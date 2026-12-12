from dataclasses import asdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from ad_growth.action_log import evaluate_pending_action_logs, export_action_logs_csv, record_ticket_execution
from ad_growth.budget_constitution import calibrate_tcpl_three_step, compute_budget_constitution, derive_t6_channels_from_meta_ads, parse_t6_pacing_csv, run_t6_dual_track_monitor
from ad_growth.causal_router import build_causal_router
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
from ad_growth.meta_preflight import audit_meta_object_names, build_and_validate_meta_preflight, compile_tcpl_meta_automated_rules
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.order_reconciler import MAX_ORDER_CSV_BYTES, build_live_l0_health, parse_third_party_orders_csv, reconcile_meta_vs_real_orders
from ad_growth.omnichannel_service import amazon_ppc_summary, creator_brief_payload, creator_summary, process_amazon_ppc_upload, process_creator_upload, process_sku_health_upload, sku_health_summary
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.report_exporter import build_weekly_executive_snapshot
from ad_growth.runtime_config import runtime_config
from ad_growth.security import (
    SESSION_COOKIE_NAME,
    _session_secret,
    authenticate_user,
    can_persist_compliance_audit,
    check_route_authorization,
    create_session_token,
    extract_client_ip,
    get_current_user,
    is_auth_enabled,
    rate_limiter,
    set_session_cookie,
)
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
    if is_auth_enabled():
        _session_secret()  # fail-closed at boot when SESSION_SECRET missing/weak
    if store.count_ads() == 0:
        await _run_full_pipeline(load_seed_csv())
    yield


app = FastAPI(
    title="AD-Growth v4.4-causal-os: Causal Incrementality, Audience Defense & Trigger Hub OS",
    version="4.4.0-causal-os",
    lifespan=lifespan,
)

app.include_router(build_causal_router(store))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ==============================================================================
# v4.0-prod Security Middleware (ADR-007/008/009 - Private-by-Default, Zero-Trust)
# ==============================================================================
AUTH_WHITELIST_PATHS = {
    "/healthz",
    "/login",
    "/api/auth/login",
    "/api/auth/logout",
    "/static/warroom.css",
    "/favicon.ico",
}

HEAVY_POST_PREFIXES = (
    "/api/inspect-media",
    "/api/run-entry-b",
    "/api/upload-",
    "/api/push-alert",
    "/api/v4/content/",
    "/api/v4/compliance/audit",
    "/api/v4/amazon-ppc/upload-csv", "/api/v4/amazon-ppc/reset",
    "/api/v4/creators/upload-csv", "/api/v4/creators/reset",
    "/api/v4/sku-health/upload-csv", "/api/v4/sku-health/reset", "/api/v4/causal/upload-geo-csv", "/api/v4/causal/reset", "/api/v4/defense/upload-audience-csv", "/api/v4/defense/upload-fraud-csv", "/api/v4/defense/reset",
)


@app.middleware("http")
async def prod_security_middleware(request: Request, call_next):
    path = request.url.path

    if is_auth_enabled() and path not in AUTH_WHITELIST_PATHS:
        user = get_current_user(request)
        if user is None:
            if path.startswith("/api/"):
                return JSONResponse({"error": "Authentication required"}, status_code=401)
            return RedirectResponse("/login", status_code=302)
        if not check_route_authorization(request.method, path, user["role"]):
            return JSONResponse(
                {"error": f"Role '{user['role']}' is not authorized for {request.method} {path}"},
                status_code=403,
            )

    if request.method.upper() == "POST" and any(path.startswith(pref) for pref in HEAVY_POST_PREFIXES):
        client_ip = extract_client_ip(request)
        if not rate_limiter.allow(f"heavy:{client_ip}", max_requests=12, window_sec=60):
            return JSONResponse({"error": "Rate limit exceeded (12 requests/minute)"}, status_code=429)

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ==============================================================================
# Auth & Ops Endpoints (whitelisted, no login required)
# ==============================================================================
@app.get("/healthz")
async def api_healthz():
    return {"status": "ok", "version": "4.4.0-causal-os", "auth_enabled": is_auth_enabled()}


@app.get("/login")
async def login_page() -> FileResponse:
    return FileResponse(BASE_DIR / "static" / "login.html")


