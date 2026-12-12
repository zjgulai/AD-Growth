"""
AD-Growth v4.0 Core Engine 1 (S108 + S107 + TCPL Financial Derivation):
1. T1-T2 Monthly Budget Constitution:
   - Binding constraint cap: min(cash_cap, mom_growth_cap, roi_implied_cap = target_gmv / target_roi)
   - 12% Locked Mobility Reserve Pool (48% Scale-Up / 32% Clearance / 20% Risk Repair; Authorization != Spend)
   - Largest-Remainder Method integer platform allocation (respecting 15%-35% concentration bounds)
   - Phase Curve (Warmup 25% / Peak 55% / Encore 20%) & Target ROAS = max(BE_ROAS*1.25, Hist_ROAS*StageFactor)
2. NA / EU Dual-Track TCPL 3-Step Strict Calibration:
   - Step 0 (Market Tax): EU strips VAT-OSS (e.g. 19% EUR); NA keeps pre-tax USD
   - Step 1 (Refund): Effective_AOV = Net_AOV * (1 - refund_rate)
   - Step 2 (Under-Attribution): Dynamic tolerance band = 1/(1 - u) - 1; Display_CPA_Ceiling = Real_TCPL / (1 - u)
   - Step 3 (LTV Credit): Conservative repeat LTV uplift when LTV/CAC >= 3.0
3. T6 Dual-Track Anomaly Monitor (Pacing Track x Rolling 7d ROI Track):
   - 4 Anomaly types: SURGE (>=2x & >=min_spend), STALL (<0.2x), FRONT_LOAD (>60% by 14:00), NIGHT_ANOMALY (>25% 00-06h)
   - ACT Decision Matrix (Reallocated budget NEVER touches the 12% Reserve Pool)
"""
import math
from typing import Any
from ad_growth.runtime_config import runtime_config

MARKET_PROFILES: dict[str, dict[str, Any]] = {
    "NA": {
        "market": "NA",
        "label": "北美市场 (NA · US/CA)",
        "currency": "USD",
        "symbol": "$",
        "fx_from_usd": 1.0,
        "vat_included_pct": 0.0,
        "compliance_regime": "FDA / CPSC / FTC",
        "default_sites": ["US", "CA"],
        "insurance_note": "支持美国 Aeroflow / FSA / HSA 医保 0 元报销漏斗",
    },
    "EU": {
        "market": "EU",
        "label": "欧洲市场 (EU · DE/UK/FR/IT/ES)",
        "currency": "EUR",
        "symbol": "€",
        "fx_from_usd": 0.92,
        "vat_included_pct": 19.0,  # Standard VAT-OSS blended baseline (DE 19% / FR-UK 20%)
        "compliance_regime": "CE / MDR / GDPR / VAT-OSS",
        "default_sites": ["DE", "UK", "FR", "IT", "ES"],
        "insurance_note": "欧区不走美国医保漏斗，强化 CE/MDR 认证、BPA-free 可验证安全点与含税价透明",
    },
}

PHASE_WEIGHTS: dict[str, dict[str, Any]] = {
    "warmup": {"label": "预热期 (Warmup)", "budget_share": 0.25, "roas_stage_factor": 0.95},
    "peak": {"label": "爆发期 (Peak)", "budget_share": 0.55, "roas_stage_factor": 0.92},
    "encore": {"label": "返场期 (Encore)", "budget_share": 0.20, "roas_stage_factor": 1.05},
}

RESERVE_POOL_RATIO = 0.12


def _market_profile(market: str) -> dict[str, Any]:
    key = str(market or "").upper()
    if key not in MARKET_PROFILES:
        raise ValueError("market must be NA or EU")
    return MARKET_PROFILES[key]


def _finite_positive(name: str, value: float, *, allow_zero: bool = False) -> float:
    v = float(value)
    if not math.isfinite(v) or v < 0 or (v == 0 and not allow_zero):
        raise ValueError(f"{name} must be a finite positive number")
    return v


def _bounded_pct(name: str, value: float, maximum: float) -> float:
    v = float(value)
    if not math.isfinite(v) or v < 0 or v > maximum:
        raise ValueError(f"{name} must be a finite percentage in [0, {maximum}]")
    return v
RESERVE_SUB_SPLITS = {
    "performance_scale_up": {"label": "效果加码池 (48%)", "ratio": 0.48},
    "clearance_sprint": {"label": "清库冲刺池 (32%)", "ratio": 0.32},
    "risk_repair": {"label": "风险修复池 (20%)", "ratio": 0.20},
}


