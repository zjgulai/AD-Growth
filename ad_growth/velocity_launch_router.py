"""FastAPI router for AD-Growth v6.0.0-beta1 Creative Velocity (/api/v6/velocity/*)
and Dual-Source Product Launch Radar (/api/v6/launch-radar/*).
"""
from __future__ import annotations

import sys
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field

from ad_growth import data_hub_store as hub
from ad_growth.creative_velocity import (
    analyze_creative_velocity,
    ingest_competitor_ad_csv,
    ingest_competitor_ad_snapshots,
    resolve_velocity_category,
)
from ad_growth.product_launch_radar import (
    build_intercept_keyword_pack,
    dispatch_launch_feishu_brief,
    export_intercept_keywords_csv,
    list_product_launches,
    scan_competitor_launches,
)
from ad_growth.security import get_current_user
from ad_growth.workspace_slots import current_slot, reset_current_slot, resolve_request_slot, set_current_slot

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


class VelocityIngestRequest(BaseModel):
    category_id: str = "baby_monitor_bm04"
    cadence: str = "weekly"
    replace_category: bool = False
    rows: list[dict[str, Any]] = Field(default_factory=list)


class LaunchScanRequest(BaseModel):
    category_id: str = "baby_monitor_bm04"
    targets: list[dict[str, Any]] | None = None
    use_exa: bool = False
    max_cost_usd: float = Field(default=0.0, ge=0.0, le=15.0)


class LaunchFeishuPushRequest(BaseModel):
    category_id: str = "baby_monitor_bm04"
    launch_id: str = ""
    target_group: str = "merchandising"
    webhook_url: str = ""
    dry_run: bool = True


def _require_writer(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not user or user.get("role") not in {"operator", "admin"}:
        raise HTTPException(status_code=403, detail="guest 为只读角色，快照录入与新品增量探测仅限 operator 或 admin")
    return user


def build_velocity_launch_router(store: Any) -> APIRouter:
    router = APIRouter(prefix="/api/v6", tags=["v6-velocity-launch-radar"])

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    def _budget_snapshot(s: Any) -> dict[str, Any]:
        pol = hub.get_policy(s)
        return {
            "spend_today_usd": hub.spend_today_usd(s),
            "daily_workspace_cap_usd": min(15.0, float(pol.get("daily_workspace_cap_usd", 15.0))),
            "spend_month_usd": hub.spend_month_usd(s),
            "monthly_workspace_cap_usd": float(pol.get("monthly_workspace_cap_usd", 220.0)),
        }

    @router.get("/velocity/summary")
    async def api_velocity_summary(
        category_id: str = "baby_monitor_bm04", cadence: str = "weekly",
    ) -> dict[str, Any]:
        s = active_store()
        try:
            vel = analyze_creative_velocity(s, category_id=category_id, cadence=cadence)
            launches = list_product_launches(s, category_id=category_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {**vel, "launch_radar": launches, "budget": _budget_snapshot(s)}

    @router.post("/velocity/ingest")
    async def api_velocity_ingest(req: VelocityIngestRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        try:
            return ingest_competitor_ad_snapshots(
                active_store(), req.rows, category_id=req.category_id, cadence=req.cadence, replace_category=req.replace_category,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/velocity/upload-csv")
    async def api_velocity_upload_csv(
        request: Request,
        file: UploadFile = File(...),
        category_id: str = Form(default="baby_monitor_bm04"),
        cadence: str = Form(default="weekly"),
    ) -> dict[str, Any]:
        _require_writer(request)
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(raw) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="快照 CSV 大小不得超过 5MB")
        try:
            return ingest_competitor_ad_csv(active_store(), raw, category_id=category_id, cadence=cadence)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/launch-radar/summary")
    async def api_launch_radar_summary(category_id: str = "baby_monitor_bm04") -> dict[str, Any]:
        s = active_store()
        return {**list_product_launches(s, category_id=category_id), "budget": _budget_snapshot(s)}

    @router.post("/launch-radar/scan")
    async def api_launch_radar_scan(req: LaunchScanRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        try:
            return await scan_competitor_launches(
                active_store(), category_id=req.category_id, targets=req.targets, use_exa=req.use_exa, max_cost_usd=req.max_cost_usd,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/launch-radar/intercept-keywords")
    async def api_launch_intercept_keywords(
        category_id: str = "baby_monitor_bm04", launch_id: str = "", workspace: str = Query(default=""),
    ) -> Response:
        from fastapi.responses import JSONResponse
        slot = resolve_request_slot(workspace) if workspace.strip() else current_slot()
        tok = set_current_slot(slot)
        try:
            pack = build_intercept_keyword_pack(active_store(), category_id=category_id, launch_id=launch_id)
        finally:
            reset_current_slot(tok)
        return JSONResponse(content=pack, headers={"X-ADG-Workspace": slot})

    @router.get("/launch-radar/export-keywords-csv")
    async def api_launch_export_keywords_csv(
        category_id: str = "baby_monitor_bm04", launch_id: str = "", workspace: str = Query(default=""),
    ) -> Response:
        slot = resolve_request_slot(workspace) if workspace.strip() else current_slot()
        cid = resolve_velocity_category(category_id)
        tok = set_current_slot(slot)
        try:
            payload = export_intercept_keywords_csv(active_store(), category_id=cid, launch_id=launch_id)
        finally:
            reset_current_slot(tok)
        return Response(
            content=payload,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="intercept_keywords_{slot}_{cid}.csv"',
                "X-ADG-Workspace": slot,
            },
        )

    @router.post("/launch-radar/feishu-push")
    async def api_launch_feishu_push(req: LaunchFeishuPushRequest, request: Request) -> dict[str, Any]:
        user = _require_writer(request)
        if not req.dry_run and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="实时外发飞书群 Webhook 仅限 admin 角色，operator 请使用安全预览")
        try:
            return await dispatch_launch_feishu_brief(
                active_store(), category_id=req.category_id, launch_id=req.launch_id,
                target_group=req.target_group, webhook_url=req.webhook_url, dry_run=req.dry_run,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
