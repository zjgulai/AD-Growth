"""
Momcozy AD-Growth v4.6 Data Hub MCP Server (Claude Desktop / Cursor Ready)
Exposes 48 tools uniting Right-Brain Competitor Intelligence, Left-Brain Meta CSV G0-G8 Diagnostics,
Live Runtime Parameter Governance, Entry-C Radar, and the v4.6 Credential/Data Hub.
"""
from dataclasses import asdict
import json
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from ad_growth.action_log import evaluate_pending_action_logs, record_ticket_execution
from ad_growth.causal_mcp_tools import register_causal_mcp_tools
from ad_growth.live_radar_mcp_tools import register_live_radar_mcp_tools
from ad_growth.data_hub_mcp_tools import register_data_hub_mcp_tools
from ad_growth.budget_constitution import calibrate_tcpl_three_step, compute_budget_constitution, run_t6_dual_track_monitor
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.config import settings
from ad_growth.decision_engine import (
    TrackingHealthL0,
    generate_8gate_five_part_tickets,
    schedule_80_20_testing_slots,
)
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.ingestors import fetch_apify_brand_ads, load_seed_csv, parse_csv_content
from ad_growth.kb_bridge import check_ad_agent_bridge_status as bridge_status_lookup, propose_knowledge_card_to_staging
from ad_growth.meta_csv_parser import MAX_META_CSV_BYTES, parse_meta_ads_manager_csv
from ad_growth.meta_preflight import audit_meta_object_names, build_and_validate_meta_preflight, compile_tcpl_meta_automated_rules
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.order_reconciler import MAX_ORDER_CSV_BYTES, build_live_l0_health, parse_third_party_orders_csv, reconcile_meta_vs_real_orders
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.report_exporter import export_weekly_snapshot_to_file
from ad_growth.runtime_config import PARAMETER_SCHEMA, runtime_config
from ad_growth.storage import AdGrowthStore

mcp = FastMCP("Momcozy-AD-Growth-v4.6")
store = AdGrowthStore()
classifier = HighThroughputAdClassifier()
enricher = MultimodalEnricher()
notifier = GrowthAlertNotifier(store)

_EDITABLE_SKU_FIELDS = {
    "aov_usd",
    "base_gross_margin_pct",
    "tiktok_net_margin_pct",
    "inventory_rate_pct",
    "expected_180d_ltv_rmb",
    "amazon_halo_multiplier",
    "insurance_eligible",
}


def _coerce_json_input(raw: Any, expected_type: type) -> Any:
    """Accepts native dict/list OR JSON-encoded string from diverse MCP clients (Cursor/Claude)."""
    if raw is None:
        return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        parsed = json.loads(text)
    else:
        parsed = raw
    if not isinstance(parsed, expected_type):
        raise ValueError(f"Expected {expected_type.__name__}, got {type(parsed).__name__}")
    return parsed


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def _sentinel_gate_impact() -> list[dict[str, Any]]:
    out = []
    for code, channel in [("M5", "tiktok_shop"), ("S12_PRO", "amazon_halo"), ("M9", "shopify_dtc")]:
        gate = evaluate_sku_economics_gate(code, channel)
        out.append(
            {
                "sku_code": code,
                "channel": channel,
                "gate_passed": gate["gate_passed"],
                "margin_locked": gate["margin_locked"],
                "inventory_locked": gate["inventory_locked"],
                "tcpl_anchor_usd": gate["caliber_exec_usd"]["tcpl_anchor_usd"],
                "prescribed_pivot": gate["prescribed_pivot"],
            }
        )
    return out


# ==================== v4.0 PHASE 1 TOOLS ====================

@mcp.tool()
def compute_monthly_budget_constitution(
    market: str = "NA",
    cash_cap: float = 120000.0,
    prev_month_spend: float = 95000.0,
    mom_growth_multiplier: float = 1.25,
    target_gmv: float = 480000.0,
    target_roi: float = 4.2,
    inventory_coverage_ratio: float = 1.25,
) -> str:
    """
    [v4.0 Budget Constitution T1-T2] Compute NA/EU monthly budget ceiling = min(cash_cap, MoM_cap, GMV/ROI),
    identify binding constraint, lock 12% Mobility Reserve Pool (48% scale / 32% clearance / 20% risk repair),
    and output Largest-Remainder platform budgets & Warmup(25%)/Peak(55%)/Encore(20%) stage ROAS targets.
    """
    res = compute_budget_constitution(
        market=market, cash_cap=cash_cap, prev_month_spend=prev_month_spend,
        mom_growth_multiplier=mom_growth_multiplier, target_gmv=target_gmv,
        target_roi=target_roi, inventory_coverage_ratio=inventory_coverage_ratio,
    )
    return _json(res)


