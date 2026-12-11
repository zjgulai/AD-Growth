"""
Meta Ads Manager Real Export CSV Parser & Caliber Reconciler (EN / ZH-CN / ZH-TW).
Implements AD-Agent brain/AGENTS.md & ad-account-write-safety-gate.md mandates:
1. Reconcile Numerator / Denominator / Deduplication / Time-Window BEFORE computing ratios.
2. Automatically strip Meta 'Total / 总计 / Summary' rows (empty Ad Name) to prevent double-counting.
3. Verify Currency (USD / CNY / RMB / HKD / EUR / GBP) before emitting any dollar-denominated action.
4. Support both single-row-per-ad exports AND 'Breakdown: By Day' multi-row exports (extracting true Peak CTR).
"""
import csv
import datetime as dt
import io
import math
import re
from dataclasses import asdict, dataclass
from typing import Any
from ad_growth.decision_engine import LiveAdPerformance
from ad_growth.runtime_config import runtime_config

MAX_META_CSV_BYTES = 10 * 1024 * 1024

# Static non-USD display currencies remain fixed reference rates; CNY/RMB follow the live
# runtime FX caliber so Finance, CEO cockpit and Meta CSV normalization never drift apart.
def fx_to_usd_map() -> dict[str, float]:
    live_fx = float(runtime_config.get_params()["usd_to_rmb_fx"])
    return {
        "USD": 1.0,
        "CNY": 1.0 / live_fx,
        "RMB": 1.0 / live_fx,
        "HKD": 1.0 / 7.80,
        "EUR": 1.08,
        "GBP": 1.27,
        "CAD": 0.73,
        "AUD": 0.66,
    }


SUPPORTED_CURRENCIES = {"USD", "CNY", "RMB", "HKD", "EUR", "GBP", "CAD", "AUD"}

