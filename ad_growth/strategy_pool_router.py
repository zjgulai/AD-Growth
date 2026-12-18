"""FastAPI router for AD-Growth v6.0.0-rc1 Search Keyword Pool & Strategy Delivery Cabin
(/api/v6/keyword-pool/* & /api/v6/strategy-delivery/*).
"""
from __future__ import annotations

import sys
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field

from ad_growth.creative_velocity import resolve_velocity_category
from ad_growth.keyword_pool_intel import (
    analyze_category_keyword_pool,
    ingest_keyword_pool_csvs,
    reset_keyword_pool_snapshot,
)
from ad_growth.security import get_current_user
from ad_growth.strategy_delivery_v6 import (
    analyze_dedup_funnel_and_creative_gaps,
    build_dual_path_strategy_and_12groups,
    export_12group_wordlist_csv,
    push_strategy_draft_to_ad_agent_staging,
)
from ad_growth.workspace_slots import current_slot, reset_current_slot, resolve_request_slot, set_current_slot

MAX_CSV_BYTES = 10 * 1024 * 1024


class KeywordPoolResetRequest(BaseModel):
    category_id: str = "baby_monitor_bm04"


class StrategyBriefRequest(BaseModel):
    category_id: str = "baby_monitor_bm04"
    lp_rows: list[dict[str, Any]] | None = None
    own_creatives: list[str] | None = None


class PushAdAgentStrategyRequest(BaseModel):
    category_id: str = "baby_monitor_bm04"
    staging_subdir: str = Field(default="", max_length=160)
    dry_run: bool = False


def _require_writer(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not user or user.get("role") not in {"operator", "admin"}:
        raise HTTPException(status_code=403, detail="guest 为只读角色，词池导入与知识库草案推送仅限 operator 或 admin")
    return user


def build_strategy_pool_router(store: Any) -> APIRouter:
    router = APIRouter(prefix="/api/v6", tags=["v6-keyword-pool-strategy"])

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @router.get("/keyword-pool/summary")
    async def api_keyword_pool_summary(category_id: str = "baby_monitor_bm04") -> dict[str, Any]:
        s = active_store()
        try:
            pool = analyze_category_keyword_pool(s, category_id=category_id)
            strategy = build_dual_path_strategy_and_12groups(s, category_id=category_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {**pool, "strategy_delivery": strategy}

    @router.post("/keyword-pool/upload-csv")
    async def api_keyword_pool_upload_csv(
        request: Request,
        category_id: str = Form(default="baby_monitor_bm04"),
        kp_file: UploadFile | None = File(default=None),
        search_terms_file: UploadFile | None = File(default=None),
        file: UploadFile | None = File(default=None),
    ) -> dict[str, Any]:
        _require_writer(request)
        primary_kp = kp_file or file
        if primary_kp is None and search_terms_file is None:
            raise HTTPException(status_code=400, detail="请至少上传 Google Keyword Planner 词表或自有搜索词报告 CSV")
        kp_raw: bytes | None = None
        st_raw: bytes | None = None
        if primary_kp is not None:
            kp_raw = await primary_kp.read(MAX_CSV_BYTES + 1)
            if len(kp_raw) > MAX_CSV_BYTES:
                raise HTTPException(status_code=413, detail="单个词表 CSV 文件不得超过 10MB")
        if search_terms_file is not None:
            st_raw = await search_terms_file.read(MAX_CSV_BYTES + 1)
            if len(st_raw) > MAX_CSV_BYTES:
                raise HTTPException(status_code=413, detail="单个搜索词报告 CSV 文件不得超过 10MB")
        try:
            s = active_store()
            res = ingest_keyword_pool_csvs(s, category_id=category_id, kp_raw=kp_raw, search_terms_raw=st_raw)
            res["strategy_delivery"] = build_dual_path_strategy_and_12groups(s, category_id=category_id)
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/keyword-pool/reset")
    async def api_keyword_pool_reset(req: KeywordPoolResetRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        return reset_keyword_pool_snapshot(active_store(), category_id=req.category_id)

    @router.get("/strategy-delivery/summary")
    async def api_strategy_delivery_summary(category_id: str = "baby_monitor_bm04") -> dict[str, Any]:
        try:
            return build_dual_path_strategy_and_12groups(active_store(), category_id=category_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/strategy-delivery/brief")
    async def api_strategy_delivery_brief(req: StrategyBriefRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        s = active_store()
        try:
            funnel = analyze_dedup_funnel_and_creative_gaps(
                s, category_id=req.category_id, lp_rows=req.lp_rows, own_creatives=req.own_creatives,
            )
            plan = build_dual_path_strategy_and_12groups(s, category_id=req.category_id)
            plan["funnel_audit"] = funnel
            return plan
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/strategy-delivery/export-12groups-csv")
    async def api_export_12groups_csv(
        category_id: str = "baby_monitor_bm04",
        workspace: str = Query(default=""),
    ) -> Response:
        slot = resolve_request_slot(workspace) if workspace.strip() else current_slot()
        cid = resolve_velocity_category(category_id)
        tok = set_current_slot(slot)
        try:
            payload = export_12group_wordlist_csv(active_store(), category_id=cid)
        finally:
            reset_current_slot(tok)
        return Response(
            content=payload,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="google_ads_12groups_{slot}_{cid}.csv"',
                "X-ADG-Workspace": slot,
            },
        )

    @router.post("/strategy-delivery/push-ad-agent")
    async def api_push_strategy_to_ad_agent(req: PushAdAgentStrategyRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        try:
            return push_strategy_draft_to_ad_agent_staging(
                active_store(),
                category_id=req.category_id,
                staging_subdir=req.staging_subdir,
                dry_run=req.dry_run,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
