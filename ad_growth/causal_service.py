"""Shared upload, persistence and sample-fallback service for v4.4 causal-os engines."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

from ad_growth.audience_defense import audit_t4_audience_packs, combine_defense_results, detect_click_fraud_and_hijack
from ad_growth.causal_incrementality import evaluate_geo_did_csv, optimize_hill_marginal_roas
from ad_growth.causal_store import CausalStore
from ad_growth.omnichannel_service import read_csv_upload

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GEO_SAMPLE = "sample_geo_did_experiment.csv"
AUDIENCE_SAMPLE = "sample_t4_audience_packs.csv"
FRAUD_SAMPLE = "sample_click_fraud_hourly.csv"


def _with_source(result: dict[str, Any], mode: str, filename: str = "", uploaded_at: str = "") -> dict[str, Any]:
    out = dict(result)
    out["data_source_mode"] = mode
    out["source_filename"] = filename
    out["uploaded_at"] = uploaded_at
    out["auto_write_allowed"] = False
    return out


def sample_causal_result() -> dict[str, Any]:
    return {
        "status": "ok",
        "geo_did": evaluate_geo_did_csv((DATA_DIR / GEO_SAMPLE).read_bytes(), filename=GEO_SAMPLE),
        "hill_allocation": optimize_hill_marginal_roas(),
        "auto_write_allowed": False,
    }


def sample_defense_result() -> dict[str, Any]:
    audience = audit_t4_audience_packs((DATA_DIR / AUDIENCE_SAMPLE).read_bytes(), filename=AUDIENCE_SAMPLE)
    fraud = detect_click_fraud_and_hijack((DATA_DIR / FRAUD_SAMPLE).read_bytes(), filename=FRAUD_SAMPLE)
    return combine_defense_results(audience, fraud)


def causal_summary(store: Any) -> dict[str, Any]:
    result, meta = CausalStore(store).load_causal_geo_analysis()
    if result:
        return _with_source(result, "uploaded_csv", (meta or {}).get("source_filename", ""), (meta or {}).get("uploaded_at", ""))
    return _with_source(sample_causal_result(), "sample_builtin", GEO_SAMPLE, "")


def defense_summary(store: Any) -> dict[str, Any]:
    causal_store = CausalStore(store)
    audience, audience_meta = causal_store.load_audience_pack_analysis()
    fraud, fraud_meta = causal_store.load_traffic_defense_analysis()
    if audience or fraud:
        if not audience:
            audience = audit_t4_audience_packs((DATA_DIR / AUDIENCE_SAMPLE).read_bytes(), filename=AUDIENCE_SAMPLE)
        if not fraud:
            fraud = detect_click_fraud_and_hijack((DATA_DIR / FRAUD_SAMPLE).read_bytes(), filename=FRAUD_SAMPLE)
        combined = combine_defense_results(audience, fraud)
        filename = "+".join(x for x in [(audience_meta or {}).get("source_filename", ""), (fraud_meta or {}).get("source_filename", "")] if x)
        uploaded_at = max((audience_meta or {}).get("uploaded_at", ""), (fraud_meta or {}).get("uploaded_at", ""))
        return _with_source(combined, "uploaded_csv", filename, uploaded_at)
    return _with_source(sample_defense_result(), "sample_builtin", f"{AUDIENCE_SAMPLE}+{FRAUD_SAMPLE}", "")


async def process_geo_upload(store: Any, file: UploadFile) -> dict[str, Any]:
    raw = await read_csv_upload(file, "geo-DiD 实验")
    filename = file.filename or "geo_did.csv"
    try:
        result = {
            "status": "ok",
            "geo_did": evaluate_geo_did_csv(raw, filename=filename),
            "hill_allocation": optimize_hill_marginal_roas(),
            "auto_write_allowed": False,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    causal_store = CausalStore(store)
    causal_store.save_causal_geo_analysis(result, filename=filename)
    _, meta = causal_store.load_causal_geo_analysis()
    return _with_source(result, "uploaded_csv", filename, (meta or {}).get("uploaded_at", ""))


async def process_audience_upload(store: Any, file: UploadFile) -> dict[str, Any]:
    raw = await read_csv_upload(file, "T4 人群包")
    filename = file.filename or "audience.csv"
    try:
        result = audit_t4_audience_packs(raw, filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    CausalStore(store).save_audience_pack_analysis(result, filename=filename)
    return defense_summary(store)


async def process_fraud_upload(store: Any, file: UploadFile) -> dict[str, Any]:
    raw = await read_csv_upload(file, "B7 点击欺诈")
    filename = file.filename or "fraud.csv"
    try:
        result = detect_click_fraud_and_hijack(raw, filename=filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    CausalStore(store).save_traffic_defense_analysis(result, filename=filename)
    return defense_summary(store)
