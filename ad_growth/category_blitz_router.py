from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
import json
import asyncio
from ad_growth.category_blitz import CategoryBlitzEngine
from ad_growth.category_corpus import BRANDS, generate_mock_ad_data

router = APIRouter()
engine = CategoryBlitzEngine()

@router.get("/api/v5/category-blitz/stream")
async def stream_category_blitz(
    brand_count: int = Query(32, ge=1, le=32),
    ads_per_brand: int = Query(20, ge=1, le=100)
):
    """Real-time SSE stream of ad blitz teardown."""
    async def event_generator():
        ads = []
        for brand in BRANDS[:brand_count]:
            ads.extend(generate_mock_ad_data(brand, ads_per_brand))

        async for result in engine.classify_batch(ads):
            yield f"data: {json.dumps(result)}\n\n"
            await asyncio.sleep(0.01) # Progress simulation

    return StreamingResponse(event_generator(), media_type="text/event-stream")
