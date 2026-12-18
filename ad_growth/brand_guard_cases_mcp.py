"""EMG-MCP v6.0.0-alpha2 tools for 9-market 7-network Brand Guard zero-click triage and 5-state case dossiers."""
from __future__ import annotations

import json
import sys
from typing import Any

from mcp.types import ToolAnnotations

from ad_growth.brand_guard_cases import (
    dispatch_brand_case_alert,
    execute_9markets_brand_sweep,
    get_brand_case_or_demo,
    ingest_ad_observation_to_case,
    list_brand_cases,
    transition_brand_case,
)
from ad_growth.brand_guard_evidence import build_v6_enforcement_dossier
from ad_growth.brand_guard_v6_rules import MOMCOZY_7_NETWORKS, NINE_MARKETS, list_9market_patrol_matrix


def _dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def register_brand_guard_cases_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register 2 Brand Guard v6 case enforcement tools (bringing total catalog 62 -> 64)."""

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @mcp.tool(
        annotations=ToolAnnotations(
            title="九国七平台品牌词零点击初筛与工单抓捕",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=True,
        )
    )
    async def triage_brand_bidding_cases_9markets(
        markets: str = "US,UK,DE,FR,CA,AU,PL,IT,ES",
        keywords: str = "",
        max_cost_usd: float = 0.0,
        allow_network: bool = False,
        observations_json: str = "",
    ) -> str:
        """执行 9 国 7 大联盟品牌词第一阶实名付费方零点击排己初筛与第二阶取证入单（受 $220 月度硬熔断与 mcp_jobs 异步工单保护）。"""
        try:
            mkt_list = [m.strip() for m in str(markets or "").split(",") if m.strip()] or list(NINE_MARKETS)
            obs = json.loads(observations_json) if str(observations_json or "").strip() else None
            if obs is not None and not isinstance(obs, list):
                return _dump({"status": "error", "message": "observations_json 必须为 JSON 数组"})
            result = await execute_9markets_brand_sweep(
                active_store(),
                markets=mkt_list,
                keywords=keywords,
                observations=obs,
                max_cost_usd=float(max_cost_usd or 0.0),
                allow_network=bool(allow_network),
            )
            return _dump(result)
        except Exception as exc:
            return _dump({"status": "error", "error_type": type(exc).__name__, "message": str(exc)})

    @mcp.tool(
        annotations=ToolAnnotations(
            title="管理品牌词五态违规工单与英文拒付证据包",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def manage_brand_violation_case_and_dossier(
        action: str = "list",
        case_id: str = "",
        market: str = "ALL",
        network: str = "ALL",
        status: str = "ALL",
        recovered_usd: float = 0.0,
        note: str = "",
        payload_json: str = "",
    ) -> str:
        """查询/流转品牌词五态工单或生成 7 大联盟官方英文拒付清退申诉函（action: list | dossier | create | transition | alert_preview）。"""
        act = str(action or "list").strip().lower()
        s = active_store()
        try:
            if act == "list":
                res = list_brand_cases(s, market=market, network=network, status=status)
                res["patrol_matrix"] = list_9market_patrol_matrix()
                res["networks"] = list(MOMCOZY_7_NETWORKS)
                return _dump(res)
            if act == "dossier":
                target_id = case_id.strip() or "CASE-202612-0018"
                case = get_brand_case_or_demo(s, target_id)
                if case is None:
                    return _dump({"status": "error", "message": f"未找到工单: {target_id}"})
                return _dump({"status": "OK", "dossier": build_v6_enforcement_dossier(case)})
            if act == "create":
                data = json.loads(payload_json or "{}")
                if not isinstance(data, dict):
                    return _dump({"status": "error", "message": "payload_json 必须为 JSON 对象"})
                return _dump(await ingest_ad_observation_to_case(s, data, allow_network=bool(data.get("allow_network"))))
            if act == "transition":
                updated = transition_brand_case(s, case_id.strip(), new_status=status, recovered_usd=recovered_usd, note=note)
                return _dump({"status": "OK", "case": updated})
            if act == "alert_preview":
                return _dump(await dispatch_brand_case_alert(s, case_id=case_id.strip(), dry_run=True))
            return _dump({"status": "error", "message": f"不支持的 action: {action}"})
        except Exception as exc:
            return _dump({"status": "error", "error_type": type(exc).__name__, "message": str(exc)})

    return {
        "triage_brand_bidding_cases_9markets": triage_brand_bidding_cases_9markets,
        "manage_brand_violation_case_and_dossier": manage_brand_violation_case_and_dossier,
    }