@mcp.tool()
def calibrate_tcpl_three_step_tool(
    sku_code: str = "M5",
    market: str = "NA",
    refund_rate_pct: float = 6.5,
    under_attribution_rate_pct: float = 20.0,
    click_to_site_loss_pct: float | None = None,
    target_net_margin_pct: float = 15.0,
    ltv_repeat_multiplier: float = 1.25,
) -> str:
    """
    [v4.0 Financial TCPL Calibration] Execute strict NA/EU 3-step calibration (EU VAT-OSS -> Refund ->
    Platform Under-Attribution Band 1/(1-u)-1 -> LTV Credit). u = Meta reporting gap only;
    click->site loss is a separate layer surfaced via click_to_site_loss_pct (never enters the math).
    """
    res = calibrate_tcpl_three_step(
        sku_code=sku_code, market=market, refund_rate_pct=refund_rate_pct,
        under_attribution_rate_pct=under_attribution_rate_pct,
        click_to_site_loss_pct=click_to_site_loss_pct,
        target_net_margin_pct=target_net_margin_pct, ltv_repeat_multiplier=ltv_repeat_multiplier,
    )
    return _json(res)


@mcp.tool()
def run_t6_dual_track_monitor_tool(market: str = "ALL") -> str:
    """
    [v4.0 T6 Dual-Track Monitor] Audit Spending Pace vs Phase Curve and Rolling 7d ROI across NA/EU channels,
    catching SURGE/STALL/FRONT_LOAD/NIGHT_SPIKE anomalies and emitting ACT instructions without touching 12% reserve.
    """
    return _json(run_t6_dual_track_monitor(market_filter=market))


@mcp.tool()
def compile_meta_preflight_and_rules(
    market: str = "NA",
    country_code: str = "US",
    pool: str = "TEST",
    ad_status: str | None = None,
    sku_code: str = "M9",
    material_id: str = "AD001",
    hook: str = "PainPoint-NightFeed",
    under_attribution_rate_pct: float = 20.0,
    threshold_profile: str = "s104_playbook",
    landing_page_url: str = "https://momcozy.com/products/mobile-flow-m9",
) -> str:
    """
    [v4.0 Meta Launch Pre-Flight & Automated Rules] Generate+validate S105 3-layer naming
    ([TEST]/[SCALE]/[RETARGET] pools on Campaign, [TESTING]/[WINNER]/[HOLD] status on Ad),
    lock Meta Dynamic UTM snapshot BEFORE publish, and compile 6 TCPL-calibrated Automated Rules
    with C25/C26 threshold_profile selection (s104_playbook auto-actions | s25_aligned notify-only).
    """
    preflight = build_and_validate_meta_preflight(
        market=market, country_code=country_code, pool=pool, ad_status=ad_status,
        sku_code=sku_code, material_id=material_id, hook=hook, landing_page_url=landing_page_url,
    )
    rules = compile_tcpl_meta_automated_rules(
        sku_code=sku_code, market=market, under_attribution_rate_pct=under_attribution_rate_pct,
        threshold_profile=threshold_profile,
    )
    return _json({"preflight": preflight, "automated_rules": rules})


@mcp.tool()
def audit_meta_object_names_tool(
    campaign_name: str,
    adset_name: str,
    ad_name: str,
    expected_tcpl_anchor: int | None = None,
    expected_pool: str | None = None,
) -> str:
    """
    [v4.0 Meta Naming Audit] Validate EXISTING Meta Campaign/AdSet/Ad names against the S105
    spec (field counts, enums, <=60 chars, pool/status tag separation, TCPL anchor freshness,
    HOLD exemption review deadline). Returns Go/No-Go for launch.
    """
    return _json(audit_meta_object_names(
        campaign_name=campaign_name, adset_name=adset_name, ad_name=ad_name,
        expected_tcpl_anchor=expected_tcpl_anchor, expected_pool=expected_pool,
    ))


# ==================== EXISTING 20 MCP TOOLS ====================

@mcp.tool()
def export_weekly_executive_snapshot(
    output_path: str = "",
    daily_budget_usd: float = 1500.0,
    focus_sku: str = "M5",
    focus_channel: str = "tiktok_shop",
    report_title: str = "Momcozy 母婴跨境广告增长与投放风控周报",
) -> str:
    """
    [Executive Report Exporter] Export a standalone print-ready A4 HTML executive snapshot containing
    the active scenario preset, L0 health, C1-C23 dual-caliber KPIs, 6-SKU risk matrix, TCPL slots,
    G0-G8 tickets, category pain distribution, brand benchmarks, whitespace opportunities, LP leaks,
    and active parameter/formula appendix. output_path must end with .html or .htm.
    """
    try:
        result = export_weekly_snapshot_to_file(
            store=store,
            output_path=output_path,
            daily_budget_usd=daily_budget_usd,
            focus_sku=focus_sku,
            focus_channel=focus_channel,
            report_title=report_title,
        )
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})
    return _json(result)


