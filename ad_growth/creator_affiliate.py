"""TikTok/affiliate creator NetCVR detox, profit accounting and compliant brief generation."""
import csv
import io
import math
from typing import Any

from ad_growth.amazon_ppc import _decode_csv_text, _number, _optional_number
from ad_growth.compliance_gate import audit_creative_compliance
from ad_growth.content_factory import generate_trust_content_pack
from ad_growth.runtime_config import runtime_config

MAX_CREATOR_CSV_BYTES = 10 * 1024 * 1024


def _canon_header(value: str) -> str:
    text = str(value or "").strip().lower().replace("%", "pct")
    return "".join(ch for ch in text if ch.isalnum())


_COLUMN_ALIASES = {
    "creatorid": "creator_id",
    "达人id": "creator_id",
    "creatorhandle": "creator_handle",
    "达人昵称": "creator_handle",
    "market": "market",
    "市场": "market",
    "skucode": "sku_code",
    "sku": "sku_code",
    "推广sku": "sku_code",
    "views": "views",
    "播放量": "views",
    "completionratepct": "completion_rate_pct",
    "完播率": "completion_rate_pct",
    "engagementratepct": "engagement_rate_pct",
    "互动率": "engagement_rate_pct",
    "clicks": "clicks",
    "点击量": "clicks",
    "orders": "orders",
    "总订单数": "orders",
    "订单数": "orders",
    "gmv": "gmv",
    "销售额": "gmv",
    "returnedorders": "returned_orders",
    "退货单数": "returned_orders",
    "refundratepct": "refund_rate_pct",
    "退货率": "refund_rate_pct",
    "commissionpct": "commission_pct",
    "佣金率": "commission_pct",
    "flatfee": "flat_fee",
    "坑位费": "flat_fee",
    "sparkadspend": "spark_ad_spend",
    "投流花费": "spark_ad_spend",
    "audiencematchpct": "audience_match_pct",
    "受众匹配度": "audience_match_pct",
    "utmorders": "utm_orders",
    "utm订单": "utm_orders",
    "codeorders": "code_orders",
    "折扣码订单": "code_orders",
}
_COLUMN_ALIASES = {_canon_header(k): v for k, v in _COLUMN_ALIASES.items()}
_NUMERIC_FIELDS = (
    "views", "completion_rate_pct", "engagement_rate_pct", "clicks", "orders", "gmv",
    "returned_orders", "commission_pct", "flat_fee", "spark_ad_spend", "audience_match_pct",
    "utm_orders", "code_orders",
)


def parse_creator_affiliate_csv(raw_bytes_or_text: bytes | bytearray | str, filename: str = "creators.csv") -> list[dict[str, Any]]:
    """Parse a bilingual creator/affiliate CSV and strip blank or total rows."""
    text = _decode_csv_text(raw_bytes_or_text, "Creator affiliate")
    rows: list[dict[str, Any]] = []
    for raw_row in csv.DictReader(io.StringIO(text)):
        row = {
            _COLUMN_ALIASES.get(_canon_header(k), _canon_header(k)): (v or "").strip()
            for k, v in raw_row.items()
            if k is not None
        }
        handle = str(row.get("creator_handle") or row.get("creator_id") or "").strip()
        if not handle or any(x in handle.lower() for x in ("total", "总计", "汇总")):
            continue
        out: dict[str, Any] = {
            "creator_id": str(row.get("creator_id") or handle).strip(),
            "creator_handle": handle if handle.startswith("@") else "@" + handle.lstrip("@"),
            "market": str(row.get("market") or "NA").strip().upper(),
            "sku_code": str(row.get("sku_code") or "M5").strip().upper(),
        }
        for field in _NUMERIC_FIELDS:
            out[field] = _number(row.get(field), field, filename)
        refund = _optional_number(row.get("refund_rate_pct"), "refund_rate_pct", filename)
        out["refund_rate_pct"] = refund
        if out["market"] not in {"NA", "EU"}:
            raise ValueError(f"{filename}: market must be NA or EU for {handle}")
        rows.append(out)
    if not rows:
        raise ValueError("Creator affiliate CSV contains no valid creator rows")
    return rows


