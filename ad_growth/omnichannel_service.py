"""Shared upload, persistence and sample-fallback service for v4.3 omnichannel engines."""
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

from ad_growth.amazon_ppc import analyze_amazon_search_term_report
from ad_growth.creator_affiliate import evaluate_creator_affiliate_csv
from ad_growth.sku_health import scan_default_sku_health, scan_sku_health_csv

MAX_OMNICHANNEL_UPLOAD_BYTES = 10 * 1024 * 1024
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


async def read_csv_upload(file: UploadFile, label: str) -> bytes:
    filename = file.filename or "upload.csv"
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail=f"{label} 仅支持 .csv 文件")
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    if size > MAX_OMNICHANNEL_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"{label} 超过 10MB 安全上限，请按日期拆分后上传")
    return await file.read()


def _sample_bytes(filename: str) -> bytes:
    return (DATA_DIR / filename).read_bytes()


def _with_source(result: dict[str, Any], mode: str, source_filename: str = "", uploaded_at: str = "") -> dict[str, Any]:
    out = dict(result)
    out["data_source_mode"] = mode
    out["source_filename"] = source_filename
    out["uploaded_at"] = uploaded_at
    out["auto_write_allowed"] = False
    return out


async def process_amazon_ppc_upload(
    store,
    file: UploadFile,
    target_acos_pct: float = 25.0,
    sku_code: str = "M5",
    market: str = "NA",
    tiktok_external_daily_clicks: int = 0,
) -> dict[str, Any]:
    raw = await read_csv_upload(file, "Amazon 搜索词报告")
    try:
        result = analyze_amazon_search_term_report(
            raw,
            filename=file.filename or "amz_search_terms.csv",
            target_acos_pct=target_acos_pct,
            sku_code=sku_code,
            market=market,
            tiktok_external_daily_clicks=tiktok_external_daily_clicks,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.save_amazon_ppc_analysis(result, filename=file.filename or "")
    _, meta = store.load_amazon_ppc_analysis()
    return _with_source(result, "uploaded_csv", file.filename or "", (meta or {}).get("uploaded_at", ""))


def amazon_ppc_summary(store) -> dict[str, Any]:
    result, meta = store.load_amazon_ppc_analysis()
    if result:
        return _with_source(result, "uploaded_csv", (meta or {}).get("source_filename", ""), (meta or {}).get("uploaded_at", ""))
    sample = analyze_amazon_search_term_report(_sample_bytes("sample_amazon_search_terms_14d.csv"), filename="sample_amazon_search_terms_14d.csv")
    return _with_source(sample, "sample_builtin", "sample_amazon_search_terms_14d.csv", "")


async def process_creator_upload(store, file: UploadFile, market: str = "ALL") -> dict[str, Any]:
    raw = await read_csv_upload(file, "TikTok/联盟达人 CSV")
    try:
        result = evaluate_creator_affiliate_csv(raw, filename=file.filename or "creators.csv", market=market)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.save_creator_affiliate_analysis(result, filename=file.filename or "")
    _, meta = store.load_creator_affiliate_analysis()
    return _with_source(result, "uploaded_csv", file.filename or "", (meta or {}).get("uploaded_at", ""))


def creator_summary(store, market: str = "ALL") -> dict[str, Any]:
    result, meta = store.load_creator_affiliate_analysis()
    if result:
        out = _with_source(result, "uploaded_csv", (meta or {}).get("source_filename", ""), (meta or {}).get("uploaded_at", ""))
        if (market or "ALL").upper() != "ALL":
            out = dict(out)
            out["creators"] = [r for r in result.get("creators", []) if r.get("market") == market.upper()]
            out["creators_count"] = len(out["creators"])
            out["tier_counts"] = {
                tier: sum(1 for r in out["creators"] if r.get("tier") == tier)
                for tier in ("WHITELIST_SPARK_SCALE", "WATCH_HOOK_OPTIMIZE", "DETOX_ELIMINATE")
            }
            out["total_gmv"] = round(sum(float(r.get("gmv") or 0) for r in out["creators"]), 2)
            out["total_net_contribution"] = round(sum(float(r.get("net_contribution") or 0) for r in out["creators"]), 2)
            out["coupon_leak_count"] = sum(1 for r in out["creators"] if r.get("coupon_leak_suspected"))
        return out
    sample = evaluate_creator_affiliate_csv(_sample_bytes("sample_tiktok_creators_detox.csv"), filename="sample_tiktok_creators_detox.csv", market=market)
    return _with_source(sample, "sample_builtin", "sample_tiktok_creators_detox.csv", "")


async def process_sku_health_upload(store, file: UploadFile) -> dict[str, Any]:
    raw = await read_csv_upload(file, "SKU 健康度 CSV")
    try:
        result = scan_sku_health_csv(raw, filename=file.filename or "sku_health.csv")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.save_sku_health_analysis(result, filename=file.filename or "")
    _, meta = store.load_sku_health_analysis()
    return _with_source(result, "uploaded_csv", file.filename or "", (meta or {}).get("uploaded_at", ""))


def sku_health_summary(store) -> dict[str, Any]:
    result, meta = store.load_sku_health_analysis()
    if result:
        return _with_source(result, "uploaded_csv", (meta or {}).get("source_filename", ""), (meta or {}).get("uploaded_at", ""))
    return scan_default_sku_health()


def creator_brief_payload(creator_handle: str, sku_code: str, market: str, persona_slice: str) -> dict[str, Any]:
    from ad_growth.creator_affiliate import build_compliant_influencer_brief

    try:
        return build_compliant_influencer_brief(creator_handle=creator_handle, sku_code=sku_code, market=market, persona_slice=persona_slice)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
