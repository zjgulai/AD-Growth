"""Momcozy AD-Growth v4.9 Live Autopilot EMG-MCP composition root (stdio/local or remote proxy)."""
from __future__ import annotations

import os
import sys
from typing import Any


def _cli_value(flag: str, argv: list[str] | None = None) -> str:
    args = list(sys.argv if argv is None else argv)
    if flag not in args:
        return ""
    index = args.index(flag)
    return args[index + 1] if index + 1 < len(args) else ""


def _remote_requested(argv: list[str]) -> bool:
    return "--remote" in argv or bool(os.getenv("AD_GROWTH_REMOTE_URL", "").strip())


def compose_local_mcp(store: Any = None, classifier: Any = None, enricher: Any = None, notifier: Any = None) -> Any:
    """Compose the local FastMCP registry lazily so remote-proxy entrypoints stay DuckDB-free."""
    if "mcp" in globals():
        for key, value in {"store": store, "classifier": classifier, "enricher": enricher, "notifier": notifier}.items():
            if value is not None:
                globals()[key] = value
        return globals()["mcp"]

    from mcp.server.fastmcp import FastMCP

    from ad_growth.autopilot_mcp_tools import register_autopilot_mcp_tools
    from ad_growth.brand_aff_mcp_tools import register_brand_aff_mcp_tools
    from ad_growth.brand_guard_cases_mcp import register_brand_guard_cases_mcp_tools
    from ad_growth.velocity_launch_mcp import register_velocity_launch_mcp_tools
    from ad_growth.strategy_pool_mcp import register_strategy_pool_mcp_tools
    from ad_growth.category_blitz_mcp import register_category_blitz_mcp_tools
    from ad_growth.category_projects_mcp import register_category_projects_mcp_tools
    from ad_growth.causal_mcp_tools import register_causal_mcp_tools
    from ad_growth.classifier import HighThroughputAdClassifier
    from ad_growth.data_hub_mcp_tools import register_data_hub_mcp_tools
    from ad_growth.live_radar_mcp_tools import register_live_radar_mcp_tools
    from ad_growth.mcp_catalog_bindings import register_catalog_capabilities
    from ad_growth.mcp_catalog_meta import MCP_SERVER_NAME, apply_registered_tool_metadata, validate_catalog
    from ad_growth.mcp_core_ops_tools import register_core_ops_tools
    from ad_growth.mcp_intel_admin_tools import register_intel_admin_tools
    from ad_growth.multimodal import MultimodalEnricher
    from ad_growth.notifier import GrowthAlertNotifier
    from ad_growth.storage import AdGrowthStore

    local_mcp = FastMCP(MCP_SERVER_NAME)
    local_store = store or AdGrowthStore()
    local_classifier = classifier or HighThroughputAdClassifier()
    local_enricher = enricher or MultimodalEnricher()
    local_notifier = notifier or GrowthAlertNotifier(local_store)

    globals()["mcp"] = local_mcp
    globals()["store"] = local_store
    globals()["classifier"] = local_classifier
    globals()["enricher"] = local_enricher
    globals()["notifier"] = local_notifier

    for registrar in (
        register_core_ops_tools(local_mcp, local_store),
        register_intel_admin_tools(local_mcp, local_store, local_classifier, local_enricher, local_notifier),
        register_causal_mcp_tools(local_mcp, local_store),
        register_live_radar_mcp_tools(local_mcp, local_store),
        register_data_hub_mcp_tools(local_mcp, local_store),
        register_brand_aff_mcp_tools(local_mcp, local_store),
        register_autopilot_mcp_tools(local_mcp, local_store),
        register_category_blitz_mcp_tools(local_mcp, local_store),
        register_category_projects_mcp_tools(local_mcp, local_store),
        register_brand_guard_cases_mcp_tools(local_mcp, local_store),
        register_velocity_launch_mcp_tools(local_mcp, local_store),
        register_strategy_pool_mcp_tools(local_mcp, local_store),
    ):
        globals().update(registrar)
    register_catalog_capabilities(local_mcp, local_store)

    registered_names = sorted(getattr(local_mcp._tool_manager, "_tools", {}))
    catalog_mismatches = validate_catalog(registered_names) + apply_registered_tool_metadata(local_mcp)
    if catalog_mismatches:
        raise RuntimeError(f"MCP catalog/registration mismatch: {sorted(set(catalog_mismatches))}")
    return local_mcp


def __getattr__(name: str) -> Any:
    if name in {"mcp", "store", "classifier", "enricher", "notifier"}:
        compose_local_mcp()
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _apply_stdio_toolset_filter(local_mcp: Any, argv: list[str]) -> None:
    raw = _cli_value("--toolsets", argv) or os.getenv("MCP_TOOLSETS", "")
    if not raw.strip():
        return
    from ad_growth.mcp_catalog_meta import selected_tool_names

    keep = set(selected_tool_names(raw))
    for name in list(local_mcp._tool_manager._tools):
        if name not in keep:
            del local_mcp._tool_manager._tools[name]


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if _remote_requested(args):
        from ad_growth.mcp_proxy import main as proxy_main

        return proxy_main(args)
    local_mcp = compose_local_mcp()
    _apply_stdio_toolset_filter(local_mcp, args)
    local_mcp.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