@mcp.tool()
def list_config_presets() -> str:
    """
    [Scenario Presets] List built-in maternal business scenario presets and user-saved custom presets,
    including active status, descriptions, highlights, includes_skus flag, and diffs vs factory defaults.
    """
    presets = runtime_config.list_presets()
    summary = [
        {
            "preset_id": item["preset_id"],
            "name": item["name"],
            "badge": item["badge"],
            "is_builtin": item["is_builtin"],
            "is_active": item["is_active"],
            "includes_skus": item["includes_skus"],
            "description": item["description"],
            "highlights": item["highlights"],
            "diff_vs_default": item["diff_vs_default"],
        }
        for item in presets
    ]
    return _json(
        {
            "active_preset_id": runtime_config.get_active_preset_id(),
            "total_presets": len(summary),
            "presets": summary,
        }
    )


@mcp.tool()
def apply_config_preset(preset_id: str, dry_run: bool = False) -> str:
    """
    [Scenario Presets] Apply daily_steady, peak_promo_scale, tiktok_profit_defense, or a custom preset.
    Built-in presets update scalar operating thresholds while preserving the live SKU inventory/AOV ledger.
    dry_run=True returns the exact before/after parameter diff without persisting.
    """
    try:
        result = runtime_config.apply_preset(preset_id=preset_id, dry_run=dry_run)
    except KeyError as exc:
        return _json(
            {
                "status": "not_found",
                "error": str(exc),
                "available_preset_ids": [item["preset_id"] for item in runtime_config.list_presets()],
            }
        )
    except ValueError as exc:
        return _json({"status": "validation_error", "error": str(exc)})

    if dry_run:
        return _json(result)
    return _json(
        {
            "status": result["status"],
            "preset_id": result["preset_id"],
            "preset_name": result["preset_name"],
            "changes_applied": result["changes_applied"],
            "skus_restored_from_preset": result["skus_restored_from_preset"],
            "immediate_gate_impact": _sentinel_gate_impact(),
        }
    )


@mcp.tool()
def save_custom_preset(
    name: str,
    description: str = "",
    include_skus: bool = True,
    params_patch: dict[str, Any] | str | None = None,
    skus_patch: list[dict[str, Any]] | str | None = None,
) -> str:
    """
    [Scenario Presets] Save the active runtime configuration as a reusable custom preset.
    Optionally apply params_patch / skus_patch first, then freeze the resulting state.
    include_skus controls whether the 6-SKU economics snapshot is stored inside the preset.
    """
    try:
        parsed_params = _coerce_json_input(params_patch, dict)
        parsed_skus = _coerce_json_input(skus_patch, list)
        saved = runtime_config.save_custom_preset(
            name=name,
            description=description,
            include_skus=include_skus,
            params_override=parsed_params,
            skus_override=parsed_skus,
        )
    except (ValueError, json.JSONDecodeError) as exc:
        return _json({"status": "error", "error": str(exc)})
    return _json(
        {
            "status": saved["status"],
            "preset_id": saved["preset_id"],
            "name": saved["name"],
            "includes_skus": saved["includes_skus"],
            "created_at": saved["created_at"],
            "immediate_gate_impact": _sentinel_gate_impact(),
        }
    )


@mcp.tool()
def delete_custom_preset(preset_id: str) -> str:
    """
    [Scenario Presets] Delete a user-created custom preset. Built-in presets are protected.
    """
    try:
        result = runtime_config.delete_custom_preset(preset_id)
        return _json({"status": result["status"], "preset_id": result["preset_id"]})
    except (ValueError, KeyError) as exc:
        return _json({"status": "error", "error": str(exc)})


