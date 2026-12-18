"""FastAPI router for AD-Growth v6.0.0-alpha2 Brand Guard 9-Market 7-Platform 5-State Cases."""
from __future__ import annotations

import sys
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from ad_growth import data_hub_store as hub
from ad_growth.brand_guard_cases import (
    CASE_STATES,
    dispatch_brand_case_alert,
    execute_9markets_brand_sweep,
    export_brand_cases_csv,
    get_brand_case_or_demo,
    ingest_ad_observation_to_case,
    list_brand_cases,
    transition_brand_case,
)
from ad_growth.brand_guard_evidence import build_v6_enforcement_dossier
from ad_growth.brand_guard_v6_rules import MOMCOZY_7_NETWORKS, NINE_MARKETS, list_9market_patrol_matrix
from ad_growth.security import get_current_user
from ad_growth.workspace_slots import current_slot, reset_current_slot, resolve_request_slot, set_current_slot


class CaseCreateRequest(BaseModel):
    market: str = "US"
    keyword: str = "momcozy"
    position: int = Field(default=1, ge=1, le=20)
    ad_slot_type: str = "text_ad"
    display_domain: str = "www.momcozy.com"
    ad_url: str = Field(default="", max_length=16384)
    final_url: str = Field(default="", max_length=16384)
    headline: str = "Momcozy Official Store"
    price_text: str = ""
    benchmark_price_usd: float = Field(default=0.0, ge=0.0, le=5000.0)
    verified_payer_name: str = ""
    verified_payer_country: str = ""
    sub_id: str = ""
    note: str = ""
    allow_network: bool = False
    allow_headless_browser: bool = False


class NineMarketSweepRequest(BaseModel):
    markets: list[str] = Field(default_factory=lambda: list(NINE_MARKETS))
    keywords: str = ""
    max_cost_usd: float = Field(default=0.0, ge=0.0, le=220.0)
    allow_network: bool = False
    observations: list[dict[str, Any]] | None = None


class CaseTransitionRequest(BaseModel):
    status: str
    recovered_usd: float | None = Field(default=None, ge=0.0, le=1000000.0)
    note: str = ""


class CaseAlertRequest(BaseModel):
    case_id: str = ""
    webhook_url: str = ""
    dry_run: bool = True


def _require_writer(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not user or user.get("role") not in {"operator", "admin"}:
        raise HTTPException(status_code=403, detail="guest 为只读角色，品牌词执法建单与状态流转仅限 operator 或 admin")
    return user


def build_brand_guard_cases_router(store: Any) -> APIRouter:
    router = APIRouter(prefix="/api/v6/brand-cases", tags=["v6-brand-guard-cases"])

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @router.get("/summary")
    async def api_brand_cases_summary(
        market: str = "ALL", network: str = "ALL", status: str = "ALL", severity: str = "ALL",
    ) -> dict[str, Any]:
        s = active_store()
        policy = hub.get_policy(s)
        listing = list_brand_cases(s, market=market, network=network, status=status, severity=severity)
        return {
            **listing,
            "patrol_matrix": list_9market_patrol_matrix(),
            "networks": list(MOMCOZY_7_NETWORKS),
            "monthly_budget": {
                "spend_month_usd": hub.spend_month_usd(s),
                "monthly_workspace_cap_usd": policy["monthly_workspace_cap_usd"],
            },
        }

    @router.post("/triage-create")
    async def api_brand_case_triage_create(req: CaseCreateRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        try:
            return await ingest_ad_observation_to_case(
                active_store(),
                req.model_dump(),
                allow_network=req.allow_network,
                allow_headless_browser=req.allow_headless_browser,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/sweep-9markets")
    async def api_brand_cases_sweep_9markets(req: NineMarketSweepRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        try:
            return await execute_9markets_brand_sweep(
                active_store(),
                markets=req.markets,
                keywords=req.keywords,
                observations=req.observations,
                max_cost_usd=req.max_cost_usd,
                allow_network=req.allow_network,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/{case_id}/transition")
    async def api_brand_case_transition(case_id: str, req: CaseTransitionRequest, request: Request) -> dict[str, Any]:
        _require_writer(request)
        try:
            case = transition_brand_case(
                active_store(), case_id, new_status=req.status, recovered_usd=req.recovered_usd, note=req.note,
            )
            return {"status": "OK", "case": case, "states": CASE_STATES}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/{case_id}/dossier")
    async def api_brand_case_dossier(
        case_id: str, format: str = Query(default="json"), workspace: str = Query(default=""),
    ) -> Response:
        slot = resolve_request_slot(workspace) if workspace.strip() else current_slot()
        tok = set_current_slot(slot)
        try:
            case = get_brand_case_or_demo(active_store(), case_id)
            if case is None or case.get("workspace_slot") != slot:
                raise HTTPException(status_code=404, detail=f"当前工作区 ({slot}) 未找到工单 {case_id}")
            dossier = build_v6_enforcement_dossier(case, slot=slot)
        finally:
            reset_current_slot(tok)
        if format.lower() == "html":
            return HTMLResponse(content=dossier["printable_html"], headers={"X-ADG-Workspace": slot})
        from fastapi.responses import JSONResponse
        return JSONResponse(content=dossier, headers={"X-ADG-Workspace": slot})

    @router.get("/export-csv")
    async def api_brand_cases_export_csv(workspace: str = Query(default="")) -> Response:
        slot = resolve_request_slot(workspace) if workspace.strip() else current_slot()
        tok = set_current_slot(slot)
        try:
            payload = export_brand_cases_csv(active_store())
        finally:
            reset_current_slot(tok)
        return Response(
            content=payload,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="brand_guard_cases_{slot}.csv"',
                "X-ADG-Workspace": slot,
            },
        )

    @router.post("/alert")
    async def api_brand_cases_alert(req: CaseAlertRequest, request: Request) -> dict[str, Any]:
        user = _require_writer(request)
        if not req.dry_run and user.get("role") != "admin":
            raise HTTPException(status_code=403, detail="外发实时 Webhook 告警仅限 admin 角色，operator 请使用 dry_run 预览")
        try:
            return await dispatch_brand_case_alert(
                active_store(), case_id=req.case_id, webhook_url=req.webhook_url, dry_run=req.dry_run,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return router