def largest_remainder_round(raw_values: dict[str, float], target_total: int) -> dict[str, int]:
    """T1 Mandate: Largest-Remainder Method guarantees integer allocations sum exactly to target_total."""
    if not raw_values or target_total <= 0:
        return {k: 0 for k in raw_values}
    total_raw = sum(max(0.0, v) for v in raw_values.values())
    if total_raw <= 0:
        return {k: 0 for k in raw_values}

    exact = {k: (max(0.0, v) / total_raw) * target_total for k, v in raw_values.items()}
    floored = {k: int(math.floor(val)) for k, val in exact.items()}
    remainder = target_total - sum(floored.values())

    ranked = sorted(exact.keys(), key=lambda k: (exact[k] - floored[k], k), reverse=True)
    for k in ranked[:remainder]:
        floored[k] += 1
    return floored


def compute_budget_constitution(
    *,
    market: str = "NA",
    cash_cap: float = 120000.0,
    prev_month_spend: float = 95000.0,
    mom_growth_multiplier: float = 1.25,
    target_gmv: float = 480000.0,
    target_roi: float = 4.2,
    platform_breakeven_roas: float = 2.2,
    historical_roas: float = 3.9,
    platform_weights: dict[str, float] | None = None,
    inventory_coverage_ratio: float = 1.25,
) -> dict[str, Any]:
    """
    S108 T1-T2 Monthly Budget Constitution Engine (NA/EU Dual-Track).
    """
    mkt = _market_profile(market)
    for _name, _value in {"cash_cap": cash_cap, "prev_month_spend": prev_month_spend, "mom_growth_multiplier": mom_growth_multiplier, "target_gmv": target_gmv, "target_roi": target_roi, "platform_breakeven_roas": platform_breakeven_roas, "historical_roas": historical_roas, "inventory_coverage_ratio": inventory_coverage_ratio}.items():
        _finite_positive(_name, _value, allow_zero=_name in {"prev_month_spend"})
    mom_cap = round(prev_month_spend * mom_growth_multiplier, 2)
    roi_implied_cap = round(target_gmv / max(target_roi, 0.1), 2)

    candidates = {
        "cash_budget_cap": round(cash_cap, 2),
        "mom_growth_cap": mom_cap,
        "roi_implied_cap": roi_implied_cap,
    }
    binding_key = min(candidates, key=lambda k: candidates[k])
    monthly_total_int = int(round(candidates[binding_key]))

    # Lock 12% Mobility Reserve Pool OUTSIDE platform x objective matrix
    reserve_total = int(round(monthly_total_int * RESERVE_POOL_RATIO))
    active_matrix_budget = monthly_total_int - reserve_total
    reserve_alloc = largest_remainder_round(
        {k: v["ratio"] for k, v in RESERVE_SUB_SPLITS.items()},
        reserve_total,
    )

    # Platform allocation with 15%-35% concentration warning & Largest-Remainder exact sum
    default_plat = (
        {"Meta_DTC": 0.35, "Amazon_PPC": 0.30, "TikTok_Shop": 0.20, "Google_Shopping": 0.15}
        if mkt["market"] == "NA"
        else {"Meta_EU": 0.32, "Amazon_EU": 0.33, "Google_EU": 0.20, "TikTok_UK_EU": 0.15}
    )
    raw_plat = platform_weights or default_plat
    norm_sum = max(0.0001, sum(raw_plat.values()))
    plat_shares = {k: round(v / norm_sum, 4) for k, v in raw_plat.items()}
    plat_warnings: list[str] = []
    for pname, sh in plat_shares.items():
        if sh < 0.15 or sh > 0.35:
            plat_warnings.append(
                f"平台 '{pname}' 占比 {round(sh*100,1)}% 超出 T1 推荐集中度护栏 [15%, 35%]"
            )
    platform_budgets = largest_remainder_round(plat_shares, active_matrix_budget)

    # Phase breakdown (25% Warmup / 55% Peak / 20% Encore) + Dynamic Stage Target ROAS
    phase_budgets = largest_remainder_round(
        {k: v["budget_share"] for k, v in PHASE_WEIGHTS.items()},
        active_matrix_budget,
    )
    phases_out = []
    for pkey, pmeta in PHASE_WEIGHTS.items():
        stage_target_roas = round(
            max(platform_breakeven_roas * 1.25, historical_roas * pmeta["roas_stage_factor"]),
            2,
        )
        phases_out.append(
            {
                "phase": pkey,
                "label": pmeta["label"],
                "share_pct": int(round(pmeta["budget_share"] * 100)),
                "budget": phase_budgets[pkey],
                "roas_stage_factor": pmeta["roas_stage_factor"],
                "target_roas": stage_target_roas,
            }
        )

    inventory_gate_passed = inventory_coverage_ratio >= 1.10
    guardrail_alerts = list(plat_warnings)
    if not inventory_gate_passed:
        guardrail_alerts.append(
            f"库存覆盖倍数 {inventory_coverage_ratio:.2f}x < 1.10x 红线：禁止大促加码，冻结效果加码机动金！"
        )

    return {
        "market": mkt,
        "binding_constraint": binding_key,
        "candidates": candidates,
        "monthly_total_cap": monthly_total_int,
        "active_matrix_budget": active_matrix_budget,
        "reserve_pool": {
            "ratio_pct": 12.0,
            "total": reserve_total,
            "rule": "12% 机动金硬隔离（不进常规平台矩阵）；铁律：授权额度 ≠ 必须消耗，无触发条件结余归库。",
            "buckets": [
                {
                    "key": k,
                    "label": RESERVE_SUB_SPLITS[k]["label"],
                    "ratio_pct": int(round(RESERVE_SUB_SPLITS[k]["ratio"] * 100)),
                    "amount": reserve_alloc[k],
                }
                for k in RESERVE_SUB_SPLITS
            ],
        },
        "platform_allocation": [
            {
                "platform": k,
                "share_pct": round(plat_shares[k] * 100.0, 1),
                "budget": platform_budgets[k],
            }
            for k in platform_budgets
        ],
        "phase_schedule": phases_out,
        "three_track_warnings": {
            "weekly_pace_pct": [90, 100, 110],
            "cumulative_drift_pct": ["+3% (黄)", "+5% (橙)", "+8% (红/熔断)"],
            "cpa_stop_loss_pct": ["+15% (预警)", "+30% (止损)"],
        },
        "inventory_coverage_ratio": inventory_coverage_ratio,
        "inventory_gate_passed": inventory_gate_passed,
        "guardrail_alerts": guardrail_alerts,
    }


