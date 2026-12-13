"""FastAPI router for v4.4 causal-os endpoints (keeps app.py as a thin composition root)."""
from __future__ import annotations

import sys
from typing import Any, Literal

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import PlainTextResponse

from ad_growth.causal_service import (
    AUDIENCE_SAMPLE,
    DATA_DIR,
    FRAUD_SAMPLE,
    GEO_SAMPLE,
    causal_summary,
    defense_summary,
    process_audience_upload,
    process_fraud_upload,
    process_geo_upload,
)
from ad_growth.causal_store import CausalStore
from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub


def build_causal_router(store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @router.get("/api/v4/trigger-hub")
    async def api_v4_trigger_hub() -> dict[str, Any]:
        return synthesize_cross_domain_trigger_hub(active_store())

    @router.get("/api/v4/causal/summary")
    async def api_v4_causal_summary() -> dict[str, Any]:
        return causal_summary(active_store())

    @router.post("/api/v4/causal/upload-geo-csv")
    async def api_v4_causal_upload_geo(file: UploadFile = File(...)) -> dict[str, Any]:
        return await process_geo_upload(active_store(), file)

    @router.post("/api/v4/causal/reset")
    async def api_v4_causal_reset() -> dict[str, str]:
        CausalStore(active_store()).clear_causal_geo_analysis()
        return {"status": "cleared"}

    @router.get("/api/v4/causal/sample-geo-csv")
    async def api_v4_causal_sample_geo() -> PlainTextResponse:
        return PlainTextResponse(
            (DATA_DIR / GEO_SAMPLE).read_text(encoding="utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{GEO_SAMPLE}"'},
        )

    @router.get("/api/v4/defense/summary")
    async def api_v4_defense_summary() -> dict[str, Any]:
        return defense_summary(active_store())

    @router.post("/api/v4/defense/upload-audience-csv")
    async def api_v4_defense_upload_audience(file: UploadFile = File(...)) -> dict[str, Any]:
        return await process_audience_upload(active_store(), file)

    @router.post("/api/v4/defense/upload-fraud-csv")
    async def api_v4_defense_upload_fraud(file: UploadFile = File(...)) -> dict[str, Any]:
        return await process_fraud_upload(active_store(), file)

    @router.post("/api/v4/defense/reset")
    async def api_v4_defense_reset() -> dict[str, str]:
        CausalStore(active_store()).clear_defense()
        return {"status": "cleared"}

    @router.get("/api/v4/defense/sample-csv")
    async def api_v4_defense_sample(kind: Literal["audience", "fraud"] = "audience") -> PlainTextResponse:
        filename = FRAUD_SAMPLE if kind == "fraud" else AUDIENCE_SAMPLE
        return PlainTextResponse(
            (DATA_DIR / filename).read_text(encoding="utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return router
