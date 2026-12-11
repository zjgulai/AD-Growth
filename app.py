from dataclasses import asdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from fastapi import FastAPI, File, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, StreamingResponse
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
from ad_growth.kb_bridge import check_ad_agent_bridge_status, propose_knowledge_card_to_staging
from ad_growth.meta_csv_parser import MAX_META_CSV_BYTES, parse_meta_ads_manager_csv
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.order_reconciler import MAX_ORDER_CSV_BYTES, build_live_l0_health, parse_third_party_orders_csv, reconcile_meta_vs_real_orders
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.report_exporter import build_weekly_executive_snapshot
from ad_growth.runtime_config import runtime_config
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
    title="AD-Growth v3.6: Momcozy Real Order Reconciliation War-Room",
    version="3.6.0",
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
    purchase_eq: float | None = None
    report_delay_hours: float | None = None
    order_discrepancy_pct: float | None = None


class RuntimeConfigPatch(BaseModel):
    params: dict[str, Any] | None = None
    skus: list[dict[str, Any]] | None = None


class PresetApplyRequest(BaseModel):
    preset_id: str
    dry_run: bool = False


class PresetSaveRequest(BaseModel):
    name: str
    description: str = ""
    include_skus: bool = True
    preset_id: str = ""
    params: dict[str, Any] | None = None
    skus: list[dict[str, Any]] | None = None


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/export-weekly-report")
async def api_export_weekly_report(
    daily_budget_usd: float = Query(1500.0, gt=0, le=1000000),
    sku_code: str = Query("M5"),
    channel: str = Query("tiktok_shop"),
    simulate_p0_halt: bool = Query(False),
    download: bool = Query(False, description="true=download .html file; false=open print-ready report in new tab"),
):
    bundle = build_weekly_executive_snapshot(
        store=store,
        daily_budget_usd=daily_budget_usd,
        focus_sku=sku_code,
        focus_channel=channel,
        simulate_p0_halt=simulate_p0_halt,
    )
    headers = {}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{bundle["suggested_filename"]}"'
    return HTMLResponse(content=bundle["html"], headers=headers)


@app.get("/api/runtime-config")
async def api_get_runtime_config():
    """Returns all live parameters, exact active values, business calibers, math formulas & SKU registry."""
    return runtime_config.get_full_payload()


@app.put("/api/runtime-config")
async def api_put_runtime_config(patch: RuntimeConfigPatch):
    """Updates parameters and/or SKU profiles in DuckDB and applies them globally in real time."""
    try:
        return runtime_config.update(params_patch=patch.params, skus_patch=patch.skus)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@app.post("/api/runtime-config/reset")
async def api_reset_runtime_config():
    return runtime_config.reset_defaults()


@app.get("/api/runtime-config/presets")
async def api_list_presets():
    return {"active_preset_id": runtime_config.get_active_preset_id(), "presets": runtime_config.list_presets()}


@app.post("/api/runtime-config/presets/apply")
async def api_apply_preset(req: PresetApplyRequest):
    try:
        return runtime_config.apply_preset(preset_id=req.preset_id, dry_run=req.dry_run)
    except KeyError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@app.post("/api/runtime-config/presets")
async def api_save_custom_preset(req: PresetSaveRequest):
    try:
        return runtime_config.save_custom_preset(
            name=req.name,
            description=req.description,
            include_skus=req.include_skus,
            preset_id=req.preset_id,
            params_override=req.params,
            skus_override=req.skus,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@app.delete("/api/runtime-config/presets/{preset_id}")
async def api_delete_custom_preset(preset_id: str):
    try:
        return runtime_config.delete_custom_preset(preset_id)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=403)
    except KeyError as exc:
        return JSONResponse({"error": str(exc)}, status_code=404)