def calibrate_tcpl_three_step(
    *,
    sku_code: str = "M5",
    market: str = "NA",
    gross_margin_pct: float | None = None,
    target_net_margin_pct: float = 15.0,
    refund_rate_pct: float = 6.5,
    # Platform under-attribution rate u: fraction of real orders Meta fails to report
    # (attribution window/model loss). Empirical source = order_reconciler discrepancy.
    # NOTE: S107's ~50% figure is click->site arrival loss (privacy-consent layer) — a
    # DIFFERENT layer that must NOT be merged into u. Pass it via click_to_site_loss_pct.
    under_attribution_rate_pct: float = 20.0,
    # Informational only: S107 meeting-note click->site loss estimate (unverified by BI).
    # Surfaced in output as a separate-layer warning; never enters the TCPL math.
    click_to_site_loss_pct: float | None = None,
    ltv_repeat_multiplier: float = 1.25,
    observed_ltv_cac_ratio: float | None = None,
    ltv_credit_ratio: float = 0.30,
    vat_rate_pct: float | None = None,
) -> dict[str, Any]:
    """
    Strict 3-Step Financial TCPL Calibration Order (Refund -> Under-Attribution -> LTV),
    preceded by EU VAT-OSS tax stripping when market == 'EU'.
    Step 2's u is the PLATFORM under-attribution rate (Meta reports fewer conversions than
    reality), calibrated by 1/(1-u). It is NOT the click->site arrival loss layer.
    """
    mkt = _market_profile(market)
    _bounded_pct("target_net_margin_pct", target_net_margin_pct, 90)
    _bounded_pct("refund_rate_pct", refund_rate_pct, 50)
    _bounded_pct("under_attribution_rate_pct", under_attribution_rate_pct, 75)
    if click_to_site_loss_pct is not None:
        _bounded_pct("click_to_site_loss_pct", click_to_site_loss_pct, 95)
    if vat_rate_pct is not None:
        _bounded_pct("vat_rate_pct", vat_rate_pct, 35)
    if observed_ltv_cac_ratio is not None:
        _finite_positive("observed_ltv_cac_ratio", observed_ltv_cac_ratio)
    skus = runtime_config.get_skus()
    sku = skus.get(sku_code.upper(), skus["M5"])

    # Convert SKU USD AOV to Market Currency
    gross_aov = round(float(sku["aov_usd"]) * mkt["fx_from_usd"], 2)
    gm = (float(gross_margin_pct) if gross_margin_pct is not None else float(sku["base_gross_margin_pct"])) / 100.0
    net_m = min(gm - 0.02, max(0.0, target_net_margin_pct / 100.0))
    refund_r = min(0.50, max(0.0, refund_rate_pct / 100.0))
    u_rate = min(0.75, max(0.0, under_attribution_rate_pct / 100.0))
    vat_r = (float(vat_rate_pct) if vat_rate_pct is not None else float(mkt["vat_included_pct"])) / 100.0

    # Step 0: EU VAT-OSS Net Revenue Basis
    net_of_tax_aov = round(gross_aov / (1.0 + vat_r), 2) if vat_r > 0 else gross_aov

    # Step 1: Refund Rate Calibration
    effective_aov = round(net_of_tax_aov * (1.0 - refund_r), 2)
    breakeven_cpa = round(effective_aov * gm, 2)
    breakeven_roas = round(1.0 / max(gm, 0.01), 2)
    allowable_margin = max(0.02, gm - net_m)
    target_roas = round(1.0 / allowable_margin, 2)
    step1_real_tcpl = round(effective_aov * allowable_margin, 2)

    # Step 2: Under-Attribution Dynamic Tolerance Band: 1/(1 - u) - 1
    tolerance_band_pct = round(((1.0 / (1.0 - u_rate)) - 1.0) * 100.0, 1)
    step2_display_cpa_ceiling = round(step1_real_tcpl / (1.0 - u_rate), 2)
    step2_display_roas_floor = round(target_roas * (1.0 - u_rate), 2)

    # Step 3: Conservative LTV credit is inert until independently evidenced LTV/CAC >= 3.0.
    ltv_credit_applied = observed_ltv_cac_ratio is not None and observed_ltv_cac_ratio >= 3.0
    ltv_uplift_factor = 1.0 + (max(0.0, ltv_repeat_multiplier - 1.0) * max(0.0, min(0.50, ltv_credit_ratio)) if ltv_credit_applied else 0.0)
    step3_ltv_real_tcpl = round(min(breakeven_cpa * 1.10, step1_real_tcpl * ltv_uplift_factor), 2)
    step3_ltv_display_cpa = round(step3_ltv_real_tcpl / (1.0 - u_rate), 2)

    return {
        "market": mkt,
        "sku_code": sku["sku_code"],
        "sku_name": sku["display_name"],
        "inputs": {
            "gross_aov": gross_aov,
            "vat_rate_pct": round(vat_r * 100.0, 1),
            "gross_margin_pct": round(gm * 100.0, 1),
            "target_net_margin_pct": round(net_m * 100.0, 1),
            "refund_rate_pct": round(refund_r * 100.0, 1),
            "under_attribution_rate_pct": round(u_rate * 100.0, 1),
            "click_to_site_loss_pct": click_to_site_loss_pct,
            "ltv_repeat_multiplier": ltv_repeat_multiplier,
            "observed_ltv_cac_ratio": observed_ltv_cac_ratio,
        },
        "steps": {
            "step0_tax_net_aov": net_of_tax_aov,
            "step1_refund_effective_aov": effective_aov,
            "step1_breakeven_cpa": breakeven_cpa,
            "step1_breakeven_roas": breakeven_roas,
            "step1_target_roas": target_roas,
            "step1_real_tcpl": step1_real_tcpl,
            "step2_dynamic_tolerance_band_pct": tolerance_band_pct,
            "step2_platform_display_cpa_ceiling": step2_display_cpa_ceiling,
            "step2_platform_display_roas_floor": step2_display_roas_floor,
            "step3_ltv_calibrated_real_tcpl": step3_ltv_real_tcpl,
            "step3_ltv_platform_display_cpa": step3_ltv_display_cpa,
        },
        "formulas": {
            "refund": "Effective_AOV = Net_of_Tax_AOV × (1 - Refund_Rate)",
            "real_tcpl": "Real_TCPL = Effective_AOV × (Gross_Margin - Target_Net_Margin)",
            "under_attribution": "Tolerance_Band = 1/(1 - u) - 1 ; Display_CPA_Ceiling = Real_TCPL / (1 - u)",
            "ltv_credit": "LTV_TCPL = min(Breakeven_CPA × 1.10, Real_TCPL × (1 + (LTV_Mult - 1) × CreditRatio))",
        },
        "ltv_credit_applied": ltv_credit_applied,
        "click_to_site_loss_note": (
            f"点击→到站丢失约 {click_to_site_loss_pct}% 属隐私授权/落地页承接层（S107 会议口径，未经 BI 复核），"
            "与平台欠归因 u 是不同层级、不可相加替代；需通过隐私授权与三方归因单独治理，本 TCPL 校准未将其计入。"
            if click_to_site_loss_pct is not None
            else None
        ),
        "executive_guidance": (
            f"在 {mkt['market']} 市场扣除 {round(vat_r*100,1)}% 税与 {round(refund_r*100,1)}% 退款后，真实目标 TCPL 为 "
            f"{mkt['symbol']}{step1_real_tcpl}（LTV 校准后 {mkt['symbol']}{step3_ltv_real_tcpl}）。"
            f"考虑到平台欠归因 {round(u_rate*100,1)}%（Meta 回传少记，动态容错带 +{tolerance_band_pct}%），"
            f"Meta 后台显示 CPA 在 {mkt['symbol']}{step2_display_cpa_ceiling} 以内、显示 ROAS ≥ {step2_display_roas_floor}x 均属真实达标，严禁误杀！"
        ),
    }