# Ordered regex patterns for canonical Meta Ads Manager columns (English + Simplified/Traditional Chinese)
COLUMN_PATTERNS: dict[str, list[str]] = {
    "ad_id": [
        r"^ad\s*id$",
        r"^ad_id$",
        r"^广告编号$",
        r"^广告\s*id$",
        r"^廣告編號$",
    ],
    "ad_name": [
        r"^ad\s*name$",
        r"^ad_name$",
        r"^headline$",
        r"^广告名称$",
        r"^廣告名稱$",
        r"^广告标题$",
    ],
    "adset_name": [
        r"^ad\s*set\s*name$",
        r"^adset_name$",
        r"^广告组名称$",
        r"^廣告組合名稱$",
    ],
    "campaign_name": [
        r"^campaign\s*name$",
        r"^campaign_name$",
        r"^广告系列名称$",
        r"^行銷活動名稱$",
    ],
    "currency": [
        r"^currency$",
        r"^币种$",
        r"^货币$",
        r"^幣別$",
    ],
    "spend": [
        r"^amount\s*spent",
        r"^spend",
        r"^已?花费金额",
        r"^花費金額",
        r"^总花费",
        r"^广告花费",
    ],
    "impressions": [
        r"^impressions$",
        r"^展示次数$",
        r"^曝光量?$",
        r"^曝光次數$",
    ],
    "reach": [
        r"^reach$",
        r"^覆盖人数$",
        r"^触达人数$",
        r"^觸及人數$",
    ],
    "frequency": [
        r"^frequency$",
        r"^频次$",
        r"^频率$",
        r"^頻率$",
    ],
    "cpm": [
        r"^cpm",
        r"^千次展示费用",
        r"^每千次曝光成本",
    ],
    "plays_3s": [
        r"^3-second\s*video\s*plays",
        r"^3s.*plays",
        r"^video_plays_3s$",
        r"视频\s*3\s*秒播放",
        r"3\s*秒视频播放",
        r"3秒播放次数",
        r"3\s*秒影片觀看",
    ],
    "hook_3s_rate": [
        r"^hook_3s_rate",
        r"^3s\s*hook\s*rate",
        r"^3秒播放率",
        r"^前3秒完播率",
    ],
    "thruplays": [
        r"^thruplays?$",
        r"thruplay\s*次数",
        r"thruplay\s*次數",
        r"^视频完播次数$",
    ],
    "link_clicks": [
        r"^link\s*clicks$",
        r"^inline\s*link\s*clicks$",
        r"^链接点击量$",
        r"^独立链接点击量$",
        r"^連結點擊次數$",
    ],
    "link_ctr": [
        r"^ctr\s*\(link",
        r"^link_ctr",
        r"^链接点击率",
        r"^ctr（链接",
        r"^連結點閱率",
    ],
    "peak_link_ctr": [
        r"^peak.*ctr",
        r"^历史峰值点击率",
        r"^峰值链接点击率",
    ],
    "lpv": [
        r"^landing\s*page\s*views$",
        r"^website\s*landing\s*page\s*views$",
        r"^落地页浏览量$",
        r"^着陆页浏览量$",
        r"^連結頁面瀏覽次數$",
    ],
    "atc": [
        r"^adds?\s*to\s*cart$",
        r"^website\s*adds?\s*to\s*cart$",
        r"^加入购物车",
        r"^网站加入购物车",
        r"^加购次数$",
        r"^加到購物車",
    ],
    "ic": [
        r"^checkouts?\s*initiated$",
        r"^initiated\s*checkouts?$",
        r"^website\s*checkouts?\s*initiated$",
        r"^发起结账",
        r"^网站发起结账",
        r"^开始结账",
        r"^開始結帳",
    ],
    "purchases": [
        r"^purchases?$",
        r"^website\s*purchases?$",
        r"^购物次数$",
        r"^网站购物$",
        r"^购买次数$",
        r"^购物$",
        r"^購買次數$",
    ],
    "results": [
        r"^results$",
        r"^成效$",
        r"^成果$",
    ],
    "result_indicator": [
        r"^result\s*indicator$",
        r"^result\s*type$",
        r"^成效类型$",
        r"^成效指标$",
    ],
    "revenue": [
        r"purchases?\s*conversion\s*value",
        r"^conversion\s*value",
        r"^revenue",
        r"购物转化价值",
        r"网站购物转化价值",
        r"购买转化价值",
        r"销售额",
        r"購買轉換值",
    ],
    "day_date": [
        r"^day$",
        r"^date$",
        r"^单日$",
        r"^日期$",
    ],
    "reporting_starts": [
        r"^reporting\s*starts$",
        r"^starts$",
        r"^报告开始日期$",
        r"^开始日期$",
        r"^分析報告開始$",
    ],
    "reporting_ends": [
        r"^reporting\s*ends$",
        r"^ends$",
        r"^报告结束日期$",
        r"^结束日期$",
        r"^分析報告結束$",
    ],
    "days_running": [
        r"^days_running$",
        r"^days\s*active$",
        r"^投放天数$",
        r"^活跃天数$",
    ],
    "hours_since_edit": [
        r"^hours_since_last_change$",
        r"^last\s*significant\s*edit",
        r"^上次重要编辑",
        r"^距上次编辑小时",
    ],
    "sku_code": [
        r"^sku$",
        r"^sku_code$",
        r"^产线$",
        r"^产品型号$",
    ],
    "channel": [
        r"^channel$",
        r"^渠道$",
    ],
    "lcp_sec": [
        r"^lcp_sec$",
        r"^首屏加载秒数$",
    ],
    "message_match": [
        r"^message_match$",
        r"^落地页匹配$",
    ],
}

SUMMARY_MARKERS = {"total", "totals", "summary", "总计", "汇总", "合计", "總計", "平均值"}


@dataclass
class MetaCSVImportReport:
    source_filename: str
    encoding_used: str
    detected_currency: str
    fx_rate_to_usd: float
    raw_rows_read: int
    summary_or_empty_rows_skipped: int
    daily_breakdown_rows_merged: int
    unique_ads_loaded: int
    matched_columns: dict[str, str]
    warnings: list[str]