@app.post("/api/auth/login")
async def api_auth_login(request: Request):
    client_ip = extract_client_ip(request)
    if not rate_limiter.allow(f"login:{client_ip}", max_requests=5, window_sec=60):
        return JSONResponse({"error": "登录尝试过于频繁，请 1 分钟后再试"}, status_code=429)
    try:
        body = await request.json()
    except Exception:
        body = {}
    username = str(body.get("username", ""))
    password = str(body.get("password", ""))
    user = authenticate_user(username, password)
    if user is None:
        return JSONResponse({"error": "用户名、密码错误或访客权限已过期"}, status_code=401)
    token = create_session_token(user)
    response = JSONResponse({"status": "ok", "user": user})
    set_session_cookie(response, token)
    return response


@app.post("/api/auth/logout")
async def api_auth_logout():
    response = JSONResponse({"status": "logged_out"})
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return response


@app.get("/api/auth/me")
async def api_auth_me(request: Request):
    return {"auth_enabled": is_auth_enabled(), "user": get_current_user(request)}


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


class BudgetConstitutionRequest(BaseModel):
    market: str = "NA"
    cash_cap: float = 120000.0
    prev_month_spend: float = 95000.0
    mom_growth_multiplier: float = 1.25
    target_gmv: float = 480000.0
    target_roi: float = 4.2
    platform_breakeven_roas: float = 2.2
    historical_roas: float = 3.9
    inventory_coverage_ratio: float = 1.25


class TCPLCalibrateRequest(BaseModel):
    sku_code: str = "M5"
    market: str = "NA"
    gross_margin_pct: float | None = None
    target_net_margin_pct: float = 15.0
    refund_rate_pct: float = 6.5
    under_attribution_rate_pct: float = 20.0
    click_to_site_loss_pct: float | None = None
    ltv_repeat_multiplier: float = 1.25
    vat_rate_pct: float | None = None


class MetaPreflightRequest(BaseModel):
    market: str = "NA"
    country_code: str = "US"
    pool: str = "TEST"
    ad_status: str | None = None
    objective: str = "Purchase"
    sku_code: str = "M9"
    budget_type: str = "CBO"
    tcpl_anchor_usd: float | None = None
    audience_type: str = "BROAD"
    audience_desc: str | None = None
    placement: str = "Auto"
    attribution_window: str = "7d1d"
    batch: str = "B01"
    material_id: str = "AD001"
    creative_format: str = "VID"
    hook: str | None = None
    size: str = "4x5"
    designer: str | None = None
    # legacy aliases (mapped onto the S105 fields when the new ones are absent)
    audience: str | None = None
    pain_angle: str | None = None
    creator_code: str | None = None
    landing_page_url: str = "https://momcozy.com/products/mobile-flow-m9"


class MetaAuditNamesRequest(BaseModel):
    campaign_name: str
    adset_name: str
    ad_name: str
    expected_tcpl_anchor: int | None = None
    expected_pool: str | None = None


class MetaRulesCompileRequest(BaseModel):
    sku_code: str = "M5"
    market: str = "NA"
    tcpl_override: float | None = None
    under_attribution_rate_pct: float = 20.0
    refund_rate_pct: float = 6.5
    threshold_profile: str = "s104_playbook"

class T6MonitorRequest(BaseModel):
    market: str = "ALL"
    channels: list[dict[str, Any]] | None = None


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



class ActionLogRequest(BaseModel):
    ad_id: str
    sku_code: str = ""
    channel: str = ""
    priority: str = "P1"
    action_detail: str = ""
    baseline_spend_usd: float = 0.0
    baseline_cpa_usd: float = 0.0
    baseline_roas: float = 0.0
    market: str = "NA"
    campaign_role: str = ""
    automation_level: str = "L2"
    anomaly: str = ""
    root_cause_layer: str = ""
    action_type: str = "manual_single_variable"


class ContentGenerateRequest(BaseModel):
    sku_code: str = "M5"
    market: str = "NA"
    persona_slice: str | None = None
    pain_angle: str | None = None
    competitor: str = "Elvie"
    # Backward-compatible aliases from the first v4.2 frontend draft.
    maternal_persona: str | None = None
    pain_point_focus: str | None = None
    is_creator_ugc: bool = False
    infant_on_camera: bool = False
    save_audit: bool = False


