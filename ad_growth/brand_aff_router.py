"""FastAPI transport boundary for v4.8 Brand Guard and Competitor Aff intelligence."""
from __future__ import annotations

import sys
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field, StrictFloat, StrictInt

from ad_growth.brand_aff_service import (
    MAX_INLINE_CSV_BYTES,
    brand_guard_summary,
    competitor_aff_summary,
    scan_brand_guard,
    scan_competitor_aff,
)
from ad_growth.brand_aff_exports import brand_evidence_csv_text, sample_csv_text
from ad_growth.brand_aff_store import AFF_TABLE, BRAND_TABLE, reset_snapshot
from ad_growth.brand_bidding_guard import uncloak_redirect_chain
from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer


class BrandScanRequest(BaseModel):
    market: str = "US"
    keywords: str = ""
    max_cost_usd: StrictFloat = 0.0
    provider: str = "auto"
    allow_network: bool = False


class UncloakRequest(BaseModel):
    url: str
    allow_network: bool = False
    max_hops: StrictInt = Field(default=8, ge=1, le=8)


class CompetitorAffScanRequest(BaseModel):
    market: str = "NA"
    max_cost_usd: StrictFloat = 0.0
    include_monid_zero_cost: bool = True
    include_serp: bool = True
    refresh: bool = True


class PoachBriefRequest(BaseModel):
    competitor: str = "Eufy"
    publisher_name: str = ""
    publisher_domain_or_channel: str = ""
    channel_type: str = "EDITORIAL_AUTHORITY"
    market: str = "NA"
    monthly_traffic_or_views: StrictFloat = 0
    comp_comm_pct: StrictFloat = 0.0
    discount_pct: StrictFloat = 0.0
    promo_code: str = ""
    rank_position_in_article: StrictInt = 0
    momcozy_present: bool = False
    momcozy_rank: StrictInt = 0
    planned_fan_discount_pct: StrictFloat = 10.0


async def _read_csv_upload(file: UploadFile, label: str) -> str:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail=f"{label} only accepts .csv files")
    raw = await file.read(MAX_INLINE_CSV_BYTES + 1)
    if len(raw) > MAX_INLINE_CSV_BYTES:
        raise HTTPException(status_code=413, detail=f"{label} CSV exceeds the 10MB safety limit")
    return raw.decode("utf-8-sig", errors="replace")


def _value_error(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


def build_brand_aff_router(store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @router.get("/api/v4/brand-guard/summary")
    async def api_v4_brand_guard_summary() -> dict[str, Any]:
        return brand_guard_summary(active_store())

    @router.post("/api/v4/brand-guard/scan")
    async def api_v4_brand_guard_scan(req: BrandScanRequest) -> dict[str, Any]:
        try:
            return await scan_brand_guard(active_store(), market=req.market, keywords=req.keywords, max_cost_usd=req.max_cost_usd, provider=req.provider, allow_network=req.allow_network)
        except ValueError as exc:
            raise _value_error(exc) from exc

    @router.post("/api/v4/brand-guard/uncloak")
    async def api_v4_brand_guard_uncloak(req: UncloakRequest) -> dict[str, Any]:
        try:
            return await uncloak_redirect_chain(req.url, max_hops=req.max_hops, allow_network=req.allow_network)
        except ValueError as exc:
            raise _value_error(exc) from exc

    @router.post("/api/v4/brand-guard/upload-csv")
    async def api_v4_brand_guard_upload(file: UploadFile = File(...)) -> dict[str, Any]:
        text = await _read_csv_upload(file, "Brand Guard")
        try:
            return await scan_brand_guard(active_store(), csv_text=text, source_filename=file.filename or "upload.csv")
        except ValueError as exc:
            raise _value_error(exc) from exc

    @router.post("/api/v4/brand-guard/reset")
    async def api_v4_brand_guard_reset() -> dict[str, Any]:
        return reset_snapshot(active_store(), BRAND_TABLE)

    @router.get("/api/v4/brand-guard/sample-csv")
    async def api_v4_brand_guard_sample() -> PlainTextResponse:
        return PlainTextResponse(sample_csv_text("brand"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="sample_brand_guard_serp.csv"'})

    @router.get("/api/v4/brand-guard/export-evidence-csv")
    async def api_v4_brand_guard_export_evidence() -> Response:
        summary = brand_guard_summary(active_store())
        text = brand_evidence_csv_text(summary.get("incidents") or [])
        return Response(content=b"\xef\xbb\xbf" + text.encode("utf-8"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="brand_guard_evidence.csv"'})

    @router.get("/api/v4/competitor-aff/summary")
    async def api_v4_competitor_aff_summary() -> dict[str, Any]:
        return competitor_aff_summary(active_store())

    @router.post("/api/v4/competitor-aff/scan")
    async def api_v4_competitor_aff_scan(req: CompetitorAffScanRequest) -> dict[str, Any]:
        try:
            return await scan_competitor_aff(active_store(), market=req.market, max_cost_usd=req.max_cost_usd, refresh=req.refresh, include_monid_zero_cost=req.include_monid_zero_cost, include_serp=req.include_serp)
        except ValueError as exc:
            raise _value_error(exc) from exc

    @router.post("/api/v4/competitor-aff/upload-csv")
    async def api_v4_competitor_aff_upload(file: UploadFile = File(...)) -> dict[str, Any]:
        text = await _read_csv_upload(file, "Competitor Aff")
        try:
            return await scan_competitor_aff(active_store(), csv_text=text, refresh=True, source_filename=file.filename or "upload.csv")
        except ValueError as exc:
            raise _value_error(exc) from exc

    @router.post("/api/v4/competitor-aff/reset")
    async def api_v4_competitor_aff_reset() -> dict[str, Any]:
        return reset_snapshot(active_store(), AFF_TABLE)

    @router.get("/api/v4/competitor-aff/sample-csv")
    async def api_v4_competitor_aff_sample() -> PlainTextResponse:
        return PlainTextResponse(sample_csv_text("competitor"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="sample_competitor_aff.csv"'})

    @router.post("/api/v4/competitor-aff/poach-brief")
    async def api_v4_competitor_aff_poach(req: PoachBriefRequest) -> dict[str, Any]:
        try:
            return plan_momcozy_affiliate_poaching_counter_offer(**req.model_dump())
        except ValueError as exc:
            raise _value_error(exc) from exc

    return router
