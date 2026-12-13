"""Core and Meta-ops MCP tools. Functions keep the historical mcp_server public signatures."""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
import sys
from typing import Any

from ad_growth.action_log import evaluate_pending_action_logs, record_ticket_execution
from ad_growth.budget_constitution import calibrate_tcpl_three_step, compute_budget_constitution, run_t6_dual_track_monitor
from ad_growth.decision_engine import generate_8gate_five_part_tickets, schedule_80_20_testing_slots
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.mcp_catalog_meta import list_toolsets_payload
from ad_growth.mcp_jobs import get_job_registry
from ad_growth.meta_csv_parser import MAX_META_CSV_BYTES, parse_meta_ads_manager_csv
from ad_growth.meta_preflight import audit_meta_object_names, build_and_validate_meta_preflight, compile_tcpl_meta_automated_rules
from ad_growth.order_reconciler import MAX_ORDER_CSV_BYTES, build_live_l0_health, parse_third_party_orders_csv, reconcile_meta_vs_real_orders
from ad_growth.runtime_config import PARAMETER_SCHEMA, runtime_config

_EDITABLE_SKU_FIELDS = {"aov_usd", "base_gross_margin_pct", "tiktok_net_margin_pct", "inventory_rate_pct", "expected_180d_ltv_rmb", "amazon_halo_multiplier", "insurance_eligible"}


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def _coerce_json_input(raw: Any, expected_type: type) -> Any:
    if raw is None:
        return None
    parsed = json.loads(raw.strip()) if isinstance(raw, str) and raw.strip() else raw
    if parsed in (None, ""):
        return None
    if not isinstance(parsed, expected_type):
        raise ValueError(f"Expected {expected_type.__name__}, got {type(parsed).__name__}")
    return parsed


def _active_store(fallback: Any) -> Any:
    module = sys.modules.get("mcp_server")
    return getattr(module, "store", fallback) if module is not None else fallback


def _read_csv_payload(csv_path: str, csv_text: str, label: str, max_bytes: int) -> tuple[bytes, str]:
    if str(csv_text or "").strip():
        raw = str(csv_text).encode("utf-8")
        if len(raw) > max_bytes:
            raise ValueError(f"{label} exceeds the 10MB safety limit")
        return raw, "inline_mcp_payload.csv"
    target = Path(str(csv_path or "")).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError(f"Only .csv {label} exports may be imported")
    if not target.is_file():
        raise ValueError(f"CSV file not found: {target}")
    if target.stat().st_size > max_bytes:
        raise ValueError(f"{label} exceeds the 10MB safety limit; split the export by date range")
    return target.read_bytes(), target.name


def _gate_snapshot(code: str, channel: str) -> dict[str, Any]:
    gate = evaluate_sku_economics_gate(code, channel)
    return {"sku_code": code, "channel": channel, "gate_passed": gate["gate_passed"], "margin_locked": gate["margin_locked"], "inventory_locked": gate["inventory_locked"], "tcpl_anchor_usd": gate["caliber_exec_usd"]["tcpl_anchor_usd"], "prescribed_pivot": gate["prescribed_pivot"]}


