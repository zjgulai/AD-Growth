from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, File, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ad_growth.category_streamer import stream_category_steal_events
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.config import settings
from ad_growth.decision_engine import (
    TrackingHealthL0,
    generate_8gate_five_part_tickets,
    schedule_80_20_testing_slots,
)
from ad_growth.economics import evaluate_sku_economics_gate, list_all_sku_profiles
from ad_growth.ingestors import fetch_apify_brand_ads, load_seed_csv, parse_csv_content
from ad_growth.kb_bridge import propose_knowledge_card_to_staging
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.storage import AdGrowthStore

BASE_DIR = Path(__file__).resolve().parent
store = AdGrowthStore()
classifier = HighThroughputAdClassifier()
enricher = MultimodalEnricher()
notifier = GrowthAlertNotifier(store)


async def _run_full_pipeline(records):
    enriched = await enricher.enrich_batch(records)
    rows, telemetry = await classifier.classify_batch(enriched)
    store.save_batch(rows, telemetry, replace=True)
    if settings.auto_notify_on_batch:
        await notifier.push_alert(dry_run=False)
    return telemetry


@asynccontextmanager
async def lifespan(_: FastAPI):
    if store.count_ads() == 0:
        await _run_full_pipeline(load_seed_csv())
    yield


app = FastAPI(
    title="AD-Growth v3.0: Momcozy Dual-Brain Maternal War-Room",
    version="3.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


class LiveScrapeRequest(BaseModel):
    brands: list[str] = ["Momcozy", "Eufy", "Elvie", "Medela", "Spectra"]
    limit_per_brand: int = 25


class MediaInspectRequest(BaseModel):
    media_url: str
    media_type: str = "video"
    context_hint: str = ""


class SlotPlanRequest(BaseModel):
    total_daily_budget_usd: float = 1500.0
    sku_code: str = "M9"
    channel: str = "shopify_dtc"
    proposed_discount_pct: float = 0.0
    active_testing_ads: int = 3


class DiagnosisRequest(BaseModel):
    daily_budget_usd: float = 1500.0
    simulate_p0_halt: bool = False


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/stream-category")
async def api_stream_category(
    mode: str = Query("whole_category", description="seed | whole_category"),
    pace_ms: int = Query(20, ge=0, le=120),
):
    """Real-time SSE endpoint powering the left-panel 'STEAL THE WHOLE CATEGORY' live matrix visualizer."""
    return StreamingResponse(
        stream_category_steal_events(mode=mode, pace_ms=pace_ms),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/skus")
async def api_skus():
    return list_all_sku_profiles()


@app.get("/api/economics-gate")
async def api_economics_gate(
    sku_code: str = "M9",
    channel: str = "shopify_dtc",
    proposed_discount_pct: float = 0.0,
):
    return evaluate_sku_economics_gate(sku_code, channel, proposed_discount_pct)


@app.post("/api/slot-scheduler")
async def api_slot_scheduler(req: SlotPlanRequest):
    ws = store.discover_whitespace()
    return schedule_80_20_testing_slots(
        total_daily_budget_usd=req.total_daily_budget_usd,
        sku_code=req.sku_code,
        channel=req.channel,
        proposed_discount_pct=req.proposed_discount_pct,
        active_testing_ads=req.active_testing_ads,
        whitespace_opportunities=ws,
    )


@app.post("/api/v3-diagnose")
async def api_v3_diagnose(req: DiagnosisRequest):
    health = (
        TrackingHealthL0(report_delay_hours=7.5, purchase_eq=3.1, order_discrepancy_pct=36.0)
        if req.simulate_p0_halt
        else TrackingHealthL0()
    )
    return generate_8gate_five_part_tickets(l0_health=health, daily_budget_usd=req.daily_budget_usd)


@app.post("/api/propose-kb-card")
async def api_propose_kb_card(competitor: str = Query("Eufy")):
    return propose_knowledge_card_to_staging(store=store, competitor=competitor)


@app.get("/api/telemetry")
async def api_telemetry():
    return store.get_telemetry()


@app.get("/api/ads")
async def api_ads(brand: str = "all", winners_only: bool = False):
    return store.list_ads(brand=brand, winners_only=winners_only)


@app.get("/api/fingerprint")
async def api_fingerprint(brand: str = "Momcozy", weighted: bool = True):
    return store.get_brand_fingerprint(brand=brand, weighted=weighted)


@app.get("/api/mismatches")
async def api_mismatches(brand: str = "all"):
    return store.get_mismatches(brand=brand)


@app.get("/api/whitespace")
async def api_whitespace():
    return store.discover_whitespace()


@app.get("/api/generate-brief")
async def api_generate_brief(competitor: str = Query("Eufy"), pain_point: str | None = Query(None)):
    return store.generate_counter_brief(competitor=competitor, pain_point=pain_point)


@app.post("/api/inspect-media")
async def api_inspect_media(req: MediaInspectRequest):
    return await enricher.inspect_media(req.media_url, req.media_type, req.context_hint)


@app.post("/api/push-alert")
async def api_push_alert(dry_run: bool = Query(False)):
    return await notifier.push_alert(dry_run=dry_run)


@app.post("/api/run-seed")
async def api_run_seed():
    telemetry = await _run_full_pipeline(load_seed_csv())
    return {"status": "ok", "telemetry": telemetry.__dict__}


@app.post("/api/upload-csv")
async def api_upload_csv(file: UploadFile = File(...)):
    raw_bytes = await file.read()
    records = parse_csv_content(raw_bytes.decode("utf-8-sig", errors="replace"))
    if not records:
        return JSONResponse({"error": "No valid rows found in CSV"}, status_code=400)
    telemetry = await _run_full_pipeline(records)
    return {"status": "ok", "telemetry": telemetry.__dict__}


@app.post("/api/run-entry-b")
async def api_run_entry_b(req: LiveScrapeRequest):
    records = await fetch_apify_brand_ads(req.brands, settings.apify_api_token, req.limit_per_brand)
    telemetry = await _run_full_pipeline(records)
    return {"status": "ok", "entry": "entry_b_apify_and_lp", "telemetry": telemetry.__dict__}


if __name__ == "__main__":
    import uvicorn

    print("🚀 Momcozy AD-Growth v3.0 Dual-Brain War-Room running at http://127.0.0.1:8000")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
