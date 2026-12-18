"""Cross-domain incident folding, priority ordering and strategic-conflict arbitration."""
from __future__ import annotations

import datetime as dt
from typing import Any, Callable

from ad_growth.runtime_config import runtime_config
from ad_growth.brand_aff_service import brand_guard_summary, brand_guard_trigger_rows
from ad_growth.budget_constitution import derive_t6_channels_from_meta_ads, run_t6_dual_track_monitor
from ad_growth.causal_service import causal_summary, defense_summary
from ad_growth.decision_engine import generate_8gate_five_part_tickets
from ad_growth.omnichannel_service import amazon_ppc_summary, creator_summary, sku_health_summary
from ad_growth.v6_cockpit_bridge import build_v6_trigger_hub_signals, summarize_v6_three_axes

TIER_ORDER = {
    "TIER1_COMPLIANCE": 1,
    "TIER2_SAFETY_TRACKING_DEFENSE": 2,
    "TIER3_INVENTORY_MARGIN": 3,
    "TIER4_GROWTH_CAUSAL_OPT": 4,
}
SEVERITY_SCORE = {"P0": 100, "P1": 70, "P2": 40, "INFO": 10}
SCANNED_ENGINES = [
    "compliance_gate", "l0_reconciliation", "meta_8gate", "t6_monitor", "amazon_ppc",
    "creator_detox", "sku_health", "causal_incrementality", "audience_traffic_defense", "brand_guard",
]


