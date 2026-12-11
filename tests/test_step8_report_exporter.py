import asyncio
import json
from pathlib import Path

import pytest

from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.decision_engine import LiveAdPerformance
from ad_growth.ingestors import load_seed_csv
from ad_growth.report_exporter import build_weekly_executive_snapshot, export_weekly_snapshot_to_file
from ad_growth.runtime_config import runtime_config
from ad_growth.storage import AdGrowthStore


@pytest.fixture
def preserve_runtime_state():
    params = runtime_config.get_params()
    skus = list(runtime_config.get_skus().values())
    active = runtime_config.get_active_preset_id()
    yield
    runtime_config.update(params_patch=params, skus_patch=skus)
    if active in {"daily_steady", "peak_promo_scale", "tiktok_profit_defense"}:
        runtime_config.apply_preset(active)


def _seed_store(db_path: str) -> AdGrowthStore:
    store = AdGrowthStore(db_path=db_path)
    clf = HighThroughputAdClassifier()
    clf.client = None
    rows, telemetry = asyncio.run(clf.classify_batch(load_seed_csv()))
    store.save_batch(rows, telemetry, replace=True)
    return store


def test_weekly_executive_snapshot_html_and_pdf_print_styles(tmp_path: Path, preserve_runtime_state):
    store = _seed_store(str(tmp_path / "snap.duckdb"))
    runtime_config.apply_preset("peak_promo_scale")
    bundle = build_weekly_executive_snapshot(
        store=store,
        daily_budget_usd=2000.0,
        focus_sku="M9",
        focus_channel="shopify_dtc",
    )
    doc = bundle["html"]
    assert bundle["active_preset_id"] == "peak_promo_scale"
    assert bundle["modified_param_count"] >= 8
    assert "黑五 / Prime Day 大促放量模式" in doc
    assert "@page" in doc and "@media print" in doc
    assert "print-color-adjust" in doc
    assert "window.print()" in doc
    assert "C1–C23 双口径经营总览" in doc
    assert "G0–G8 八道安全闸与五段式标准作战工单" in doc
    assert "全品类母婴痛点分布" in doc
    assert "当前生效参数、业务口径与计算公式备忘表" in doc
    assert "https://cdn" not in doc and "cdn.jsdelivr" not in doc and "unpkg.com" not in doc
    assert "<script src=" not in doc.lower()

    out_file = tmp_path / "exec_report.html"
    saved = export_weekly_snapshot_to_file(store=store, output_path=str(out_file), focus_sku="M9")
    assert saved["status"] == "exported"
    assert out_file.exists() and out_file.stat().st_size > 8000
    with pytest.raises(ValueError):
        export_weekly_snapshot_to_file(store=store, output_path=str(tmp_path / "bad.txt"))


def test_report_preserves_unmeasured_funnel_semantics(tmp_path: Path, preserve_runtime_state):
    store = _seed_store(str(tmp_path / "unmeasured.duckdb"))
    row = LiveAdPerformance(
        ad_id="U-001",
        sku_code="M5",
        channel="shopify_dtc",
        campaign_role="testing_20",
        days_running=6,
        spend_usd=180.0,
        conversions=3,
        qualified_conversions=3,
        revenue_usd=620.0,
        gtm_fee_usd=20.0,
        hook_3s_rate_pct=33.0,
        thruplay_rate_pct=11.0,
        link_ctr_pct=1.4,
        peak_link_ctr_pct=1.4,
        cpm_usd=11.0,
        frequency=1.5,
        lpv_rate_pct=0.0,
        lcp_sec=2.0,
        atc_rate_pct=0.0,
        ic_to_atc_rate_pct=0.0,
        pur_to_ic_rate_pct=0.0,
        hours_since_last_change=96,
        message_match="MATCHES",
        headline="Unmeasured funnel export",
    )
    store.save_meta_performance_ads([row], {"mode": "uploaded_meta_csv", "source_filename": "unmeasured.csv"})
    bundle = build_weekly_executive_snapshot(store=store)
    doc = bundle["html"]
    assert "LPV:未测" in doc
    assert "ATC:未测" in doc
    assert "IC/ATC:未测" in doc
    assert 'fp-bad">LPV:0' not in doc
    assert 'fp-bad">IC/ATC:0' not in doc


def test_mcp_export_weekly_executive_snapshot_tool(tmp_path: Path):
    from mcp_server import export_weekly_executive_snapshot

    dest = tmp_path / "mcp_weekly_brief.html"
    res = json.loads(
        export_weekly_executive_snapshot(
            output_path=str(dest),
            daily_budget_usd=1800.0,
            focus_sku="M5",
            focus_channel="tiktok_shop",
        )
    )
    assert res["status"] == "exported"
    assert Path(res["file_path"]).exists()
    assert res["total_tickets_count"] >= 1
    assert "Momcozy" in dest.read_text(encoding="utf-8")

    bad = json.loads(export_weekly_executive_snapshot(output_path=str(tmp_path / "bad.txt")))
    assert bad["status"] == "error"