DEFAULT_T6_CHANNELS: list[dict[str, Any]] = [
    {
        "channel_id": "NA_META_SCALE_M5",
        "market": "NA",
        "phase": "peak",
        "expected_daily_spend": 1200.0,
        "actual_daily_spend": 2580.0,  # 2.15x -> SURGE + Overspend Red!
        "spend_by_14h_pct": 68.0,      # >60% -> FRONT_LOAD!
        "spend_00_06h_pct": 14.0,
        "rolling_7d_roi": 2.40,
        "target_roi": 3.80,            # 0.63x -> ROI Red!
        "min_judge_spend": 300.0,
    },
    {
        "channel_id": "NA_META_TEST_M9",
        "market": "NA",
        "phase": "peak",
        "expected_daily_spend": 400.0,
        "actual_daily_spend": 240.0,   # 0.60x -> Underspend
        "spend_by_14h_pct": 38.0,
        "spend_00_06h_pct": 10.0,
        "rolling_7d_roi": 4.85,
        "target_roi": 3.80,            # 1.28x -> Good ROI + Underspend -> BID_UP 5-12%!
        "min_judge_spend": 150.0,
    },
    {
        "channel_id": "EU_DE_META_AIR1",
        "market": "EU",
        "phase": "warmup",
        "expected_daily_spend": 500.0,
        "actual_daily_spend": 65.0,    # 0.13x < 0.2x -> STALL!
        "spend_by_14h_pct": 30.0,
        "spend_00_06h_pct": 8.0,
        "rolling_7d_roi": 3.60,
        "target_roi": 3.80,
        "min_judge_spend": 150.0,
    },
    {
        "channel_id": "NA_TT_SHOP_M5",
        "market": "NA",
        "phase": "peak",
        "expected_daily_spend": 600.0,
        "actual_daily_spend": 610.0,   # Normal pace
        "spend_by_14h_pct": 45.0,
        "spend_00_06h_pct": 31.0,      # >25% -> NIGHT_ANOMALY!
        "rolling_7d_roi": 7.10,
        "target_roi": 8.00,            # 0.89x -> ROI Orange -> FORBID_BUDGET_ADD!
        "min_judge_spend": 200.0,
    },
]


