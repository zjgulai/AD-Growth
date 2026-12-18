"""EMG-MCP v6.0.0-rc1 tools for Category Search Keyword Pool Dislocation & 12-Group Strategy Delivery (66 -> 68 tools)."""
from __future__ import annotations

import json
import sys
from typing import Any

from mcp.types import ToolAnnotations

from ad_growth.creative_velocity import resolve_velocity_category
from ad_growth.keyword_pool_intel import (
    _analyze_uploaded_pool,
    analyze_category_keyword_pool,
    ingest_keyword_pool_csvs,
    parse_google_csv_rows,
)
from ad_growth.strategy_delivery_v6 import (
    analyze_dedup_funnel_and_creative_gaps,
    build_dual_path_strategy_and_12groups,
    export_12group_wordlist_csv,
    push_strategy_draft_to_ad_agent_staging,
)
from ad_growth.workspace_slots import current_slot


def _dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def register_strategy_pool_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register 2 v6.0.0-rc1 Search Pool & Strategy Delivery tools (bringing total catalog 66 -> 68)."""

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @mcp.tool(
        annotations=ToolAnnotations(
            title="分析品类搜索词池季节曲线与Google-Meta搜投错位矩阵",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def analyze_category_search_pool_and_dislocation(
        category_id: str = "baby_monitor_bm04",
        kp_csv_text: str = "",
        search_terms_csv_text: str = "",
        persist: bool = False,
    ) -> str:
        """解析 Google Keyword Planner 与自有搜索词 CSV（支持内联直传或读取当前槽位快照），输出 12 个月季节峰谷比、品牌词占比、Google 月搜 vs Meta 在投错位表与老机塌方换购池。"""
        s = active_store()
        try:
            cid = resolve_velocity_category(category_id)
            has_inline = bool(str(kp_csv_text or "").strip() or str(search_terms_csv_text or "").strip())
            if has_inline and persist:
                return _dump(
                    ingest_keyword_pool_csvs(
                        s,
                        category_id=cid,
                        kp_raw=kp_csv_text if str(kp_csv_text or "").strip() else None,
                        search_terms_raw=search_terms_csv_text if str(search_terms_csv_text or "").strip() else None,
                    )
                )
            if has_inline:
                kp_rows = parse_google_csv_rows(kp_csv_text) if str(kp_csv_text or "").strip() else []
                st_rows = parse_google_csv_rows(search_terms_csv_text) if str(search_terms_csv_text or "").strip() else []
                return _dump(_analyze_uploaded_pool(s, current_slot(), cid, kp_rows, st_rows))
            return _dump(analyze_category_keyword_pool(s, category_id=cid))
        except Exception as exc:
            return _dump({"status": "error", "error_type": type(exc).__name__, "message": str(exc)})

    @mcp.tool(
        annotations=ToolAnnotations(
            title="导出12组Google投放词单与分价位双路径策略及AD-Agent草案",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def export_category_12group_wordlist_and_strategy(
        action: str = "summary",
        category_id: str = "baby_monitor_bm04",
        lp_rows_json: str = "",
        own_creatives_json: str = "",
        staging_subdir: str = "",
        dry_run: bool = True,
    ) -> str:
        """执行归一化落地页去重 5 漏斗统计、自有素材卖点缺口审计、12 组 Google Ads Editor 标准词单生成（含合规否定词墙）或推送 AD-Agent staging 草案。"""
        act = str(action or "summary").strip().lower()
        s = active_store()
        try:
            cid = resolve_velocity_category(category_id)
            if act == "summary":
                lp_rows = json.loads(lp_rows_json) if str(lp_rows_json or "").strip() else None
                own_creatives = json.loads(own_creatives_json) if str(own_creatives_json or "").strip() else None
                plan = build_dual_path_strategy_and_12groups(s, category_id=cid)
                if lp_rows is not None or own_creatives is not None:
                    plan["funnel_audit"] = analyze_dedup_funnel_and_creative_gaps(
                        s, category_id=cid, lp_rows=lp_rows, own_creatives=own_creatives,
                    )
                return _dump(plan)
            if act == "export_csv":
                csv_text = export_12group_wordlist_csv(s, category_id=cid).decode("utf-8-sig")
                return _dump({"status": "OK", "category_id": cid, "workspace_slot": current_slot(), "csv_preview": csv_text})
            if act == "push_staging":
                return _dump(
                    push_strategy_draft_to_ad_agent_staging(
                        s, category_id=cid, staging_subdir=staging_subdir, dry_run=bool(dry_run),
                    )
                )
            return _dump({"status": "error", "message": f"不支持的 action: {action}"})
        except Exception as exc:
            return _dump({"status": "error", "error_type": type(exc).__name__, "message": str(exc)})

    return {
        "analyze_category_search_pool_and_dislocation": analyze_category_search_pool_and_dislocation,
        "export_category_12group_wordlist_and_strategy": export_category_12group_wordlist_and_strategy,
    }
