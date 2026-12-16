from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
import json
import asyncio
from ad_growth.category_blitz import CategoryBlitzEngine
from ad_growth.category_corpus import COMPETITOR_BRANDS, ZONE_LABELS, generate_mock_ad_data

router = APIRouter()
engine = CategoryBlitzEngine()


@router.get("/api/v5/category-blitz/stream")
async def stream_category_blitz(
    brand_count: int = Query(32, ge=1, le=32),
    ads_per_brand: int = Query(20, ge=1, le=100),
    market: str = Query("NA"),
    zone: str = Query("all"),
):
    """Real-time SSE stream of ad blitz teardown with regional and war-zone filters."""
    m = market.upper()
    if m not in {"NA", "EU"}:
        raise HTTPException(status_code=400, detail="market must be NA or EU")
    if zone != "all" and zone not in ZONE_LABELS:
        raise HTTPException(status_code=400, detail=f"zone must be all or one of {sorted(ZONE_LABELS)}")
    selected = [b for b in COMPETITOR_BRANDS if zone == "all" or b["zone"] == zone][:brand_count]

    async def event_generator():
        ads: list[dict] = []
        for brand in selected:
            ads.extend(generate_mock_ad_data(brand["name"], ads_per_brand, market=m))
        async for result in engine.classify_batch(ads, market=m):
            yield f"data: {json.dumps(result, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.01)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
