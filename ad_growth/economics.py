"""
AD-Agent Left-Brain Module 1: Maternal SKU Unit Economics, Margin/Inventory Gates & Dual-Caliber Lens.
Encodes rules from:
- momcozy-internal-metrics.md (ROAS SUM iron law, CEO 4.0 benchmark, CAC <= 150 RMB, LTV >= 600 RMB,
  Amazon 90-95% inventory gate, TikTok OGSM turnaround ROAS >= 8.0 & Gross Margin >= 20%)
- CONFLICTS.md C1-C23 (Strict isolation between Platform USD Execution Caliber vs CEO RMB Full Caliber)
"""
from dataclasses import asdict, dataclass
from typing import Any

USD_TO_RMB_FX = 7.20


@dataclass(frozen=True)
class MaternalSKUProfile:
    sku_code: str
    display_name: str
    tactical_role: str  # flagship_profit | volume_defender | discreet_challenger | clinical_specialist | trimester_ltv_entry
    maternal_lifecycle: str  # pregnancy_28_38w | postpartum_0_12w | return_to_work_12w_plus
    aov_usd: float
    base_gross_margin_pct: float
    tiktok_net_margin_pct: float
    inventory_rate_pct: float
    expected_180d_ltv_rmb: float
    amazon_halo_multiplier: float
    insurance_eligible: bool


MOMCOZY_SKU_REGISTRY: dict[str, MaternalSKUProfile] = {
    "M9": MaternalSKUProfile(
        sku_code="M9",
        display_name="Momcozy M9 Mobile Flow App Flagship",
        tactical_role="flagship_profit",
        maternal_lifecycle="postpartum_0_12w",
        aov_usd=269.99,
        base_gross_margin_pct=56.0,
        tiktok_net_margin_pct=24.5,
        inventory_rate_pct=94.2,
        expected_180d_ltv_rmb=1450.0,
        amazon_halo_multiplier=1.30,
        insurance_eligible=True,
    ),
    "M5": MaternalSKUProfile(
        sku_code="M5",
        display_name="Momcozy M5 All-in-One DoubleFit",
        tactical_role="volume_defender",
        maternal_lifecycle="postpartum_0_12w",
        aov_usd=199.99,
        base_gross_margin_pct=49.0,
        tiktok_net_margin_pct=16.7,  # Matches AD-Agent TikTok problem-channel baseline (<20% redline!)
        inventory_rate_pct=92.5,
        expected_180d_ltv_rmb=1180.0,
        amazon_halo_multiplier=1.35,
        insurance_eligible=True,
    ),
    "S12_PRO": MaternalSKUProfile(
        sku_code="S12_PRO",
        display_name="Momcozy S12 Pro Dual-Cup Workhorse",
        tactical_role="volume_defender",
        maternal_lifecycle="postpartum_0_12w",
        aov_usd=139.99,
        base_gross_margin_pct=44.0,
        tiktok_net_margin_pct=18.2,
        inventory_rate_pct=87.5,  # Below 90% Amazon safe inventory threshold -> triggers Inventory Freeze!
        expected_180d_ltv_rmb=890.0,
        amazon_halo_multiplier=1.25,
        insurance_eligible=True,
    ),
    "AIR_1": MaternalSKUProfile(
        sku_code="AIR_1",
        display_name="Momcozy Air 1 Ultra-Slim Discreet Pump",
        tactical_role="discreet_challenger",
        maternal_lifecycle="return_to_work_12w_plus",
        aov_usd=249.99,
        base_gross_margin_pct=55.0,
        tiktok_net_margin_pct=23.0,
        inventory_rate_pct=95.0,
        expected_180d_ltv_rmb=1360.0,
        amazon_halo_multiplier=1.28,
        insurance_eligible=True,
    ),
    "V2": MaternalSKUProfile(
        sku_code="V2",
        display_name="Momcozy V2 Hospital-Grade Pocket Portable",
        tactical_role="clinical_specialist",
        maternal_lifecycle="postpartum_0_12w",
        aov_usd=179.99,
        base_gross_margin_pct=51.0,
        tiktok_net_margin_pct=21.5,
        inventory_rate_pct=93.0,
        expected_180d_ltv_rmb=1120.0,
        amazon_halo_multiplier=1.22,
        insurance_eligible=True,
    ),
    "JELLY_BRA": MaternalSKUProfile(
        sku_code="JELLY_BRA",
        display_name="Momcozy Jelly Strip Seamless Nursing Bra (2-Pack)",
        tactical_role="trimester_ltv_entry",
        maternal_lifecycle="pregnancy_28_38w",
        aov_usd=54.99,
        base_gross_margin_pct=63.0,
        tiktok_net_margin_pct=26.0,
        inventory_rate_pct=96.4,
        expected_180d_ltv_rmb=720.0,  # Acquires expecting mom early -> cross-sells pump + warmer >= 600 RMB LTV
        amazon_halo_multiplier=1.18,
        insurance_eligible=False,
    ),
}

