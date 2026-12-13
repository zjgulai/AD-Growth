"""T4 audience freshness governance and B7 click-fraud / listing-hijack defense."""
from __future__ import annotations

import csv
import io
from typing import Any, Iterable

MAX_DEFENSE_CSV_BYTES = 10 * 1024 * 1024

_AUDIENCE_ALIASES = {
    "pack_id": ("pack_id", "人群包ID", "包ID"),
    "pack_name": ("pack_name", "人群包名称", "包名称"),
    "pack_type": ("pack_type", "人群包类型", "包类型"),
    "days_since_update": ("days_since_update", "距今天数", "未刷新天数"),
    "base_size": ("base_size", "基础规模"),
    "addon_size": ("addon_size", "扩量规模"),
    "incremental_rate": ("incremental_rate", "增量率"),
    "exclusion_size": ("exclusion_size", "排除规模"),
    "overlap_rate": ("overlap_rate", "重叠率"),
    "r_1to5": ("r_1to5", "R分", "recency"),
    "f_1to5": ("f_1to5", "F分", "frequency"),
    "m_1to5": ("m_1to5", "M分", "monetary"),
    "annual_spend": ("annual_spend", "年消费", "年消费金额"),
    "gross_margin_pct": ("gross_margin_pct", "毛利率"),
    "retention_factor": ("retention_factor", "留存系数"),
}

_FRAUD_ALIASES = {
    "campaign_id": ("campaign_id", "计划ID", "广告系列ID"),
    "channel": ("channel", "渠道"),
    "sku_code": ("sku_code", "SKU", "sku"),
    "cvr_zscore": ("cvr_zscore", "CVR_Z分数", "转化率zscore"),
    "clicks_zscore": ("clicks_zscore", "点击_Z分数", "点击量zscore"),
    "exhausted_before_12h": ("exhausted_before_12h", "中午前耗尽", "12点前耗尽"),
    "spend_before_12h_pct": ("spend_before_12h_pct", "12点前消耗占比%"),
    "clicks_09_11_pct": ("clicks_09_11_pct", "9-11点点击占比%"),
    "unauthorized_3p_sellers": ("unauthorized_3p_sellers", "未授权三方卖家数", "跟卖卖家数"),
}

_EXCLUSION_TYPES = {"NEG_FEEDBACK", "NEG_FEEDBACK_COMPLAINT", "E01_REFUND", "E01_REFUND_HIGH_RETURN", "E03_RECENT_BUYER", "E03_RECENT_30D_BUYER"}
_PRIORITY = {
    "NEG_FEEDBACK_COMPLAINT": 1,
    "NEG_FEEDBACK": 1,
    "E01_REFUND_HIGH_RETURN": 2,
    "E01_REFUND": 2,
    "E03_RECENT_30D_BUYER": 3,
    "E03_RECENT_BUYER": 3,
    "POSITIVE_SEED_LOOKALIKE": 4,
    "POSITIVE_SEED": 4,
    "LOOKALIKE": 4,
}


def _norm_key(key: Any) -> str:
    return "".join(ch for ch in str(key or "").strip().lower() if ch.isalnum())


def _canonical(row: dict[str, Any], aliases: dict[str, tuple[str, ...]]) -> dict[str, Any]:
    normalized = {_norm_key(k): v for k, v in row.items()}
    out: dict[str, Any] = {}
    for canonical, names in aliases.items():
        for name in names:
            if _norm_key(name) in normalized:
                out[canonical] = normalized[_norm_key(name)]
                break
    return out


def _rows(raw: bytes | bytearray | str | Iterable[dict[str, Any]], aliases: dict[str, tuple[str, ...]], label: str) -> list[dict[str, Any]]:
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_DEFENSE_CSV_BYTES:
            raise ValueError(f"{label} CSV 超过 10MB 安全上限")
        data = list(csv.DictReader(io.StringIO(bytes(raw).decode("utf-8-sig", errors="replace"))))
    elif isinstance(raw, str):
        if len(raw.encode("utf-8")) > MAX_DEFENSE_CSV_BYTES:
            raise ValueError(f"{label} CSV 超过 10MB 安全上限")
        data = list(csv.DictReader(io.StringIO(raw)))
    else:
        data = list(raw)
    return [_canonical(row, aliases) for row in data]


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or str(value).strip() == "":
            return default
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def _rate(value: Any) -> float:
    number = _float(value)
    return number / 100.0 if number > 1.0 else number


