"""HTTP boundary for synthetic teardown; live collection remains in the v4 scanners."""
from __future__ import annotations

import json
import sys
from typing import Any, AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from ad_growth.category_blitz import BlitzRequest, CounterRequest, engine, generate_counter_play, stream_blitz
from ad_growth.category_corpus import DATA_SOURCE_MODE, MOMCOZY_ANCHOR, competitor_brands
from ad_growth.category_queries import LOCALES
from ad_growth.category_live import LiveRequest, readiness, stream_live, validate_live_request
from ad_growth.category_live_budget import BudgetBlocked
from ad_growth.security import get_current_user
from fastapi import Request

router = APIRouter(prefix="/api/v5/category-blitz")


def blitz_options(
    mode: str = Query("turbo_corpus", max_length=32),
    brand_count: int = Query(32, ge=1, le=32),
    ads_per_brand: int = Query(20, ge=1, le=100),
    max_ads: int = Query(640, ge=1, le=640),
    zone: str = Query("all", max_length=32),
    locale: str | None = Query(None, max_length=2),
    market: str | None = Query(None, max_length=2),
) -> BlitzRequest:
    if mode != "turbo_corpus":
        raise HTTPException(422, "live_tri_key requires an explicit POST /api/v5/category-blitz/live request")
    try:
        return BlitzRequest.model_validate(dict(mode=mode, brand_count=brand_count, ads_per_brand=ads_per_brand,
                                               max_ads=max_ads, zone=zone, locale=locale, market=market))
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False, include_input=False)) from exc


@router.get("/registry")
async def registry() -> dict[str, Any]:
    return {"brands": competitor_brands(), "momcozy_anchor": MOMCOZY_ANCHOR,
            "data_source_mode": DATA_SOURCE_MODE, "supported_modes": ["turbo_corpus", "live_tri_key"], "locales": list(LOCALES)}


@router.get("/stream")
async def stream_category_blitz(options: BlitzRequest = Depends(blitz_options)) -> StreamingResponse:
    async def events() -> AsyncGenerator[str, None]:
        frames = stream_blitz(options)
        try:
            async for frame in frames:
                yield f"data: {json.dumps(frame, ensure_ascii=False, allow_nan=False)}\n\n"
        finally:
            await frames.aclose()
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/latest")
async def latest(options: BlitzRequest = Depends(blitz_options)) -> dict[str, Any]:
    result = engine.latest(options)
    return {"result": result, "data_source_mode": DATA_SOURCE_MODE,
            "cache_scope": "process/workspace/mode/locale/zone", "persistent": False}


@router.post("/steal-counter")
def steal_counter(options: CounterRequest) -> dict[str, Any]:
    return generate_counter_play(options)


@router.get('/readiness')
def live_readiness() -> dict[str, Any]:
    return readiness(sys.modules['app'].store)


@router.post('/live')
async def collect_live(options: LiveRequest, request: Request) -> StreamingResponse:
    user = get_current_user(request)
    if not user or user.get('role') not in {'operator', 'admin'}:
        raise HTTPException(403, 'Live collection requires operator/admin')
    store = sys.modules['app'].store
    try:
        validate_live_request(options, store)
    except BudgetBlocked as exc:
        raise HTTPException(409, exc.reason) from exc
    except ValueError as exc:
        raise HTTPException(409, 'Gemini credentials missing') from exc
    async def events() -> AsyncGenerator[str, None]:
        frames = stream_live(options, store)
        try:
            async for frame in frames:
                yield f'data: {json.dumps(frame, ensure_ascii=False, allow_nan=False)}\n\n'
        finally:
            await frames.aclose()
    return StreamingResponse(events(), media_type='text/event-stream',
                             headers={'Cache-Control':'no-store', 'X-Accel-Buffering':'no'})
