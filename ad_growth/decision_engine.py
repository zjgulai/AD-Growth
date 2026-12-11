"""
AD-Agent Left-Brain Module 2 (v3.2 Live-Configurable G0-G8 Edition):
All G0-G8 thresholds, TCPL 80/20 splits, Day 7 Fair Share, Day 14 Graduation & Learning/Cooldown locks
are dynamically sourced from runtime_config.
"""
from dataclasses import asdict, dataclass
from typing import Any
from ad_growth.economics import (
    classify_ceo_roas_band,
    compute_aggregate_roas,
    evaluate_sku_economics_gate,
)
from ad_growth.runtime_config import runtime_config


@dataclass
class TrackingHealthL0:
    report_delay_hours: float = 1.1
    purchase_eq: float = 8.4
    atc_eq: float = 7.2
    order_discrepancy_pct: float = 7.5
    dedup_error_pct: float = 2.8
    attribution_maturity_pct: float = 89.0


@dataclass
class LiveAdPerformance:
    ad_id: str
    sku_code: str
    channel: str
    campaign_role: str
    days_running: int
    spend_usd: float
    conversions: int
    qualified_conversions: int
    revenue_usd: float
    gtm_fee_usd: float
    hook_3s_rate_pct: float
    thruplay_rate_pct: float
    link_ctr_pct: float
    peak_link_ctr_pct: float
    cpm_usd: float
    frequency: float
    lpv_rate_pct: float
    lcp_sec: float
    atc_rate_pct: float
    ic_to_atc_rate_pct: float
    pur_to_ic_rate_pct: float
    hours_since_last_change: int
    message_match: str = "MATCHES"
    headline: str = ""


DEFAULT_MOMCOZY_ACCOUNT_SNAPSHOT: list[LiveAdPerformance] = [
    LiveAdPerformance(
        ad_id="MC-002", sku_code="M5", channel="shopify_dtc", campaign_role="testing_20",
        days_running=10, spend_usd=420.0, conversions=8, qualified_conversions=7, revenue_usd=1399.9,
        gtm_fee_usd=45.0, hook_3s_rate_pct=34.2, thruplay_rate_pct=11.5, link_ctr_pct=1.42,
        peak_link_ctr_pct=1.50, cpm_usd=10.4, frequency=1.8, lpv_rate_pct=84.0, lcp_sec=2.1,
        atc_rate_pct=4.8, ic_to_atc_rate_pct=38.0, pur_to_ic_rate_pct=52.0,
        hours_since_last_change=96, message_match="BREAKS_INSURANCE_PATH",
        headline="Did You Know Insurance Covers Momcozy M5 for $0?",
    ),
    LiveAdPerformance(
        ad_id="MC-001", sku_code="M5", channel="shopify_dtc", campaign_role="scaling_80",
        days_running=84, spend_usd=6800.0, conversions=162, qualified_conversions=155, revenue_usd=31990.0,
        gtm_fee_usd=520.0, hook_3s_rate_pct=29.0, thruplay_rate_pct=9.4, link_ctr_pct=0.79,
        peak_link_ctr_pct=1.38, cpm_usd=11.8, frequency=5.6, lpv_rate_pct=86.0, lcp_sec=2.0,
        atc_rate_pct=4.1, ic_to_atc_rate_pct=68.0, pur_to_ic_rate_pct=74.0,
        hours_since_last_change=140, message_match="MATCHES",
        headline="Zero Flange Pain. DoubleFit Silicone Comfort.",
    ),
    LiveAdPerformance(
        ad_id="MC-003", sku_code="M9", channel="shopify_dtc", campaign_role="testing_20",
        days_running=16, spend_usd=390.0, conversions=8, qualified_conversions=7, revenue_usd=2159.9,
        gtm_fee_usd=38.0, hook_3s_rate_pct=37.5, thruplay_rate_pct=12.8, link_ctr_pct=1.55,
        peak_link_ctr_pct=1.60, cpm_usd=11.1, frequency=1.6, lpv_rate_pct=88.0, lcp_sec=1.9,
        atc_rate_pct=5.2, ic_to_atc_rate_pct=71.0, pur_to_ic_rate_pct=78.0,
        hours_since_last_change=120, message_match="MATCHES",
        headline="150ml Full Cup Output — App-Controlled Suction",
    ),
    LiveAdPerformance(
        ad_id="MC-007-NEW", sku_code="AIR_1", channel="shopify_dtc", campaign_role="testing_20",
        days_running=3, spend_usd=115.0, conversions=2, qualified_conversions=2, revenue_usd=499.9,
        gtm_fee_usd=12.0, hook_3s_rate_pct=21.0, thruplay_rate_pct=6.5, link_ctr_pct=0.72,
        peak_link_ctr_pct=0.75, cpm_usd=10.9, frequency=1.2, lpv_rate_pct=82.0, lcp_sec=2.2,
        atc_rate_pct=2.9, ic_to_atc_rate_pct=64.0, pur_to_ic_rate_pct=71.0,
        hours_since_last_change=18, message_match="MATCHES",
        headline="Office Quiet Wearable Test v1",
    ),
    LiveAdPerformance(
        ad_id="MC-008-TT", sku_code="M5", channel="tiktok_shop", campaign_role="testing_20",
        days_running=9, spend_usd=310.0, conversions=10, qualified_conversions=8, revenue_usd=1922.0,
        gtm_fee_usd=65.0, hook_3s_rate_pct=19.4, thruplay_rate_pct=5.8, link_ctr_pct=0.61,
        peak_link_ctr_pct=0.82, cpm_usd=8.9, frequency=2.1, lpv_rate_pct=76.0, lcp_sec=2.5,
        atc_rate_pct=3.1, ic_to_atc_rate_pct=61.0, pur_to_ic_rate_pct=70.0,
        hours_since_last_change=80, message_match="MATCHES",
        headline="TikTok Flash Discount M5 Wearable",
    ),
]


