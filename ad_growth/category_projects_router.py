"""FastAPI router for multi-category strategic profiles and official search-ad payer whitelist."""
from __future__ import annotations

import sys
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ad_growth.category_projects import (
    delete_official_payer,
    get_category_project,
    is_verified_official_payer,
    list_category_projects,
    list_official_payers,
    upsert_category_project,
    upsert_official_payer,
)
from ad_growth.security import get_current_user


class CategoryUpsertBody(BaseModel):
    category_id: str = Field(min_length=2, max_length=63)
    display_name: str = Field(min_length=1, max_length=80)
    own_flagship_skus: list[dict[str, Any]] | None = None
    direct_rivals: list[dict[str, Any]] | None = None
    reference_rivals: list[dict[str, Any]] | None = None
    strategy_redlines: dict[str, Any] | None = None


class CategoryPatchBody(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    own_flagship_skus: list[dict[str, Any]] | None = None
    direct_rivals: list[dict[str, Any]] | None = None
    reference_rivals: list[dict[str, Any]] | None = None
    strategy_redlines: dict[str, Any] | None = None


class OfficialPayerBody(BaseModel):
    payer_id: str | None = Field(default=None, max_length=63)
    payer_name: str = Field(min_length=1, max_length=160)
    payer_name_en: str = Field(default="", max_length=160)
    registered_location: str = Field(default="", max_length=32)
    platform: str = "ALL"
    authorization_type: str = "OFFICIAL_SELF"
    allowed_domains: list[str] = Field(default_factory=lambda: ["momcozy.com"])
    notes: str = ""


def _require_operator_or_admin(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not user or user.get("role") not in {"operator", "admin"}:
        raise HTTPException(status_code=403, detail="Modifying category profiles or payer whitelist requires operator or admin role")
    return user


def build_category_projects_router(default_store: Any) -> APIRouter:
    router = APIRouter(prefix="/api/v6", tags=["v6-category-projects"])

    def active_store() -> Any:
        app_mod = sys.modules.get("app")
        return getattr(app_mod, "store", default_store) if app_mod is not None else default_store

    @router.get("/categories")
    async def api_list_categories() -> dict[str, Any]:
        categories = list_category_projects(active_store())
        return {
            "categories": categories,
            "count": len(categories),
            "overview_option": {"category_id": "ALL", "display_name": "全品类总览 (32)", "total_rivals": 32},
        }

    @router.get("/categories/{category_id}")
    async def api_get_category(category_id: str) -> dict[str, Any]:
        project = get_category_project(category_id, active_store())
        if not project:
            raise HTTPException(status_code=404, detail="category_id not found")
        return {"category": project}

    @router.post("/categories")
    async def api_create_or_upsert_category(body: CategoryUpsertBody, request: Request) -> dict[str, Any]:
        _require_operator_or_admin(request)
        try:
            saved = upsert_category_project(body.model_dump(exclude_none=True), active_store())
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "saved", "category": saved}

    @router.put("/categories/{category_id}")
    async def api_update_category(category_id: str, body: CategoryPatchBody, request: Request) -> dict[str, Any]:
        _require_operator_or_admin(request)
        existing = get_category_project(category_id, active_store())
        payload = body.model_dump(exclude_none=True)
        payload["category_id"] = category_id
        if "display_name" not in payload:
            if not existing:
                raise HTTPException(status_code=404, detail="category_id not found")
            payload["display_name"] = existing["display_name"]
        try:
            saved = upsert_category_project(payload, active_store())
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "updated", "category": saved}

    @router.get("/official-payers")
    async def api_list_official_payers(
        check_payer: str | None = Query(default=None, max_length=160),
        payer_country: str | None = Query(default=None, max_length=64),
        domain: str | None = Query(default=None, max_length=255),
        platform: str = Query(default="ALL", max_length=20),
    ) -> dict[str, Any]:
        st = active_store()
        payers = list_official_payers(st)
        out: dict[str, Any] = {"payers": payers, "count": len(payers)}
        if check_payer is not None:
            out["verification"] = {
                "payer_name": check_payer,
                "payer_country": payer_country,
                "domain": domain,
                "platform": platform,
                "is_verified_official": is_verified_official_payer(check_payer, domain=domain, payer_country=payer_country, platform=platform, store=st),
            }
        return out

    @router.post("/official-payers")
    async def api_upsert_official_payer(body: OfficialPayerBody, request: Request) -> dict[str, Any]:
        _require_operator_or_admin(request)
        try:
            saved = upsert_official_payer(body.model_dump(exclude_none=True), active_store())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "saved", "payer": saved}

    @router.delete("/official-payers/{payer_id}")
    async def api_delete_official_payer(payer_id: str, request: Request) -> dict[str, Any]:
        _require_operator_or_admin(request)
        deleted = delete_official_payer(payer_id, active_store())
        if not deleted:
            raise HTTPException(status_code=404, detail="payer_id not found")
        return {"status": "deleted", "payer_id": payer_id}

    return router