@mcp.tool()
def get_runtime_config(query: str = "", group: str = "all", sku_code: str = "") -> str:
    """
    [Config & Caliber Center] Query active runtime parameters, exact business calibers,
    mathematical formulas, AD-Agent rule provenance, and Momcozy 6-SKU economics profiles.
    - query: keyword search across key/label/caliber/formula (e.g. 'TCPL', '毛利', 'ROAS', 'EQ', '频次').
    - group: all | ceo_caliber | channel_ogsm | tcpl_80_20 | g0_g8_gates | right_brain_intel | sku_matrix.
    - sku_code: optional SKU filter such as M9, M5, S12_PRO, AIR_1, V2, JELLY_BRA.
    """
    full = runtime_config.get_full_payload()
    q = query.strip().lower()
    grp = group.strip().lower() or "all"
    sku_filter = sku_code.strip().upper()

    matched_params = []
    if grp != "sku_matrix":
        for item in full["schema"]:
            if grp != "all" and item["group"] != grp:
                continue
            if q:
                haystack = (
                    f"{item['key']} {item['label']} {item['caliber']} "
                    f"{item['formula']} {item['source']} {item['group_title']}"
                ).lower()
                if q not in haystack:
                    continue
            matched_params.append(
                {
                    "key": item["key"],
                    "group": item["group"],
                    "label": item["label"],
                    "active_value": item["value"],
                    "factory_default": item["default"],
                    "is_modified": item["is_modified"],
                    "unit": item["unit"],
                    "valid_range": [item["min"], item["max"]],
                    "caliber": item["caliber"],
                    "formula": item["formula"],
                    "source": item["source"],
                }
            )

    matched_skus = []
    if grp in ("all", "sku_matrix") or sku_filter:
        for sku in full["skus"]:
            if sku_filter and sku["sku_code"].upper() != sku_filter:
                continue
            if q and not sku_filter and grp == "all":
                sku_hay = f"{sku['sku_code']} {sku['display_name']} {sku['tactical_role']} {sku['maternal_lifecycle']}".lower()
                generic_sku_query = any(k in q for k in ("sku", "库存", "毛利", "ltv", "客单", "aov", "医保"))
                if q not in sku_hay and not generic_sku_query:
                    continue
            matched_skus.append(sku)

    return _json(
        {
            "filter_applied": {"query": query, "group": grp, "sku_code": sku_filter},
            "active_preset_id": full.get("active_preset_id"),
            "active_preset_name": full.get("active_preset_name"),
            "total_params_matched": len(matched_params),
            "total_skus_matched": len(matched_skus),
            "modified_param_keys": [p["key"] for p in full["schema"] if p["is_modified"]],
            "parameters": matched_params,
            "skus": matched_skus,
        }
    )


@mcp.tool()
def update_runtime_config(
    params_patch: dict[str, Any] | str | None = None,
    skus_patch: list[dict[str, Any]] | str | None = None,
    reset_to_defaults: bool = False,
    dry_run: bool = False,
) -> str:
    """
    [Config & Caliber Center] Live-update runtime thresholds and Momcozy SKU profiles.
    Persists valid patches to DuckDB and hot-syncs with the Web War-Room process.
    - params_patch: dict or JSON string, e.g. {"shopify_target_roas": 3.5}.
    - skus_patch: list or JSON string, e.g. [{"sku_code":"S12_PRO","inventory_rate_pct":93.5}].
    - reset_to_defaults: restore all scalar parameters and SKU profiles.
    - dry_run: preview strict validation and before/after diff without persisting.
    """
    runtime_config.reload()
    before_params = runtime_config.get_params()
    before_skus = runtime_config.get_skus()
    schema_by_key = {item["key"]: item for item in PARAMETER_SCHEMA}

    if reset_to_defaults:
        if dry_run:
            return _json(
                {
                    "status": "dry_run_preview",
                    "action": "reset_all_to_factory_defaults",
                    "currently_modified_keys": [
                        k for k, v in before_params.items() if k in schema_by_key and v != schema_by_key[k]["default"]
                    ],
                    "persisted": False,
                }
            )
        after_payload = runtime_config.reset_defaults()
        return _json(
            {
                "status": "reset_to_factory_defaults",
                "params": after_payload["params"],
                "skus_count": len(after_payload["skus"]),
            }
        )

    try:
        parsed_params = _coerce_json_input(params_patch, dict) or {}
        parsed_skus = _coerce_json_input(skus_patch, list) or []
    except (ValueError, json.JSONDecodeError) as exc:
        return _json({"status": "error", "error": f"Invalid patch payload: {exc}"})

    if not parsed_params and not parsed_skus:
        return _json(
            {
                "status": "no_op",
                "message": "Provide params_patch, skus_patch, or set reset_to_defaults=True.",
            }
        )

    unknown_keys = sorted(k for k in parsed_params if k not in schema_by_key)
    unknown_skus = sorted(
        {
            str(s.get("sku_code", "")).upper() or "<empty>"
            for s in parsed_skus
            if str(s.get("sku_code", "")).upper() not in before_skus
        }
    )
    if unknown_keys or unknown_skus:
        return _json(
            {
                "status": "validation_error",
                "unknown_param_keys": unknown_keys,
                "unknown_sku_codes": unknown_skus,
                "hint": "Call get_runtime_config() first to inspect exact parameter keys and SKU codes.",
            }
        )

    try:
        validated_params = runtime_config._validated_scalar_patch(parsed_params)
        validated_skus_by_code = runtime_config._validated_sku_patch(parsed_skus)
    except ValueError as exc:
        return _json({"status": "validation_error", "error": str(exc)})

    changes: list[dict[str, Any]] = []
    for key, value in validated_params.items():
        meta = schema_by_key[key]
        changes.append(
            {
                "scope": "parameter",
                "key": key,
                "label": meta["label"],
                "before": before_params[key],
                "after": value,
                "unit": meta["unit"],
            }
        )

    for row in parsed_skus:
        code = str(row["sku_code"]).upper()
        patch = validated_skus_by_code.get(code, {})
        for field in sorted(patch):
            if field not in _EDITABLE_SKU_FIELDS:
                continue
            changes.append(
                {
                    "scope": f"sku:{code}",
                    "key": field,
                    "before": before_skus[code][field],
                    "after": patch[field],
                }
            )

    if dry_run:
        return _json(
            {
                "status": "dry_run_preview",
                "persisted": False,
                "strict_validation": "passed",
                "planned_changes": changes,
                "warnings": [],
            }
        )

    try:
        runtime_config.update(params_patch=validated_params, skus_patch=parsed_skus)
    except ValueError as exc:
        return _json({"status": "validation_error", "error": str(exc)})

    check_targets: list[tuple[str, str]] = [("M5", "tiktok_shop"), ("S12_PRO", "amazon_halo"), ("M9", "shopify_dtc")]
    for row in parsed_skus:
        code = str(row["sku_code"]).upper()
        if all(target[0] != code for target in check_targets):
            check_targets.append((code, "shopify_dtc"))

    gate_impact = []
    for code, channel in check_targets:
        gate = evaluate_sku_economics_gate(code, channel)
        gate_impact.append(
            {
                "sku_code": code,
                "channel": channel,
                "gate_passed": gate["gate_passed"],
                "margin_locked": gate["margin_locked"],
                "inventory_locked": gate["inventory_locked"],
                "tcpl_anchor_usd": gate["caliber_exec_usd"]["tcpl_anchor_usd"],
                "prescribed_pivot": gate["prescribed_pivot"],
            }
        )

    return _json(
        {
            "status": "updated_and_persisted",
            "persisted_to_duckdb": True,
            "changes_applied": changes,
            "warnings": [],
            "immediate_gate_impact": gate_impact,
        }
    )