def evaluate_l0_tracking_gate(health: TrackingHealthL0) -> dict[str, Any]:
    cfg = runtime_config.get_params()
    delay_max = float(cfg["l0_report_delay_halt_hours"])
    eq_min = float(cfg["l0_purchase_eq_halt_min"])
    gap_max = float(cfg["l0_order_discrepancy_halt_pct"])
    dedup_max = float(cfg["l0_dedup_error_halt_pct"])
    maturity_min = float(cfg["l0_attribution_maturity_min_pct"])

    triggers: list[str] = []
    if health.report_delay_hours > delay_max:
        triggers.append(f"G0_REPORT_DELAY: {health.report_delay_hours}h > {delay_max}h freeze threshold")
    if health.purchase_eq < eq_min:
        triggers.append(f"G1_LOW_EMQ: Purchase EQ {health.purchase_eq} < {eq_min} P0 floor (Target >= 8.0)")
    if health.order_discrepancy_pct > gap_max:
        triggers.append(f"G2_ORDER_GAP: 3rd-party Shopify/Meta discrepancy {health.order_discrepancy_pct}% > {gap_max}%")
    if health.dedup_error_pct > dedup_max:
        triggers.append(f"G2_DEDUP_BROKEN: Duplicate CAPI/Pixel event rate {health.dedup_error_pct}% > {dedup_max}%")

    p0_halt = len(triggers) > 0
    maturity_hold = health.attribution_maturity_pct < maturity_min
    return {
        "p0_halt": p0_halt,
        "attribution_maturity_hold": maturity_hold,
        "status": "P0_HALT_FROZEN" if p0_halt else (f"MATURITY_WAIT_<{maturity_min}%" if maturity_hold else "G0_G2_HEALTHY"),
        "triggers": triggers,
        "metrics": asdict(health),
    }