class ComplianceAuditRequest(BaseModel):
    text: str
    market: str = "NA"
    sku_code: str = "M5"
    asset_type: str = "paid_ad_script"
    is_creator_ugc: bool = False
    infant_on_camera: bool = False
    visual_notes: str = ""
    save_log: bool = False


def _persist_compliance_verdict(verdict: dict[str, Any], operator: str, source: str) -> dict[str, Any]:
    import datetime as dt
    import uuid

    row = {
        "audit_id": "AUD-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6],
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "market": verdict.get("market", ""),
        "sku_code": verdict.get("sku_code", ""),
        "asset_type": verdict.get("asset_type", ""),
        "verdict": verdict.get("verdict", ""),
        "can_publish_auto": bool(verdict.get("can_publish_auto")),
        "blocked_gates_json": verdict.get("blocked_gates") or verdict.get("blocking_gates", []),
        "blocking_gates_json": verdict.get("blocking_gates", []),
        "gates_json": verdict.get("gates", {}),
        "snippet": verdict.get("snippet", "")[:280],
        "input_snippet": verdict.get("snippet", "")[:280],
        "operator": operator,
        "source": source,
        "is_creator_ugc": bool(verdict.get("is_creator_ugc", False)),
        "infant_escalation": bool(verdict.get("infant_escalation_triggered", False)),
        "infant_on_camera": bool(verdict.get("infant_escalation_triggered", False)),
    }
    return store.insert_compliance_audit_log(row)

@app.get('/api/v4/history-batches')
async def api_v4_history_batches():
    return {"batches":store.list_meta_batches(12),"trend":store.compute_latest_batch_trend()}
@app.get('/api/v4/action-logs')
async def api_v4_action_logs(status: str = Query('all')):
    logs=store.list_action_logs(status,100)
    rollback_count=len(store.list_action_logs('ROLLBACK_REQUIRED',100000))
    return {"logs":logs,"rollback_required_count":rollback_count}
@app.post('/api/v4/action-logs')
async def api_v4_record_action(req: ActionLogRequest, request: Request):
    user=get_current_user(request) or {"username":"anonymous"}
    try:
        return record_ticket_execution(store,req.model_dump(),user['username'])
    except ValueError as exc:
        return JSONResponse({"error":str(exc)},status_code=400)
@app.post('/api/v4/action-logs/{log_id}/resolve-rollback')
async def api_v4_resolve_rollback(log_id: str):
    import datetime as dt
    row=store.get_action_log(log_id)
    if not row: return JSONResponse({"error":"Action-Log not found"},status_code=404)
    if row.get('review_status')!='ROLLBACK_REQUIRED':
        return JSONResponse({"error":"only ROLLBACK_REQUIRED logs can be resolved as rolled back","review_status":row.get('review_status')},status_code=409)
    store.update_action_log_review(log_id,'ROLLED_BACK',dt.datetime.now().isoformat(timespec="seconds"),reason='人工确认已执行回滚'); return {"status":"rolled_back","log_id":log_id}
