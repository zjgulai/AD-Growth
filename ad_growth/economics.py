"""
AD-Agent Left-Brain Module 1 (v3.2 Live-Configurable):
Reads all CEO redlines, FX rates, Channel OGSM thresholds & SKU economics directly from runtime_config.
"""
from typing import Any
from ad_growth.runtime_config import runtime_config

USD_TO_RMB_FX = 7.20  # Exported default alias; functions read live runtime_config dynamically.


def _get_channel_rules(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    inv_floor = float(cfg["min_inventory_safe_pct"])
    cac_ceo = float(cfg["ceo_cac_ceiling_rmb"])
    return {
        "shopify_dtc": {
            "label": "Shopify DTC (Meta Paid Social)",
            "target_roas": float(cfg["shopify_target_roas"]),
            "stop_loss_roas_2d": float(cfg["shopify_stop_loss_roas_2d"]),
            "min_gross_margin_pct": float(cfg["shopify_min_margin_pct"]),
            "max_cac_rmb_ceo": cac_ceo,
            "max_cac_rmb_channel": max(cac_ceo, 200.0),
            "min_inventory_pct": inv_floor,
        },
        "tiktok_shop": {
            "label": "TikTok Shop (OGSM Turnaround Gate)",
            "target_roas": float(cfg["tiktok_target_roas"]),
            "stop_loss_roas_2d": float(cfg["tiktok_stop_loss_roas_2d"]),
            "min_gross_margin_pct": float(cfg["tiktok_min_margin_pct"]),
            "max_cac_rmb_ceo": cac_ceo,
            "max_cac_rmb_channel": cac_ceo,
            "min_inventory_pct": inv_floor,
        },
        "amazon_halo": {
            "label": "Amazon US Attribution & Off-Site Traffic",
            "target_roas": float(cfg["amazon_target_roas"]),
            "stop_loss_roas_2d": float(cfg["amazon_stop_loss_roas_2d"]),
            "min_gross_margin_pct": float(cfg["amazon_min_margin_pct"]),
            "max_cac_rmb_ceo": cac_ceo,
            "max_cac_rmb_channel": max(cac_ceo, 160.0),
            "min_inventory_pct": inv_floor,
        },
    }


def compute_aggregate_roas(sales_amounts: list[float], ad_costs: list[float]) -> float:
    """AD-Agent Iron Law: ROAS MUST be SUM(sales_amount) / SUM(ABS(total_ad_cost))."""
    total_cost = sum(abs(float(c)) for c in ad_costs)
    if total_cost <= 0:
        return 0.0
    total_sales = sum(float(s) for s in sales_amounts)
    return round(total_sales / total_cost, 3)


def classify_ceo_roas_band(roas: float) -> str:
    cfg = runtime_config.get_params()
    g_min = float(cfg["ceo_roas_green_min"])
    y_min = float(cfg["ceo_roas_yellow_min"])
    if roas >= g_min:
        return f"GREEN_HEALTHY (>={g_min})"
    if roas >= y_min:
        return f"YELLOW_WATCH ({y_min}-{g_min})"
    return f"RED_CRITICAL (<{y_min})"


def evaluate_sku_economics_gate(
    sku_code: str = "M9",
    channel: str = "shopify_dtc",
    proposed_discount_pct: float = 0.0,
) -> dict[str, Any]:
    cfg = runtime_config.get_params()
    skus = runtime_config.get_skus()
    sku = skus.get(sku_code.upper(), skus["M9"])
    channels = _get_channel_rules(cfg)
    ch = channels.get(channel, channels["shopify_dtc"])

    fx = float(cfg["usd_to_rmb_fx"])
    gtm_ratio = float(cfg["gtm_overhead_ratio"])
    ltv_min = float(cfg["ceo_ltv_min_rmb"])
    ltv_cac_min = float(cfg["ceo_ltv_cac_min_ratio"])

    raw_margin = float(sku["tiktok_net_margin_pct"] if channel == "tiktok_shop" else sku["base_gross_margin_pct"])
    effective_margin_pct = round(max(0.0, raw_margin - proposed_discount_pct), 2)
    effective_aov_usd = round(float(sku["aov_usd"]) * (1.0 - proposed_discount_pct / 100.0), 2)

    inventory_locked = float(sku["inventory_rate_pct"]) < ch["min_inventory_pct"]
    margin_locked = effective_margin_pct < ch["min_gross_margin_pct"]

    if sku["tactical_role"] == "trimester_ltv_entry" and float(sku["expected_180d_ltv_rmb"]) >= ltv_min:
        tcpl_usd = round(min(effective_aov_usd * (effective_margin_pct / 100.0), ch["max_cac_rmb_ceo"] / fx), 2)
    else:
        tcpl_usd = round(effective_aov_usd / ch["target_roas"], 2)

    breakeven_roas = round(100.0 / max(effective_margin_pct, 1.0), 2)
    breakeven_cpa_usd = round(effective_aov_usd * (effective_margin_pct / 100.0), 2)

    full_caliber_cac_rmb = round(tcpl_usd * (1.0 + gtm_ratio) * fx, 2)
    expected_ltv = float(sku["expected_180d_ltv_rmb"])
    halo_multiplier = float(sku["amazon_halo_multiplier"])
    ltv_to_cac_before_halo = round(expected_ltv / max(full_caliber_cac_rmb, 1.0), 2)
    ltv_to_cac = round((expected_ltv * halo_multiplier) / max(full_caliber_cac_rmb, 1.0), 2)

    block_reasons: list[str] = []
    prescribed_pivot = "GREEN_CLEAR: Approved for standard hook & offer testing."
    if inventory_locked:
        block_reasons.append(
            f"INVENTORY_FREEZE_LOCK: {sku['sku_code']} stock at {sku['inventory_rate_pct']}% (< {ch['min_inventory_pct']}% BSR safety floor)."
        )
        prescribed_pivot = "PAUSE OFF-SITE SCALING: Hold new Testing ads & divert traffic to in-stock M9/M5 to prevent Amazon BSR stockout."
    if margin_locked:
        block_reasons.append(
            f"MARGIN_REDLINE_LOCK: Net margin {effective_margin_pct}% < {ch['min_gross_margin_pct']}% {channel} OGSM gate (Target ROAS >= {ch['target_roas']})."
        )
        prescribed_pivot = (
            "FORBID PRICE DISCOUNT: Pivot hook to '$0 Insurance/FSA Eligibility' or High-Margin Milk Storage Bag Gift Bundle."
            if sku["insurance_eligible"]
            else "FORBID SINGLE-UNIT DISCOUNT: Force 'Buy 2 Bras Save 15%' bundle to lift AOV & protect net margin floor."
        )

    return {
        "sku": sku,
        "channel": channel,
        "channel_label": ch["label"],
        "gate_passed": not (inventory_locked or margin_locked),
        "inventory_locked": inventory_locked,
        "margin_locked": margin_locked,
        "block_reasons": block_reasons,
        "prescribed_pivot": prescribed_pivot,
        "caliber_exec_usd": {
            "caliber_name": "Platform Execution Caliber (USD · Media Spend Only)",
            "effective_aov_usd": effective_aov_usd,
            "effective_margin_pct": effective_margin_pct,
            "target_roas": ch["target_roas"],
            "breakeven_roas": breakeven_roas,
            "tcpl_anchor_usd": tcpl_usd,
            "breakeven_cpa_usd": breakeven_cpa_usd,
            "ad_stop_loss_roas_2d": ch["stop_loss_roas_2d"],
        },
        "caliber_ceo_rmb": {
            "caliber_name": "CEO Cockpit Full Caliber (RMB · Media+GTM · Halo MER)",
            "fx_rate": fx,
            "full_caliber_target_cac_rmb": full_caliber_cac_rmb,
            "ceo_cac_ceiling_rmb": ch["max_cac_rmb_ceo"],
            "cac_compliant": full_caliber_cac_rmb <= ch["max_cac_rmb_channel"],
            "expected_180d_ltv_rmb": float(sku["expected_180d_ltv_rmb"]),
            "ltv_to_cac_ratio": ltv_to_cac,
            "ltv_to_cac_ratio_before_halo": ltv_to_cac_before_halo,
            "ltv_compliant": float(sku["expected_180d_ltv_rmb"]) >= ltv_min and ltv_to_cac >= ltv_cac_min,
            "amazon_halo_multiplier": halo_multiplier,
            "ceo_mer_benchmark": float(cfg["ceo_roas_green_min"]),
        },
    }


def list_all_sku_profiles() -> list[dict[str, Any]]:
    return list(runtime_config.get_skus().values())