@mcp.tool()
def import_meta_ads_manager_csv(csv_path: str, daily_budget_usd: float = 1500.0) -> str:
    """
    [AD-Agent Left-Brain] Import a real Meta Ads Manager CSV export, persist it into DuckDB,
    and output full G0-G8 8-Gate Five-Part Action Tickets.
    """
    target = Path(csv_path).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError("Only .csv Meta Ads Manager exports may be imported")
    if not target.is_file():
        raise ValueError(f"CSV file not found: {target}")
    if target.stat().st_size > MAX_META_CSV_BYTES:
        raise ValueError("Meta CSV exceeds the 10MB safety limit; split the export by date range")
    perf_rows, report = parse_meta_ads_manager_csv(
        raw_bytes_or_text=target.read_bytes(),
        filename=target.name,
        existing_message_match_map=store.lookup_message_match_map(),
        historical_peak_ctr_map=store.lookup_historical_peak_ctr_map(),
    )
    report_dict = {"mode": "uploaded_meta_csv", **asdict(report)}
    store.save_meta_performance_ads(perf_rows, report_dict)
    health, live_rec = build_live_l0_health(store)
    if live_rec is not None:
        store.save_l0_reconciliation(live_rec)
    diag = generate_8gate_five_part_tickets(
        ads=perf_rows,
        l0_health=health,
        daily_budget_usd=daily_budget_usd,
        data_source_meta=report_dict,
    )
    diag["l0_reconciliation"] = live_rec
    return _json({"import_report": report_dict, "l0_reconciliation": live_rec, "diagnosis": diag})


@mcp.tool()
async def ingest_and_analyze_ads(source: str = "seed_csv", csv_path_or_brands: str = "") -> str:
    """Run multimodal enrichment + 16-dimension maternal competitor ad breakdown."""
    if source == "csv_file" and csv_path_or_brands:
        records = parse_csv_content(Path(csv_path_or_brands).read_text(encoding="utf-8"))
    elif source == "apify_live":
        brands = [b.strip() for b in (csv_path_or_brands or "Momcozy,Eufy,Elvie,Medela,Spectra").split(",") if b.strip()]
        records = await fetch_apify_brand_ads(brands, settings.apify_api_token)
    else:
        records = load_seed_csv()
    enriched = await enricher.enrich_batch(records)
    rows, telemetry = await classifier.classify_batch(enriched)
    store.save_batch(rows, telemetry, replace=True)
    return _json(telemetry.__dict__)


@mcp.tool()
def check_sku_profit_and_inventory_gate(
    sku_code: str = "M5",
    channel: str = "tiktok_shop",
    proposed_discount_pct: float = 0.0,
) -> str:
    """Check SKU gross margin redlines, Amazon inventory lock, and dual-caliber unit economics."""
    return _json(evaluate_sku_economics_gate(sku_code, channel, proposed_discount_pct))