@app.get('/api/v4/action-logs/export-csv')
async def api_v4_export_action_logs():
    return PlainTextResponse(export_action_logs_csv(store.list_action_logs('all',100000)),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="action_logs_21col.csv"'})
@app.post('/api/v4/t6-upload-csv')
async def api_v4_upload_t6(file: UploadFile = File(...)):
    fn=file.filename or 't6.csv'
    if not fn.lower().endswith('.csv'): return JSONResponse({'error':'T6 仅支持 .csv'},status_code=400)
    file.file.seek(0,2); size=file.file.tell(); file.file.seek(0)
    if size>10*1024*1024: return JSONResponse({'error':'T6 CSV 超过 10MB 上限'},status_code=413)
    try: tracks=parse_t6_pacing_csv(await file.read(),fn)
    except ValueError as e: return JSONResponse({'error':str(e)},status_code=400)
    store.save_t6_channels(tracks,fn); return {"status":"ok","tracks_count":len(tracks),"data_source_mode":"uploaded_t6_csv"}
@app.post('/api/v4/t6-reset')
async def api_v4_reset_t6(): store.clear_t6_channels(); return {"status":"cleared"}
@app.get('/api/v4/sample-t6-csv')
async def api_v4_sample_t6():
    return PlainTextResponse((BASE_DIR/'data/sample_t6_pacing_real.csv').read_text(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="sample_t6_pacing_real.csv"'})


class InfluencerBriefRequest(BaseModel): creator_handle: str = "@mom_creator"; sku_code: str = "M5"; market: str = "NA"; persona_slice: str = "second_time_working"


@app.get('/api/v4/amazon-ppc/summary')
async def api_v4_amazon_ppc_summary(): return amazon_ppc_summary(store)
@app.post('/api/v4/amazon-ppc/upload-csv')
async def api_v4_amazon_ppc_upload(file: UploadFile = File(...), target_acos_pct: float = 25.0, sku_code: str = 'M5', market: str = 'NA', tiktok_external_daily_clicks: int = 0): return await process_amazon_ppc_upload(store,file,target_acos_pct,sku_code,market,tiktok_external_daily_clicks)
@app.post('/api/v4/amazon-ppc/reset')
async def api_v4_amazon_ppc_reset(): store.clear_amazon_ppc_analysis(); return {'status':'cleared'}
@app.get('/api/v4/amazon-ppc/sample-csv')
async def api_v4_amazon_ppc_sample(): return PlainTextResponse((BASE_DIR/'data/sample_amazon_search_terms_14d.csv').read_text(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="sample_amazon_search_terms_14d.csv"'})
@app.get('/api/v4/creators/summary')
async def api_v4_creators_summary(market: str = 'ALL'): return creator_summary(store,market)
@app.post('/api/v4/creators/upload-csv')
async def api_v4_creators_upload(file: UploadFile = File(...), market: str = 'ALL'): return await process_creator_upload(store,file,market)
@app.post('/api/v4/creators/reset')
async def api_v4_creators_reset(): store.clear_creator_affiliate_analysis(); return {'status':'cleared'}
@app.get('/api/v4/creators/sample-csv')
async def api_v4_creators_sample(): return PlainTextResponse((BASE_DIR/'data/sample_tiktok_creators_detox.csv').read_text(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="sample_tiktok_creators_detox.csv"'})
@app.post('/api/v4/creators/brief')
async def api_v4_creators_brief(req: InfluencerBriefRequest): return creator_brief_payload(req.creator_handle,req.sku_code,req.market,req.persona_slice)
@app.get('/api/v4/sku-health/summary')
async def api_v4_sku_health_summary(): return sku_health_summary(store)
@app.post('/api/v4/sku-health/upload-csv')
async def api_v4_sku_health_upload(file: UploadFile = File(...)): return await process_sku_health_upload(store,file)
@app.post('/api/v4/sku-health/reset')
async def api_v4_sku_health_reset(): store.clear_sku_health_analysis(); return {'status':'cleared'}
@app.get('/api/v4/sku-health/sample-csv')
async def api_v4_sku_health_sample(sample: str = 'full', mode: str | None = None): selector=(mode or sample); fn='sample_sku_health_partial_no_cogs.csv' if selector.startswith('partial') else 'sample_sku_health_full.csv'; return PlainTextResponse((BASE_DIR/'data'/fn).read_text(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="{fn}"'})


@app.post("/api/v4/content/generate")
async def api_v4_content_generate(req: ContentGenerateRequest, request: Request):
    from ad_growth.content_factory import generate_trust_content_pack

    user = get_current_user(request) or {"username": "anonymous", "role": "guest"}
    if req.save_audit and not can_persist_compliance_audit(user.get("role", "guest")):
        return JSONResponse({"error": "Saving compliance audit logs requires operator/admin role"}, status_code=403)
    try:
        pack = generate_trust_content_pack(
            sku_code=req.sku_code,
            market=req.market,
            persona_slice=req.persona_slice or req.maternal_persona or "second_time_working",
            pain_angle=req.pain_angle or req.pain_point_focus or "noise_discretion",
            competitor=req.competitor,
            is_creator_ugc=req.is_creator_ugc,
            infant_on_camera=req.infant_on_camera,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    if req.save_audit:
        row = _persist_compliance_verdict(pack["compliance_verdict"], user.get("username", "unknown"), "content_factory")
        pack["audit_log_id"] = row["audit_id"]
        pack["audit_saved"] = True
    else:
        pack["audit_saved"] = False
    return pack


@app.post("/api/v4/compliance/audit")
async def api_v4_compliance_audit(req: ComplianceAuditRequest, request: Request):
    from ad_growth.compliance_gate import audit_creative_compliance

    user = get_current_user(request) or {"username": "anonymous", "role": "guest"}
    if req.save_log and not can_persist_compliance_audit(user.get("role", "guest")):
        return JSONResponse({"error": "Saving compliance audit logs requires operator/admin role"}, status_code=403)
    if len(req.text) > 50000 or len(req.visual_notes) > 10000:
        return JSONResponse({"error": "text must be <=50000 chars and visual_notes <=10000 chars"}, status_code=400)
    try:
        verdict = audit_creative_compliance(
            req.text,
            market=req.market,
            sku_code=req.sku_code,
            asset_type=req.asset_type,
            is_creator_ugc=req.is_creator_ugc,
            infant_on_camera=req.infant_on_camera,
            visual_notes=req.visual_notes,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    verdict["audit_saved"] = False
    if req.save_log:
        row = _persist_compliance_verdict(verdict, user.get("username", "unknown"), "compliance_auditor")
        verdict["audit_log_id"] = row["audit_id"]
        verdict["audit_saved"] = True
    return verdict


@app.get("/api/v4/compliance/logs")
async def api_v4_compliance_logs(market: str = Query("all"), sku_code: str = Query("all"), limit: int = Query(30, ge=1, le=200)):
    logs = store.list_compliance_audit_logs(market=market, sku_code=sku_code, limit=limit)
    return {"logs": logs, "count": len(logs), "market": market, "sku_code": sku_code}


@app.get("/api/v4/content/personas-and-facts")
async def api_v4_content_personas_and_facts():
    from ad_growth.content_factory import list_personas_and_fact_base

    return list_personas_and_fact_base()

@app.post("/api/upload-meta-csv")
async def api_upload_meta_csv(
    file: UploadFile = File(...),
    daily_budget_usd: float = Query(1500.0),
):
    filename = file.filename or "meta_ads_export.csv"
    if not filename.lower().endswith(".csv"):
        return JSONResponse({"error": "Meta 报表仅支持 .csv 文件"}, status_code=400)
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
            filename=filename,
            existing_message_match_map=store.lookup_message_match_map(),
            historical_peak_ctr_map=store.lookup_historical_peak_ctr_map(),
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    if not perf_rows:
        return JSONResponse({"error": "CSV 中未找到有效在投广告行（已自动跳过空白汇总行）"}, status_code=400)

    report_dict = {"mode": "uploaded_meta_csv", **asdict(report)}
    store.save_meta_performance_ads(perf_rows, report_dict)
    batch_snapshot = store.record_meta_batch_snapshot(perf_rows, report_dict)
    rollback_reviews = evaluate_pending_action_logs(store, perf_rows)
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
    return {"status": "ok", "import_report": report_dict, "batch_snapshot": batch_snapshot, "trend": store.compute_latest_batch_trend(), "rollback_reviews": rollback_reviews, "diagnosis": diagnosis}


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
    diag["trend"] = store.compute_latest_batch_trend()
    rollback_logs = store.list_action_logs("ROLLBACK_REQUIRED", 100)
    diag["rollback_alerts"] = {"rollback_required_count": len(rollback_logs), "logs": rollback_logs[:10]}
    return diag


# ==================== v4.0 PHASE 1 ENDPOINTS (NA/EU DUAL-TRACK) ====================

@app.post("/api/v4/budget-constitution")
async def api_v4_budget_constitution(req: BudgetConstitutionRequest):
    try:
        return compute_budget_constitution(
            market=req.market,
            cash_cap=req.cash_cap,
            prev_month_spend=req.prev_month_spend,
            mom_growth_multiplier=req.mom_growth_multiplier,
            target_gmv=req.target_gmv,
            target_roi=req.target_roi,
            platform_breakeven_roas=req.platform_breakeven_roas,
            historical_roas=req.historical_roas,
            inventory_coverage_ratio=req.inventory_coverage_ratio,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

@app.post("/api/v4/tcpl-calibrate")
async def api_v4_tcpl_calibrate(req: TCPLCalibrateRequest):
    try:
        return calibrate_tcpl_three_step(
            sku_code=req.sku_code,
            market=req.market,
            gross_margin_pct=req.gross_margin_pct,
            target_net_margin_pct=req.target_net_margin_pct,
            refund_rate_pct=req.refund_rate_pct,
            under_attribution_rate_pct=req.under_attribution_rate_pct,
            click_to_site_loss_pct=req.click_to_site_loss_pct,
            ltv_repeat_multiplier=req.ltv_repeat_multiplier,
            vat_rate_pct=req.vat_rate_pct,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

@app.get("/api/v4/t6-monitor")
async def api_v4_t6_monitor(market: str = Query("ALL", description="ALL | NA | EU")):
    if market.upper() not in {"ALL", "NA", "EU"}:
        return JSONResponse({"error": "market must be ALL, NA or EU"}, status_code=400)
    channels,meta=store.load_t6_channels()
    mode="uploaded_t6_csv"; label=meta.get("source_filename","uploaded") if meta else "uploaded"
    if channels is None:
        ads,_=store.load_meta_performance_ads(); channels=derive_t6_channels_from_meta_ads(ads) if ads else None; mode="derived_from_meta_csv" if ads else "demo_baseline"; label="derived from uploaded Meta CSV" if ads else "explicit demo baseline"
    return run_t6_dual_track_monitor(channels=channels, market_filter=market, data_source_mode=mode, source_label=label)

@app.post("/api/v4/t6-monitor")
async def api_v4_t6_monitor_post(req: T6MonitorRequest):
    if req.market.upper() not in {"ALL", "NA", "EU"}:
        return JSONResponse({"error": "market must be ALL, NA or EU"}, status_code=400)
    if req.channels is not None:
        return run_t6_dual_track_monitor(
            channels=req.channels,
            market_filter=req.market,
            data_source_mode="caller_supplied_channels",
            source_label="caller supplied T6 channel payload",
        )
    channels, meta = store.load_t6_channels()
    mode = "uploaded_t6_csv"; label = meta.get("source_filename", "uploaded") if meta else "uploaded"
    if channels is None:
        ads, _ = store.load_meta_performance_ads()
        channels = derive_t6_channels_from_meta_ads(ads) if ads else None
        mode = "derived_from_meta_csv" if ads else "demo_baseline"
        label = "derived from uploaded Meta CSV" if ads else "explicit demo baseline"
    return run_t6_dual_track_monitor(channels=channels, market_filter=req.market, data_source_mode=mode, source_label=label)


@app.post("/api/v4/meta-preflight")
async def api_v4_meta_preflight(req: MetaPreflightRequest):
    try:
        return build_and_validate_meta_preflight(
            market=req.market,
            country_code=req.country_code,
            pool=req.pool,
            ad_status=req.ad_status,
            objective=req.objective,
            sku_code=req.sku_code,
            budget_type=req.budget_type,
            tcpl_anchor_usd=req.tcpl_anchor_usd,
            audience_type=req.audience_type,
            audience_desc=req.audience_desc,
            placement=req.placement,
            attribution_window=req.attribution_window,
            batch=req.batch,
            material_id=req.material_id,
            creative_format=req.creative_format,
            hook=req.hook,
            size=req.size,
            designer=req.designer,
            audience=req.audience,
            pain_angle=req.pain_angle,
            creator_code=req.creator_code,
            landing_page_url=req.landing_page_url,
        )
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


@app.post("/api/v4/meta-audit-names")
async def api_v4_meta_audit_names(req: MetaAuditNamesRequest):
    return audit_meta_object_names(
        campaign_name=req.campaign_name,
        adset_name=req.adset_name,
        ad_name=req.ad_name,
        expected_tcpl_anchor=req.expected_tcpl_anchor,
        expected_pool=req.expected_pool,
    )


@app.post("/api/v4/meta-rules-compile")
async def api_v4_meta_rules_compile(req: MetaRulesCompileRequest):
    try:
        return compile_tcpl_meta_automated_rules(
            sku_code=req.sku_code,
            market=req.market,
            tcpl_override=req.tcpl_override,
            under_attribution_rate_pct=req.under_attribution_rate_pct,
            refund_rate_pct=req.refund_rate_pct,
            threshold_profile=req.threshold_profile,
        )

    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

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
    except Exception as exc:
        return JSONResponse({"error": f"AD-Agent cloud/local bridge failed: {type(exc).__name__}"}, status_code=502)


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
    try:
        return await enricher.inspect_media(req.media_url, req.media_type, req.context_hint)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)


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

    print("🚀 Momcozy AD-Growth v4.4 Causal OS running at http://127.0.0.1:8000")
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