def run_t6_dual_track_monitor(
    channels: list[dict[str, Any]] | None = None,
    market_filter: str = "ALL",
    data_source_mode: str | None = None,
    source_label: str | None = None,
) -> dict[str, Any]:
    """
    S108 T6 Dual-Track Monitor (MON/ANO/ACT):
    Track 1: Spending Pace vs Phase Weight Curve
    Track 2: Rolling 7d ROI vs Target ROI
    """
    items = channels if channels is not None else DEFAULT_T6_CHANNELS
    if market_filter and market_filter.upper() in ("NA", "EU"):
        items = [c for c in items if str(c.get("market", "NA")).upper() == market_filter.upper()]

    results: list[dict[str, Any]] = []
    released_reallocation_budget = 0.0

    for c in items:
        exp = max(1.0, float(c["expected_daily_spend"]))
        act = float(c["actual_daily_spend"])
        pace_ratio = round(act / exp, 3)
        pace_pct = round(pace_ratio * 100.0, 1)

        roi_7d = float(c["rolling_7d_roi"])
        t_roi = max(0.1, float(c["target_roi"]))
        roi_ratio = round(roi_7d / t_roi, 3)
        min_judge = float(c.get("min_judge_spend", 150.0))

        # Pace status
        if pace_pct > 110.0:
            pace_status = "PACE_RED_OVERSPEND"
        elif pace_pct < 70.0:
            pace_status = "PACE_AMBER_UNDERSPEND"
        else:
            pace_status = "PACE_GREEN_NORMAL"

        # ROI status
        if roi_ratio >= 1.0:
            roi_status = "ROI_GREEN_TARGET_MET"
        elif roi_ratio >= 0.85:
            roi_status = "ROI_ORANGE_WATCH"
        else:
            roi_status = "ROI_RED_BLEEDING"

        # 4 Anomaly Detections
        anomalies: list[str] = []
        if pace_ratio >= 2.0 and act >= min_judge:
            anomalies.append(f"ANO_SURGE ({pace_ratio}x 基线消耗且超最小判断门槛)")
        if pace_ratio < 0.20:
            anomalies.append(f"ANO_STALL (消耗骤停 {pace_pct}% < 20% 基线)")
        if float(c.get("spend_by_14h_pct", 40.0)) > 60.0:
            anomalies.append(f"ANO_FRONT_LOAD (14:00前消耗 {c['spend_by_14h_pct']}% > 60%)")
        if float(c.get("spend_00_06h_pct", 10.0)) > 25.0:
            anomalies.append(f"ANO_NIGHT_SPIKE (00-06点夜间异常占比 {c['spend_00_06h_pct']}% > 25%)")

        # ACT Action Matrix
        if pace_ratio < 0.20:
            act_code = "ACT_2H_TROUBLESHOOT"
            act_text = "2 小时内紧急排查：核查广告拒审、出价过低、付款失败或人群排除包过期阻断。"
            severity = "P0"
        elif pace_status == "PACE_RED_OVERSPEND" and roi_status == "ROI_RED_BLEEDING":
            act_code = "ACT_IMMEDIATE_PAUSE"
            act_text = "超速红 + ROI 红：立即关停该单元止血！释放预算重配至优效欠速单元（严禁动用 12% 机动金）。"
            severity = "P0"
            released_reallocation_budget += max(0.0, act - exp)
        elif roi_status == "ROI_GREEN_TARGET_MET" and pace_status == "PACE_AMBER_UNDERSPEND":
            act_code = "ACT_BID_UP_5_TO_12_PCT"
            act_text = "优效欠速：单次小步提价 +5% ~ +12% 或承接关停单元释放预算，48h 观察放量。"
            severity = "P1"
        elif roi_status == "ROI_ORANGE_WATCH":
            act_code = "ACT_FORBID_BUDGET_ADD"
            act_text = "ROI 橙灯警戒：禁止追加任何预算！排查夜间异常/前耗，仅允许在现有盘子内换新前3秒钩子。"
            severity = "P1"
        else:
            act_code = "ACT_HOLD_STEADY"
            act_text = "进度与 ROI 双轨健康，维持当前投放节奏。"
            severity = "OK"

        results.append(
            {
                "channel_id": c["channel_id"],
                "market": c.get("market", "NA"),
                "phase": c.get("phase", "peak"),
                "expected_daily_spend": exp,
                "actual_daily_spend": act,
                "pace_pct": pace_pct,
                "pace_status": pace_status,
                "rolling_7d_roi": roi_7d,
                "target_roi": t_roi,
                "roi_status": roi_status,
                "anomalies": anomalies,
                "severity": severity,
                "act_code": act_code,
                "act_instruction": act_text,
            }
        )

    return {
        "market_filter": market_filter,
        "channels_monitored": len(results),
        "p0_alerts": sum(1 for r in results if r["severity"] == "P0"),
        "released_reallocation_pool": round(released_reallocation_budget, 2),
        "reserve_pool_rule": "重配释放预算仅在常规 88% 矩阵内部腾挪，绝不动用 12% 机动金。",
        "data_source": "demo_t6_snapshot" if channels is None else (data_source_mode or "caller_supplied_channels"),
        "data_source_mode": data_source_mode or ("demo_baseline" if channels is None else "caller_supplied_channels"),
        "source_label": source_label or ("explicit demo baseline" if channels is None else "caller supplied T6 channel payload"),
        "tracks": results,
    }

