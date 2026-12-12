"""Deterministic Amazon search-term four-layer routing and A10 synergy engine."""
import csv
import datetime as dt
import io
import math
import re
from typing import Any

from ad_growth.runtime_config import runtime_config

MAX_AMAZON_PPC_CSV_BYTES = 10 * 1024 * 1024
BAYESIAN_KAPPA = 20.0
PRIOR_CVR = 0.03
NEGATIVE_FREEZE_WINDOW_DAYS = 14


def _canon_header(value: str) -> str:
    text = str(value or "").strip().lower().replace("%", "pct")
    return "".join(ch for ch in text if ch.isalnum())


_COLUMN_ALIASES = {
    "customersearchterm": "search_term",
    "searchterm": "search_term",
    "客户搜索词": "search_term",
    "搜索词": "search_term",
    "campaignname": "campaign_name",
    "广告活动名称": "campaign_name",
    "adgroupname": "ad_group_name",
    "广告组名称": "ad_group_name",
    "matchtype": "match_type",
    "匹配类型": "match_type",
    "impressions": "impressions",
    "展示量": "impressions",
    "曝光量": "impressions",
    "clicks": "clicks",
    "点击量": "clicks",
    "spend": "spend",
    "花费": "spend",
    "7daytotalsales": "sales",
    "14daytotalsales": "sales",
    "totalsales": "sales",
    "总销售额": "sales",
    "销售额": "sales",
    "7daytotalorders": "orders",
    "14daytotalorders": "orders",
    "totalorders": "orders",
    "总订单数": "orders",
    "订单数": "orders",
    "startdate": "start_date",
    "开始日期": "start_date",
    "enddate": "end_date",
    "结束日期": "end_date",
    "days": "days",
    "天数": "days",
    "organicrank": "organic_rank",
    "自然排名": "organic_rank",
    "inkeywordmatrix": "in_keyword_matrix",
    "词库已覆盖": "in_keyword_matrix",
    "sku": "sku_code",
    "skucode": "sku_code",
    "产线": "sku_code",
    "market": "market",
    "市场": "market",
}
_COLUMN_ALIASES = {_canon_header(k): v for k, v in _COLUMN_ALIASES.items()}


def _decode_csv_text(raw_bytes_or_text: bytes | bytearray | str, engine_label: str) -> str:
    raw = raw_bytes_or_text if isinstance(raw_bytes_or_text, (bytes, bytearray)) else bytes(str(raw_bytes_or_text), "utf-8")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{engine_label} CSV encoding unsupported")


def _number(value: Any, field: str, filename: str, default: float = 0.0) -> float:
    text = str(value or "").strip()
    if not text:
        return default
    cleaned = text.replace(",", "").replace("$", "").replace("€", "").replace("£", "").replace("¥", "").replace("%", "")
    try:
        result = float(cleaned)
    except ValueError as exc:
        raise ValueError(f"{filename}: numeric parse failed for {field}: {text}") from exc
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{filename}: non-finite or negative numeric value for {field}")
    return result


def _optional_number(value: Any, field: str, filename: str) -> float | None:
    if str(value or "").strip() == "":
        return None
    return _number(value, field, filename)


def _parse_bool(value: Any) -> bool | None:
    text = str(value or "").strip().lower()
    if not text:
        return None
    if text in {"1", "true", "yes", "y", "covered", "是", "已覆盖"}:
        return True
    if text in {"0", "false", "no", "n", "uncovered", "否", "未覆盖"}:
        return False
    return None


