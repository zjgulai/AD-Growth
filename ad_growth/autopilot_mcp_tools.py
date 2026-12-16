"""Three canonical v4.9 EMG-MCP live autopilot tools with budget locks and async handoff."""
from __future__ import annotations

import asyncio
import json
import sys
import threading
from typing import Any

from ad_growth.live_autopilot_service import execute_competitor_aff_live_sweep, execute_monid_brand_guard_serp
from ad_growth.tikhub_autopilot import execute_tikhub_live_signal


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


def register_autopilot_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register three v4.9 live autopilot tools."""

    def active_store() -> Any:
        module = sys.modules.get("mcp_server")
        return getattr(module, "store", store) if module is not None else store

    @mcp.tool()
    def exa_discover_competitor_affiliates_and_gaps(competitors: str = "Eufy,Elvie", market: str = "US", max_cost_usd: float = 0.05) -> str:
        """Scan US/EU maternal gift guides and review blogs with Exa highlights+links to discover competitor affiliate footprints and Momcozy gaps."""
        try:
            comps = [c.strip() for c in competitors.split(",") if c.strip()] or ["Eufy", "Elvie"]
            res = _run_async(execute_competitor_aff_live_sweep(active_store(), comps, market=market, max_cost_usd=max_cost_usd))
            return _json(res)
        except Exception as exc:
            return _json({"status": "FAILED", "error": str(exc), "cost_usd": 0.0})

    @mcp.tool()
    def monid_live_brand_bidding_serp_sweep(keywords: str = "momcozy s12 pro,momcozy m5", market: str = "US", max_cost_usd: float = 0.05) -> str:
        """Sweep live Google Paid SERP via Monid 0-Markup gateway across US/CA/GB/DE/FR to capture unauthorized affiliate hijackers."""
        try:
            terms = [k.strip() for k in keywords.split(",") if k.strip()]
            res = _run_async(execute_monid_brand_guard_serp(active_store(), terms, market=market, max_cost_usd=max_cost_usd))
            return _json(res)
        except Exception as exc:
            return _json({"status": "FAILED", "error": str(exc), "cost_usd": 0.0})

    @mcp.tool()
    def tikhub_harvest_youtube_and_creator_signals(query_or_handle: str = "wearable breast pump review", is_creator_handle: bool = False, max_cost_usd: float = 0.03) -> str:
        """Harvest YouTube review descriptions for competitor discount codes/links, or verify public TikTok creator engagement metrics."""
        try:
            res = _run_async(execute_tikhub_live_signal(active_store(), query_or_handle, is_creator_handle=is_creator_handle, max_cost_usd=max_cost_usd))
            return _json(res)
        except Exception as exc:
            return _json({"status": "FAILED", "error": str(exc), "cost_usd": 0.0})

    return {
        "exa_discover_competitor_affiliates_and_gaps": exa_discover_competitor_affiliates_and_gaps,
        "monid_live_brand_bidding_serp_sweep": monid_live_brand_bidding_serp_sweep,
        "tikhub_harvest_youtube_and_creator_signals": tikhub_harvest_youtube_and_creator_signals,
    }
