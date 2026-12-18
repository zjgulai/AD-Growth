"""FastAPI router for v4.6 data hub: catalog/cost/inspect/policy/run/social-voc-ingest/purge-cache + /tools page."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictFloat, StrictInt

from ad_growth import credential_vault as vault
from ad_growth import data_hub_store as hub
from ad_growth.data_catalog import calculate_acquisition_cost_comparison
from ad_growth.data_router import discover_connectors, execute_routed_collection, ingest_free_youtube_reddit_to_voc_pack, inspect_connector_run
from ad_growth.security import get_current_user

BASE_DIR = Path(__file__).resolve().parent.parent


class CredentialSaveRequest(BaseModel):
    key_name: str
    secret: str = Field(min_length=1, max_length=4096)


class InspectRequest(BaseModel):
    connector_id: str
    planned_calls: StrictInt = Field(default=20, ge=1, le=500)
    expected_results_per_call: StrictInt = Field(default=20, ge=1, le=200)
    eu_countries: Any = "DE"


class PolicyPatchRequest(BaseModel):
    max_cost_zero_lock: bool | None = None
    allow_monid_paid_wallet: bool | None = None
    per_run_cap_usd: StrictFloat | None = Field(default=None, ge=0.0, le=1000.0)
    daily_workspace_cap_usd: StrictFloat | None = Field(default=None, ge=0.0, le=10000.0)
    monthly_workspace_cap_usd: StrictFloat | None = Field(default=None, ge=0.0, le=100000.0)
    cache_ttl_days: StrictInt | None = Field(default=None, ge=1, le=90)


class RunRequest(BaseModel):
    scenario: str = "social_video_voc"
    target_query: str = "Momcozy M9 vs Eufy S1"
    market: str = "NA"
    max_cost_usd: StrictFloat = Field(default=0.0, ge=0.0, le=1000.0)
    connector_id: str = ""
    planned_calls: StrictInt = Field(default=1, ge=1, le=50)


class VocIngestRequest(BaseModel):
    topic_or_competitor: str = "Eufy S1 Pro wearable pump"
    market: str = "NA"
    channel: str = "shopify_dtc"


class CostCalcRequest(BaseModel):
    ads_count: StrictInt = Field(default=400, ge=0, le=100000)
    lp_pages: StrictInt = Field(default=40, ge=0, le=10000)
    yt_videos: StrictInt = Field(default=20, ge=0, le=5000)
    reddit_threads: StrictInt = Field(default=15, ge=0, le=5000)
    amazon_reviews: StrictInt = Field(default=200, ge=0, le=100000)


def build_data_hub_router(store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @router.get("/tools")
    async def tools_page() -> FileResponse:
        return FileResponse(BASE_DIR / "static" / "tools.html")

    @router.get("/api/v4/credentials")
    async def api_credentials_list(request: Request) -> dict[str, Any]:
        user = get_current_user(request) or {"role": "guest", "username": "anonymous"}
        return vault.list_provider_credentials(active_store(), role=str(user.get("role") or "guest"))

    @router.put("/api/v4/credentials")
    async def api_credentials_save(req: CredentialSaveRequest, request: Request) -> dict[str, Any]:
        user = get_current_user(request) or {"username": "unknown"}
        try:
            return vault.save_provider_credential(active_store(), req.key_name, req.secret, updated_by=str(user.get("username") or "unknown"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.delete("/api/v4/credentials/{key_name}")
    async def api_credentials_delete(key_name: str) -> dict[str, Any]:
        try:
            vault.delete_provider_credential(active_store(), key_name)
            return {"key_name": key_name, "cleared": True, "source": vault.credential_source(active_store(), key_name)}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/api/v4/credentials/{key_name}/verify")
    async def api_credentials_verify(key_name: str, allow_paid_probe: bool = False) -> dict[str, Any]:
        try:
            return await vault.verify_provider_key(active_store(), key_name, allow_paid_probe=allow_paid_probe)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/api/v4/data-hub/catalog")
    async def api_data_hub_catalog(scenario: str = "all", tier: str = "all") -> dict[str, Any]:
        return discover_connectors(active_store(), scenario=scenario, tier=tier)

    @router.post("/api/v4/data-hub/calculate-cost")
    async def api_data_hub_calculate_cost(req: CostCalcRequest) -> dict[str, Any]:
        return calculate_acquisition_cost_comparison(
            ads_count=req.ads_count, lp_pages=req.lp_pages, yt_videos=req.yt_videos,
            reddit_threads=req.reddit_threads, amazon_reviews=req.amazon_reviews,
        )

    @router.post("/api/v4/data-hub/inspect")
    async def api_data_hub_inspect(req: InspectRequest) -> dict[str, Any]:
        try:
            return inspect_connector_run(active_store(), req.connector_id, req.planned_calls, req.expected_results_per_call, req.eu_countries)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/api/v4/data-hub/policy")
    async def api_data_hub_policy_get() -> dict[str, Any]:
        s = active_store()
        return {**hub.get_policy(s), "spend_today_usd": hub.spend_today_usd(s), "spend_month_usd": hub.spend_month_usd(s), "cost_summary": hub.cost_summary(s)}

    @router.put("/api/v4/data-hub/policy")
    async def api_data_hub_policy_put(req: PolicyPatchRequest) -> dict[str, Any]:
        patch = {k: v for k, v in req.model_dump().items() if v is not None}
        if not patch:
            raise HTTPException(status_code=400, detail="at least one policy field is required")
        return hub.update_policy(active_store(), patch)

    @router.post("/api/v4/data-hub/run")
    async def api_data_hub_run(req: RunRequest) -> dict[str, Any]:
        try:
            return await execute_routed_collection(
                active_store(), req.scenario, req.target_query, market=req.market,
                max_cost_usd=req.max_cost_usd, connector_id=req.connector_id, planned_calls=req.planned_calls,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/api/v4/data-hub/social-voc-ingest")
    async def api_data_hub_voc_ingest(req: VocIngestRequest) -> dict[str, Any]:
        try:
            return await ingest_free_youtube_reddit_to_voc_pack(active_store(), req.topic_or_competitor, market=req.market, channel=req.channel)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/api/v4/data-hub/purge-cache")
    async def api_data_hub_purge_cache() -> dict[str, Any]:
        store_ref = active_store()
        purged = hub.purge_expired_raw_cache(store_ref, ttl_days=hub.get_policy(store_ref)["cache_ttl_days"])
        return {"status": "ok", "purged_entries": purged}

    return router
