"""FastAPI router for v4.0/v4.1 planning and monitoring endpoints."""
from __future__ import annotations

import sys
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ad_growth.budget_constitution import (
    calibrate_tcpl_three_step,
    compute_budget_constitution,
    derive_t6_channels_from_meta_ads,
    run_t6_dual_track_monitor,
)
from ad_growth.meta_preflight import (
    audit_meta_object_names,
    build_and_validate_meta_preflight,
    compile_tcpl_meta_automated_rules,
)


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


def build_v4_planning_router(store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    def _t6_channels() -> tuple[Any, str, str]:
        channels, meta = active_store().load_t6_channels()
        mode = "uploaded_t6_csv"
        label = meta.get("source_filename", "uploaded") if meta else "uploaded"
        if channels is None:
            ads, _ = active_store().load_meta_performance_ads()
            channels = derive_t6_channels_from_meta_ads(ads) if ads else None
            mode = "derived_from_meta_csv" if ads else "demo_baseline"
            label = "derived from uploaded Meta CSV" if ads else "explicit demo baseline"
        return channels, mode, label

    @router.post("/api/v4/budget-constitution")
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

    @router.post("/api/v4/tcpl-calibrate")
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

    @router.get("/api/v4/t6-monitor")
    async def api_v4_t6_monitor(market: str = Query("ALL", description="ALL | NA | EU")):
        if market.upper() not in {"ALL", "NA", "EU"}:
            return JSONResponse({"error": "market must be ALL, NA or EU"}, status_code=400)
        channels, mode, label = _t6_channels()
        return run_t6_dual_track_monitor(channels=channels, market_filter=market, data_source_mode=mode, source_label=label)

    @router.post("/api/v4/t6-monitor")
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
        channels, mode, label = _t6_channels()
        return run_t6_dual_track_monitor(channels=channels, market_filter=req.market, data_source_mode=mode, source_label=label)

    @router.post("/api/v4/meta-preflight")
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

    @router.post("/api/v4/meta-audit-names")
    async def api_v4_meta_audit_names(req: MetaAuditNamesRequest):
        return audit_meta_object_names(
            campaign_name=req.campaign_name,
            adset_name=req.adset_name,
            ad_name=req.ad_name,
            expected_tcpl_anchor=req.expected_tcpl_anchor,
            expected_pool=req.expected_pool,
        )

    @router.post("/api/v4/meta-rules-compile")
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

    return router
