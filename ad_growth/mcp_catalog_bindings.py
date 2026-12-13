"""FastMCP resources/prompts binding for the EMG-MCP v1.0 self-describing catalog."""
from __future__ import annotations

import sys
from typing import Any

from ad_growth.mcp_catalog_meta import PROMPT_DEFINITIONS, RESOURCE_DEFINITIONS, render_prompt_text, render_resource


def _active_store(fallback: Any) -> Any:
    module = sys.modules.get("mcp_server")
    return getattr(module, "store", fallback) if module is not None else fallback


def register_catalog_capabilities(mcp: Any, store: Any) -> None:
    """Register six concrete resources and four reusable SOP prompts without changing tool count."""
    for uri, meta in RESOURCE_DEFINITIONS.items():
        def _make_resource(resource_uri: str) -> Any:
            def _resource_body() -> str:
                return render_resource(resource_uri, _active_store(store))
            return _resource_body

        resource_fn = _make_resource(uri)
        resource_fn.__name__ = str(meta["name"])
        mcp.resource(uri, name=meta["name"], title=meta["title"], description=meta["description"], mime_type=meta["mimeType"])(resource_fn)

    @mcp.prompt(name="morning-patrol", title=PROMPT_DEFINITIONS["morning-patrol"]["title"], description=PROMPT_DEFINITIONS["morning-patrol"]["description"])
    def morning_patrol(market: str = "NA", daily_budget_usd: str = "1500") -> str:
        return render_prompt_text("morning-patrol", {"market": market, "daily_budget_usd": daily_budget_usd})

    @mcp.prompt(name="competitor-raid", title=PROMPT_DEFINITIONS["competitor-raid"]["title"], description=PROMPT_DEFINITIONS["competitor-raid"]["description"])
    def competitor_raid(competitor: str = "Eufy", market: str = "NA") -> str:
        return render_prompt_text("competitor-raid", {"competitor": competitor, "market": market})

    @mcp.prompt(name="voc-counter", title=PROMPT_DEFINITIONS["voc-counter"]["title"], description=PROMPT_DEFINITIONS["voc-counter"]["description"])
    def voc_counter(topic: str = "wearable pump leak", market: str = "NA") -> str:
        return render_prompt_text("voc-counter", {"topic": topic, "market": market})

    @mcp.prompt(name="causal-arbitration", title=PROMPT_DEFINITIONS["causal-arbitration"]["title"], description=PROMPT_DEFINITIONS["causal-arbitration"]["description"])
    def causal_arbitration(market: str = "NA") -> str:
        return render_prompt_text("causal-arbitration", {"market": market})
