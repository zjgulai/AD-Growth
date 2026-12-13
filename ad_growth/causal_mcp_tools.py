"""Four canonical v4.4 MCP tools, registered through a two-line composition hook."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

from ad_growth.audience_defense import MAX_DEFENSE_CSV_BYTES, audit_t4_audience_packs, detect_click_fraud_and_hijack
from ad_growth.causal_incrementality import MAX_CAUSAL_CSV_BYTES, evaluate_geo_did_csv, optimize_hill_marginal_roas
from ad_growth.causal_service import causal_summary, defense_summary
from ad_growth.causal_store import CausalStore
from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False)


def _read_local_csv(csv_path: str, max_bytes: int, label: str, csv_text: str = "") -> tuple[bytes, str, str]:
    if str(csv_text or "").strip():
        raw = str(csv_text).encode("utf-8")
        if len(raw) > max_bytes:
            raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
        return raw, "inline_mcp_payload.csv", "mcp_csv_text"
    target = Path(csv_path).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError(f"{label} only accepts .csv files")
    if not target.is_file():
        raise ValueError(f"{label} CSV file not found: {target}")
    if target.stat().st_size > max_bytes:
        raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
    return target.read_bytes(), target.name, "mcp_csv_path"


def register_causal_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register four tools and return their direct Python callables for tests/composition."""

    def active_store() -> Any:
        module = sys.modules.get("mcp_server")
        return getattr(module, "store", store) if module is not None else store

    @mcp.tool()
    def evaluate_geo_did_incrementality_csv(csv_path: str = "", reset: bool = False, csv_text: str = "") -> str:
        """Evaluate geo-DiD true incrementality, contamination exclusion, parallel-trend guardrails and cannibalization."""
        try:
            causal_store = CausalStore(active_store())
            if reset:
                causal_store.clear_causal_geo_analysis()
            if not csv_path and not csv_text.strip():
                return _json(causal_summary(active_store()))
            raw, filename, mode = _read_local_csv(csv_path, MAX_CAUSAL_CSV_BYTES, "geo-DiD experiment", csv_text)
            result = {
                "status": "ok",
                "geo_did": evaluate_geo_did_csv(raw, filename=filename),
                "hill_allocation": optimize_hill_marginal_roas(),
                "auto_write_allowed": False,
                "data_source_mode": mode,
                "source_filename": filename,
            }
            causal_store.save_causal_geo_analysis(result, filename=filename)
            return _json(result)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def optimize_hill_marginal_roas_allocation(total_regular_budget: float = 0.0) -> str:
        """Optimize regular-budget allocation using analytic Hill-curve marginal ROAS, with +/-20% guardrails and untouched mobility reserve."""
        try:
            return _json(optimize_hill_marginal_roas(total_regular_budget=total_regular_budget))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def audit_t4_audience_freshness_and_click_fraud(
        audience_csv_path: str = "",
        fraud_csv_path: str = "",
        reset: bool = False,
        audience_csv_text: str = "",
        fraud_csv_text: str = "",
    ) -> str:
        """Audit T4 freshness locks, atomic effective audience size, B7 click fraud and listing hijack alerts."""
        try:
            active = active_store()
            causal_store = CausalStore(active)
            if reset:
                causal_store.clear_defense()
            input_modes = []
            if audience_csv_path or audience_csv_text.strip():
                raw, filename, mode = _read_local_csv(audience_csv_path, MAX_DEFENSE_CSV_BYTES, "T4 audience", audience_csv_text)
                input_modes.append(mode)
                causal_store.save_audience_pack_analysis(audit_t4_audience_packs(raw, filename=filename), filename=filename)
            if fraud_csv_path or fraud_csv_text.strip():
                raw, filename, mode = _read_local_csv(fraud_csv_path, MAX_DEFENSE_CSV_BYTES, "B7 click fraud", fraud_csv_text)
                input_modes.append(mode)
                causal_store.save_traffic_defense_analysis(detect_click_fraud_and_hijack(raw, filename=filename), filename=filename)
            summary = defense_summary(active)
            if input_modes:
                summary["csv_input_mode"] = "mcp_csv_text" if all(mode == "mcp_csv_text" for mode in input_modes) else "mcp_csv_mixed"
            return _json(summary)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def run_cross_domain_trigger_hub() -> str:
        """Run the nine-engine cross-domain Trigger Hub with root-cause dedupe, tier ordering and strategic-conflict arbitration."""
        return _json(synthesize_cross_domain_trigger_hub(active_store()))

    return {
        "evaluate_geo_did_incrementality_csv": evaluate_geo_did_incrementality_csv,
        "optimize_hill_marginal_roas_allocation": optimize_hill_marginal_roas_allocation,
        "audit_t4_audience_freshness_and_click_fraud": audit_t4_audience_freshness_and_click_fraud,
        "run_cross_domain_trigger_hub": run_cross_domain_trigger_hub,
    }