def _parse_date(value: Any) -> dt.date | None:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def parse_amazon_search_term_csv(raw_bytes_or_text: bytes | bytearray | str, filename: str = "amz_search_terms.csv") -> list[dict[str, Any]]:
    """Parse and aggregate an English/Chinese Amazon Search Term Report, stripping total rows."""
    text = _decode_csv_text(raw_bytes_or_text, "Amazon search term")
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    for raw_row in csv.DictReader(io.StringIO(text)):
        row = {
            _COLUMN_ALIASES.get(_canon_header(k), _canon_header(k)): (v or "").strip()
            for k, v in raw_row.items()
            if k is not None
        }
        term = str(row.get("search_term", "")).strip()
        if not term or any(x in term.lower() for x in ("total", "总计", "汇总")):
            continue
        campaign = str(row.get("campaign_name", "")).strip() or "Unknown Campaign"
        match = str(row.get("match_type", "")).strip().upper() or "UNKNOWN"
        key = (term.lower(), match, campaign)
        entry = grouped.setdefault(
            key,
            {
                "search_term": term,
                "campaign_name": campaign,
                "ad_group_name": str(row.get("ad_group_name", "")).strip(),
                "match_type": match,
                "impressions": 0.0,
                "clicks": 0.0,
                "spend": 0.0,
                "sales": 0.0,
                "orders": 0.0,
                "organic_rank": None,
                "in_keyword_matrix": None,
                "sku_code": str(row.get("sku_code", "")).strip().upper(),
                "market": str(row.get("market", "")).strip().upper(),
                "_min_date": None,
                "_max_date": None,
                "_days": 0.0,
            },
        )
        for field in ("impressions", "clicks", "spend", "sales", "orders"):
            entry[field] += _number(row.get(field), field, filename)
        organic = _optional_number(row.get("organic_rank"), "organic_rank", filename)
        if organic is not None:
            entry["organic_rank"] = int(organic) if entry["organic_rank"] is None else min(int(entry["organic_rank"]), int(organic))
        covered = _parse_bool(row.get("in_keyword_matrix"))
        if covered is not None:
            entry["in_keyword_matrix"] = covered if entry["in_keyword_matrix"] is None else bool(entry["in_keyword_matrix"] or covered)
        entry["_days"] = max(entry["_days"], _number(row.get("days"), "days", filename))
        for field, boundary in (("start_date", "_min_date"), ("end_date", "_max_date")):
            parsed = _parse_date(row.get(field))
            if parsed is None:
                continue
            current = entry[boundary]
            if current is None or (boundary == "_min_date" and parsed < current) or (boundary == "_max_date" and parsed > current):
                entry[boundary] = parsed
        if not entry.get("sku_code"):
            entry["sku_code"] = str(row.get("sku_code", "")).strip().upper()
        if not entry.get("market"):
            entry["market"] = str(row.get("market", "")).strip().upper()

    rows: list[dict[str, Any]] = []
    all_starts = [entry["_min_date"] for entry in grouped.values() if entry["_min_date"]]
    all_ends = [entry["_max_date"] for entry in grouped.values() if entry["_max_date"]]
    report_span = (max(all_ends) - min(all_starts)).days + 1 if all_starts and all_ends else 0
    for entry in grouped.values():
        if entry["clicks"] <= 0 and entry["impressions"] <= 0 and entry["orders"] <= 0:
            continue
        date_span = 0
        if entry["_min_date"] and entry["_max_date"]:
            date_span = (entry["_max_date"] - entry["_min_date"]).days + 1
        entry["report_window_days"] = int(report_span)
        entry["window_days"] = int(max(entry["_days"], date_span, report_span, 0))
        entry["start_date"] = entry["_min_date"].isoformat() if entry["_min_date"] else ""
        entry["end_date"] = entry["_max_date"].isoformat() if entry["_max_date"] else ""
        for private in ("_min_date", "_max_date", "_days"):
            entry.pop(private, None)
        entry["orders"] = int(round(entry["orders"]))
        entry["clicks"] = int(round(entry["clicks"]))
        entry["impressions"] = int(round(entry["impressions"]))
        rows.append(entry)
    if not rows:
        raise ValueError("Amazon search term CSV contains no valid search-term rows")
    return rows