@app.get("/api/stream-category")
async def api_stream_category(
    mode: str = Query("whole_category", description="seed | whole_category"),
    pace_ms: int | None = Query(None, ge=0, le=120),
):
    effective_pace = int(runtime_config.get_params()["stream_pace_ms"]) if pace_ms is None else pace_ms
    """Real-time SSE endpoint powering the 'STEAL THE WHOLE CATEGORY' live matrix visualizer."""
    return StreamingResponse(
        stream_category_steal_events(mode=mode, pace_ms=effective_pace),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/upload-meta-csv")
async def api_upload_meta_csv(
    file: UploadFile = File(...),
    daily_budget_usd: float = Query(1500.0),
):
    # Check the spooled upload size before materializing it in memory.
    file.file.seek(0, 2)
    upload_size = file.file.tell()
    file.file.seek(0)
    if upload_size > MAX_META_CSV_BYTES:
        return JSONResponse({"error": "Meta CSV 文件超过 10MB 安全上限，请拆分时间范围后重新导出"}, status_code=400)
    raw_bytes = await file.read()
    try:
        perf_rows, report = parse_meta_ads_manager_csv(
            raw_bytes_or_text=raw_bytes,
            filename=file.filename or "meta_ads_export.csv",
            existing_message_match_map=store.lookup_message_match_map(),
            historical_peak_ctr_map=store.lookup_historical_peak_ctr_map(),
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    if not perf_rows:
        return JSONResponse({"error": "CSV 中未找到有效在投广告行（已自动跳过空白汇总行）"}, status_code=400)

    report_dict = {"mode": "uploaded_meta_csv", **asdict(report)}
    store.save_meta_performance_ads(perf_rows, report_dict)
    health, live_rec = build_live_l0_health(store)
    if live_rec is not None:
        store.save_l0_reconciliation(live_rec)
    diagnosis = generate_8gate_five_part_tickets(
        ads=perf_rows,
        l0_health=health,
        daily_budget_usd=daily_budget_usd,
        data_source_meta=report_dict,
    )
    diagnosis["l0_reconciliation"] = live_rec
    return {"status": "ok", "import_report": report_dict, "diagnosis": diagnosis}


@app.post("/api/reset-meta-performance")
async def api_reset_meta_performance():
    store.clear_meta_performance_ads()
    return {"status": "reset_to_default_snapshot"}


@app.get("/api/sample-meta-csv")
async def api_sample_meta_csv(lang: str = Query("zh", description="zh | en")):
    fname = "sample_meta_ads_manager_zh.csv" if lang.lower() == "zh" else "sample_meta_ads_manager_en.csv"
    target = BASE_DIR / "data" / fname
    return PlainTextResponse(
        target.read_text(encoding="utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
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
    persisted_ads, _ = store.load_meta_performance_ads()
    active_testing = (
        sum(1 for a in persisted_ads if a.campaign_role == "testing_20")
        if persisted_ads is not None
        else req.active_testing_ads
    )
    return schedule_80_20_testing_slots(
        total_daily_budget_usd=req.total_daily_budget_usd,
        sku_code=req.sku_code,
        channel=req.channel,
        proposed_discount_pct=req.proposed_discount_pct,
        active_testing_ads=active_testing,
        whitespace_opportunities=ws,
    )


@app.post("/api/v3-diagnose")
async def api_v3_diagnose(req: DiagnosisRequest):
    health, live_rec = build_live_l0_health(
        store=store,
        simulate_p0_halt=req.simulate_p0_halt,
        purchase_eq=req.purchase_eq,
        report_delay_hours=req.report_delay_hours,
        order_discrepancy_pct=req.order_discrepancy_pct,
    )
    persisted_ads, audit_meta = store.load_meta_performance_ads()
    diag = generate_8gate_five_part_tickets(
        ads=persisted_ads,
        l0_health=health,
        daily_budget_usd=req.daily_budget_usd,
        data_source_meta=audit_meta,
    )
    diag["l0_reconciliation"] = live_rec
    return diag


@app.post("/api/upload-orders-csv")
async def api_upload_orders_csv(
    file: UploadFile = File(...),
    platform: str = Query("auto", description="auto | shopify | amazon | erp_generic"),
    scope: str = Query("auto", description="auto | all_paid | meta_utm_only"),
    daily_budget_usd: float = Query(1500.0),
):
    filename = file.filename or "orders.csv"
    if not filename.lower().endswith(".csv"):
        return JSONResponse({"error": "订单对账仅支持 .csv 文件"}, status_code=400)
    # Check the spooled upload size before materializing it in memory.
    file.file.seek(0, 2)
    upload_size = file.file.tell()
    file.file.seek(0)
    if upload_size > MAX_ORDER_CSV_BYTES:
        return JSONResponse({"error": "订单 CSV 文件超过 10MB 安全上限，请拆分时间范围后重新导出"}, status_code=400)
    raw_bytes = await file.read()
    try:
        erp_snap = parse_third_party_orders_csv(raw_bytes, filename=filename, platform=platform, attribution_scope=scope)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    persisted_ads, audit_meta = store.load_meta_performance_ads()
    store.save_l0_reconciliation(reconcile_meta_vs_real_orders(erp_snap, persisted_ads))
    health, live_rec = build_live_l0_health(store)
    diag = generate_8gate_five_part_tickets(ads=persisted_ads, l0_health=health, daily_budget_usd=daily_budget_usd, data_source_meta=audit_meta)
    diag["l0_reconciliation"] = live_rec
    return {"status": "ok", "reconciliation": live_rec, "diagnosis": diag}


@app.get("/api/l0-reconciliation")
async def api_get_l0_reconciliation():
    _, live_rec = build_live_l0_health(store)
    return {"connected": live_rec is not None, "reconciliation": live_rec}


@app.post("/api/reset-orders-reconciliation")
async def api_reset_orders_reconciliation():
    store.clear_l0_reconciliation()
    return {"status": "cleared_to_default_l0"}


@app.get("/api/sample-orders-csv")
async def api_sample_orders_csv(sample: str = Query("shopify_broken", description="shopify_healthy | shopify_broken | amazon_broken")):
    mapping = {
        "shopify_healthy": "sample_shopify_orders_healthy.csv",
        "shopify_broken": "sample_shopify_orders_broken_g2.csv",
        "amazon_broken": "sample_amazon_orders_broken_g2.csv",
    }
    fname = mapping.get(sample)
    if not fname:
        return JSONResponse({"error": "unknown order sample"}, status_code=404)
    target = BASE_DIR / "data" / fname
    return PlainTextResponse(target.read_text(encoding="utf-8"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.get("/api/ad-agent-bridge/status")
async def api_ad_agent_bridge_status():
    """Returns local AD-Agent repository connectivity, staging target and kb_audit availability."""
    return check_ad_agent_bridge_status()


@app.post("/api/propose-kb-card")
async def api_propose_kb_card(
    competitor: str = Query("Eufy"),
    pain_point: str | None = Query(None),
    run_audit: bool = Query(True),
    dry_run: bool = Query(False),
):
    try:
        return propose_knowledge_card_to_staging(
            store=store,
            competitor=competitor,
            pain_point=pain_point,
            run_audit=run_audit,
            dry_run=dry_run,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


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

    print("🚀 Momcozy AD-Growth v3.6 Real Order Reconciliation War-Room running at http://127.0.0.1:8000")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
