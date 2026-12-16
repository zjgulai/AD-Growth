from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
import json
import asyncio
from ad_growth.category_blitz import CategoryBlitzEngine

router = APIRouter()
engine = CategoryBlitzEngine()

@router.get("/api/v5/category-blitz/stream")
async def stream_category_blitz(
    category: str = Query("breast_pump"),
    market: str = Query("NA"),
    ads_per_brand: int = Query(20, ge=1, le=100)
):
    """Real-time SSE stream of ad blitz teardown."""
    async def event_generator():
        async for result in engine.classify_batch(category, market, ads_per_brand):
            yield f"data: {json.dumps(result)}\n\n"
            await asyncio.sleep(0.01)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