def synthesize_cross_domain_trigger_hub(store) -> dict[str, Any]:
    """Read live subsystem state, fold duplicate symptoms and arbitrate strategy collisions."""
    signals: list[dict[str, Any]] = []
    engine_errors: list[dict[str, str]] = []

    def add(
        engine: str,
        tier: str,
        root_cause: str,
        title: str,
        severity: str = "P1",
        sku_code: str = "",
        channel: str = "",
        action: str = "",
        evidence: str = "",
        growth_intent: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        signals.append({
            "source_engine": engine,
            "tier": tier,
            "root_cause": root_cause,
            "title": title,
            "severity": severity,
            "sku_code": str(sku_code or "").upper(),
            "channel": str(channel or ""),
            "recommended_action": action,
            "evidence": evidence,
            "growth_intent": bool(growth_intent),
            "details": details or {},
        })

    def safe_collect(engine: str, collector: Callable[[], None]) -> None:
        try:
            collector()
        except Exception as exc:  # fail-soft at the hub boundary; errors are explicitly surfaced
            engine_errors.append({"engine": engine, "error": f"{type(exc).__name__}: {exc}"[:240]})

    def collect_compliance() -> None:
        if not hasattr(store, "list_compliance_audit_logs"):
            return
        for row in store.list_compliance_audit_logs(limit=100):
            verdict = str(row.get("verdict") or "").upper()
            blocked = "BLOCK" in verdict or "REJECT" in verdict or row.get("can_publish_auto") is False
            if not blocked:
                continue
            sku = row.get("sku_code") or "UNKNOWN"
            add(
                "compliance_gate", "TIER1_COMPLIANCE", f"RC_COMPLIANCE_VETO:{sku}",
                f"合规一票否决：{sku} {row.get('asset_type') or ''}", "P0", sku, row.get("market") or "",
                "冻结发布/放量，先完成法务与医学边界复核",
                f"verdict={verdict}; gates={row.get('blocking_gates_json') or row.get('blocked_gates_json') or ''}",
            )

    def collect_l0() -> None:
        report = store.load_l0_reconciliation() if hasattr(store, "load_l0_reconciliation") else None
        if not report:
            return
        disc = float(report.get("order_discrepancy_pct") or 0.0)
        warning = str(report.get("g2_status") or "").upper()
        if report.get("p0_halt_triggered") or "P0" in warning or disc >= 30.0:
            add(
                "l0_reconciliation", "TIER2_SAFETY_TRACKING_DEFENSE", "RC_L0_TRACKING_CORRUPTION",
                "L0 三方订单差异触发 P0-HALT", "P0", "ALL", "meta_capi",
                "冻结所有预算削减/关停动作，先修复 Pixel/CAPI 去重与订单归因",
                f"order_discrepancy={disc}%; g2_status={warning}",
            )
        elif disc >= 20.0:
            add(
                "l0_reconciliation", "TIER2_SAFETY_TRACKING_DEFENSE", "RC_L0_TRACKING_CORRUPTION",
                "L0 三方订单差异进入观察带", "P1", "ALL", "meta_capi",
                "核对 Events Manager 去重率，禁止只凭平台 ROAS 做放量",
                f"order_discrepancy={disc}%; g2_status={warning}",
            )

    def collect_meta_tickets() -> None:
        ads, audit = store.load_meta_performance_ads() if hasattr(store, "load_meta_performance_ads") else (None, None)
        payload = generate_8gate_five_part_tickets(ads, data_source_meta=audit)
        if payload.get("l0_gate", {}).get("p0_halt"):
            add(
                "meta_8gate", "TIER2_SAFETY_TRACKING_DEFENSE", "RC_L0_TRACKING_CORRUPTION",
                "Meta L0 熔断：全账户写入冻结", "P0", "ALL", "meta_capi",
                "冻结所有广告账户写入，先修复追踪链路",
                "; ".join(payload.get("l0_gate", {}).get("triggers") or []),
            )
            return
        for ticket in payload.get("tickets", []):
            priority = str(ticket.get("priority") or "")
            sku = ticket.get("sku_code") or ""
            channel = ticket.get("channel") or ""
            contract = ticket.get("five_part_contract") or {}
            if priority == "P1_GRADUATE_WINNER":
                add(
                    "meta_8gate", "TIER4_GROWTH_CAUSAL_OPT", f"RC_META_SCALING_WINNER:{sku}:{ticket.get('ad_id')}",
                    f"Meta 测试赢家申请毕业放量：{ticket.get('headline') or ticket.get('ad_id')}", "P1", sku, channel,
                    contract.get("4_smallest_action", "人工复核后毕业"), contract.get("2_evidence", ""),
                    growth_intent=True,
                )
            elif priority.startswith("P0"):
                add(
                    "meta_8gate", "TIER2_SAFETY_TRACKING_DEFENSE", f"RC_META_P0_SAFETY:{sku}:{priority}",
                    f"Meta {priority}：{ticket.get('headline') or ticket.get('ad_id')}", "P0", sku, channel,
                    contract.get("4_smallest_action", "人工止血"), contract.get("2_evidence", ""),
                )
            elif priority == "P1_OGSM_MARGIN_GATE":
                add(
                    "meta_8gate", "TIER4_GROWTH_CAUSAL_OPT", f"RC_META_CHANNEL_ROAS_TARGET:{sku}:{ticket.get('ad_id')}",
                    f"Meta/TikTok 渠道 ROI 目标未达：{sku}", "P1", sku, channel,
                    contract.get("4_smallest_action", "人工复核渠道目标与钩子"), contract.get("2_evidence", ""),
                )

    def collect_t6() -> None:
        channels, meta = store.load_t6_channels() if hasattr(store, "load_t6_channels") else (None, None)
        mode = "uploaded_t6_csv" if channels else "demo_baseline"
        if not channels:
            ads, _audit = store.load_meta_performance_ads() if hasattr(store, "load_meta_performance_ads") else (None, None)
            channels = derive_t6_channels_from_meta_ads(ads) if ads else None
            mode = "derived_from_meta_csv" if channels else "demo_baseline"
        payload = run_t6_dual_track_monitor(channels=channels, data_source_mode=mode, source_label=(meta or {}).get("source_filename", ""))
        sku_codes = set(runtime_config.get_skus().keys())
        for track in payload.get("tracks", []):
            channel_id = str(track.get("channel_id") or "")
            sku = next((x for x in sku_codes if x in channel_id.upper()), "")
            anomalies = track.get("anomalies") or []
            act_code = str(track.get("act_code") or "")
            if anomalies or track.get("severity") in {"P0", "P1"}:
                add(
                    "t6_monitor", "TIER2_SAFETY_TRACKING_DEFENSE", f"RC_T6_PACE_ANOMALY:{channel_id}",
                    f"T6 双轨异常：{channel_id}", str(track.get("severity") or "P1"), sku, channel_id,
                    str(track.get("act_text") or "人工排查"), "; ".join(anomalies) or act_code,
                )
            if act_code == "ACT_BID_UP_5_TO_12_PCT":
                add(
                    "t6_monitor", "TIER4_GROWTH_CAUSAL_OPT", f"RC_T6_EFFICIENT_UNDERSPEED:{channel_id}",
                    f"T6 优效欠速申请小步放量：{channel_id}", "P1", sku, channel_id,
                    str(track.get("act_text") or "单次 +5%~+12% 人工放量"), f"roi={track.get('rolling_7d_roi')} target={track.get('target_roi')}",
                    growth_intent=True,
                )

    def collect_amazon() -> None:
        payload = amazon_ppc_summary(store)
        sku = payload.get("sku_code") or ""
        for term in payload.get("terms", []):
            search_term = str(term.get("search_term") or "")[:48]
            if term.get("uncovered_gold_term") or (term.get("layer") == "HARVEST_EXACT" and float(term.get("recommended_bid_adjustment_pct") or 0) > 0):
                add(
                    "amazon_ppc", "TIER4_GROWTH_CAUSAL_OPT", f"RC_AMAZON_HARVEST_TERM:{sku}:{search_term}",
                    f"Amazon 未覆盖金词/收割词申请扩张：{search_term}", "P1", sku, "amazon_ppc",
                    str(term.get("recommended_action") or "人工复核后低幅加价"), f"bid_adjustment={term.get('recommended_bid_adjustment_pct')}%; layer={term.get('layer')}",
                    growth_intent=True,
                )
            if term.get("layer") == "NEGATIVE_EXACT_BAYES" or term.get("a10_synergy_action"):
                add(
                    "amazon_ppc", "TIER4_GROWTH_CAUSAL_OPT", f"RC_AMAZON_WASTE_OR_CANNIBAL:{sku}:{search_term}",
                    f"Amazon 浪费/自蚕食降权：{search_term}", "P2", sku, "amazon_ppc",
                    str(term.get("recommended_action") or "人工复核后否词/降价"), f"layer={term.get('layer')}; a10={term.get('a10_synergy_action')}",
                )

    def collect_creators() -> None:
        payload = creator_summary(store)
        for row in payload.get("creators", []):
            sku = row.get("sku_code") or ""
            handle = row.get("creator_handle") or row.get("creator_id") or "unknown"
            if row.get("tier") == "WHITELIST_SPARK_SCALE":
                add(
                    "creator_detox", "TIER4_GROWTH_CAUSAL_OPT", f"RC_CREATOR_WHITELIST_SCALE:{sku}:{handle}",
                    f"达人白名单申请 Spark 放量：{handle}", "P1", sku, "tiktok_creator",
                    str(row.get("tier_action") or "小额 Spark 加码"), f"net_cvr={row.get('net_cvr_pct')}%; net_contribution={row.get('net_contribution')}",
                    growth_intent=True,
                )
            elif row.get("tier") == "DETOX_ELIMINATE" or row.get("coupon_leak_suspected"):
                add(
                    "creator_detox", "TIER2_SAFETY_TRACKING_DEFENSE", f"RC_CREATOR_ATTRIBUTION_LEAK:{sku}:{handle}",
                    f"达人归因/券站漏单 detox：{handle}", "P0" if row.get("coupon_leak_suspected") else "P1", sku, "tiktok_creator",
                    str(row.get("tier_action") or "停止寄样投流"), "; ".join(row.get("tier_reasons") or []),
                )

    def collect_sku_health() -> None:
        payload = sku_health_summary(store)
        for row in payload.get("skus", []):
            sku = row.get("sku_code") or ""
            if row.get("inventory_alert"):
                add(
                    "sku_health", "TIER3_INVENTORY_MARGIN", f"RC_SUPPLY_STOCKOUT_GUARD:{sku}",
                    f"SKU 库存护城河低位：{sku}", "P0" if float(row.get("inventory_rate_pct") or 100) < 70 else "P1", sku, "inventory",
                    "冻结补量/清仓放量，先由供应链确认补货节奏", f"inventory_rate={row.get('inventory_rate_pct')}%; dos={row.get('inventory_dos')}",
                )
            if row.get("margin_strategy") == "FORBID_PRICE_CUT_USE_GWP":
                add(
                    "sku_health", "TIER3_INVENTORY_MARGIN", f"RC_MARGIN_REDLINE:{sku}",
                    f"SKU 毛利红线禁止降价：{sku}", "P1", sku, "economics",
                    "禁止降价促销与低毛利放量，优先 GWP/组合装", f"net_margin={row.get('net_margin_pct')}%; tiktok_margin={row.get('tiktok_net_margin_pct')}%",
                )
        cfg = runtime_config.get_params()
        min_stock = float(cfg.get("inventory_min_stockout_pct", 92.0))
        for sku, profile in runtime_config.get_skus().items():
            inv = float(profile.get("inventory_rate_pct") or 100.0)
            if inv < min_stock:
                add(
                    "sku_health", "TIER3_INVENTORY_MARGIN", f"RC_SUPPLY_STOCKOUT_GUARD:{sku}",
                    f"运行时库存率低于补库存红线：{sku}", "P1", sku, "runtime_config",
                    "冻结任何新扩量动作，先完成补库存", f"inventory_rate={inv}% < min={min_stock}%",
                )

    def collect_causal() -> None:
        payload = causal_summary(store)
        geo = payload.get("geo_did") or {}
        channels = sorted({x.get("channel") for x in geo.get("pair_details", []) if x.get("channel") and not x.get("exclusion_reason")}) or ["unknown"]
        verdict = str(geo.get("scale_verdict") or "HOLD_INSUFFICIENT_EVIDENCE")
        for channel in channels:
            if verdict == "APPROVED_CONTROLLED_SCALE":
                add(
                    "causal_incrementality", "TIER4_GROWTH_CAUSAL_OPT", f"RC_CAUSAL_APPROVED_SCALE:{channel}",
                    f"geo-DiD 真增量通过，可申请受控放量：{channel}", "P1", "", channel,
                    "仅在 20% 单次护栏内人工放量，并保持 12% 机动金隔离", f"iROAS={geo.get('iroas')} confidence={geo.get('confidence_pct')}",
                    growth_intent=True,
                )
            else:
                add(
                    "causal_incrementality", "TIER4_GROWTH_CAUSAL_OPT", f"RC_CAUSAL_ATTRIBUTION_BUBBLE:{channel}",
                    f"平台归因泡沫/因果证据不足，冻结放量：{channel}", "P0" if geo.get("brand_crowding_out") or geo.get("organic_cannibalization") else "P1", "", channel,
                    "冻结追加预算；先排除品牌词/自然流蚕食并补足有效 geo pair", f"platform_roas={geo.get('weighted_platform_roas')} iROAS={geo.get('iroas')} verdict={verdict}",
                    details={"scale_verdict": verdict, "confidence_pct": geo.get("confidence_pct")},
                )

    def collect_defense() -> None:
        payload = defense_summary(store)
        for pack in (payload.get("audience") or {}).get("packs", []):
            status = pack.get("freshness_status")
            if status == "P0_GLOBAL_EXCLUSION_BLOCK":
                add(
                    "audience_traffic_defense", "TIER2_SAFETY_TRACKING_DEFENSE", f"RC_T4_EXCLUSION_STALE:{pack.get('pack_id')}",
                    f"T4 排除包过期全局阻断：{pack.get('pack_name')}", "P0", "", "cdp_audience",
                    str(pack.get("action_required") or "立即刷新排除包"), f"days_since_update={pack.get('days_since_update')}",
                )
            elif status == "P1_POSITIVE_PACK_FROZEN":
                add(
                    "audience_traffic_defense", "TIER4_GROWTH_CAUSAL_OPT", f"RC_T4_POSITIVE_PACK_FROZEN:{pack.get('pack_id')}",
                    f"T4 正向人群包冻结：{pack.get('pack_name')}", "P1", "", "cdp_audience",
                    str(pack.get("action_required") or "冻结扩量"), f"days_since_update={pack.get('days_since_update')}",
                )
        for row in (payload.get("fraud") or {}).get("campaigns", []):
            if row.get("hit_count", 0) >= 2:
                add(
                    "audience_traffic_defense", "TIER2_SAFETY_TRACKING_DEFENSE", f"RC_CLICK_FRAUD:{row.get('campaign_id')}",
                    f"点击欺诈三特征疑似：{row.get('campaign_id')}", "P0", row.get("sku_code") or "", row.get("channel") or "",
                    str(row.get("recommended_action") or "导出证据申诉"), "+".join(row.get("signals") or []),
                )
            if row.get("listing_hijack_alert"):
                add(
                    "audience_traffic_defense", "TIER1_COMPLIANCE", f"RC_LISTING_HIJACK:{row.get('sku_code')}",
                    f"未授权跟卖侵入：{row.get('sku_code')}", "P0", row.get("sku_code") or "", row.get("channel") or "",
                    str(row.get("hijack_action") or "品牌法务处置"), f"unauthorized_3p_sellers={row.get('unauthorized_3p_sellers')}",
                )

    def collect_brand_guard() -> None:
        for item in brand_guard_trigger_rows(brand_guard_summary(store)):
            add(**item)
        for v6_item in build_v6_trigger_hub_signals(store):
            add(**v6_item)

    for engine, collector in [
        ("compliance_gate", collect_compliance), ("l0_reconciliation", collect_l0), ("meta_8gate", collect_meta_tickets),
        ("t6_monitor", collect_t6), ("amazon_ppc", collect_amazon), ("creator_detox", collect_creators),
        ("sku_health", collect_sku_health), ("causal_incrementality", collect_causal), ("audience_traffic_defense", collect_defense), ("brand_guard", collect_brand_guard),
    ]:
        safe_collect(engine, collector)

    groups: dict[str, dict[str, Any]] = {}
    for signal in signals:
        key = signal["root_cause"]
        group = groups.setdefault(key, {**signal, "folded_symptom_count": 0, "source_engines": [], "evidence_items": [], "actions": []})
        group["folded_symptom_count"] += 1
        if SEVERITY_SCORE.get(signal["severity"], 0) > SEVERITY_SCORE.get(group["severity"], 0):
            group.update({k: v for k, v in signal.items() if k not in {"folded_symptom_count", "source_engines", "evidence_items", "actions"}})
        for item, target in [(signal["source_engine"], group["source_engines"]), (signal["evidence"], group["evidence_items"]), (signal["recommended_action"], group["actions"])]:
            if item and item not in target:
                target.append(item)
        group["growth_intent"] = bool(group.get("growth_intent") or signal.get("growth_intent"))
        group["priority_score"] = SEVERITY_SCORE.get(group.get("severity", "INFO"), 10) + max(0, 10 - TIER_ORDER.get(group["tier"], 4))

    incidents = list(groups.values())
    incidents.sort(key=lambda x: (TIER_ORDER.get(x["tier"], 99), -SEVERITY_SCORE.get(x["severity"], 0), x["root_cause"]))
    for row in incidents:
        row["evidence_items"] = row["evidence_items"][:6]
        row["actions"] = row["actions"][:4]
        row.pop("evidence", None)
        row.pop("recommended_action", None)
        row.pop("source_engine", None)

    inventory_constraints = {x["sku_code"]: x for x in incidents if x["root_cause"].startswith("RC_SUPPLY_STOCKOUT_GUARD") and x.get("sku_code")}
    margin_constraints = {x["sku_code"]: x for x in incidents if x["root_cause"].startswith("RC_MARGIN_REDLINE") and x.get("sku_code")}
    growth_claims = [x for x in incidents if x.get("growth_intent")]
    conflicts: list[dict[str, Any]] = []
    seen_conflicts: set[tuple[str, str, str]] = set()

    def add_conflict(conflict_type: str, sku: str, channel: str, parties: dict[str, str], winning_rule: str, decision: str, evidence: dict[str, Any]) -> None:
        key = (conflict_type, sku or "", channel or "")
        if key in seen_conflicts:
            return
        seen_conflicts.add(key)
        side_a = parties.get("growth_claim") or "未标注增长主张"
        side_b = next((v for k, v in parties.items() if k != "growth_claim" and v), "未标注约束证据")
        conflicts.append({
            "conflict_id": f"CONF-{len(conflicts) + 1:03d}",
            "conflict_type": conflict_type,
            "sku_code": sku or "",
            "channel": channel or "",
            "sku_or_channel": sku or channel or "GLOBAL",
            "side_a_growth_claim": side_a,
            "side_b_constraint_claim": side_b,
            "parties": parties,
            "winning_rule": winning_rule,
            "arbitration_decision": decision,
            "evidence": evidence,
        })

    for claim in growth_claims:
        sku = claim.get("sku_code") or ""
        channel = claim.get("channel") or ""
        if sku in inventory_constraints:
            add_conflict(
                "SCALE_VS_LOW_INVENTORY", sku, channel,
                {"growth_claim": claim["title"], "inventory_constraint": inventory_constraints[sku]["title"]},
                "TIER3_INVENTORY_GT_TIER4_GROWTH",
                "库存护城河优先：冻结放量/加码，先补库存；任何扩量需供应链人工放行。",
                {"inventory": inventory_constraints[sku]["evidence_items"][:2], "growth": claim["evidence_items"][:2]},
            )
        if sku in margin_constraints:
            add_conflict(
                "RESTOCK_SCALE_VS_CLEARANCE_LOW_MARGIN", sku, channel,
                {"growth_claim": claim["title"], "margin_constraint": margin_constraints[sku]["title"]},
                "TIER3_MARGIN_REDLINE_GT_TIER4_GROWTH",
                "毛利红线优先：禁止降价清仓式放量，改用 GWP/组合装并复核贡献利润。",
                {"margin": margin_constraints[sku]["evidence_items"][:2], "growth": claim["evidence_items"][:2]},
            )

    causal = causal_summary(store)
    geo = causal.get("geo_did") or {}
    platform_roas = float(geo.get("weighted_platform_roas") or 0.0)
    causal_blocked = (
        float(geo.get("iroas") or 0.0) < 1.5
        or bool(geo.get("brand_crowding_out"))
        or bool(geo.get("organic_cannibalization"))
        or str(geo.get("scale_verdict")) != "APPROVED_CONTROLLED_SCALE"
    )
    if platform_roas >= 4.0 and causal_blocked:
        channel = next((x.get("channel") for x in geo.get("pair_details", []) if x.get("channel") and not x.get("exclusion_reason")), "")
        add_conflict(
            "PLATFORM_ROAS_VS_CAUSAL_IROAS", "", channel,
            {
                "growth_claim": f"平台自报加权 ROAS {platform_roas}x 支持扩张",
                "causal_evidence": f"geo-DiD iROAS {geo.get('iroas')}x / verdict {geo.get('scale_verdict')}",
            },
            "CAUSAL_INCREMENTALITY_VETOES_PLATFORM_ATTRIBUTION",
            "因果增量证据优先：冻结追加预算，先排除品牌词/自然流蚕食并补足有效 geo pair，禁止按平台自报 ROAS 放量。",
            {
                "platform_roas": platform_roas,
                "iroas": geo.get("iroas"),
                "attribution_inflation_pct": geo.get("attribution_inflation_pct"),
                "brand_crowding_out": geo.get("brand_crowding_out"),
                "organic_cannibalization": geo.get("organic_cannibalization"),
            },
        )
    if geo.get("honest_low_sample") and growth_claims:
        add_conflict(
            "CAUSAL_CONFIDENCE_VS_SCALING", "", "geo_did",
            {"growth_claim": "存在放量申请", "causal_evidence": "有效 geo pair < 3，置信度未测"},
            "INSUFFICIENT_CAUSAL_EVIDENCE_BLOCKS_SCALE",
            "有效配对不足时禁止放量；输出 INSUFFICIENT_GEO_PAIRS，不伪造置信度。",
            {"valid_pair_count": geo.get("valid_pair_count"), "confidence_pct": geo.get("confidence_pct")},
        )

    conflicts.sort(key=lambda x: (x["conflict_type"], x["sku_code"], x["channel"]))
    return {
        "status": "ok",
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "scanned_engines": SCANNED_ENGINES,
        "engine_count": len(SCANNED_ENGINES),
        "engine_errors": engine_errors,
        "raw_signal_count": len(signals),
        "deduplicated_count": len(incidents),
        "folded_symptom_count": sum(int(x["folded_symptom_count"]) for x in incidents),
        "tier_counts": {tier: sum(1 for x in incidents if x["tier"] == tier) for tier in TIER_ORDER},
        "priority_order": [
            "TIER1_COMPLIANCE(医疗/合规/隐私/跟卖一票否决)",
            "TIER2_SAFETY_TRACKING_DEFENSE(L0/T6/点击欺诈/T4过期)",
            "TIER3_INVENTORY_MARGIN(库存与毛利生命线)",
            "TIER4_GROWTH_CAUSAL_OPT(增长与因果优化)",
        ],
        "incidents": incidents,
        "strategic_conflict_count": len(conflicts),
        "conflicts": conflicts,
        "v6_cockpit": summarize_v6_three_axes(store),
        "auto_write_allowed": False,
        "decision_support_only": True,
    }