def decode_csv_bytes(raw_bytes: bytes) -> tuple[str, str]:
    encodings = ("utf-8-sig", "utf-8", "gb18030", "latin-1") if raw_bytes.startswith(b"\xef\xbb\xbf") else ("utf-8", "gb18030", "latin-1")
    for enc in encodings:
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace"), "utf-8-replace"


def _clean_num(val: Any) -> float:
    if val is None:
        return 0.0
    s = str(val).strip()
    if not s or s in ("-", "--", "N/A", "n/a", "null", "None"):
        return 0.0
    s = re.sub(r"[,$¥€£%\s]|HK\$|CA\$|AU\$|RMB|CNY|USD", "", s, flags=re.I)
    try:
        num = float(s)
    except ValueError:
        return 0.0
    return num if math.isfinite(num) else 0.0


def _parse_date(val: str) -> dt.date | None:
    s = (val or "").strip()
    if not s or s.lower() in ("ongoing", "进行中", "-"):
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _match_headers(raw_headers: list[str]) -> tuple[dict[str, str], str | None]:
    """Maps canonical field -> exact CSV header name, and detects currency suffix like '(CNY)'."""
    matched: dict[str, str] = {}
    header_currency: str | None = None

    for h in raw_headers:
        if not h:
            continue
        h_clean = h.strip()
        m_curr = re.search(r"\((USD|CNY|RMB|HKD|EUR|GBP|CAD|AUD)\)", h_clean, re.I)
        if m_curr and not header_currency:
            header_currency = m_curr.group(1).upper()

        # Strip currency suffix for pattern matching
        h_norm = re.sub(r"\s*\((USD|CNY|RMB|HKD|EUR|GBP|CAD|AUD)\)\s*$", "", h_clean, flags=re.I).strip().lower()

        for canonical, patterns in COLUMN_PATTERNS.items():
            if canonical in matched:
                continue
            if any(re.search(pat, h_norm, re.I) for pat in patterns):
                matched[canonical] = h
                break

    return matched, header_currency


def infer_momcozy_sku(text_blob: str) -> str:
    t = text_blob.lower()
    if any(k in t for k in ("m9", "mobile flow", "mobile-flow")):
        return "M9"
    if any(k in t for k in ("s12", "s12 pro", "s12pro")):
        return "S12_PRO"
    if any(k in t for k in ("air 1", "air1", "air-1", "ultra-slim", "slim")):
        return "AIR_1"
    if any(k in t for k in ("v2", "v1", "hospital-grade", "hospital grade", "医院级")):
        return "V2"
    if any(k in t for k in ("bra", "jelly", "nursing bra", "文胸", "哺乳内衣", "内衣")):
        return "JELLY_BRA"
    return "M5"


def infer_channel(text_blob: str) -> str:
    t = text_blob.lower()
    if any(k in t for k in ("tiktok", "tt_shop", "tt-", "tt ", "tk_", "抖音")):
        return "tiktok_shop"
    if any(k in t for k in ("amazon", "amz", "fba", "亚马逊")):
        return "amazon_halo"
    return "shopify_dtc"


def infer_campaign_role(text_blob: str) -> str:
    t = text_blob.lower()
    if any(k in t for k in ("scale", "scaling", "asc", "advantage+", "winner", "evergreen", "放量", "扩量", "主力", "常青")):
        return "scaling_80"
    return "testing_20"


def _parse_hours_since_edit(raw_val: str, reference_end: dt.date | None, default_hours: int = 72) -> int:
    s = (raw_val or "").strip()
    if not s:
        return default_hours
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return max(0, int(float(s)))
    edit_date = _parse_date(s)
    if edit_date and reference_end:
        return max(0, (reference_end - edit_date).days * 24)
    return default_hours