def evaluate_creator_affiliate_rows(rows: list[dict[str, Any]], market: str = "ALL") -> dict[str, Any]:
    """Compute NetCVR, VAT-aware retained contribution, coupon-leak detection and three-tier routing."""
    market_filter = (market or "ALL").upper()
    sku_profiles = runtime_config.get_skus()
    evaluated: list[dict[str, Any]] = []
    for raw in rows:
        row = dict(raw)
        if market_filter != "ALL" and row.get("market") != market_filter:
            continue
        clicks = float(row.get("clicks") or 0.0)
        orders = float(row.get("orders") or 0.0)
        gmv = float(row.get("gmv") or 0.0)
        returned_orders = float(row.get("returned_orders") or 0.0)
        explicit_refund_pct = row.get("refund_rate_pct")
        refund_rate = float(explicit_refund_pct) / 100.0 if explicit_refund_pct is not None else (returned_orders / orders if orders > 0 else 0.0)
        refund_rate = max(0.0, min(1.0, refund_rate))
        refund_rate_pct = round(refund_rate * 100.0, 2)
        raw_cvr_pct = orders / clicks * 100.0 if clicks > 0 else 0.0
        net_cvr_pct = round(raw_cvr_pct * (1.0 - refund_rate), 2)
        tax_net_gmv = gmv / 1.19 if row.get("market") == "EU" else gmv
        retained_net_gmv = tax_net_gmv * (1.0 - refund_rate)
        sku_profile = sku_profiles.get(str(row.get("sku_code") or "").upper(), {})
        sku_gm_ratio = float(sku_profile.get("base_gross_margin_pct", 0.0) or 0.0) / 100.0
        gross_profit = retained_net_gmv * sku_gm_ratio
        creator_total_cost = retained_net_gmv * float(row.get("commission_pct") or 0.0) / 100.0 + float(row.get("flat_fee") or 0.0) + float(row.get("spark_ad_spend") or 0.0)
        net_contribution = round(gross_profit - creator_total_cost, 2)
        net_margin_pct = round(net_contribution / retained_net_gmv * 100.0, 2) if retained_net_gmv > 0 else None
        code_orders = float(row.get("code_orders") or 0.0)
        utm_orders = float(row.get("utm_orders") or 0.0)
        views = float(row.get("views") or 0.0)
        coupon_leak = bool(code_orders >= 10 and code_orders > max(utm_orders, 1.0) * 3.0 and views < 5000)
        audience_match = float(row.get("audience_match_pct") or 0.0)
        whitelist = bool(
            audience_match >= 60.0
            and refund_rate_pct <= 15.0
            and net_margin_pct is not None
            and net_margin_pct >= 20.0
            and not coupon_leak
        )
        detox = bool(audience_match < 60.0 or refund_rate_pct > 18.0 or net_contribution < 0 or coupon_leak)
        if whitelist:
            tier = "WHITELIST_SPARK_SCALE"
            tier_action = "开启 Spark Ads 小额加码；单次预算调整 <= +10%，保留 5 天回滚窗口，并在 7–14 天疲劳期更换前3秒钩子。"
            spark_adjustment = 10.0
        elif detox:
            tier = "DETOX_ELIMINATE"
            tier_action = "停止寄样、坑位与投流，回收专属折扣码并复盘退货/券站漏单链路。"
            spark_adjustment = 0.0
        else:
            tier = "WATCH_HOOK_OPTIMIZE"
            tier_action = "禁止固定坑位费，仅保留纯佣合作，下发前3秒钩子整改 Brief 后观察。"
            spark_adjustment = 0.0
        reasons = []
        if audience_match < 60.0:
            reasons.append("audience_match_below_60pct")
        if refund_rate_pct > 18.0:
            reasons.append("refund_rate_above_18pct")
        if net_contribution < 0:
            reasons.append("negative_net_contribution")
        if coupon_leak:
            reasons.append("coupon_leak_suspected")
        if whitelist:
            reasons.append("margin_audience_refund_thresholds_passed")
        evaluated.append({
            **row,
            "orders": int(round(orders)),
            "returned_orders": int(round(returned_orders)),
            "utm_orders": int(round(utm_orders)),
            "code_orders": int(round(code_orders)),
            "raw_cvr_pct": round(raw_cvr_pct, 2),
            "refund_rate_pct": refund_rate_pct,
            "net_cvr_pct": net_cvr_pct,
            "tax_net_gmv": round(tax_net_gmv, 2),
            "retained_net_gmv": round(retained_net_gmv, 2),
            "sku_gm_ratio": round(sku_gm_ratio, 4),
            "gross_profit": round(gross_profit, 2),
            "creator_total_cost": round(creator_total_cost, 2),
            "net_contribution": net_contribution,
            "net_margin_pct": net_margin_pct,
            "coupon_leak_suspected": coupon_leak,
            "tier": tier,
            "tier_action": tier_action,
            "tier_reasons": reasons,
            "spark_budget_adjustment_pct": spark_adjustment,
            "spark_budget_adjustment_cap_pct": 10.0,
            "rollback_window_days": 5 if whitelist else None,
            "hook_refresh_window_days": [7, 14] if whitelist else None,
            "auto_write_allowed": False,
        })
    tier_counts = {
        "WHITELIST_SPARK_SCALE": sum(1 for r in evaluated if r["tier"] == "WHITELIST_SPARK_SCALE"),
        "WATCH_HOOK_OPTIMIZE": sum(1 for r in evaluated if r["tier"] == "WATCH_HOOK_OPTIMIZE"),
        "DETOX_ELIMINATE": sum(1 for r in evaluated if r["tier"] == "DETOX_ELIMINATE"),
    }
    return {
        "market": market_filter,
        "creators_count": len(evaluated),
        "creators": evaluated,
        "tier_counts": tier_counts,
        "total_gmv": round(sum(float(r.get("gmv") or 0) for r in evaluated), 2),
        "total_net_contribution": round(sum(float(r.get("net_contribution") or 0) for r in evaluated), 2),
        "coupon_leak_count": sum(1 for r in evaluated if r["coupon_leak_suspected"]),
        "auto_write_allowed": False,
        "decision_support_note": "达人分层与 Spark 建议仅作人工只读决策支持，不自动写 TikTok/联盟账户。",
    }


