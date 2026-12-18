"""Intelligence, compliance, content and admin MCP tools."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.ingestors import fetch_apify_brand_ads, load_seed_csv, parse_csv_content
from ad_growth.kb_bridge import check_ad_agent_bridge_status as bridge_status_lookup, propose_knowledge_card_to_staging
from ad_growth.report_exporter import export_weekly_snapshot_to_file
from ad_growth.runtime_config import runtime_config

MAX_INLINE_CSV_BYTES = 10 * 1024 * 1024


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


def _mcp_attr(name: str, fallback: Any) -> Any:
    module = sys.modules.get("mcp_server")
    return getattr(module, name, fallback) if module is not None else fallback


def _sentinel_gate_impact() -> list[dict[str, Any]]:
    return [_gate_snapshot(code, channel) for code, channel in [("M5", "tiktok_shop"), ("S12_PRO", "amazon_halo"), ("M9", "shopify_dtc")]]


def _gate_snapshot(code: str, channel: str) -> dict[str, Any]:
    gate = evaluate_sku_economics_gate(code, channel)
    return {"sku_code": code, "channel": channel, "gate_passed": gate["gate_passed"], "margin_locked": gate["margin_locked"], "inventory_locked": gate["inventory_locked"], "tcpl_anchor_usd": gate["caliber_exec_usd"]["tcpl_anchor_usd"], "prescribed_pivot": gate["prescribed_pivot"]}


def _read_local_csv_for_mcp(csv_path: str, max_bytes: int, label: str, csv_text: str = "") -> tuple[bytes, str, str]:
    if str(csv_text or "").strip():
        raw = str(csv_text).encode("utf-8")
        if len(raw) > max_bytes:
            raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
        return raw, "inline_mcp_payload.csv", "mcp_csv_text"
    target = Path(str(csv_path or "")).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError(f"{label} only accepts .csv files")
    if not target.is_file():
        raise ValueError(f"{label} CSV file not found: {target}")
    if target.stat().st_size > max_bytes:
        raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
    return target.read_bytes(), target.name, "mcp_csv_path"


def register_intel_admin_tools(mcp: Any, store: Any, classifier: Any, enricher: Any, notifier: Any) -> dict[str, Any]:
    """Register right-brain intelligence, content/compliance and admin workflow tools."""

    def st() -> Any:
        return _mcp_attr("store", store)

    @mcp.tool()
    def export_weekly_executive_snapshot(output_path: str = "", daily_budget_usd: float = 1500.0, focus_sku: str = "M5", focus_channel: str = "tiktok_shop", report_title: str = "Momcozy 母婴跨境广告增长与投放风控周报") -> str:
        """Export the standalone print-ready A4 executive snapshot; output_path must end with .html or .htm."""
        try:
            result = export_weekly_snapshot_to_file(store=st(), output_path=output_path, daily_budget_usd=daily_budget_usd, focus_sku=focus_sku, focus_channel=focus_channel, report_title=report_title)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})
        return _json(result)

    @mcp.tool()
    def list_config_presets() -> str:
        """List built-in and custom scenario presets, activation state, highlights and factory diffs."""
        presets = runtime_config.list_presets()
        summary = [{"preset_id": item["preset_id"], "name": item["name"], "badge": item["badge"], "is_builtin": item["is_builtin"], "is_active": item["is_active"], "includes_skus": item["includes_skus"], "description": item["description"], "highlights": item["highlights"], "diff_vs_default": item["diff_vs_default"]} for item in presets]
        return _json({"active_preset_id": runtime_config.get_active_preset_id(), "total_presets": len(summary), "presets": summary})

    @mcp.tool()
    def apply_config_preset(preset_id: str, dry_run: bool = False) -> str:
        """Apply or preview a built-in/custom operating preset while preserving protected live SKU ledger state."""
        try:
            result = runtime_config.apply_preset(preset_id=preset_id, dry_run=dry_run)
        except KeyError as exc:
            return _json({"status": "not_found", "error": str(exc), "available_preset_ids": [item["preset_id"] for item in runtime_config.list_presets()]})
        except ValueError as exc:
            return _json({"status": "validation_error", "error": str(exc)})
        if dry_run:
            return _json(result)
        return _json({"status": result["status"], "preset_id": result["preset_id"], "preset_name": result["preset_name"], "changes_applied": result["changes_applied"], "skus_restored_from_preset": result["skus_restored_from_preset"], "immediate_gate_impact": _sentinel_gate_impact()})

    @mcp.tool()
    def save_custom_preset(name: str, description: str = "", include_skus: bool = True, params_patch: dict[str, Any] | str | None = None, skus_patch: list[dict[str, Any]] | str | None = None) -> str:
        """Save the active runtime configuration, optionally after a patch, as a reusable custom preset."""
        try:
            parsed_params = _coerce_json_input(params_patch, dict)
            parsed_skus = _coerce_json_input(skus_patch, list)
            saved = runtime_config.save_custom_preset(name=name, description=description, include_skus=include_skus, params_override=parsed_params, skus_override=parsed_skus)
        except (ValueError, json.JSONDecodeError) as exc:
            return _json({"status": "error", "error": str(exc)})
        return _json({"status": saved["status"], "preset_id": saved["preset_id"], "name": saved["name"], "includes_skus": saved["includes_skus"], "created_at": saved["created_at"], "immediate_gate_impact": _sentinel_gate_impact()})

    @mcp.tool()
    def delete_custom_preset(preset_id: str) -> str:
        """Delete a user-created custom preset; built-in presets are protected."""
        try:
            result = runtime_config.delete_custom_preset(preset_id)
            return _json({"status": result["status"], "preset_id": result["preset_id"]})
        except (ValueError, KeyError) as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    async def ingest_and_analyze_ads(source: str = "seed_csv", csv_path_or_brands: str = "", csv_text: str = "") -> str:
        """Run multimodal enrichment and 16-dimension maternal competitor ad breakdown."""
        if source == "csv_file" and (csv_path_or_brands or csv_text.strip()):
            text = csv_text if csv_text.strip() else Path(csv_path_or_brands).read_text(encoding="utf-8")
            if len(text.encode("utf-8")) > MAX_INLINE_CSV_BYTES:
                raise ValueError("Competitor ad CSV exceeds the 10MB safety limit")
            records = parse_csv_content(text)
        elif source == "apify_live":
            brands = [b.strip() for b in (csv_path_or_brands or "Momcozy,Eufy,Elvie,Medela,Spectra").split(",") if b.strip()]
            from ad_growth.config import settings
            records = await fetch_apify_brand_ads(brands, settings.apify_api_token)
        else:
            records = load_seed_csv()
        active_enricher = _mcp_attr("enricher", enricher)
        active_classifier = _mcp_attr("classifier", classifier)
        enriched = await active_enricher.enrich_batch(records)
        rows, telemetry = await active_classifier.classify_batch(enriched)
        st().save_batch(rows, telemetry, replace=True)
        return _json(telemetry.__dict__)

    @mcp.tool()
    def check_sku_profit_and_inventory_gate(sku_code: str = "M5", channel: str = "tiktok_shop", proposed_discount_pct: float = 0.0) -> str:
        """Check SKU gross margin redlines, Amazon inventory lock, and dual-caliber unit economics."""
        return _json(evaluate_sku_economics_gate(sku_code, channel, proposed_discount_pct))

    @mcp.tool()
    def check_ad_agent_bridge_status(target_repo_path: str = "", staging_subdir: str = "") -> str:
        """Verify local AD-Agent connectivity, staging path, Python executable, kb_audit and queued draft cards."""
        return _json(bridge_status_lookup(target_repo_path=target_repo_path, staging_subdir=staging_subdir))

    @mcp.tool()
    def propose_winning_card_to_ad_agent_staging(competitor: str = "Eufy", pain_point: str = "", target_repo_path: str = "", run_audit: bool = True, dry_run: bool = False) -> str:
        """Generate a counter-strategy card into AD-Agent staging only; dry_run previews without writes."""
        try:
            return _json(propose_knowledge_card_to_staging(store=st(), competitor=competitor, pain_point=pain_point or None, target_repo_path=target_repo_path, run_audit=run_audit, dry_run=dry_run))
        except ValueError as exc:
            return _json({"status": "guardrail_blocked", "error": str(exc)})

    @mcp.tool()
    async def enrich_video_or_image_ad(media_url: str, media_type: str = "video", context_hint: str = "") -> str:
        """Extract keyframes/audio through FFmpeg and summarize the media through the configured vision path."""
        return _json(await _mcp_attr("enricher", enricher).inspect_media(media_url, media_type, context_hint))

    @mcp.tool()
    def audit_landing_page_mismatches(brand: str = "all") -> str:
        """Audit landing-page leaks and high-risk claims."""
        return _json(st().get_mismatches(brand=brand))

    @mcp.tool()
    def compare_maternal_brands(brand_a: str = "Momcozy", brand_b: str = "Eufy") -> str:
        """Compare longevity-weighted maternal strategy fingerprints between two brands."""
        return _json({"brand_a": st().get_brand_fingerprint(brand_a), "brand_b": st().get_brand_fingerprint(brand_b)})

    @mcp.tool()
    def discover_category_whitespace() -> str:
        """Rank competitor PainPoint x Persona cells where Momcozy is under-indexed."""
        return _json(st().discover_whitespace())

    @mcp.tool()
    async def push_feishu_dingtalk_alert(dry_run: bool = False) -> str:
        """Push or preview signed interactive ROAS leak and evergreen radar cards."""
        return _json(await _mcp_attr("notifier", notifier).push_alert(dry_run=dry_run))

    @mcp.tool()
    def generate_na_eu_trust_content_pack(sku_code: str = "M5", market: str = "NA", persona_slice: str = "second_time_working", pain_angle: str = "noise_discretion", competitor: str = "Elvie", is_creator_ugc: bool = False, infant_on_camera: bool = False) -> str:
        """Generate TrustBrief, TikTok hooks, 4D copy and Amazon persuasion chain screened by G1-G4."""
        from ad_growth.content_factory import generate_trust_content_pack
        try:
            return _json(generate_trust_content_pack(sku_code=sku_code, market=market, persona_slice=persona_slice, pain_angle=pain_angle, competitor=competitor, is_creator_ugc=is_creator_ugc, infant_on_camera=infant_on_camera))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def audit_creative_four_stage_veto_gate(text: str, market: str = "NA", sku_code: str = "M5", is_creator_ugc: bool = False, infant_on_camera: bool = False, visual_notes: str = "", category_id: str = "ALL") -> str:
        """Audit creative text through the independent P0 veto gates G1-G4 plus optional category redlines."""
        from ad_growth.compliance_gate import audit_creative_compliance
        try:
            return _json(audit_creative_compliance(text, market=market, sku_code=sku_code, asset_type="paid_ad_script", is_creator_ugc=is_creator_ugc, infant_on_camera=infant_on_camera, visual_notes=visual_notes, category_id=category_id, store=st()))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def generate_amazon_listing_persuasion_chain(sku_code: str = "M9", market: str = "NA", persona_slice: str = "first_time_expecting") -> str:
        """Generate a persona-distinct Amazon Listing/PDP persuasion chain, title and five bullets."""
        from ad_growth.content_factory import generate_amazon_listing_persuasion_chain
        try:
            return _json(generate_amazon_listing_persuasion_chain(sku_code=sku_code, market=market, persona_slice=persona_slice))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def analyze_amazon_search_terms_csv(csv_path: str = "", target_acos_pct: float = 25.0, sku_code: str = "M5", market: str = "NA", tiktok_external_daily_clicks: int = 0, reset: bool = False, csv_text: str = "") -> str:
        """Analyze Amazon search terms into harvest/expand/negative/observe layers with Bayesian protection."""
        from ad_growth.amazon_ppc import MAX_AMAZON_PPC_CSV_BYTES, analyze_amazon_search_term_report
        from ad_growth.omnichannel_service import amazon_ppc_summary
        try:
            if reset:
                st().clear_amazon_ppc_analysis()
            if not csv_path and not csv_text.strip():
                return _json(amazon_ppc_summary(st()))
            raw, filename, mode = _read_local_csv_for_mcp(csv_path, MAX_AMAZON_PPC_CSV_BYTES, "Amazon search term", csv_text)
            result = analyze_amazon_search_term_report(raw, filename=filename, target_acos_pct=target_acos_pct, sku_code=sku_code, market=market, tiktok_external_daily_clicks=tiktok_external_daily_clicks)
            st().save_amazon_ppc_analysis(result, filename=filename)
            return _json({**result, "data_source_mode": mode, "source_filename": filename})
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def evaluate_creator_affiliate_detox_csv(csv_path: str = "", market: str = "ALL", reset: bool = False, csv_text: str = "") -> str:
        """Evaluate affiliate creators through NetCVR, retained contribution, coupon-leak detection and detox routing."""
        from ad_growth.creator_affiliate import MAX_CREATOR_CSV_BYTES, evaluate_creator_affiliate_csv
        from ad_growth.omnichannel_service import creator_summary
        try:
            if reset:
                st().clear_creator_affiliate_analysis()
            if not csv_path and not csv_text.strip():
                return _json(creator_summary(st(), market=market))
            raw, filename, mode = _read_local_csv_for_mcp(csv_path, MAX_CREATOR_CSV_BYTES, "Creator affiliate", csv_text)
            result = evaluate_creator_affiliate_csv(raw, filename=filename, market=market)
            st().save_creator_affiliate_analysis(result, filename=filename)
            return _json({**result, "data_source_mode": mode, "source_filename": filename})
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def scan_sku_health_sabc_with_degradation(csv_path: str = "", reset: bool = False, csv_text: str = "") -> str:
        """Scan SKU health with fixed weights or honest DEGRADED_VELOCITY_ONLY fallback."""
        from ad_growth.omnichannel_service import sku_health_summary
        from ad_growth.sku_health import MAX_SKU_HEALTH_CSV_BYTES, scan_sku_health_csv
        try:
            if reset:
                st().clear_sku_health_analysis()
            if not csv_path and not csv_text.strip():
                return _json(sku_health_summary(st()))
            raw, filename, mode = _read_local_csv_for_mcp(csv_path, MAX_SKU_HEALTH_CSV_BYTES, "SKU health", csv_text)
            result = scan_sku_health_csv(raw, filename=filename)
            st().save_sku_health_analysis(result, filename=filename)
            return _json({**result, "data_source_mode": mode, "source_filename": filename})
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def generate_compliant_influencer_brief(creator_handle: str = "@mom_creator", sku_code: str = "M5", market: str = "NA", persona_slice: str = "second_time_working") -> str:
        """Generate a compliant influencer brief with localized disclosure, GDPR/usage-rights language and screening."""
        from ad_growth.creator_affiliate import build_compliant_influencer_brief
        try:
            return _json(build_compliant_influencer_brief(creator_handle=creator_handle, sku_code=sku_code, market=market, persona_slice=persona_slice))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    names = ["export_weekly_executive_snapshot", "list_config_presets", "apply_config_preset", "save_custom_preset", "delete_custom_preset", "ingest_and_analyze_ads", "check_sku_profit_and_inventory_gate", "check_ad_agent_bridge_status", "propose_winning_card_to_ad_agent_staging", "enrich_video_or_image_ad", "audit_landing_page_mismatches", "compare_maternal_brands", "discover_category_whitespace", "push_feishu_dingtalk_alert", "generate_na_eu_trust_content_pack", "audit_creative_four_stage_veto_gate", "generate_amazon_listing_persuasion_chain", "analyze_amazon_search_terms_csv", "evaluate_creator_affiliate_detox_csv", "scan_sku_health_sabc_with_degradation", "generate_compliant_influencer_brief"]
    out = {}
    for tool_name in names:
        obj = locals().get(tool_name)
        if obj is not None:
            out[tool_name] = obj
    out["evaluate_creator_net_cvr_detox"] = evaluate_creator_affiliate_detox_csv
    out["scan_sku_health_sabc"] = scan_sku_health_sabc_with_degradation
    return out