def _bool(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "是", "真"}


def _freshness(days: int, exclusion: bool) -> tuple[str, str]:
    if days == 0:
        return "FRESH_0D", "GREEN"
    if 1 <= days <= 3:
        return "STALE_WARN_1_3D", "YELLOW"
    if exclusion:
        return "P0_GLOBAL_EXCLUSION_BLOCK", "P0"
    return "P1_POSITIVE_PACK_FROZEN", "P1"


def audit_t4_audience_packs(raw: bytes | bytearray | str | Iterable[dict[str, Any]], filename: str = "audience.csv") -> dict[str, Any]:
    """Audit T4 audience packs with independent RFM/LTV tracks and a hard freshness gate."""
    rows = _rows(raw, _AUDIENCE_ALIASES, "T4 人群包")
    if not rows:
        raise ValueError("T4 人群包 CSV 没有任何有效行")

    packs: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        pack_type = str(row.get("pack_type") or "POSITIVE_SEED").strip().upper()
        is_exclusion = pack_type in _EXCLUSION_TYPES
        days = int(_float(row.get("days_since_update")))
        base = _float(row.get("base_size"))
        addon = _float(row.get("addon_size"))
        inc_rate = _rate(row.get("incremental_rate"))
        exclusion_size = _float(row.get("exclusion_size"))
        overlap_rate = _rate(row.get("overlap_rate"))
        effective_size = max(0, int(round(base + addon * inc_rate - exclusion_size * overlap_rate)))
        r_score = min(5.0, max(1.0, _float(row.get("r_1to5"), 1.0)))
        f_score = min(5.0, max(1.0, _float(row.get("f_1to5"), 1.0)))
        m_score = min(5.0, max(1.0, _float(row.get("m_1to5"), 1.0)))
        rfm = round((0.40 * r_score + 0.35 * f_score + 0.25 * m_score) * 20.0, 1)
        ltv = round(_float(row.get("annual_spend")) * (_float(row.get("gross_margin_pct")) / 100.0) * _float(row.get("retention_factor")), 2)
        status, severity = _freshness(days, is_exclusion)
        packs.append(
            {
                "pack_id": str(row.get("pack_id") or f"PACK_{idx}"),
                "pack_name": str(row.get("pack_name") or row.get("pack_id") or f"PACK_{idx}"),
                "pack_type": pack_type,
                "is_exclusion_pack": is_exclusion,
                "exclusion_priority": _PRIORITY.get(pack_type, 4),
                "days_since_update": days,
                "freshness_status": status,
                "freshness_severity": severity,
                "base_size": int(round(base)),
                "addon_size": int(round(addon)),
                "incremental_rate": round(inc_rate, 4),
                "exclusion_size": int(round(exclusion_size)),
                "overlap_rate": round(overlap_rate, 4),
                "effective_size": effective_size,
                "rfm_operational_score": rfm,
                "ltv_strategic_value": ltv,
                "dual_track_note": "RFM 仅用于触达频次与促活节奏；LTV 仅用于种子包筛选与获客成本上限。",
                "action_required": (
                    "立即阻断投放并刷新 CDP 排除管道"
                    if status == "P0_GLOBAL_EXCLUSION_BLOCK"
                    else ("冻结扩量与新建计划，等待 T-1 刷新" if status == "P1_POSITIVE_PACK_FROZEN" else "保持只读监测")
                ),
            }
        )

    packs.sort(key=lambda x: (x["exclusion_priority"], -int(x["is_exclusion_pack"]), x["pack_id"]))
    p0_blocks = [x for x in packs if x["freshness_status"] == "P0_GLOBAL_EXCLUSION_BLOCK"]
    p1_frozen = [x for x in packs if x["freshness_status"] == "P1_POSITIVE_PACK_FROZEN"]
    return {
        "status": "ok",
        "filename": filename,
        "pack_count": len(packs),
        "packs": packs,
        "global_exclusion_block": bool(p0_blocks),
        "p0_global_exclusion_block_count": len(p0_blocks),
        "positive_pack_frozen_count": len(p1_frozen),
        "effective_reachable_size": sum(x["effective_size"] for x in packs if not x["is_exclusion_pack"] and x["freshness_status"] != "P1_POSITIVE_PACK_FROZEN"),
        "exclusion_priority_order": ["NEG_FEEDBACK_COMPLAINT", "E01_REFUND_HIGH_RETURN", "E03_RECENT_30D_BUYER", "POSITIVE_SEED_LOOKALIKE"],
        "auto_write_allowed": False,
    }


