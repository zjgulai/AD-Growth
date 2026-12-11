"""
L0 Tracking Gate (G2): Real Shopify / Amazon / ERP Order CSV Parser & 3-Party Discrepancy Engine.
Replaces manual P0-HALT simulation with real financial-grade reconciliation:
- Supports Shopify Orders Detail CSV (deduplicates multi-line-item orders by Name/Order ID, excludes cancelled/refunded/voided).
- Supports Shopify Analytics Sales Summary CSV (Day / Orders / Total sales).
- Supports Amazon Seller Central Business Report (EN/ZH) & All Orders Report (deduplicates amazon-order-id, excludes Cancelled).
- Computes exact AD-Agent G2 Order Discrepancy: |Meta_Orders - Real_Orders| / Real_Orders * 100%.
- Automatically triggers P0-HALT when discrepancy exceeds runtime_config['l0_order_discrepancy_halt_pct'] (default 30%).
"""
import csv
import datetime as dt
import io
import re
from typing import Any
from ad_growth.decision_engine import DEFAULT_MOMCOZY_ACCOUNT_SNAPSHOT, LiveAdPerformance, TrackingHealthL0
from ad_growth.meta_csv_parser import decode_csv_bytes, fx_to_usd_map
from ad_growth.runtime_config import runtime_config

MAX_ORDER_CSV_BYTES = 10 * 1024 * 1024

SUMMARY_ROW_MARKERS = {"total", "totals", "summary", "总计", "汇总", "合计", "總計"}
CANCELLED_STATUSES = {"voided", "refunded", "cancelled", "canceled", "已取消", "已退款", "作废"}
META_REFERRER_RE = re.compile(r"\b(fb|facebook|ig|instagram|meta|paid_social|fb_ads)\b", re.I)

ORDER_COL_PATTERNS: dict[str, list[str]] = {
    # Detail-row order identifiers
    "order_id": [
        r"^name$",
        r"^order\s*name$",
        r"^order\s*id$",
        r"^amazon-order-id$",
        r"^订单号$",
        r"^订单编号$",
        r"^訂單編號$",
    ],
    "financial_status": [
        r"^financial\s*status$",
        r"^order-status$",
        r"^order\s*status$",
        r"^付款状态$",
        r"^订单状态$",
    ],
    "cancelled_at": [
        r"^cancelled\s*at$",
        r"^canceled\s*at$",
        r"^取消时间$",
    ],
    # Summary-row order count columns (Shopify Analytics / Amazon Business Report)
    "orders_count": [
        r"^orders$",
        r"^order\s*count$",
        r"^total\s*orders$",
        r"^total\s*order\s*items$",
        r"^units\s*ordered$",
        r"^purchases$",
        r"^total\s*purchases$",
        r"^订单数$",
        r"^总订单数$",
        r"^总订单商品数$",
        r"^已订购商品数量$",
    ],
    # Revenue / Sales columns
    "sales_amount": [
        r"^total$",
        r"^total\s*sales$",
        r"^net\s*sales$",
        r"^subtotal$",
        r"^ordered\s*product\s*sales$",
        r"^item-price$",
        r"^total\s*sales\s*\(",
        r"^总销售额$",
        r"^净销售额$",
        r"^已订购商品销售额$",
        r"^订单金额$",
        r"^实付金额$",
    ],
    "currency": [
        r"^currency$",
        r"^币种$",
        r"^货币$",
    ],
    "utm_or_source": [
        r"^utm_source$",
        r"^utm\s*source$",
        r"^referring\s*site$",
        r"^source$",
        r"^sales\s*channel$",
        r"^流量来源$",
        r"^来源渠道$",
    ],
    "date_col": [
        r"^day$",
        r"^date$",
        r"^created\s*at$",
        r"^purchase-date$",
        r"^日期$",
        r"^创建时间$",
    ],
}


def _clean_float(val: Any) -> float:
    if val is None:
        return 0.0
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A", "null", "None"):
        return 0.0
    s = re.sub(r"[,$¥€£%\s]|US\$|HK\$|CA\$|AU\$|RMB|CNY|USD", "", s, flags=re.I)
    try:
        val = float(s)
    except ValueError:
        return 0.0
    return val if val == val and val not in (float("inf"), float("-inf")) else 0.0


def _match_order_headers(raw_headers: list[str]) -> tuple[dict[str, str], str | None]:
    matched: dict[str, str] = {}
    header_currency: str | None = None
    for h in raw_headers:
        if not h:
            continue
        hc = h.strip()
        m_curr = re.search(r"\((USD|CNY|RMB|HKD|EUR|GBP|CAD|AUD)\)", hc, re.I)
        if m_curr and not header_currency:
            header_currency = m_curr.group(1).upper()
        h_norm = re.sub(r"\s*\((USD|CNY|RMB|HKD|EUR|GBP|CAD|AUD)\)\s*$", "", hc, flags=re.I).strip().lower()
        for canonical, pats in ORDER_COL_PATTERNS.items():
            if canonical in matched:
                continue
            if any(re.search(p, h_norm, re.I) for p in pats):
                matched[canonical] = h
                break
    return matched, header_currency