def parse_t6_pacing_csv(raw_bytes_or_text, filename="t6.csv"):
    import csv, io, math
    raw=raw_bytes_or_text if isinstance(raw_bytes_or_text,(bytes,bytearray)) else bytes(str(raw_bytes_or_text),'utf-8')
    for enc in ('utf-8-sig','gb18030'):
        try: text=raw.decode(enc); break
        except UnicodeDecodeError: continue
    else: raise ValueError('T6 CSV encoding unsupported')
    mp={'channel_id':'channel_id','渠道单元':'channel_id','market':'market','市场':'market','phase':'phase','阶段':'phase','expected_daily_spend':'expected_daily_spend','计划日预算':'expected_daily_spend','actual_daily_spend':'actual_daily_spend','实际消耗':'actual_daily_spend','spend_by_14h_pct':'spend_by_14h_pct','14点前占比':'spend_by_14h_pct','spend_00_06h_pct':'spend_00_06h_pct','夜间占比':'spend_00_06h_pct','rolling_7d_roi':'rolling_7d_roi','7日roi':'rolling_7d_roi','target_roi':'target_roi','目标roi':'target_roi'}
    out=[]
    for row in csv.DictReader(io.StringIO(text)):
        d={mp.get((k or '').strip().lower(),(k or '').strip()):(v or '').strip() for k,v in row.items() if k}
        cid=d.get('channel_id','')
        if not cid or '合计' in cid or 'total' in cid.lower(): continue
        try:
            row={'channel_id':cid,'market':d.get('market','NA').upper(),'phase':d.get('phase','peak').lower(),'expected_daily_spend':float(d.get('expected_daily_spend') or 0),'actual_daily_spend':float(d.get('actual_daily_spend') or 0),'spend_by_14h_pct':float(d.get('spend_by_14h_pct') or 0),'spend_00_06h_pct':float(d.get('spend_00_06h_pct') or 0),'rolling_7d_roi':float(d.get('rolling_7d_roi') or 0),'target_roi':float(d.get('target_roi') or 1),'min_judge_spend':float(d.get('min_judge_spend') or 150)}
            numeric_keys=('expected_daily_spend','actual_daily_spend','spend_by_14h_pct','spend_00_06h_pct','rolling_7d_roi','target_roi','min_judge_spend')
            if any(not math.isfinite(row[k]) or row[k] < 0 for k in numeric_keys) or row['target_roi'] <= 0 or row['spend_by_14h_pct'] > 100 or row['spend_00_06h_pct'] > 100:
                raise ValueError('non-finite or out-of-range numeric value')
            out.append(row)
        except ValueError: raise ValueError(f'T6 CSV numeric parse failed: {filename}')
    if not out: raise ValueError('T6 CSV contains no valid channel rows')
    return out

def derive_t6_channels_from_meta_ads(meta_ads):
    groups={}
    for a in meta_ads or []:
        key=(getattr(a,'channel','meta') or 'meta',getattr(a,'campaign_role','unknown') or 'unknown'); g=groups.setdefault(key,{'spend':0.0,'rev':0.0,'days':1,'n':0}); g['spend']+=float(getattr(a,'spend_usd',0) or 0); g['rev']+=float(getattr(a,'revenue_usd',0) or 0); g['days']=max(g['days'],int(getattr(a,'days_running',1) or 1)); g['n']+=1
    out=[]
    for (ch,role),g in groups.items():
        daily=g['spend']/max(1,g['days']); roi=g['rev']/max(1e-9,g['spend'])
        out.append({'channel_id':f'{ch}_{role}'.upper(),'market':'NA','phase':'peak','expected_daily_spend':round(daily,2),'actual_daily_spend':round(daily,2),'spend_by_14h_pct':0.0,'spend_00_06h_pct':0.0,'rolling_7d_roi':round(roi,2),'target_roi':4.0,'min_judge_spend':150,'time_split_measured':False})
    return out