@mcp.tool()
def plan_tcpl_80_20_testing_slots(
    total_daily_budget_usd: float = 1500.0,
    sku_code: str = "M9",
    channel: str = "shopify_dtc",
    active_testing_ads: int = 2,
) -> str:
    """Calculate Scaling/Testing split, concurrent Testing slots, Day-7 Fair Share, and slot queue."""
    persisted_ads, _ = store.load_meta_performance_ads()
    active_cnt = (
        sum(1 for a in persisted_ads if a.campaign_role == "testing_20")
        if persisted_ads is not None
        else active_testing_ads
    )
    plan = schedule_80_20_testing_slots(
        total_daily_budget_usd=total_daily_budget_usd,
        sku_code=sku_code,
        channel=channel,
        active_testing_ads=active_cnt,
        whitespace_opportunities=store.discover_whitespace(),
    )
    return _json(plan)


@mcp.tool()
def run_g0_g8_eight_gate_diagnosis(daily_budget_usd: float = 1500.0, simulate_p0_halt: bool = False) -> str:
    """Run G0-G8 funnel diagnostics using the latest persisted real Shopify/Amazon L0 G2 reconciliation."""
    health, live_rec = build_live_l0_health(store, simulate_p0_halt=simulate_p0_halt)
    persisted_ads, audit_meta = store.load_meta_performance_ads()
    diag = generate_8gate_five_part_tickets(
        ads=persisted_ads,
        l0_health=health,
        daily_budget_usd=daily_budget_usd,
        data_source_meta=audit_meta,
    )
    diag["l0_reconciliation"] = live_rec
    return _json(diag)


@mcp.tool()
def reconcile_third_party_orders_csv(
    csv_path: str = "",
    platform: str = "auto",
    scope: str = "auto",
    daily_budget_usd: float = 1500.0,
    reset: bool = False,
) -> str:
    """
    [L0 Tracking Gate G2] Reconcile a local Shopify/Amazon orders CSV against Meta attributed orders.
    Deduplicates multi-line orders, strips cancelled/refunded rows, persists DuckDB evidence, and triggers
    P0-HALT when discrepancy exceeds the live runtime threshold. reset=True clears stored reconciliation.
    """
    if reset:
        store.clear_l0_reconciliation()
        return _json({"status": "cleared_to_default_l0"})
    if not csv_path:
        _, live_rec = build_live_l0_health(store)
        return _json({"connected": live_rec is not None, "reconciliation": live_rec})
    target = Path(csv_path).expanduser().resolve()
    try:
        if target.suffix.lower() != ".csv":
            raise ValueError("Only .csv Shopify/Amazon order exports may be reconciled")
        if not target.is_file():
            raise ValueError(f"CSV file not found: {target}")
        if target.stat().st_size > MAX_ORDER_CSV_BYTES:
            raise ValueError("Order CSV exceeds the 10MB safety limit; split the export by date range")
        erp_snap = parse_third_party_orders_csv(target.read_bytes(), filename=target.name, platform=platform, attribution_scope=scope)
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})
    persisted_ads, audit_meta = store.load_meta_performance_ads()
    store.save_l0_reconciliation(reconcile_meta_vs_real_orders(erp_snap, persisted_ads))
    health, live_rec = build_live_l0_health(store)
    diag = generate_8gate_five_part_tickets(ads=persisted_ads, l0_health=health, daily_budget_usd=daily_budget_usd, data_source_meta=audit_meta)
    return _json({"status": "reconciled", "reconciliation": live_rec, "l0_gate": diag["l0_gate"], "tickets": diag["tickets"]})


@mcp.tool()
def check_ad_agent_bridge_status(target_repo_path: str = "", staging_subdir: str = "") -> str:
    """
    [AD-Agent Cross-Repo Bridge] Verify local AD-Agent connectivity, resolved staging/ directory,
    detected Python executable, src/kb_audit.py availability, and queued draft cards.
    """
    return _json(bridge_status_lookup(target_repo_path=target_repo_path, staging_subdir=staging_subdir))


@mcp.tool()
def propose_winning_card_to_ad_agent_staging(
    competitor: str = "Eufy",
    pain_point: str = "",
    target_repo_path: str = "",
    run_audit: bool = True,
    dry_run: bool = False,
) -> str:
    """
    [AD-Agent Cross-Repo Bridge] Generate a 9-field Frontmatter + 3-section maternal counter-strategy card,
    ontology JSON and staging manifest; write only inside AD-Agent staging/ (never main cards/) and optionally
    execute local AD-Agent/src/kb_audit.py. dry_run previews without writing files.
    """
    try:
        return _json(
            propose_knowledge_card_to_staging(
                store=store,
                competitor=competitor,
                pain_point=pain_point or None,
                target_repo_path=target_repo_path,
                run_audit=run_audit,
                dry_run=dry_run,
            )
        )
    except ValueError as exc:
        return _json({"status": "guardrail_blocked", "error": str(exc)})