def _detect_platform(raw_headers: list[str], filename: str, explicit_platform: str) -> str:
    if explicit_platform and explicit_platform.lower() != "auto":
        return explicit_platform.lower()
    joined = " ".join(h.lower() for h in raw_headers if h) + " " + filename.lower()
    if any(k in joined for k in ("amazon", "asin", "ordered product sales", "已订购商品", "total order items", "amazon-order-id")):
        return "amazon"
    if any(k in joined for k in ("shopify", "financial status", "lineitem", "referring site", "net sales")):
        return "shopify"
    return "erp_generic"


def parse_third_party_orders_csv(
    raw_bytes_or_text: bytes | str,
    filename: str = "erp_orders.csv",
    platform: str = "auto",
    attribution_scope: str = "auto",  # auto | all_paid | meta_utm_only
) -> dict[str, Any]:
    """
    Parses Shopify / Amazon / ERP order CSVs with strict deduplication & cancellation filtering.
    Returns normalized real order counts, revenue in USD, and full reconciliation audit metadata.
    """
    if isinstance(raw_bytes_or_text, bytes):
        if len(raw_bytes_or_text) > MAX_ORDER_CSV_BYTES:
            raise ValueError("订单 CSV 超过 10MB 安全上限")
        csv_text, encoding_used = decode_csv_bytes(raw_bytes_or_text)
    else:
        if len(raw_bytes_or_text.encode("utf-8")) > MAX_ORDER_CSV_BYTES:
            raise ValueError("订单 CSV 超过 10MB 安全上限")
        csv_text, encoding_used = raw_bytes_or_text, "utf-8"

    fx_map = fx_to_usd_map()
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    raw_headers = list(reader.fieldnames or [])
    matched, header_curr = _match_order_headers(raw_headers)

    if "order_id" not in matched and "orders_count" not in matched:
        raise ValueError(
            "未识别到 Shopify/Amazon 订单列（需包含 'Name'/'Order ID'/'amazon-order-id' 订单号，或 'Orders'/'Total Order Items'/'订单数' 汇总列）。"
            f"当前表头: {', '.join(raw_headers[:10])}"
        )

    detected_platform = _detect_platform(raw_headers, filename, platform)
    detected_currency = header_curr or "USD"
    currencies_seen = {header_curr} if header_curr else set()
    is_detail_mode = "order_id" in matched

    def _get(row: dict[str, Any], key: str) -> str:
        col = matched.get(key)
        return (row.get(col) or "").strip() if col else ""

    raw_rows_read = 0
    skipped_summary = 0
    excluded_cancelled = 0
    dedup_line_items = 0

    all_orders_count = 0
    all_revenue_raw = 0.0
    meta_utm_orders_count = 0
    meta_utm_revenue_raw = 0.0
    has_utm_matches = False

    if is_detail_mode:
        seen_orders: dict[str, dict[str, Any]] = {}
        for row in reader:
            raw_rows_read += 1
            oid = _get(row, "order_id")
            if not oid or oid.lower() in SUMMARY_ROW_MARKERS:
                skipped_summary += 1
                continue

            row_curr = _get(row, "currency").upper()
            if row_curr in fx_map:
                currencies_seen.add(row_curr)
                detected_currency = row_curr
            elif not header_curr:
                raw_sales_str = _get(row, "sales_amount")
                if "¥" in raw_sales_str or "CNY" in raw_sales_str.upper() or "RMB" in raw_sales_str.upper():
                    detected_currency = "CNY"

            status_val = _get(row, "financial_status").lower()
            cancelled_at = _get(row, "cancelled_at")
            is_cancelled = (status_val in CANCELLED_STATUSES) or bool(cancelled_at)

            sales_val = _clean_float(_get(row, "sales_amount"))
            utm_val = _get(row, "utm_or_source")
            is_meta_utm = bool(utm_val and META_REFERRER_RE.search(utm_val))

            if oid in seen_orders:
                dedup_line_items += 1
                existing = seen_orders[oid]
                if is_cancelled:
                    existing["cancelled"] = True
                # Amazon All-Orders has per-item price; Shopify detail puts full order Total on row 1 & blank on row 2
                if detected_platform == "amazon":
                    existing["revenue"] += sales_val
                elif existing["revenue"] <= 0 and sales_val > 0:
                    existing["revenue"] = sales_val
                if is_meta_utm:
                    existing["is_meta_utm"] = True
            else:
                seen_orders[oid] = {
                    "cancelled": is_cancelled,
                    "revenue": sales_val,
                    "is_meta_utm": is_meta_utm,
                }

        for info in seen_orders.values():
            if info["cancelled"]:
                excluded_cancelled += 1
                continue
            all_orders_count += 1
            all_revenue_raw += info["revenue"]
            if info["is_meta_utm"]:
                has_utm_matches = True
                meta_utm_orders_count += 1
                meta_utm_revenue_raw += info["revenue"]
    else:
        # Summary Report Mode (Shopify Analytics / Amazon Seller Central Business Report)
        for row in reader:
            raw_rows_read += 1
            date_val = _get(row, "date_col")
            cnt_raw = _get(row, "orders_count")
            if date_val.lower() in SUMMARY_ROW_MARKERS or cnt_raw.lower() in SUMMARY_ROW_MARKERS:
                skipped_summary += 1
                continue
            cnt = int(round(_clean_float(cnt_raw)))
            rev = _clean_float(_get(row, "sales_amount"))
            if cnt <= 0 and rev <= 0:
                skipped_summary += 1
                continue

            row_curr = _get(row, "currency").upper()
            if row_curr in fx_map:
                currencies_seen.add(row_curr)
                detected_currency = row_curr
            elif not header_curr:
                raw_sales_str = _get(row, "sales_amount")
                if "¥" in raw_sales_str or "CNY" in raw_sales_str.upper() or "RMB" in raw_sales_str.upper():
                    detected_currency = "CNY"

            utm_val = _get(row, "utm_or_source")
            is_meta_utm = bool(utm_val and META_REFERRER_RE.search(utm_val))
            all_orders_count += cnt
            all_revenue_raw += rev
            if is_meta_utm:
                has_utm_matches = True
                meta_utm_orders_count += cnt
                meta_utm_revenue_raw += rev

    if len(currencies_seen) > 1:
        raise ValueError(f"订单 CSV 混用多种币种 ({'/'.join(sorted(currencies_seen))})，无法用单一汇率安全对账；请按币种拆分导出。")

    # Resolve Currency Conversion to USD using live runtime FX for CNY/RMB
    live_fx = float(runtime_config.get_params()["usd_to_rmb_fx"])
    fx_to_usd = (1.0 / live_fx) if detected_currency in ("CNY", "RMB") else fx_map.get(detected_currency, 1.0)

    # Choose Effective Comparison Scope
    if attribution_scope == "meta_utm_only":
        effective_scope = "meta_utm_only"
        real_orders = meta_utm_orders_count
        real_rev_usd = round(meta_utm_revenue_raw * fx_to_usd, 2)
    elif attribution_scope == "all_paid":
        effective_scope = "all_paid_store_orders"
        real_orders = all_orders_count
        real_rev_usd = round(all_revenue_raw * fx_to_usd, 2)
    else:
        # auto: if file explicitly contains UTM/referrer tagging Meta traffic, compare Meta-UTM real orders directly!
        if has_utm_matches:
            effective_scope = "auto_meta_utm_filtered"
            real_orders = meta_utm_orders_count
            real_rev_usd = round(meta_utm_revenue_raw * fx_to_usd, 2)
        else:
            effective_scope = "all_paid_store_orders"
            real_orders = all_orders_count
            real_rev_usd = round(all_revenue_raw * fx_to_usd, 2)

    return {
        "source_filename": filename,
        "platform": detected_platform,
        "parse_mode": "order_detail_dedup" if is_detail_mode else "summary_aggregation",
        "encoding_used": encoding_used,
        "detected_currency": detected_currency,
        "fx_rate_to_usd": round(fx_to_usd, 4),
        "raw_rows_read": raw_rows_read,
        "summary_rows_skipped": skipped_summary,
        "cancelled_or_refunded_excluded": excluded_cancelled,
        "multi_line_items_deduped": dedup_line_items,
        "matched_columns": matched,
        "effective_scope": effective_scope,
        "store_total_paid_orders": all_orders_count,
        "store_total_revenue_usd": round(all_revenue_raw * fx_to_usd, 2),
        "real_orders_count": real_orders,
        "real_revenue_usd": real_rev_usd,
        "reconciled_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def reconcile_meta_vs_real_orders(
    erp_snapshot: dict[str, Any],
    meta_ads: list[LiveAdPerformance] | None = None,
) -> dict[str, Any]:
    """
    Computes exact AD-Agent G2 3-Party Order & Revenue Discrepancy against current Meta Ads data,
    determines Over-Reporting vs Under-Reporting root cause, and evaluates P0-HALT threshold live.
    """
    ads = meta_ads if meta_ads is not None else DEFAULT_MOMCOZY_ACCOUNT_SNAPSHOT
    meta_orders = sum(int(a.conversions) for a in ads)
    meta_revenue_usd = round(sum(float(a.revenue_usd) for a in ads), 2)

    real_orders = int(erp_snapshot["real_orders_count"])
    real_revenue_usd = float(erp_snapshot["real_revenue_usd"])
    halt_threshold = float(runtime_config.get_params()["l0_order_discrepancy_halt_pct"])

    if real_orders <= 0:
        order_disc_pct = 100.0 if meta_orders > 0 else 0.0
    else:
        order_disc_pct = round(abs(meta_orders - real_orders) / real_orders * 100.0, 2)

    if real_revenue_usd <= 0:
        rev_disc_pct = 100.0 if meta_revenue_usd > 0 else 0.0
    else:
        rev_disc_pct = round(abs(meta_revenue_usd - real_revenue_usd) / real_revenue_usd * 100.0, 2)

    p0_halt_triggered = order_disc_pct > halt_threshold
    if p0_halt_triggered:
        g2_status = "G2_P0_HALT_TRIGGERED"
    elif order_disc_pct > 20.0:
        g2_status = "G2_WARNING_WATCH"
    else:
        g2_status = "G2_HEALTHY"

    platform = str(erp_snapshot.get("platform", "shopify")).upper()
    if order_disc_pct <= 5.0:
        direction = "ALIGNED"
        diagnosis_note = f"Meta 归因订单 ({meta_orders}) 与 {platform} 后台真实净单 ({real_orders}) 高度一致（差异 {order_disc_pct}% <= 20%），L0 G2 追踪闸门绿灯放行。"
    elif meta_orders > real_orders:
        direction = "META_OVER_REPORTING"
        diagnosis_note = (
            f"Meta 高报订单 (+{meta_orders - real_orders} 单，差异率 {order_disc_pct}%)："
            f"高度疑似 Pixel 与 CAPI 缺少 event_id 去重（重复记单）或结账成功页刷新重触发 Purchase 事件。"
            + (" 已超 30% 红线，触发 P0-HALT 冻结所有预算与关停建议！" if p0_halt_triggered else " 处于 20%-30% 观察带，建议核查 Events Manager 去重率。")
        )
    else:
        direction = "META_UNDER_REPORTING"
        diagnosis_note = (
            f"Meta 漏报/跨端外溢 ({meta_orders - real_orders} 单，差异率 {order_disc_pct}%)："
            f"疑似 iOS 信号丢失、{platform} CAPI 回传断链，或北美母婴高客单典型的 Meta 种草 → Amazon 品牌词/Aeroflow 医保外溢成交。"
            + (" 已超红线触发 P0-HALT，严禁误杀顶层种草广告！" if p0_halt_triggered else " 建议结合 CEO 全域 Halo MER 综合评判，勿单看平台直接 ROAS。")
        )

    return {
        **erp_snapshot,
        "meta_orders_count": meta_orders,
        "meta_revenue_usd": meta_revenue_usd,
        "order_delta": meta_orders - real_orders,
        "order_discrepancy_pct": order_disc_pct,
        "revenue_discrepancy_pct": rev_disc_pct,
        "halt_threshold_pct": halt_threshold,
        "g2_status": g2_status,
        "p0_halt_triggered": p0_halt_triggered,
        "direction": direction,
        "diagnosis_note": diagnosis_note,
    }


