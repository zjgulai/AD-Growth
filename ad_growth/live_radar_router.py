"""FastAPI router for v4.5 Entry-C radar, competitor VoC and SKILL.md discovery."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ad_growth.live_radar import run_entry_c_two_stage_radar
from ad_growth.live_radar_store import (
    clear_competitor_voc_snapshot,
    load_competitor_voc_snapshot,
    load_latest_entry_c_radar_run,
    save_competitor_voc_snapshot,
)
from ad_growth.omnichannel_service import read_csv_upload
from ad_growth.skill_protocol import build_skill_manifest, render_skill_md, render_workflow_md
from ad_growth.voc_miner import parse_competitor_reviews_csv

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VOC_SAMPLE = "sample_competitor_reviews_1_2_star.csv"


class RadarScanRequest(BaseModel):
    competitor_domain_or_brand: str = "eufy.com"
    market: str = "NA"
    provider: str = "auto"
    max_ads: int = Field(default=120, ge=1, le=500)
    persist_winners: bool = False


def build_live_radar_router(store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    async def _sample_radar() -> dict[str, Any]:
        result = await run_entry_c_two_stage_radar(active_store(), provider="deterministic_replay", max_ads=12)
        result["data_source_mode"] = "deterministic_replay_builtin"
        return result

    def _sample_voc() -> dict[str, Any]:
        result = parse_competitor_reviews_csv((DATA_DIR / VOC_SAMPLE).read_bytes(), filename=VOC_SAMPLE)
        result["data_source_mode"] = "sample_builtin"
        result["source_filename"] = VOC_SAMPLE
        return result

    @router.post("/api/v4/radar/scan")
    async def api_v4_radar_scan(req: RadarScanRequest) -> dict[str, Any]:
        try:
            return await run_entry_c_two_stage_radar(
                active_store(),
                competitor_domain_or_brand=req.competitor_domain_or_brand,
                market=req.market,
                provider=req.provider,
                max_ads=req.max_ads,
                persist_winners=req.persist_winners,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/api/v4/radar/summary")
    async def api_v4_radar_summary() -> dict[str, Any]:
        result, meta = load_latest_entry_c_radar_run(active_store())
        if result:
            out = dict(result)
            out["data_source_mode"] = "persisted_entry_c_snapshot"
            out["persisted_meta"] = meta or {}
            return out
        return await _sample_radar()

    @router.get("/api/v4/voc/summary")
    async def api_v4_voc_summary() -> dict[str, Any]:
        result, meta = load_competitor_voc_snapshot(active_store())
        if result:
            out = dict(result)
            out["data_source_mode"] = "uploaded_csv"
            out["source_filename"] = (meta or {}).get("source_filename", "")
            out["uploaded_at"] = (meta or {}).get("uploaded_at", "")
            return out
        return _sample_voc()

    @router.post("/api/v4/voc/upload-csv")
    async def api_v4_voc_upload(file: UploadFile = File(...)) -> dict[str, Any]:
        raw = await read_csv_upload(file, "竞品差评 VoC")
        filename = file.filename or "reviews.csv"
        try:
            result = parse_competitor_reviews_csv(raw, filename=filename)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        save_competitor_voc_snapshot(active_store(), result, filename=filename)
        result["data_source_mode"] = "uploaded_csv"
        result["source_filename"] = filename
        return result

    @router.post("/api/v4/voc/reset")
    async def api_v4_voc_reset() -> dict[str, str]:
        clear_competitor_voc_snapshot(active_store())
        return {"status": "cleared"}

    @router.get("/api/v4/voc/sample-csv")
    async def api_v4_voc_sample() -> PlainTextResponse:
        return PlainTextResponse(
            (DATA_DIR / VOC_SAMPLE).read_text(encoding="utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{VOC_SAMPLE}"'},
        )

    @router.get("/skills/momcozy-ad-growth/workflows/{workflow_id}.md")
    async def api_v4_skill_workflow(workflow_id: str) -> PlainTextResponse:
        try:
            return PlainTextResponse(render_workflow_md(workflow_id, active_store()), media_type="text/markdown; charset=utf-8")
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="unknown workflow_id") from exc

    @router.get("/api/v4/skill-manifest")
    async def api_v4_skill_manifest() -> dict[str, Any]:
        return build_skill_manifest(active_store())

    @router.get("/skills/momcozy-ad-growth/SKILL.md")
    async def api_v4_skill_md() -> PlainTextResponse:
        return PlainTextResponse(render_skill_md(active_store()), media_type="text/markdown; charset=utf-8")

    return router