def evaluate_creator_affiliate_csv(raw_bytes_or_text: bytes | bytearray | str, filename: str = "creators.csv", market: str = "ALL") -> dict[str, Any]:
    return evaluate_creator_affiliate_rows(parse_creator_affiliate_csv(raw_bytes_or_text, filename=filename), market=market)


def build_compliant_influencer_brief(
    creator_handle: str = "@mom_creator",
    sku_code: str = "M5",
    market: str = "NA",
    persona_slice: str = "second_time_working",
) -> dict[str, Any]:
    """Build a stateless NA/EU creator brief and screen its creator-facing copy through G1-G4."""
    market_norm = (market or "NA").upper()
    if market_norm not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    handle = str(creator_handle or "@mom_creator").strip()
    if not handle.startswith("@"):
        handle = "@" + handle.lstrip("@")
    pack = generate_trust_content_pack(
        sku_code=sku_code,
        market=market_norm,
        persona_slice=persona_slice,
        pain_angle="noise_discretion" if persona_slice == "second_time_working" else "pain_anxiety",
        is_creator_ugc=True,
        infant_on_camera=False,
    )
    facts = pack["trust_brief"]["objective_parameter_facts"]
    hooks = pack["tiktok_3s_hooks"]
    if market_norm == "NA":
        disclosure = "#MomcozyPartner #ad — paid partnership disclosure must stay in the first line/caption."
        rights = "Usage rights: confirm written permission before any Spark Ads, whitelisting, editing, or paid amplification."
        regulatory = "Use FDA-registered / FDA-cleared context only; never imply regulator endorsement."
    else:
        disclosure = "Anzeige / Publicité / Pubblicità / Publicidad / Ad — localized ad disclosure must stay visible in the creator's language."
        rights = "GDPR Creator License: confirm portrait, voice, likeness, editing, cross-border reuse, and paid secondary amplification authorization in writing."
        regulatory = "Use CE/MDR and VAT-transparent consumer language; do not import US insurance mechanisms."
    hook_lines = "\n".join(f"- {h['hook_en']} / {h['hook_zh']}" for h in hooks)
    fact_lines = "\n".join(f"- {x}" for x in facts[:5]) or "- Use only the verified TrustBrief fact base."
    brief_markdown = f"""# Compliance-First Influencer Brief · {handle} · {sku_code.upper()} · {market_norm}

## 1. First-line advertising disclosure
{disclosure}

## 2. Creator direction
- Speak from your own routine and honest experience; do not pressure, shame, or rank feeding choices.
- Show calm setup, fit-check, cleaning, storage, or return-to-work context without infant privacy exposure.
- Keep the first 3 seconds focused on one scene and at most two concrete benefits.

## 3. Verified product facts you may use
{fact_lines}

## 4. Optional TikTok 3s hooks (English <=12 words)
{hook_lines}

## 5. Claims boundary
- Do not make disease treatment, prevention, guaranteed milk-output, or regulator-endorsement claims.
- Do not use shame, fear, feeding comparison, or privacy-invasive close-ups.
- Do not invent numeric specifications; if a parameter is not in the verified fact base, leave it out.
- {regulatory}

## 6. Usage rights and amplification
{rights}

## 7. Review workflow
This brief is a machine preliminary screen only. Final publication requires human review and written creator confirmation.
"""
    creator_facing_copy = "\n".join([
        disclosure,
        "Speak from your own routine and honest experience.",
        *[h["hook_en"] for h in hooks],
        regulatory,
        rights,
    ])
    verdict = audit_creative_compliance(
        creator_facing_copy,
        market=market_norm,
        sku_code=sku_code,
        asset_type="creator_ugc_brief",
        is_creator_ugc=True,
        infant_on_camera=False,
        visual_notes="creator alone demonstrating setup and storage; no infant on camera",
    )
    return {
        "creator_handle": handle,
        "sku_code": sku_code.upper(),
        "market": market_norm,
        "persona_slice": persona_slice,
        "brief_markdown": brief_markdown,
        "trust_brief": pack["trust_brief"],
        "tiktok_3s_hooks": hooks,
        "medical_redline_summary": [
            "No disease treatment or prevention claims",
            "No guaranteed milk-output claims",
            "No regulator-endorsement implication",
            "No infant privacy-invasive imagery",
        ],
        "compliance_verdict": verdict,
        "compliance_input_scope": "creator-facing disclosure, direction, hooks, rights and regulatory copy",
        "auto_write_allowed": False,
    }