@mcp.tool()
async def enrich_video_or_image_ad(media_url: str, media_type: str = "video", context_hint: str = "") -> str:
    """Extract keyframes/audio through FFmpeg and summarize the media through the configured vision path."""
    return _json(await enricher.inspect_media(media_url, media_type, context_hint))


@mcp.tool()
def audit_landing_page_mismatches(brand: str = "all") -> str:
    """Audit landing-page leaks and high-risk claims."""
    return _json(store.get_mismatches(brand=brand))


@mcp.tool()
def compare_maternal_brands(brand_a: str = "Momcozy", brand_b: str = "Eufy") -> str:
    """Compare longevity-weighted maternal strategy fingerprints between two brands."""
    return _json(
        {
            "brand_a": store.get_brand_fingerprint(brand_a),
            "brand_b": store.get_brand_fingerprint(brand_b),
        }
    )


@mcp.tool()
def discover_category_whitespace() -> str:
    """Rank competitor PainPoint x Persona cells where Momcozy is under-indexed."""
    return _json(store.discover_whitespace())


@mcp.tool()
async def push_feishu_dingtalk_alert(dry_run: bool = False) -> str:
    """Push or preview signed interactive ROAS leak and evergreen radar cards."""
    return _json(await notifier.push_alert(dry_run=dry_run))



@mcp.tool()
def get_meta_batch_trends(limit: int = 10) -> str:
    """List Meta CSV batch history and latest batch-vs-previous-batch deltas."""
    return _json({"batches":store.list_meta_batches(limit),"trend":store.compute_latest_batch_trend()})
@mcp.tool()
def record_executed_ticket_action(ad_id: str, sku_code: str, channel: str, priority: str, action_detail: str, baseline_cpa_usd: float, baseline_roas: float, baseline_spend_usd: float = 0.0, market: str = "NA", operator: str = "mcp-agent") -> str:
    """Record an executed ticket into the 21-column action log."""
    return _json(record_ticket_execution(store,{"ad_id":ad_id,"sku_code":sku_code,"channel":channel,"priority":priority,"action_detail":action_detail,"baseline_cpa_usd":baseline_cpa_usd,"baseline_roas":baseline_roas,"baseline_spend_usd":baseline_spend_usd,"market":market},operator))
@mcp.tool()
def list_action_logs_and_rollbacks(status: str = "all", evaluate_now: bool = True) -> str:
    """List action logs, optionally re-evaluating pending rollback reviews against current Meta rows."""
    reviews=[]
    if evaluate_now:
        ads,_=store.load_meta_performance_ads(); reviews=evaluate_pending_action_logs(store,ads or [])
    logs=store.list_action_logs(status,100)
    rollback_count=len(store.list_action_logs("ROLLBACK_REQUIRED",100000))
    return _json({"reviews":reviews,"logs":logs,"rollback_required_count":rollback_count})


@mcp.tool()
def generate_na_eu_trust_content_pack(
    sku_code: str = "M5",
    market: str = "NA",
    persona_slice: str = "second_time_working",
    pain_angle: str = "noise_discretion",
    competitor: str = "Elvie",
    is_creator_ugc: bool = False,
    infant_on_camera: bool = False,
) -> str:
    """Generate the deterministic TrustBrief + TikTok hook matrix + 4D ad copy + Amazon persuasion chain, screened by G1-G4."""
    from ad_growth.content_factory import generate_trust_content_pack

    try:
        return _json(generate_trust_content_pack(sku_code=sku_code, market=market, persona_slice=persona_slice, pain_angle=pain_angle, competitor=competitor, is_creator_ugc=is_creator_ugc, infant_on_camera=infant_on_camera))
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})


@mcp.tool()
def audit_creative_four_stage_veto_gate(
    text: str,
    market: str = "NA",
    sku_code: str = "M5",
    is_creator_ugc: bool = False,
    infant_on_camera: bool = False,
    visual_notes: str = "",
) -> str:
    """Audit creative text through the four independent P0 veto gates G1-G4."""
    from ad_growth.compliance_gate import audit_creative_compliance

    try:
        return _json(audit_creative_compliance(text, market=market, sku_code=sku_code, asset_type="paid_ad_script", is_creator_ugc=is_creator_ugc, infant_on_camera=infant_on_camera, visual_notes=visual_notes))
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})


@mcp.tool()
def generate_amazon_listing_persuasion_chain(
    sku_code: str = "M9",
    market: str = "NA",
    persona_slice: str = "first_time_expecting",
) -> str:
    """Generate a persona-distinct Amazon Listing/PDP 6-8s persuasion chain, interruption questions, title and five bullets."""
    from ad_growth.content_factory import generate_amazon_listing_persuasion_chain

    try:
        return _json(generate_amazon_listing_persuasion_chain(sku_code=sku_code, market=market, persona_slice=persona_slice))
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})