def _is_brand_term(search_term: str) -> bool:
    term = str(search_term or "").lower()
    if "momcozy" in term or "jelly strip" in term or "air 1" in term:
        return True
    return any(re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", term) for token in ("m5", "m9", "s12", "v2"))


def _clamp_bid_adjustment(value: float) -> float:
    return max(-15.0, min(15.0, round(value, 1)))


def analyze_amazon_search_terms(
    rows: list[dict[str, Any]],
    target_acos_pct: float = 25.0,
    sku_code: str = "M5",
    market: str = "NA",
    tiktok_external_daily_clicks: int = 0,
) -> dict[str, Any]:
    """Route search terms into harvest/expand/negative/observe layers with deterministic read-only experiments."""
    if target_acos_pct <= 0 or not math.isfinite(float(target_acos_pct)):
        raise ValueError("target_acos_pct must be a positive finite number")
    sku = str(sku_code or "M5").upper()
    sku_profile = runtime_config.get_skus().get(sku, {})
    aov = float(sku_profile.get("aov_usd", 199.99) or 199.99)
    inventory_rate = float(sku_profile.get("inventory_rate_pct", 100.0) or 100.0)
    window_days = max((int(r.get("window_days") or 0) for r in rows), default=0)
    mature = window_days >= NEGATIVE_FREEZE_WINDOW_DAYS
    analyzed: list[dict[str, Any]] = []
    suppressed_negative_count = 0

    for raw in rows:
        row = dict(raw)
        clicks = float(row.get("clicks") or 0.0)
        impressions = float(row.get("impressions") or 0.0)
        spend = float(row.get("spend") or 0.0)
        sales = float(row.get("sales") or 0.0)
        orders = int(row.get("orders") or 0)
        posterior_cvr = (orders + BAYESIAN_KAPPA * PRIOR_CVR) / (clicks + BAYESIAN_KAPPA) if clicks + BAYESIAN_KAPPA else PRIOR_CVR
        cpc = spend / max(clicks, 1.0)
        posterior_acos = cpc / max(posterior_cvr * aov, 0.01) * 100.0
        actual_acos = spend / sales * 100.0 if sales > 0 else None
        actual_for_compare = actual_acos if actual_acos is not None else float("inf")
        ctr = clicks / impressions * 100.0 if impressions > 0 else 0.0
        is_brand = _is_brand_term(row.get("search_term", ""))
        match_type = str(row.get("match_type", "")).upper()
        in_matrix = row.get("in_keyword_matrix")

        harvest = orders >= 2 and actual_for_compare <= target_acos_pct and match_type != "EXACT"
        expand = (orders == 1 and actual_for_compare <= target_acos_pct * 1.15) or (ctr >= 0.65 and posterior_acos <= target_acos_pct)
        negative = mature and (
            (orders == 0 and clicks >= 22 and posterior_acos > target_acos_pct * 1.6)
            or (orders > 0 and clicks >= 25 and actual_for_compare > target_acos_pct * 1.85 and posterior_acos > target_acos_pct * 1.5)
        )
        negative_would_trigger_without_maturity = (
            (orders == 0 and clicks >= 22 and posterior_acos > target_acos_pct * 1.6)
            or (orders > 0 and clicks >= 25 and actual_for_compare > target_acos_pct * 1.85 and posterior_acos > target_acos_pct * 1.5)
        )
        if negative_would_trigger_without_maturity and not mature:
            suppressed_negative_count += 1

        if harvest:
            layer = "HARVEST_EXACT"
            adjustment = 12.0
        elif expand:
            layer = "EXPAND_PHRASE_BROAD"
            adjustment = 10.0
        elif negative:
            layer = "NEGATIVE_EXACT_BAYES"
            adjustment = 0.0
        else:
            layer = "OBSERVE_HOLD"
            adjustment = 0.0

        uncovered_gold = bool(harvest and (in_matrix is False or (match_type in {"AUTO", "BROAD"} and in_matrix is not True)))
        if uncovered_gold:
            adjustment = 15.0
        measured_brand_cvr = orders / clicks if clicks > 0 else 0.0
        cvr_brand = measured_brand_cvr if is_brand and clicks >= 20 and measured_brand_cvr > 0 else (0.10 if is_brand else None)
        bid_max = round(aov * cvr_brand * target_acos_pct / 100.0, 2) if cvr_brand else None
        organic_rank = row.get("organic_rank")
        a10_action = None
        a10_recovery_line = ""
        if not is_brand and organic_rank is not None and 1 <= int(organic_rank) <= 3 and actual_for_compare > target_acos_pct * 0.85:
            a10_action = "TOP3_CANNIBALIZATION_DOWNSHIFT"
            adjustment = -12.0
            a10_recovery_line = "若 7 日内自然排名跌至 >=5 或总会话跌 >=15% 立即恢复原出价"

        adjustment = _clamp_bid_adjustment(adjustment)
        if layer == "HARVEST_EXACT":
            action_text = "移入 EXACT 精确收割并运行 +10%~+15% 7日只读实验"
        elif layer == "EXPAND_PHRASE_BROAD":
            action_text = "以 +10% 词组/广泛拓流实验观察 7 日"
        elif layer == "NEGATIVE_EXACT_BAYES":
            action_text = "[Negative Exact] 建议加入精确否词，人工复核后执行"
        else:
            action_text = "样本不足或受贝叶斯先验保护，继续观察"
        if a10_action:
            action_text += "；自然 Top3 防蚕食分步降档 -12%"

        analyzed.append({
            **row,
            "sku_code": row.get("sku_code") or sku,
            "market": row.get("market") or market,
            "actual_acos_pct": round(actual_acos, 2) if actual_acos is not None else None,
            "posterior_cvr_pct": round(posterior_cvr * 100.0, 3),
            "posterior_acos_pct": round(posterior_acos, 2),
            "cpc": round(cpc, 2),
            "ctr_pct": round(ctr, 3),
            "is_brand_term": is_brand,
            "cvr_brand": round(cvr_brand, 4) if cvr_brand else None,
            "bid_max": bid_max,
            "layer": layer,
            "routing_layer": layer,
            "uncovered_gold_term": uncovered_gold,
            "a10_synergy_action": a10_action,
            "a10_recovery_line": a10_recovery_line,
            "recommended_bid_adjustment_pct": adjustment,
            "recommended_action": action_text,
            "experiment_7d": {
                "duration_days": 7,
                "bid_adjustment_pct": adjustment,
                "readonly": True,
                "rollback_condition": "若 CTR/CVR/自然排名或总会话显著恶化，立即恢复原出价",
            },
            "auto_write_allowed": False,
        })

    total = len(analyzed)
    total_clicks = sum(float(r.get("clicks") or 0) for r in analyzed)
    negative = [r for r in analyzed if r["layer"] == "NEGATIVE_EXACT_BAYES"]
    harvest_rows = [r for r in analyzed if r["layer"] == "HARVEST_EXACT"]
    uncovered = [r for r in harvest_rows if r["uncovered_gold_term"]]
    cannibal = [r for r in analyzed if r["a10_synergy_action"] == "TOP3_CANNIBALIZATION_DOWNSHIFT"]
    brand_rows = [r for r in analyzed if r["is_brand_term"]]
    waste_click_share = sum(float(r.get("clicks") or 0) for r in negative) / max(total_clicks, 1.0)
    uncovered_ratio = len(uncovered) / max(len(harvest_rows), 1)
    cannibal_ratio = len(cannibal) / max(total, 1)
    brand_gap_penalty = 0.0 if brand_rows else 8.0
    health_score = max(0, min(100, round(100 - waste_click_share * 45 - uncovered_ratio * 25 - cannibal_ratio * 20 - brand_gap_penalty)))
    brand_bid_values = [r["bid_max"] for r in brand_rows if r.get("bid_max") is not None]

    priority_queue = {
        "P0_negative_or_cannibalization": [r["search_term"] for r in analyzed if r["layer"] == "NEGATIVE_EXACT_BAYES" or r["a10_synergy_action"]],
        "P1_uncovered_gold_terms": [r["search_term"] for r in uncovered],
        "P2_expand_experiments": [r["search_term"] for r in analyzed if r["layer"] == "EXPAND_PHRASE_BROAD"],
        "P3_observe_hold": [r["search_term"] for r in analyzed if r["layer"] == "OBSERVE_HOLD"],
    }
    return {
        "sku_code": sku,
        "market": market,
        "target_acos_pct": target_acos_pct,
        "aov_used": round(aov, 2),
        "window_days": window_days,
        "window_maturity": "MATURE_14D_PLUS" if mature else "UNDER_14D_LOW_CONFIDENCE",
        "window_confidence_note": "样本窗口已满 14 天，可评估成熟否词" if mature else "样本窗口不足 14 天，防高客单延迟归因误否；低置信度，禁止输出激进否词并统一降级为 OBSERVE_HOLD",
        "negative_suppressed_by_under_14d_window_count": suppressed_negative_count if not mature else 0,
        "terms_count": total,
        "terms": analyzed,
        "uncovered_gold_terms": uncovered,
        "brand_defense": {
            "brand_terms_count": len(brand_rows),
            "bid_max": max(brand_bid_values) if brand_bid_values else None,
            "formula": "bid_max = AOV × CVR_brand × target_ACOS / 100",
        },
        "a10_external_synergy": {
            "tiktok_external_daily_clicks": int(tiktok_external_daily_clicks or 0),
            "external_weight": 3.2,
            "equivalent_internal_search_push_clicks": round((tiktok_external_daily_clicks or 0) * 3.2, 2),
            "inventory_rate_pct": inventory_rate,
            "external_heating_blocked": inventory_rate < 90.0,
            "block_reason": "SKU inventory_rate_pct < 90%，联动阻断站外加热" if inventory_rate < 90.0 else "",
        },
        "health_score": health_score,
        "health_score_formula": "100 - waste_click_share*45 - uncovered_gold_ratio*25 - a10_cannibal_ratio*20 - brand_gap_penalty",
        "priority_queue": priority_queue,
        "bid_adjustment_bounds_pct": [-15.0, 15.0],
        "auto_write_allowed": False,
        "disclaimer": "0-100 健康分仅用于排查优先级排序，严格只读人工复核，不自动改写 Amazon 账户",
    }


def analyze_amazon_search_term_report(
    raw_bytes_or_text: bytes | bytearray | str,
    filename: str = "amz_search_terms.csv",
    target_acos_pct: float = 25.0,
    sku_code: str = "M5",
    market: str = "NA",
    tiktok_external_daily_clicks: int = 0,
) -> dict[str, Any]:
    rows = parse_amazon_search_term_csv(raw_bytes_or_text, filename=filename)
    return analyze_amazon_search_terms(
        rows,
        target_acos_pct=target_acos_pct,
        sku_code=sku_code,
        market=market,
        tiktok_external_daily_clicks=tiktok_external_daily_clicks,
    )