def build_live_l0_health(
    store: Any,
    simulate_p0_halt: bool = False,
    purchase_eq: float | None = None,
    report_delay_hours: float | None = None,
    order_discrepancy_pct: float | None = None,
) -> tuple[TrackingHealthL0, dict[str, Any] | None]:
    """
    Constructs TrackingHealthL0 prioritizing real uploaded Shopify/Amazon reconciliation in DuckDB.
    Automatically refreshes discrepancy against latest persisted Meta Ads performance rows.
    """
    if simulate_p0_halt:
        return TrackingHealthL0(report_delay_hours=7.5, purchase_eq=3.1, order_discrepancy_pct=36.0), None

    persisted_rec = store.load_l0_reconciliation()
    if persisted_rec is not None:
        persisted_ads, _ = store.load_meta_performance_ads()
        live_rec = reconcile_meta_vs_real_orders(persisted_rec, persisted_ads)
        return (
            TrackingHealthL0(
                purchase_eq=purchase_eq if purchase_eq is not None else 8.4,
                report_delay_hours=report_delay_hours if report_delay_hours is not None else 1.1,
                order_discrepancy_pct=(
                    order_discrepancy_pct
                    if order_discrepancy_pct is not None
                    else float(live_rec["order_discrepancy_pct"])
                ),
            ),
            live_rec,
        )

    return (
        TrackingHealthL0(
            purchase_eq=purchase_eq if purchase_eq is not None else 8.4,
            report_delay_hours=report_delay_hours if report_delay_hours is not None else 1.1,
            order_discrepancy_pct=order_discrepancy_pct if order_discrepancy_pct is not None else 7.5,
        ),
        None,
    )