CHANNEL_OGSM_RULES: dict[str, dict[str, Any]] = {
    "shopify_dtc": {
        "label": "Shopify DTC (Meta Paid Social)",
        "target_roas": 4.0,
        "stop_loss_roas_2d": 0.70,
        "min_gross_margin_pct": 40.0,
        "max_cac_rmb_ceo": 150.0,
        "max_cac_rmb_channel": 200.0,
        "min_cvr_pct": 2.5,
        "min_repeat_rate_pct": 30.0,
        "min_inventory_pct": 90.0,
    },
    "tiktok_shop": {
        "label": "TikTok Shop (OGSM Turnaround Gate)",
        "target_roas": 8.0,        # Upgraded from 6.2 baseline
        "stop_loss_roas_2d": 1.20,
        "min_gross_margin_pct": 20.0,  # Hard redline: block 16.7% low-margin discount scaling
        "max_cac_rmb_ceo": 150.0,
        "max_cac_rmb_channel": 150.0,
        "min_cvr_pct": 2.0,
        "min_repeat_rate_pct": 20.0,
        "min_inventory_pct": 90.0,
    },
    "amazon_halo": {
        "label": "Amazon US Attribution & Off-Site Traffic",
        "target_roas": 4.0,        # ACOS <= 25%
        "stop_loss_roas_2d": 1.00,
        "min_gross_margin_pct": 35.0,
        "max_cac_rmb_ceo": 150.0,
        "max_cac_rmb_channel": 160.0,
        "min_cvr_pct": 8.0,
        "min_repeat_rate_pct": 25.0,
        "min_inventory_pct": 90.0,  # Must stay in 90-95% safe band to protect BSR
    },
}


def compute_aggregate_roas(sales_amounts: list[float], ad_costs: list[float]) -> float:
    """AD-Agent Iron Law: ROAS MUST be SUM(sales_amount) / SUM(ABS(total_ad_cost)), never average of ratios."""
    total_cost = sum(abs(float(c)) for c in ad_costs)
    if total_cost <= 0:
        return 0.0
    total_sales = sum(float(s) for s in sales_amounts)
    return round(total_sales / total_cost, 3)


def classify_ceo_roas_band(roas: float) -> str:
    if roas >= 4.0:
        return "GREEN_HEALTHY (>=4.0)"
    if roas >= 3.0:
        return "YELLOW_WATCH (3.0-3.9)"
    return "RED_CRITICAL (<3.0)"