def detect_click_fraud_and_hijack(raw: bytes | bytearray | str | Iterable[dict[str, Any]], filename: str = "fraud.csv") -> dict[str, Any]:
    """Detect B7 click-fraud signatures and unauthorized Amazon listing hijackers."""
    rows = _rows(raw, _FRAUD_ALIASES, "B7 点击欺诈")
    if not rows:
        raise ValueError("B7 点击欺诈 CSV 没有任何有效行")

    campaigns: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        cvr_z = _float(row.get("cvr_zscore"))
        clicks_z = _float(row.get("clicks_zscore"))
        exhausted = _bool(row.get("exhausted_before_12h"))
        spend_before_12 = _float(row.get("spend_before_12h_pct"))
        clicks_09_11 = _float(row.get("clicks_09_11_pct"))
        sellers = int(_float(row.get("unauthorized_3p_sellers")))
        signals: list[str] = []
        if cvr_z < -2.5 and clicks_z > 2.0:
            signals.append("SIG1_STAT_OUTLIER")
        if exhausted or spend_before_12 >= 85.0:
            signals.append("SIG2_MORNING_EXHAUSTION")
        if clicks_09_11 > 35.0:
            signals.append("SIG3_09_11_SPIKE")
        hit_count = len(signals)
        if hit_count >= 2:
            verdict = "P0_CLICK_FRAUD_SUSPECTED"
            action = "FREEZE_BID_ESCALATION_EXPORT_EVIDENCE_APPEAL_INVALID_CLICKS"
        elif hit_count == 1:
            verdict = "P2_TRAFFIC_WATCH"
            action = "WATCH_HOURLY_TRAFFIC_AND_PLACEMENT_MIX"
        else:
            verdict = "CLEAN_TRAFFIC"
            action = "NO_ACTION_REQUIRED"
        hijack = sellers > 0
        campaigns.append(
            {
                "campaign_id": str(row.get("campaign_id") or f"CAMP_{idx}"),
                "channel": str(row.get("channel") or "unknown"),
                "sku_code": str(row.get("sku_code") or "").upper(),
                "cvr_zscore": round(cvr_z, 3),
                "clicks_zscore": round(clicks_z, 3),
                "exhausted_before_12h": exhausted,
                "spend_before_12h_pct": round(spend_before_12, 2),
                "clicks_09_11_pct": round(clicks_09_11, 2),
                "signals": signals,
                "hit_count": hit_count,
                "verdict": verdict,
                "recommended_action": action,
                "unauthorized_3p_sellers": sellers,
                "listing_hijack_alert": hijack,
                "hijack_verdict": "P0_LISTING_HIJACK_ALERT" if hijack else "NO_HIJACK",
                "hijack_action": "ROUTE_TO_BRAND_LEGAL_BUY_BOX_PROTECTION" if hijack else "NO_ACTION_REQUIRED",
                "overall_verdict": "P0_LISTING_HIJACK_ALERT" if hijack else verdict,
            }
        )

    return {
        "status": "ok",
        "filename": filename,
        "campaign_count": len(campaigns),
        "campaigns": campaigns,
        "p0_click_fraud_count": sum(1 for x in campaigns if x["verdict"] == "P0_CLICK_FRAUD_SUSPECTED"),
        "p2_traffic_watch_count": sum(1 for x in campaigns if x["verdict"] == "P2_TRAFFIC_WATCH"),
        "listing_hijack_count": sum(1 for x in campaigns if x["listing_hijack_alert"]),
        "signature_thresholds": {
            "SIG1_STAT_OUTLIER": "cvr_zscore < -2.5 and clicks_zscore > 2.0",
            "SIG2_MORNING_EXHAUSTION": "exhausted_before_12h or spend_before_12h_pct >= 85",
            "SIG3_09_11_SPIKE": "clicks_09_11_pct > 35",
        },
        "auto_write_allowed": False,
    }


def combine_defense_results(audience: dict[str, Any], fraud: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": "ok",
        "audience": audience,
        "fraud": fraud,
        "global_exclusion_block": bool(audience.get("global_exclusion_block")),
        "p0_click_fraud_count": int(fraud.get("p0_click_fraud_count") or 0),
        "listing_hijack_count": int(fraud.get("listing_hijack_count") or 0),
        "auto_write_allowed": False,
    }