def register_core_ops_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register shared-core, meta-ops and async-job tools; return direct-call aliases."""

    @mcp.tool()
    def list_available_mcp_toolsets() -> str:
        """List the six EMG-MCP job toolsets, exact tool membership and canonical remote URL."""
        return _json(list_toolsets_payload())

    @mcp.tool()
    async def get_mcp_job_status(job_id: str, wait_up_to_sec: float = 15.0) -> str:
        """Query or bounded-long-poll an asynchronous MCP job. Local stdio callers use the trusted admin owner context."""
        return _json(await get_job_registry().wait_status(job_id, wait_up_to_sec, "admin"))

    @mcp.tool()
    async def cancel_mcp_job(job_id: str) -> str:
        """Cancel a running asynchronous MCP job idempotently. Local stdio callers use the trusted admin owner context."""
        return _json(await get_job_registry().cancel(job_id, "admin"))

    @mcp.tool()
    def compute_monthly_budget_constitution(market: str = "NA", cash_cap: float = 120000.0, prev_month_spend: float = 95000.0, mom_growth_multiplier: float = 1.25, target_gmv: float = 480000.0, target_roi: float = 4.2, inventory_coverage_ratio: float = 1.25) -> str:
        """Compute the NA/EU monthly budget constitution, reserve split, platform allocation and stage ROAS targets."""
        return _json(compute_budget_constitution(market=market, cash_cap=cash_cap, prev_month_spend=prev_month_spend, mom_growth_multiplier=mom_growth_multiplier, target_gmv=target_gmv, target_roi=target_roi, inventory_coverage_ratio=inventory_coverage_ratio))

    @mcp.tool()
    def calibrate_tcpl_three_step_tool(sku_code: str = "M5", market: str = "NA", refund_rate_pct: float = 6.5, under_attribution_rate_pct: float = 20.0, click_to_site_loss_pct: float | None = None, target_net_margin_pct: float = 15.0, ltv_repeat_multiplier: float = 1.25) -> str:
        """Execute NA/EU three-step TCPL calibration with VAT, refund, under-attribution and evidence-gated LTV credit."""
        return _json(calibrate_tcpl_three_step(sku_code=sku_code, market=market, refund_rate_pct=refund_rate_pct, under_attribution_rate_pct=under_attribution_rate_pct, click_to_site_loss_pct=click_to_site_loss_pct, target_net_margin_pct=target_net_margin_pct, ltv_repeat_multiplier=ltv_repeat_multiplier))

    @mcp.tool()
    def run_t6_dual_track_monitor_tool(market: str = "ALL") -> str:
        """Audit T6 spending pace and rolling-7d ROI anomalies across NA/EU channels."""
        return _json(run_t6_dual_track_monitor(market_filter=market))

    @mcp.tool()
    def compile_meta_preflight_and_rules(market: str = "NA", country_code: str = "US", pool: str = "TEST", ad_status: str | None = None, sku_code: str = "M9", material_id: str = "AD001", hook: str = "PainPoint-NightFeed", under_attribution_rate_pct: float = 20.0, threshold_profile: str = "s104_playbook", landing_page_url: str = "https://momcozy.com/products/mobile-flow-m9") -> str:
        """Generate and validate S105 Meta naming/UTM pre-flight plus six TCPL-calibrated automated rules."""
        preflight = build_and_validate_meta_preflight(market=market, country_code=country_code, pool=pool, ad_status=ad_status, sku_code=sku_code, material_id=material_id, hook=hook, landing_page_url=landing_page_url)
        rules = compile_tcpl_meta_automated_rules(sku_code=sku_code, market=market, under_attribution_rate_pct=under_attribution_rate_pct, threshold_profile=threshold_profile)
        return _json({"preflight": preflight, "automated_rules": rules})

    @mcp.tool()
    def audit_meta_object_names_tool(campaign_name: str, adset_name: str, ad_name: str, expected_tcpl_anchor: int | None = None, expected_pool: str | None = None) -> str:
        """Validate existing Meta Campaign/AdSet/Ad names against the S105 launch spec."""
        return _json(audit_meta_object_names(campaign_name=campaign_name, adset_name=adset_name, ad_name=ad_name, expected_tcpl_anchor=expected_tcpl_anchor, expected_pool=expected_pool))

    @mcp.tool()
    def get_runtime_config(query: str = "", group: str = "all", sku_code: str = "") -> str:
        """Query live runtime parameters and SKU profiles with exact labels, formulas, sources and factory deltas."""
        full = runtime_config.get_full_payload()
        grp = (group or "all").strip()
        q = (query or "").strip().lower()
        sku_filter = sku_code.strip().upper()
        matched_params = []
        if grp != "sku_matrix":
            for item in full["schema"]:
                if grp != "all" and item["group"] != grp:
                    continue
                haystack = f"{item['key']} {item['label']} {item['caliber']} {item['formula']} {item['source']} {item['group_title']}".lower()
                if q and q not in haystack:
                    continue
                matched_params.append({"key": item["key"], "group": item["group"], "label": item["label"], "active_value": item["value"], "factory_default": item["default"], "is_modified": item["is_modified"], "unit": item["unit"], "valid_range": [item["min"], item["max"]], "caliber": item["caliber"], "formula": item["formula"], "source": item["source"]})
        matched_skus = []
        if grp in ("all", "sku_matrix") or sku_filter:
            for sku in full["skus"]:
                if sku_filter and sku["sku_code"].upper() != sku_filter:
                    continue
                if q and not sku_filter and grp == "all":
                    sku_hay = f"{sku['sku_code']} {sku['display_name']} {sku['tactical_role']} {sku['maternal_lifecycle']}".lower()
                    generic = any(k in q for k in ("sku", "库存", "毛利", "ltv", "客单", "aov", "医保"))
                    if q not in sku_hay and not generic:
                        continue
                matched_skus.append(sku)
        return _json({"filter_applied": {"query": query, "group": grp, "sku_code": sku_filter}, "active_preset_id": full.get("active_preset_id"), "active_preset_name": full.get("active_preset_name"), "total_params_matched": len(matched_params), "total_skus_matched": len(matched_skus), "modified_param_keys": [p["key"] for p in full["schema"] if p["is_modified"]], "parameters": matched_params, "skus": matched_skus})

    @mcp.tool()
    def update_runtime_config(params_patch: dict[str, Any] | str | None = None, skus_patch: list[dict[str, Any]] | str | None = None, reset_to_defaults: bool = False, dry_run: bool = False) -> str:
        """Validate, preview or persist live scalar/SKU runtime configuration patches."""
        runtime_config.reload()
        before_params, before_skus = runtime_config.get_params(), runtime_config.get_skus()
        schema_by_key = {item["key"]: item for item in PARAMETER_SCHEMA}
        if reset_to_defaults:
            if dry_run:
                return _json({"status": "dry_run_preview", "action": "reset_all_to_factory_defaults", "currently_modified_keys": [k for k, v in before_params.items() if k in schema_by_key and v != schema_by_key[k]["default"]], "persisted": False})
            after_payload = runtime_config.reset_defaults()
            return _json({"status": "reset_to_factory_defaults", "params": after_payload["params"], "skus_count": len(after_payload["skus"])})
        try:
            parsed_params = _coerce_json_input(params_patch, dict) or {}
            parsed_skus = _coerce_json_input(skus_patch, list) or []
        except (ValueError, json.JSONDecodeError) as exc:
            return _json({"status": "error", "error": f"Invalid patch payload: {exc}"})
        if not parsed_params and not parsed_skus:
            return _json({"status": "no_op", "message": "Provide params_patch, skus_patch, or set reset_to_defaults=True."})
        unknown_keys = sorted(k for k in parsed_params if k not in schema_by_key)
        unknown_skus = sorted({str(s.get("sku_code", "")).upper() or "<empty>" for s in parsed_skus if str(s.get("sku_code", "")).upper() not in before_skus})
        if unknown_keys or unknown_skus:
            return _json({"status": "validation_error", "unknown_param_keys": unknown_keys, "unknown_sku_codes": unknown_skus, "hint": "Call get_runtime_config() first to inspect exact parameter keys and SKU codes."})
        try:
            valid_params = runtime_config._validated_scalar_patch(parsed_params)
            valid_skus = runtime_config._validated_sku_patch(parsed_skus)
        except ValueError as exc:
            return _json({"status": "validation_error", "error": str(exc)})
        changes = [{"scope": "parameter", "key": k, "label": schema_by_key[k]["label"], "before": before_params[k], "after": v, "unit": schema_by_key[k]["unit"]} for k, v in valid_params.items()]
        for row in parsed_skus:
            code = str(row["sku_code"]).upper()
            for field, value in sorted(valid_skus.get(code, {}).items()):
                if field in _EDITABLE_SKU_FIELDS:
                    changes.append({"scope": f"sku:{code}", "key": field, "before": before_skus[code][field], "after": value})
        if dry_run:
            return _json({"status": "dry_run_preview", "persisted": False, "strict_validation": "passed", "planned_changes": changes, "warnings": []})
        try:
            runtime_config.update(params_patch=valid_params, skus_patch=parsed_skus)
        except ValueError as exc:
            return _json({"status": "validation_error", "error": str(exc)})
        targets = [("M5", "tiktok_shop"), ("S12_PRO", "amazon_halo"), ("M9", "shopify_dtc")]
        for row in parsed_skus:
            code = str(row["sku_code"]).upper()
            if all(target[0] != code for target in targets):
                targets.append((code, "shopify_dtc"))
        return _json({"status": "updated_and_persisted", "persisted_to_duckdb": True, "changes_applied": changes, "warnings": [], "immediate_gate_impact": [_gate_snapshot(code, channel) for code, channel in targets]})

    @mcp.tool()
    def import_meta_ads_manager_csv(csv_path: str = "", daily_budget_usd: float = 1500.0, csv_text: str = "") -> str:
        """Import a Meta Ads Manager CSV from a local path or inline csv_text, persist DuckDB evidence and diagnose G0-G8."""
        st = _active_store(store)
        raw, filename = _read_csv_payload(csv_path, csv_text, "Meta Ads Manager", MAX_META_CSV_BYTES)
        perf_rows, report = parse_meta_ads_manager_csv(raw_bytes_or_text=raw, filename=filename, existing_message_match_map=st.lookup_message_match_map(), historical_peak_ctr_map=st.lookup_historical_peak_ctr_map())
        report_dict = {"mode": "uploaded_meta_csv", "data_source_mode": "mcp_csv_text" if str(csv_text or "").strip() else "mcp_csv_path", "source_filename": filename, **asdict(report)}
        st.save_meta_performance_ads(perf_rows, report_dict)
        health, live_rec = build_live_l0_health(st)
        if live_rec is not None:
            st.save_l0_reconciliation(live_rec)
        diag = generate_8gate_five_part_tickets(ads=perf_rows, l0_health=health, daily_budget_usd=daily_budget_usd, data_source_meta=report_dict)
        diag["l0_reconciliation"] = live_rec
        return _json({"import_report": report_dict, "l0_reconciliation": live_rec, "diagnosis": diag})

    @mcp.tool()
    def plan_tcpl_80_20_testing_slots(total_daily_budget_usd: float = 1500.0, sku_code: str = "M9", channel: str = "shopify_dtc", active_testing_ads: int = 2) -> str:
        """Calculate scaling/testing split, concurrent slots, fair-share window and whitespace slot queue."""
        st = _active_store(store)
        persisted_ads, _ = st.load_meta_performance_ads()
        active_cnt = sum(1 for a in persisted_ads if a.campaign_role == "testing_20") if persisted_ads is not None else active_testing_ads
        return _json(schedule_80_20_testing_slots(total_daily_budget_usd=total_daily_budget_usd, sku_code=sku_code, channel=channel, active_testing_ads=active_cnt, whitespace_opportunities=st.discover_whitespace()))

    @mcp.tool()
    def run_g0_g8_eight_gate_diagnosis(daily_budget_usd: float = 1500.0, simulate_p0_halt: bool = False) -> str:
        """Run G0-G8 diagnostics using the latest persisted Shopify/Amazon L0 reconciliation."""
        st = _active_store(store)
        health, live_rec = build_live_l0_health(st, simulate_p0_halt=simulate_p0_halt)
        persisted_ads, audit_meta = st.load_meta_performance_ads()
        diag = generate_8gate_five_part_tickets(ads=persisted_ads, l0_health=health, daily_budget_usd=daily_budget_usd, data_source_meta=audit_meta)
        diag["l0_reconciliation"] = live_rec
        return _json(diag)

    @mcp.tool()
    def reconcile_third_party_orders_csv(csv_path: str = "", platform: str = "auto", scope: str = "auto", daily_budget_usd: float = 1500.0, reset: bool = False, csv_text: str = "") -> str:
        """Read, reset or reconcile Shopify/Amazon order evidence against Meta attributed orders."""
        st = _active_store(store)
        if reset:
            st.clear_l0_reconciliation()
            return _json({"status": "cleared_to_default_l0"})
        if not csv_path and not csv_text.strip():
            _, live_rec = build_live_l0_health(st)
            return _json({"connected": live_rec is not None, "reconciliation": live_rec})
        try:
            raw, filename = _read_csv_payload(csv_path, csv_text, "Shopify/Amazon order", MAX_ORDER_CSV_BYTES)
            erp_snap = parse_third_party_orders_csv(raw, filename=filename, platform=platform, attribution_scope=scope)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})
        persisted_ads, audit_meta = st.load_meta_performance_ads()
        st.save_l0_reconciliation(reconcile_meta_vs_real_orders(erp_snap, persisted_ads))
        health, live_rec = build_live_l0_health(st)
        diag = generate_8gate_five_part_tickets(ads=persisted_ads, l0_health=health, daily_budget_usd=daily_budget_usd, data_source_meta=audit_meta)
        return _json({"status": "reconciled", "data_source_mode": "mcp_csv_text" if str(csv_text or "").strip() else "mcp_csv_path", "source_filename": filename, "reconciliation": live_rec, "l0_gate": diag["l0_gate"], "tickets": diag["tickets"]})

    @mcp.tool()
    def get_meta_batch_trends(limit: int = 10) -> str:
        """List Meta CSV batch history and latest batch-vs-previous-batch deltas."""
        st = _active_store(store)
        return _json({"batches": st.list_meta_batches(limit), "trend": st.compute_latest_batch_trend()})

    @mcp.tool()
    def record_executed_ticket_action(ad_id: str, sku_code: str, channel: str, priority: str, action_detail: str, baseline_cpa_usd: float, baseline_roas: float, baseline_spend_usd: float = 0.0, market: str = "NA", operator: str = "mcp-agent") -> str:
        """Record an executed ticket into the 21-column action log."""
        payload = {"ad_id": ad_id, "sku_code": sku_code, "channel": channel, "priority": priority, "action_detail": action_detail, "baseline_cpa_usd": baseline_cpa_usd, "baseline_roas": baseline_roas, "baseline_spend_usd": baseline_spend_usd, "market": market}
        return _json(record_ticket_execution(_active_store(store), payload, operator))

    @mcp.tool()
    def list_action_logs_and_rollbacks(status: str = "all", evaluate_now: bool = True) -> str:
        """List action logs, optionally re-evaluating pending rollback reviews against current Meta rows."""
        st = _active_store(store)
        reviews = []
        if evaluate_now:
            ads, _ = st.load_meta_performance_ads()
            reviews = evaluate_pending_action_logs(st, ads or [])
        logs = st.list_action_logs(status, 100)
        return _json({"reviews": reviews, "logs": logs, "rollback_required_count": len(st.list_action_logs("ROLLBACK_REQUIRED", 100000))})

    names = ["list_available_mcp_toolsets", "get_mcp_job_status", "cancel_mcp_job", "compute_monthly_budget_constitution", "calibrate_tcpl_three_step_tool", "run_t6_dual_track_monitor_tool", "compile_meta_preflight_and_rules", "audit_meta_object_names_tool", "get_runtime_config", "update_runtime_config", "import_meta_ads_manager_csv", "plan_tcpl_80_20_testing_slots", "run_g0_g8_eight_gate_diagnosis", "reconcile_third_party_orders_csv", "get_meta_batch_trends", "record_executed_ticket_action", "list_action_logs_and_rollbacks"]
    out = {}
    for tool_name in names:
        obj = locals().get(tool_name)
        if obj is not None:
            out[tool_name] = obj
    return out