def evaluate_sku_economics_gate(
    sku_code: str = "M9",
    channel: str = "shopify_dtc",
    proposed_discount_pct: float = 0.0,
) -> dict[str, Any]:
    sku = MOMCOZY_SKU_REGISTRY.get(sku_code.upper(), MOMCOZY_SKU_REGISTRY["M9"])
    ch = CHANNEL_OGSM_RULES.get(channel, CHANNEL_OGSM_RULES["shopify_dtc"])

    raw_margin = sku.tiktok_net_margin_pct if channel == "tiktok_shop" else sku.base_gross_margin_pct
    effective_margin_pct = round(max(0.0, raw_margin - proposed_discount_pct), 2)
    effective_aov_usd = round(sku.aov_usd * (1.0 - proposed_discount_pct / 100.0), 2)

    inventory_locked = sku.inventory_rate_pct < ch["min_inventory_pct"]
    margin_locked = effective_margin_pct < ch["min_gross_margin_pct"]

    # Trimester entry SKUs (e.g. Jelly Bra) anchor TCPL on CEO CAC <= 150 RMB ($20.8) if LTV/CAC >= 3.0
    if sku.tactical_role == "trimester_ltv_entry" and sku.expected_180d_ltv_rmb >= 600.0:
        tcpl_usd = round(min(effective_aov_usd * (effective_margin_pct / 100.0), ch["max_cac_rmb_ceo"] / USD_TO_RMB_FX), 2)
    else:
        tcpl_usd = round(effective_aov_usd / ch["target_roas"], 2)

    breakeven_roas = round(100.0 / max(effective_margin_pct, 1.0), 2)
    breakeven_cpa_usd = round(effective_aov_usd * (effective_margin_pct / 100.0), 2)

    # C1-C23 Dual-Caliber Isolation
    gtm_overhead_ratio = 0.12  # GTM / influencer / agency overhead included in CEO RMB full caliber
    full_caliber_cac_rmb = round(tcpl_usd * (1.0 + gtm_overhead_ratio) * USD_TO_RMB_FX, 2)
    ltv_to_cac_before_halo = round(sku.expected_180d_ltv_rmb / max(full_caliber_cac_rmb, 1.0), 2)
    ltv_to_cac = round((sku.expected_180d_ltv_rmb * sku.amazon_halo_multiplier) / max(full_caliber_cac_rmb, 1.0), 2)

    block_reasons: list[str] = []
    prescribed_pivot = "GREEN_CLEAR: Approved for standard hook & offer testing."
    if inventory_locked:
        block_reasons.append(
            f"INVENTORY_FREEZE_LOCK: {sku.sku_code} stock at {sku.inventory_rate_pct}% (< {ch['min_inventory_pct']}% BSR safety floor)."
        )
        prescribed_pivot = "PAUSE OFF-SITE SCALING: Hold new Testing ads & divert traffic to in-stock M9/M5 to prevent Amazon BSR stockout."
    if margin_locked:
        block_reasons.append(
            f"MARGIN_REDLINE_LOCK: Net margin {effective_margin_pct}% < {ch['min_gross_margin_pct']}% {channel} OGSM gate (Target ROAS >= {ch['target_roas']})."
        )
        prescribed_pivot = (
            "FORBID PRICE DISCOUNT: Pivot hook to '$0 Insurance/FSA Eligibility' or High-Margin Milk Storage Bag Gift Bundle."
            if sku.insurance_eligible
            else "FORBID SINGLE-UNIT DISCOUNT: Force 'Buy 2 Bras Save 15%' bundle to lift AOV & protect >=20% net margin."
        )

    return {
        "sku": asdict(sku),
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
            "fx_rate": USD_TO_RMB_FX,
            "full_caliber_target_cac_rmb": full_caliber_cac_rmb,
            "ceo_cac_ceiling_rmb": ch["max_cac_rmb_ceo"],
            "cac_compliant": full_caliber_cac_rmb <= ch["max_cac_rmb_channel"],
            "expected_180d_ltv_rmb": sku.expected_180d_ltv_rmb,
            "ltv_to_cac_ratio": ltv_to_cac,
            "ltv_to_cac_ratio_before_halo": ltv_to_cac_before_halo,
            "ltv_compliant": sku.expected_180d_ltv_rmb >= 600.0 and ltv_to_cac >= 3.0,
            "amazon_halo_multiplier": sku.amazon_halo_multiplier,
            "ceo_mer_benchmark": 4.0,
        },
    }


def list_all_sku_profiles() -> list[dict[str, Any]]:
    return [asdict(v) for v in MOMCOZY_SKU_REGISTRY.values()]