def parse_meta_ads_manager_csv(
    raw_bytes_or_text: bytes | str,
    filename: str = "meta_export.csv",
    existing_message_match_map: dict[str, str] | None = None,
    historical_peak_ctr_map: dict[str, float] | None = None,
    default_hours_since_edit: int = 72,
) -> tuple[list[LiveAdPerformance], MetaCSVImportReport]:
    if isinstance(raw_bytes_or_text, bytes):
        csv_text, encoding_used = decode_csv_bytes(raw_bytes_or_text)
    else:
        csv_text, encoding_used = raw_bytes_or_text, "utf-8"

    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    raw_headers = list(reader.fieldnames or [])
    matched_cols, header_curr = _match_headers(raw_headers)

    warnings: list[str] = []
    if "spend" not in matched_cols:
        raise ValueError(
            "未检测到 Meta 花费列（需包含 'Amount spent' 或 '花费金额'）。当前表头: " + ", ".join(raw_headers[:10])
        )

    measurement_labels = {
        "impressions": "展示次数",
        "link_clicks": "链接点击量",
        "lpv": "落地页浏览量",
        "atc": "加入购物车",
        "ic": "发起结账",
        "purchases": "购物次数",
        "revenue": "购物转化价值",
    }
    missing_measurements = [label for key, label in measurement_labels.items() if key not in matched_cols]
    if missing_measurements:
        warnings.append(
            "缺少漏斗对账列: " + "、".join(missing_measurements) + "；对应比率只能按保守估计展示，禁止据此直接执行广告账户写操作。"
        )

    mm_lookup = {k.lower(): v for k, v in (existing_message_match_map or {}).items()}
    hist_peaks = {k.lower(): v for k, v in (historical_peak_ctr_map or {}).items()}

    detected_currency = header_curr or "USD"
    raw_rows_read = 0
    skipped_summary = 0
    merged_daily_rows = 0
    currency_observations: set[str] = set()

    # Group accumulator keyed by ad_id (or normalized ad_name) to handle By-Day breakdowns cleanly
    grouped: dict[str, dict[str, Any]] = {}

    def _get(row: dict[str, Any], key: str) -> str:
        col = matched_cols.get(key)
        return (row.get(col) or "").strip() if col else ""

    for row in reader:
        raw_rows_read += 1
        ad_id_val = _get(row, "ad_id")
        ad_name_val = _get(row, "ad_name")
        camp_val = _get(row, "campaign_name")
        adset_val = _get(row, "adset_name")

        # Filter out Meta Summary / Total rows (blank Ad Name & blank Ad ID, or 'Total'/'总计')
        if not ad_name_val and not ad_id_val:
            skipped_summary += 1
            continue
        if ad_name_val.lower() in SUMMARY_MARKERS or ad_id_val.lower() in SUMMARY_MARKERS:
            skipped_summary += 1
            continue
        if ad_name_val.lower().startswith("results from ") or ad_name_val.startswith("共 ") and "个广告" in ad_name_val:
            skipped_summary += 1
            continue

        spend_raw = _clean_num(_get(row, "spend"))
        impr_raw = _clean_num(_get(row, "impressions"))
        if spend_raw <= 0 and impr_raw <= 0:
            skipped_summary += 1
            continue

        # Currency evidence is collected only from real ad rows. Mixed evidence is rejected below because one
        # scalar FX rate cannot safely normalize a mixed-currency export.
        row_currency: str | None = None
        row_curr = _get(row, "currency").upper()
        if row_curr in SUPPORTED_CURRENCIES:
            row_currency = row_curr
        elif not header_curr:
            raw_spend_str = _get(row, "spend")
            upper_spend = raw_spend_str.upper()
            if "¥" in raw_spend_str or "RMB" in upper_spend or "CNY" in upper_spend:
                row_currency = "CNY"
            elif "HK$" in upper_spend:
                row_currency = "HKD"
            elif "€" in raw_spend_str or "EUR" in upper_spend:
                row_currency = "EUR"
            elif "£" in raw_spend_str or "GBP" in upper_spend:
                row_currency = "GBP"
        if row_currency:
            currency_observations.add(row_currency)

        group_key = (ad_id_val or ad_name_val).strip()
        row_clicks = _clean_num(_get(row, "link_clicks"))
        row_ctr_pct = (
            (row_clicks / impr_raw * 100.0)
            if impr_raw > 0 and "link_clicks" in matched_cols
            else _clean_num(_get(row, "link_ctr"))
        )

        # Resolve purchase count (Purchases column preferred; Results only counts when its indicator is explicitly purchase-like)
        if "purchases" in matched_cols:
            purch_raw = _clean_num(_get(row, "purchases"))
        else:
            ind = _get(row, "result_indicator").lower()
            purch_raw = _clean_num(_get(row, "results")) if ("purchase" in ind or "购物" in ind or "购买" in ind) else 0.0

        d_day = _parse_date(_get(row, "day_date"))
        d_start = _parse_date(_get(row, "reporting_starts"))
        d_end = _parse_date(_get(row, "reporting_ends"))

        if group_key not in grouped:
            grouped[group_key] = {
                "ad_id": ad_id_val or f"META-{len(grouped) + 1:03d}",
                "ad_name": ad_name_val or ad_id_val,
                "adset_name": adset_val,
                "campaign_name": camp_val,
                "sku_explicit": _get(row, "sku_code"),
                "channel_explicit": _get(row, "channel"),
                "message_match_explicit": _get(row, "message_match"),
                "days_explicit": int(_clean_num(_get(row, "days_running"))) if _get(row, "days_running") else 0,
                "hours_edit_raw": _get(row, "hours_since_edit"),
                "lcp_sec": _clean_num(_get(row, "lcp_sec")) or 2.1,
                "spend": 0.0,
                "impressions": 0.0,
                "reach": 0.0,
                "frequency_direct": _clean_num(_get(row, "frequency")),
                "cpm_fallback": _clean_num(_get(row, "cpm")),
                "plays_3s": 0.0,
                "hook_rate_weighted_sum": 0.0,
                "thruplays": 0.0,
                "link_clicks": 0.0,
                "link_ctr_weighted_sum": 0.0,
                "max_observed_ctr": max(row_ctr_pct, _clean_num(_get(row, "peak_link_ctr"))),
                "lpv": 0.0,
                "atc": 0.0,
                "ic": 0.0,
                "purchases": 0.0,
                "revenue": 0.0,
                "dates": set(),
                "min_start": d_start,
                "max_end": d_end,
                "row_count": 0,
            }
        else:
            merged_daily_rows += 1

        g = grouped[group_key]
        g["row_count"] += 1
        g["spend"] += spend_raw
        g["impressions"] += impr_raw
        g["reach"] += _clean_num(_get(row, "reach"))
        g["plays_3s"] += _clean_num(_get(row, "plays_3s"))
        g["hook_rate_weighted_sum"] += _clean_num(_get(row, "hook_3s_rate")) * max(impr_raw, 1.0)
        g["thruplays"] += _clean_num(_get(row, "thruplays"))
        g["link_clicks"] += row_clicks
        g["link_ctr_weighted_sum"] += _clean_num(_get(row, "link_ctr")) * max(impr_raw, 1.0)
        g["max_observed_ctr"] = max(g["max_observed_ctr"], row_ctr_pct, _clean_num(_get(row, "peak_link_ctr")))
        g["lpv"] += _clean_num(_get(row, "lpv"))
        g["atc"] += _clean_num(_get(row, "atc"))
        g["ic"] += _clean_num(_get(row, "ic"))
        g["purchases"] += purch_raw
        g["revenue"] += _clean_num(_get(row, "revenue"))
        if d_day:
            g["dates"].add(d_day)
        if d_start and (g["min_start"] is None or d_start < g["min_start"]):
            g["min_start"] = d_start
        if d_end and (g["max_end"] is None or d_end > g["max_end"]):
            g["max_end"] = d_end

    if len(currency_observations) > 1:
        raise ValueError("检测到混合币种报表 (" + ", ".join(sorted(currency_observations)) + ")；请按币种拆分导出后再上传，禁止统一汇率折算。")
    if header_curr and currency_observations and currency_observations != {header_curr}:
        raise ValueError(f"表头币种 {header_curr} 与行级币种 {sorted(currency_observations)[0]} 冲突；请先核对 Meta 导出账户币种。")
    if currency_observations:
        detected_currency = next(iter(currency_observations))

    fx = fx_to_usd_map().get(detected_currency, 1.0)
    if detected_currency != "USD":
        warnings.append(
            f"检测到原始报表币种为 {detected_currency}，已按汇率 {fx:.4f} 自动归一化为 USD 执行口径与 RMB 驾驶舱口径。"
        )
    if merged_daily_rows and "frequency" in matched_cols:
        warnings.append(
            "按天细分报表无法还原跨日去重 Reach；频次使用 SUM(展示)/SUM(单日 Reach) 的保守下界，疲劳判定需结合峰值 CTR 衰减复核。"
        )

    perf_list: list[LiveAdPerformance] = []
    for g in grouped.values():
        naming_blob = f"{g['campaign_name']} {g['adset_name']} {g['ad_name']}"
        sku_code = (g["sku_explicit"].upper() if g["sku_explicit"] else infer_momcozy_sku(naming_blob))
        channel = (g["channel_explicit"].lower() if g["channel_explicit"] else infer_channel(naming_blob))
        role = infer_campaign_role(f"{g['campaign_name']} {g['adset_name']}")

        if g["days_explicit"] > 0:
            days_running = g["days_explicit"]
        elif g["dates"]:
            # By-Day rows may skip zero-delivery dates; the learning window is elapsed time, not merely row count.
            days_running = max(1, (max(g["dates"]) - min(g["dates"])).days + 1)
        elif g["min_start"] and g["max_end"] and g["max_end"] >= g["min_start"]:
            days_running = max(1, (g["max_end"] - g["min_start"]).days + 1)
        else:
            days_running = 14 if role == "scaling_80" else 8

        spend_usd = round(g["spend"] * fx, 2)
        revenue_usd = round(g["revenue"] * fx, 2)
        impr = g["impressions"]
        clicks = g["link_clicks"]

        # Reconcile denominators strictly
        if impr > 0:
            cpm_usd = round((spend_usd / impr) * 1000.0, 2)
            hook_3s_pct = (
                round((g["plays_3s"] / impr) * 100.0, 2)
                if "plays_3s" in matched_cols
                else round(g["hook_rate_weighted_sum"] / impr, 2)
            )
            thruplay_pct = round((g["thruplays"] / impr) * 100.0, 2) if "thruplays" in matched_cols else 0.0
            link_ctr_pct = (
                round((clicks / impr) * 100.0, 2)
                if "link_clicks" in matched_cols
                else round(g["link_ctr_weighted_sum"] / impr, 2)
            )
        else:
            cpm_usd = round(g["cpm_fallback"] * fx, 2)
            hook_3s_pct = 0.0
            thruplay_pct = 0.0
            link_ctr_pct = 0.0

        if g["row_count"] == 1 and g["frequency_direct"] > 0:
            frequency = round(g["frequency_direct"], 2)
        elif g["reach"] > 0 and impr > 0:
            # Reach overlaps across By-Day rows, so exact period frequency is not recoverable from the export.
            # SUM(impressions) / SUM(daily reach) is the strict lower bound and avoids fabricated fatigue certainty.
            frequency = round(impr / g["reach"], 2)
        else:
            frequency = 0.0

        # Historical + Multi-day Peak CTR reconciliation
        hist_peak = hist_peaks.get(g["ad_id"].lower(), 0.0)
        peak_ctr = round(max(link_ctr_pct, g["max_observed_ctr"], hist_peak), 2)

        # L4 Post-Click Funnel Ratios
        # Unknown funnel measurements stay at zero instead of being masked as healthy. The decision engine's
        # `0 < metric` guards treat zero as unmeasured rather than as a real zero conversion event.
        if clicks > 0 and "lpv" in matched_cols:
            lpv_rate_pct = round(min(100.0, (g["lpv"] / clicks) * 100.0), 1)
        else:
            lpv_rate_pct = 0.0

        atc_rate_pct = (
            round((g["atc"] / g["lpv"]) * 100.0, 2)
            if (g["lpv"] > 0 and "atc" in matched_cols and "lpv" in matched_cols)
            else 0.0
        )

        ic_to_atc_pct = (
            round(min(100.0, (g["ic"] / g["atc"]) * 100.0), 1)
            if (g["atc"] > 0 and "ic" in matched_cols)
            else 0.0
        )

        pur_to_ic_pct = (
            round(min(100.0, (g["purchases"] / g["ic"]) * 100.0), 1)
            if (g["ic"] > 0 and "purchases" in matched_cols)
            else 0.0
        )

        conversions = int(round(g["purchases"]))
        # Estimate qualified conversions (deducting typical maternal size-exchange/refund noise ~8%)
        qual_conv = conversions if conversions <= 2 else max(1, int(round(conversions * 0.92)))

        # Cross-Brain Landing Page Message Match Inheritance
        mm = (
            g["message_match_explicit"]
            or mm_lookup.get(g["ad_id"].lower())
            or mm_lookup.get(g["ad_name"].lower())
            or "MATCHES"
        )
        if (
            mm == "MATCHES"
            and any(k in naming_blob.lower() for k in ("insurance", "fsa", "hsa", "aeroflow", "$0", "医保", "免费领"))
            and atc_rate_pct >= 3.0
            and 0.0 < ic_to_atc_pct < 55.0
        ):
            mm = "BREAKS_INSURANCE_PATH"

        reference_end = g["max_end"] or (max(g["dates"]) if g["dates"] else None)
        hours_edit = _parse_hours_since_edit(g["hours_edit_raw"], reference_end, default_hours_since_edit)

        perf_list.append(
            LiveAdPerformance(
                ad_id=g["ad_id"],
                sku_code=sku_code,
                channel=channel,
                campaign_role=role,
                days_running=days_running,
                spend_usd=spend_usd,
                conversions=conversions,
                qualified_conversions=qual_conv,
                revenue_usd=revenue_usd,
                gtm_fee_usd=round(spend_usd * 0.10, 2),
                hook_3s_rate_pct=hook_3s_pct,
                thruplay_rate_pct=thruplay_pct,
                link_ctr_pct=link_ctr_pct,
                peak_link_ctr_pct=peak_ctr,
                cpm_usd=cpm_usd,
                frequency=frequency,
                lpv_rate_pct=lpv_rate_pct,
                lcp_sec=(g["lcp_sec"] if "lcp_sec" in matched_cols else 0.0),
                atc_rate_pct=atc_rate_pct,
                ic_to_atc_rate_pct=ic_to_atc_pct,
                pur_to_ic_rate_pct=pur_to_ic_pct,
                hours_since_last_change=hours_edit,
                message_match=mm,
                headline=g["ad_name"],
            )
        )

    perf_list.sort(key=lambda x: x.spend_usd, reverse=True)
    report = MetaCSVImportReport(
        source_filename=filename,
        encoding_used=encoding_used,
        detected_currency=detected_currency,
        fx_rate_to_usd=round(fx, 4),
        raw_rows_read=raw_rows_read,
        summary_or_empty_rows_skipped=skipped_summary,
        daily_breakdown_rows_merged=merged_daily_rows,
        unique_ads_loaded=len(perf_list),
        matched_columns=matched_cols,
        warnings=warnings,
    )
    return perf_list, report
