"""Five canonical v4.6 data-hub MCP tools, registered through the one-line composition hook."""
from __future__ import annotations

import asyncio
import json
import sys
import threading
from typing import Any

from ad_growth import credential_vault as vault
from ad_growth.data_catalog import calculate_acquisition_cost_comparison
from ad_growth.data_router import discover_connectors, execute_routed_collection, ingest_free_youtube_reddit_to_voc_pack, inspect_connector_run


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False)


def _run_async(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    box: dict[str, Any] = {}
    def runner() -> None:
        try:
            box["result"] = asyncio.run(coro)
        except Exception as exc:
            box["error"] = exc
    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("result")


def register_data_hub_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register five v4.6 tools and return their direct Python callables for tests/composition."""

    def active_store() -> Any:
        module = sys.modules.get("mcp_server")
        return getattr(module, "store", store) if module is not None else store

    @mcp.tool()
    def list_provider_credentials_readiness() -> str:
        """Read-only zero-echo readiness matrix for the eight configurable provider keys (no plaintext, no masks)."""
        rows = vault.list_provider_credentials(active_store(), role="mcp")["credentials"]
        safe_rows = [
            {"key_name": r["key_name"], "is_configured": r["is_configured"], "source": r["source"], "tier": r["tier"], "apply_url": r["apply_url"]}
            for r in rows
        ]
        return _json({"credentials": safe_rows, "total_count": len(safe_rows), "zero_echo": True})

    @mcp.tool()
    def discover_and_inspect_data_connectors(scenario: str = "all", tier: str = "all", connector_id: str = "", planned_calls: int = 20, eu_countries: str = "DE") -> str:
        """Discover 24+ cross-border data connectors with verified pricing, quotas and $0 dry-run cost inspection."""
        try:
            if connector_id:
                return _json(inspect_connector_run(active_store(), connector_id, planned_calls, eu_countries=eu_countries))
            return _json(discover_connectors(active_store(), scenario=scenario, tier=tier))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def execute_budget_guarded_data_collection(scenario: str = "social_video_voc", target_query: str = "Momcozy M9 vs Eufy S1", market: str = "NA", max_cost_usd: float = 0.0) -> str:
        """Execute waterfall-routed data collection with hard maxCost lock, shared-pool quotas, budget breakers and cache-first zero-repeat-charge."""
        try:
            result = _run_async(execute_routed_collection(active_store(), scenario, target_query, market=market, max_cost_usd=max_cost_usd))
            result.setdefault("status", "COMPLETED")
            return _json(result)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def ingest_free_youtube_reddit_voc_to_counter_pack(topic_or_competitor: str = "Eufy S1 Pro wearable pump", market: str = "NA", channel: str = "shopify_dtc") -> str:
        """Zero-cost maternal loop: YouTube transcripts + Reddit threads -> PII-stripped VoC -> SKU-rerouted compliant counter packs."""
        try:
            result = _run_async(ingest_free_youtube_reddit_to_voc_pack(active_store(), topic_or_competitor, market=market, channel=channel))
            return _json(result)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def calculate_data_stack_unit_economics(ads_count: int = 400, lp_pages: int = 40, yt_videos: int = 20, amazon_reviews: int = 200) -> str:
        """Compare traditional SaaS bundle vs naive agent price-trap vs AD-Growth waterfall costs with honest host-LLM token disclosure."""
        try:
            return _json(calculate_acquisition_cost_comparison(ads_count=ads_count, lp_pages=lp_pages, yt_videos=yt_videos, amazon_reviews=amazon_reviews))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    return {
        "list_provider_credentials_readiness": list_provider_credentials_readiness,
        "discover_and_inspect_data_connectors": discover_and_inspect_data_connectors,
        "execute_budget_guarded_data_collection": execute_budget_guarded_data_collection,
        "ingest_free_youtube_reddit_voc_to_counter_pack": ingest_free_youtube_reddit_voc_to_counter_pack,
        "calculate_data_stack_unit_economics": calculate_data_stack_unit_economics,
    }