def schedule_80_20_testing_slots(
    total_daily_budget_usd: float = 1500.0,
    sku_code: str = "M9",
    channel: str = "shopify_dtc",
    proposed_discount_pct: float = 0.0,
    active_testing_ads: int = 3,
    whitespace_opportunities: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = runtime_config.get_params()
    econ = evaluate_sku_economics_gate(sku_code=sku_code, channel=channel, proposed_discount_pct=proposed_discount_pct)
    tcpl_usd = max(1.0, econ["caliber_exec_usd"]["tcpl_anchor_usd"])

    scale_ratio = float(cfg["scaling_budget_ratio"])
    test_ratio = round(1.0 - scale_ratio, 4)
    window_days = int(cfg["tcpl_slot_window_days"])
    fair_factor = float(cfg["day7_fair_share_factor"])
    scale_step_pct = float(cfg["safe_5d_scale_step_pct"])

    scaling_daily_usd = round(total_daily_budget_usd * scale_ratio, 2)
    testing_daily_usd = round(total_daily_budget_usd * test_ratio, 2)

    max_testing_slots = max(1, int((testing_daily_usd * window_days) // (2.0 * tcpl_usd)))
    open_slots = 0 if econ["inventory_locked"] else max(0, max_testing_slots - active_testing_ads)

    day7_fair_share_usd = round((testing_daily_usd / max_testing_slots) * 7.0 * fair_factor, 2)
    safe_5d_scale_ceiling_usd = round(scaling_daily_usd * (1.0 + scale_step_pct / 100.0), 2)

    queued_creatives: list[dict[str, Any]] = []
    for idx, ws in enumerate((whitespace_opportunities or [])[:open_slots], start=1):
        queued_creatives.append(
            {
                "slot_index": idx,
                "pain_point_cluster": ws.get("pain_point_cluster"),
                "maternal_persona": ws.get("maternal_persona"),
                "opportunity_score": ws.get("opportunity_score"),
                "assigned_sku": econ["sku"]["display_name"],
                "offer_guardrail": (
                    "$0 Insurance/FSA Check or Gift Bundle (Discount Locked)"
                    if econ["margin_locked"]
                    else "Standard Value / Auto-Applied Promo Match"
                ),
                "day7_kill_rule": f"Spend < ${day7_fair_share_usd} by Day 7 OR Spend >= ${tcpl_usd} with 0 conv -> L2 Pause",
                "day14_graduation_rule": f">={int(cfg['graduation_min_qual_conv'])} qual conv, >=60% qual rate, CPA <= ${tcpl_usd} -> Duplicate to Scaling",
            }
        )

    return {
        "economics_gate": econ,
        "budget_split": {
            "total_daily_budget_usd": total_daily_budget_usd,
            "scaling_ratio_pct": round(scale_ratio * 100.0, 1),
            "testing_ratio_pct": round(test_ratio * 100.0, 1),
            "scaling_80_daily_usd": scaling_daily_usd,
            "testing_20_daily_usd": testing_daily_usd,
            "safe_5d_scaling_plus20_usd": safe_5d_scale_ceiling_usd,
            "safe_5d_scale_step_pct": scale_step_pct,
            "forbidden_reset_plus30_usd": round(scaling_daily_usd * 1.30, 2),
        },
        "slot_math": {
            "tcpl_anchor_usd": tcpl_usd,
            "window_days": window_days,
            "max_testing_slots": max_testing_slots,
            "active_testing_ads": active_testing_ads,
            "open_slots_available": open_slots,
            "day7_fair_share_min_spend_usd": day7_fair_share_usd,
        },
        "recommended_slot_queue": queued_creatives,
    }


def generate_8gate_five_part_tickets(
    ads: list[LiveAdPerformance] | None = None,
    l0_health: TrackingHealthL0 | None = None,
    daily_budget_usd: float = 1500.0,
    data_source_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = runtime_config.get_params()
    fx = float(cfg["usd_to_rmb_fx"])
    ceo_cac_max = float(cfg["ceo_cac_ceiling_rmb"])
    learn_min_conv = int(cfg["learning_min_conversions"])
    cooldown_h = int(cfg["cooldown_min_hours"])
    stoploss_mult = float(cfg["stoploss_spend_tcpl_mult"])
    hook_min = float(cfg["g5_hook_3s_min_pct"])
    ctr_min = float(cfg["g5_link_ctr_min_pct"])
    freq_max = float(cfg["g5_fatigue_frequency_max"])
    decay_min = float(cfg["g5_fatigue_ctr_decay_ratio"])
    lpv_min = float(cfg["g6_lpv_rate_min_pct"])
    lcp_max = float(cfg["g6_lcp_max_sec"])
    atc_min = float(cfg["g6_atc_rate_min_pct"])
    ic_atc_min = float(cfg["g6_ic_to_atc_min_pct"])
    grad_days = int(cfg["graduation_min_days"])
    grad_conv = int(cfg["graduation_min_qual_conv"])
    grad_qual_rate = float(cfg["graduation_min_qual_rate_pct"]) / 100.0
    scale_step_pct = float(cfg["safe_5d_scale_step_pct"])

    perf_rows = ads if ads is not None else DEFAULT_MOMCOZY_ACCOUNT_SNAPSHOT
    health = l0_health or TrackingHealthL0()
    l0_verdict = evaluate_l0_tracking_gate(health)

    exec_roas = compute_aggregate_roas([a.revenue_usd for a in perf_rows], [a.spend_usd for a in perf_rows])
    full_costs_usd = [a.spend_usd + a.gtm_fee_usd for a in perf_rows]
    total_conv = sum(a.conversions for a in perf_rows)
    ceo_cac_rmb = round((sum(full_costs_usd) * fx) / max(total_conv, 1), 2)

    halo_revs = [
        a.revenue_usd * float(evaluate_sku_economics_gate(a.sku_code, a.channel)["sku"]["amazon_halo_multiplier"])
        for a in perf_rows
    ]
    ceo_halo_mer = compute_aggregate_roas(halo_revs, full_costs_usd)

    tickets: list[dict[str, Any]] = []

    if l0_verdict["p0_halt"]:
        tickets.append(
            {
                "ad_id": "ACCOUNT-WIDE",
                "headline": "Global Meta Pixel / CAPI Circuit Breaker",
                "sku_code": "ALL",
                "channel": "meta_capi",
                "campaign_role": "all_campaigns",
                "priority": "P0_CIRCUIT_BREAKER",
                "automation_level": "L1_FREEZE_ALL_WRITES",
                "gates_passed": ["G1_Account"],
                "gates_locked": ["G0_Tracking_P0_Halt", "G5_Write_Frozen"],
                "safety_gate_passed": False,
                "funnel_snapshot": {},
                "five_part_contract": {
                    "1_anomaly": "L0 Tracking & Attribution Circuit Breaker Triggered (p0-halt).",
                    "2_evidence": " | ".join(l0_verdict["triggers"]),
                    "3_root_cause": "Layer L0 (G0-G2): Pixel/CAPI event deduplication, EMQ drop, or reporting lag corrupting CPA.",
                    "4_smallest_action": "FREEZE all budget cuts, ad pauses, and bid edits immediately; fix CAPI event_id dedup & EMQ parameters.",
                    "5_impact_and_review": "Prevents false-negative killing of high-halo maternal winners; re-verify EMQ >= 6.0 after 4h/24h.",
                },
            }
        )
        return {
            "data_source": data_source_meta or {"mode": "default_momcozy_snapshot"},
            "l0_gate": l0_verdict,
            "account_summary": {
                "exec_aggregate_roas": exec_roas,
                "ceo_halo_mer": ceo_halo_mer,
                "ceo_roas_band": classify_ceo_roas_band(ceo_halo_mer),
                "ceo_full_cac_rmb": ceo_cac_rmb,
                "total_spend_usd": round(sum(a.spend_usd for a in perf_rows), 2),
                "total_revenue_usd": round(sum(a.revenue_usd for a in perf_rows), 2),
                "total_conversions": total_conv,
                "ads_evaluated": len(perf_rows),
            },
            "tickets": tickets,
        }

    for ad in perf_rows:
        econ = evaluate_sku_economics_gate(ad.sku_code, ad.channel)
        tcpl = econ["caliber_exec_usd"]["tcpl_anchor_usd"]
        stop_loss_roas = econ["caliber_exec_usd"]["ad_stop_loss_roas_2d"]
        ad_roas = compute_aggregate_roas([ad.revenue_usd], [ad.spend_usd])
        ad_cpa_usd = round(ad.spend_usd / max(ad.conversions, 1), 2) if ad.conversions > 0 else round(ad.spend_usd, 2)
        ad_cac_rmb = round(((ad.spend_usd + ad.gtm_fee_usd) * fx) / max(ad.conversions, 1), 2)
        ctr_decay = round(ad.link_ctr_pct / max(ad.peak_link_ctr_pct, 0.01), 2)

        slot_plan = schedule_80_20_testing_slots(daily_budget_usd, ad.sku_code, ad.channel)
        fair_share_7d = slot_plan["slot_math"]["day7_fair_share_min_spend_usd"]

        sample_locked = ad.conversions < learn_min_conv and ad.days_running < 7
        cooldown_locked = ad.hours_since_last_change < cooldown_h
        maturity_locked = l0_verdict["attribution_maturity_hold"]

        gates_locked: list[str] = []
        if sample_locked:
            gates_locked.append(f"Gate3_SampleLock(<{learn_min_conv} conv learning: {ad.conversions} conv / {ad.days_running}d)")
        if cooldown_locked:
            gates_locked.append(f"Gate4_CooldownLock({ad.hours_since_last_change}h < {cooldown_h}h min cooldown)")
        if maturity_locked:
            gates_locked.append("Gate3_AttributionMaturity(<80%)")

        # L4 LP-only leaks outrank learning locks because their smallest action never edits the live ad;
        # gates_locked still explicitly blocks any ad-account write. A zero post-click ratio means
        # "unmeasured" in the CSV ingestor, not proof of a real checkout collapse.
        if ad.message_match != "MATCHES" or (ad.atc_rate_pct >= atc_min and 0.0 < ad.ic_to_atc_rate_pct < ic_atc_min):
            priority = "P0_L4_FUNNEL_LEAK"
            level = "L2_CRO_LP_FIX (Zero Ad Reset)"
            anomaly = f"High-intent maternal traffic leaking at L4 Landing Page/Checkout ({ad.message_match}, IC/ATC={ad.ic_to_atc_rate_pct}% < {ic_atc_min}%)."
            root = "Layer L4 (G6 Post-Click): Mom clicks $0 Insurance/FSA or promo hook but PDP/Checkout lacks Aeroflow widget & FSA badge above fold."
            action = "One-Variable Fix on LP ONLY (do not edit live Meta Ad ID): Pin Aeroflow 60s Insurance Check + FSA/HSA badge above Buy Box."
            impact = "Expected +22%~30% checkout completion without resetting ad learning; audit CVR at 4h/24h/72h."
        elif sample_locked or cooldown_locked:
            priority = "LOCKED_LEARNING_GUARD"
            level = "L1_OBSERVE_ONLY"
            anomaly = f"Ad in active learning/cooldown window ({ad.days_running}d, {ad.conversions} conv, edited {ad.hours_since_last_change}h ago)."
            root = f"AD-Agent Iron Rule [no-judge-learning & cooldown]: Modifying budget/creative under {learn_min_conv} conversions resets Meta delivery."
            action = f"DO NOT TOUCH budget, bid, or creative. Wait until Day 7 Fair Share checkpoint & >={cooldown_h}h cooldown."
            impact = f"Protects learning stability; review at Day 7 Fair Share (${fair_share_7d} spend gate)."
        elif ad.days_running >= 7 and ad.spend_usd >= stoploss_mult * tcpl and ad_roas < stop_loss_roas:
            priority = "P0_2D_ROAS_STOPLOSS"
            level = "L2_IMMEDIATE_PAUSE"
            anomaly = f"Severe bleed: ROAS {ad_roas}x < {stop_loss_roas}x execution stop-loss line after ${ad.spend_usd} spend ({ad.conversions} conv)."
            root = f"Layer L1/L3 Value Collapse: Spend exceeded {stoploss_mult}x TCPL (${round(stoploss_mult*tcpl,1)}) without viable efficiency."
            action = f"Pause ad {ad.ad_id} immediately (One-Variable Stop-Loss) and reallocate slot to proven evergreen pain cluster."
            impact = f"Stops ~${round(ad.spend_usd / max(ad.days_running, 1), 1)}/day cash bleed immediately; verify pacing at 4h/24h."
        elif ad.link_ctr_pct >= ctr_min and ((0.0 < ad.lpv_rate_pct < lpv_min) or ad.lcp_sec > lcp_max):
            priority = "P1_L4_LPV_DROP"
            level = "L2_TECH_SPEED_FIX"
            anomaly = f"Strong ad click intent (Link CTR {ad.link_ctr_pct}% >= {ctr_min}%), but LPV arrival dropped to {ad.lpv_rate_pct}% (< {lpv_min}% G6 floor)."
            root = f"Layer L4 (G6 Page Speed / Redirect): Mobile hero media or redirect chain stalling LCP ({ad.lcp_sec}s > {lcp_max}s) before Pixel LPV fires."
            action = "Compress mobile PDP hero video to WebP poster + strip redirect hops (DO NOT touch Meta ad creative or targeting)."
            impact = f"Restoring LPV arrival from {ad.lpv_rate_pct}% -> 85% unlocks ~+{max(5, int(85 - ad.lpv_rate_pct))}% effective traffic for $0 extra spend."
        elif econ["margin_locked"] or (ad.channel == "tiktok_shop" and ad_roas < econ["caliber_exec_usd"]["target_roas"]):
            priority = "P1_OGSM_MARGIN_GATE"
            level = "L2_HUMAN_APPROVAL"
            anomaly = f"TikTok channel ROAS {ad_roas}x < {econ['caliber_exec_usd']['target_roas']}x OGSM target & net margin {econ['caliber_exec_usd']['effective_margin_pct']}% < {cfg['tiktok_min_margin_pct']}% redline."
            root = f"Economics & Hook Mismatch: Low-margin discount hook + weak 3s play rate ({ad.hook_3s_rate_pct}% < {hook_min}%)."
            action = f"Pause flash-discount variation; launch parallel new ad swapping 0-3s hook to '150ml Pour + Milk Bag Gift Bundle' (>={cfg['tiktok_min_margin_pct']}% margin)."
            impact = f"Lifts net margin above {cfg['tiktok_min_margin_pct']}% OGSM floor; rollback if 72h CPA rises >=20%."
        elif ad.frequency > freq_max and ctr_decay < decay_min:
            priority = "P1_L3_CREATIVE_FATIGUE"
            level = "L2_PARALLEL_ITERATION"
            anomaly = f"Evergreen winner experiencing audience fatigue (Frequency {ad.frequency} > {freq_max}, CTR {ad.link_ctr_pct}% is {int(ctr_decay*100)}% of peak < {int(decay_min*100)}%)."
            root = "Layer L3 (G5 Creative Fatigue): Core maternal audience saturated on original persona visual."
            action = f"FORBID editing live ad {ad.ad_id}! Launch parallel sibling ad keeping core pain point but swapping first-3s persona to Return-to-Work Mom; trim budget -20% if CPA > TCPL."
            impact = "Preserves historical social proof while restoring Link CTR >= 1.2%; check at 24h/72h."
        elif 0 < ad.hook_3s_rate_pct < hook_min and ad.link_ctr_pct < ctr_min:
            priority = "P1_L3_WEAK_3S_HOOK"
            level = "L2_HOOK_SWAP_ITERATION"
            anomaly = f"Thumb-stop failure at Layer L3: 3s Hook Rate {ad.hook_3s_rate_pct}% (< {hook_min}% G5 floor) dragging Link CTR to {ad.link_ctr_pct}% (< {ctr_min}%)."
            root = "Layer L3 (G5 Opening 3s Visual): Slow/generic lifestyle intro fails to interrupt scrolling moms."
            action = f"Launch parallel Hook-Swap variant for {ad.sku_code}: replace 0-3s with extreme visual proof (38dB meter / 150ml pour / bend-over zero-leak)."
            impact = "Lifting 3s Hook >= 32% typically boosts Link CTR +45% and lowers CPM; evaluate at Day 7 Fair Share."
        elif (
            ad.campaign_role == "testing_20"
            and ad.days_running >= grad_days
            and ad.qualified_conversions >= grad_conv
            and (ad.qualified_conversions / max(ad.conversions, 1)) >= grad_qual_rate
            and ad_cpa_usd <= tcpl
        ):
            priority = "P1_GRADUATE_WINNER"
            level = "L2_GRADUATE_80_SCALING"
            anomaly = f"Testing contender passed all Stage-2 {grad_days}-Day Graduation Gates (CPA ${ad_cpa_usd} <= TCPL ${tcpl}, {ad.qualified_conversions} qual conv)."
            root = f"Layer L1/L3 Validated Winner: Strong 3s hook ({ad.hook_3s_rate_pct}%) + full LP alignment; qualified rate >= {int(grad_qual_rate*100)}%."
            action = f"Duplicate ad into Scaling Campaign; scale Scaling budget max +{scale_step_pct}% every 5 days (NEVER >= +30%). Free 1 Testing slot."
            impact = f"Unlocks +{scale_step_pct}% compound scaling while keeping Testing slot pool clean; rollback -20% if 72h ROAS drops >=20%."
        elif ad.campaign_role == "testing_20" and ad.days_running >= 7 and ad.spend_usd < fair_share_7d:
            priority = "P2_DAY7_FAIR_SHARE_KILL"
            level = "L2_PAUSE_UNDERPERFORMER"
            anomaly = f"Failed Stage-1 Day 7 Fair Share Gate (Spend ${ad.spend_usd} < ${fair_share_7d} min threshold)."
            root = "Layer L3 Delivery Starvation: Meta auction deprioritized creative hook engagement."
            action = "Pause ad to reclaim Testing slot for top White-Space counter-creative."
            impact = "Prevents testing budget fragmentation; verify account pacing (80%-120%) at 24h."
        else:
            priority = "HEALTHY_HOLD"
            level = "L1_KEEP_STEADY"
            anomaly = f"Funnel metrics within G5-G6 healthy bands (ROAS {ad_roas}x, CPA ${ad_cpa_usd})."
            root = "Balanced delivery across Hook, LPV, and Checkout."
            action = f"Maintain single-variable discipline; next eligible +{scale_step_pct}% budget review after 5-day window."
            impact = f"Sustains >= {cfg['ceo_roas_green_min']} MER target."

        tickets.append(
            {
                "ad_id": ad.ad_id,
                "headline": ad.headline,
                "sku_code": ad.sku_code,
                "channel": ad.channel,
                "campaign_role": ad.campaign_role,
                "priority": priority,
                "automation_level": level,
                "gates_locked": gates_locked,
                "safety_gate_passed": len(gates_locked) == 0,
                "review_checkpoints": ["4h_pacing_check", "24h_cpa_check", "72h_rollback_gate(CPA+20%_or_ROAS-20%)"],
                "funnel_snapshot": {
                    "spend_usd": ad.spend_usd,
                    "roas": ad_roas,
                    "cpa_usd": ad_cpa_usd,
                    "tcpl_usd": tcpl,
                    "hook_3s_pct": ad.hook_3s_rate_pct,
                    "link_ctr_pct": ad.link_ctr_pct,
                    "peak_ctr_pct": ad.peak_link_ctr_pct,
                    "freq": ad.frequency,
                    "lpv_pct": ad.lpv_rate_pct,
                    "atc_pct": ad.atc_rate_pct,
                    "ic_atc_pct": ad.ic_to_atc_rate_pct,
                    "pur_ic_pct": ad.pur_to_ic_rate_pct,
                },
                "five_part_contract": {
                    "1_anomaly": anomaly,
                    "2_evidence": (
                        f"[Exec USD]: Spend ${ad.spend_usd}, Conv {ad.conversions}, CPA ${ad_cpa_usd} (TCPL ${tcpl}), ROAS {ad_roas}x, "
                        f"3sHook {ad.hook_3s_rate_pct}%, CTR {ad.link_ctr_pct}% (Peak {ad.peak_link_ctr_pct}%), Freq {ad.frequency}, "
                        f"LPV {ad.lpv_rate_pct}%, ATC {ad.atc_rate_pct}%, IC/ATC {ad.ic_to_atc_rate_pct}% | "
                        f"[CEO RMB]: Full CAC ¥{ad_cac_rmb} (Target <=¥{ceo_cac_max})"
                    ),
                    "3_root_cause": root,
                    "4_smallest_action": action,
                    "5_impact_and_review": impact,
                },
            }
        )

    return {
        "data_source": data_source_meta or {"mode": "default_momcozy_snapshot"},
        "l0_gate": l0_verdict,
        "account_summary": {
            "exec_aggregate_roas": exec_roas,
            "ceo_halo_mer": ceo_halo_mer,
            "ceo_roas_band": classify_ceo_roas_band(ceo_halo_mer),
            "ceo_full_cac_rmb": ceo_cac_rmb,
            "total_spend_usd": round(sum(a.spend_usd for a in perf_rows), 2),
            "total_revenue_usd": round(sum(a.revenue_usd for a in perf_rows), 2),
            "total_conversions": total_conv,
            "ads_evaluated": len(perf_rows),
        },
        "tickets": tickets,
    }