def _read_local_csv_for_mcp(csv_path: str, max_bytes: int, label: str) -> tuple[bytes, str]:
    target = Path(csv_path).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError(f"{label} only accepts .csv files")
    if not target.is_file():
        raise ValueError(f"{label} CSV file not found: {target}")
    if target.stat().st_size > max_bytes:
        raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
    return target.read_bytes(), target.name


@mcp.tool()
def analyze_amazon_search_terms_csv(
    csv_path: str = "",
    target_acos_pct: float = 25.0,
    sku_code: str = "M5",
    market: str = "NA",
    tiktok_external_daily_clicks: int = 0,
    reset: bool = False,
) -> str:
    """Analyze Amazon search terms into harvest/expand/negative/observe layers with Bayesian kappa=20 protection and A10 synergy."""
    from ad_growth.amazon_ppc import MAX_AMAZON_PPC_CSV_BYTES, analyze_amazon_search_term_report
    from ad_growth.omnichannel_service import amazon_ppc_summary

    try:
        if reset:
            store.clear_amazon_ppc_analysis()
        if not csv_path:
            return _json(amazon_ppc_summary(store))
        raw, filename = _read_local_csv_for_mcp(csv_path, MAX_AMAZON_PPC_CSV_BYTES, "Amazon search term")
        result = analyze_amazon_search_term_report(raw, filename=filename, target_acos_pct=target_acos_pct, sku_code=sku_code, market=market, tiktok_external_daily_clicks=tiktok_external_daily_clicks)
        store.save_amazon_ppc_analysis(result, filename=filename)
        return _json({**result, "data_source_mode": "mcp_csv_path", "source_filename": filename})
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})


@mcp.tool()
def evaluate_creator_affiliate_detox_csv(csv_path: str = "", market: str = "ALL", reset: bool = False) -> str:
    """Evaluate TikTok/affiliate creators through NetCVR, VAT-aware retained contribution, coupon-leak detection and three-tier detox routing."""
    from ad_growth.creator_affiliate import MAX_CREATOR_CSV_BYTES, evaluate_creator_affiliate_csv
    from ad_growth.omnichannel_service import creator_summary

    try:
        if reset:
            store.clear_creator_affiliate_analysis()
        if not csv_path:
            return _json(creator_summary(store, market=market))
        raw, filename = _read_local_csv_for_mcp(csv_path, MAX_CREATOR_CSV_BYTES, "Creator affiliate")
        result = evaluate_creator_affiliate_csv(raw, filename=filename, market=market)
        store.save_creator_affiliate_analysis(result, filename=filename)
        return _json({**result, "data_source_mode": "mcp_csv_path", "source_filename": filename})
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})


@mcp.tool()
def scan_sku_health_sabc_with_degradation(csv_path: str = "", reset: bool = False) -> str:
    """Scan maternal SKU health with fixed velocity/margin/inventory/reputation weights or honest DEGRADED_VELOCITY_ONLY fallback."""
    from ad_growth.omnichannel_service import sku_health_summary
    from ad_growth.sku_health import MAX_SKU_HEALTH_CSV_BYTES, scan_sku_health_csv

    try:
        if reset:
            store.clear_sku_health_analysis()
        if not csv_path:
            return _json(sku_health_summary(store))
        raw, filename = _read_local_csv_for_mcp(csv_path, MAX_SKU_HEALTH_CSV_BYTES, "SKU health")
        result = scan_sku_health_csv(raw, filename=filename)
        store.save_sku_health_analysis(result, filename=filename)
        return _json({**result, "data_source_mode": "mcp_csv_path", "source_filename": filename})
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})


# Backward-compatible Python aliases; FastMCP registers only the four canonical v4.3 tool names above.
evaluate_creator_net_cvr_detox = evaluate_creator_affiliate_detox_csv
scan_sku_health_sabc = scan_sku_health_sabc_with_degradation

@mcp.tool()
def generate_compliant_influencer_brief(
    creator_handle: str = "@mom_creator",
    sku_code: str = "M5",
    market: str = "NA",
    persona_slice: str = "second_time_working",
) -> str:
    """Generate a NA/EU compliant influencer brief with localized disclosure, GDPR/usage-rights language and G1-G4 preliminary screening."""
    from ad_growth.creator_affiliate import build_compliant_influencer_brief

    try:
        return _json(build_compliant_influencer_brief(creator_handle=creator_handle, sku_code=sku_code, market=market, persona_slice=persona_slice))
    except ValueError as exc:
        return _json({"status": "error", "error": str(exc)})


globals().update(register_causal_mcp_tools(mcp, store))
globals().update(register_live_radar_mcp_tools(mcp, store))
globals().update(register_data_hub_mcp_tools(mcp, store))

if __name__ == "__main__":
    mcp.run()
