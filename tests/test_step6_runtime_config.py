from pathlib import Path

import pytest

from ad_growth.decision_engine import generate_8gate_five_part_tickets, schedule_80_20_testing_slots
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.meta_csv_parser import parse_meta_ads_manager_csv
from ad_growth.runtime_config import PARAMETER_SCHEMA, RuntimeConfigManager, runtime_config


@pytest.fixture
def preserve_runtime_config():
    params = runtime_config.get_params()
    skus = list(runtime_config.get_skus().values())
    yield
    runtime_config.update(params_patch=params, skus_patch=skus)


def test_every_parameter_has_caliber_formula_and_provenance():
    assert len(PARAMETER_SCHEMA) >= 40
    for item in PARAMETER_SCHEMA:
        assert item["key"]
        assert item["label"]
        assert item["caliber"] and len(item["caliber"]) >= 12
        assert item["formula"] and len(item["formula"]) >= 8
        assert item["source"]
        assert item["min"] <= item["default"] <= item["max"]


def test_isolated_duckdb_persistence_for_runtime_config(tmp_path: Path):
    db_file = str(tmp_path / "cfg_persist.duckdb")
    mgr1 = RuntimeConfigManager(db_path=db_file)
    mgr1.update(params_patch={"usd_to_rmb_fx": 7.35})

    mgr2 = RuntimeConfigManager(db_path=db_file)
    assert mgr2.get_params()["usd_to_rmb_fx"] == 7.35


def test_runtime_config_rejects_unknown_nonfinite_and_out_of_range_values(tmp_path: Path):
    mgr = RuntimeConfigManager(db_path=str(tmp_path / "cfg_validate.duckdb"))
    with pytest.raises(ValueError, match="未知运行时参数"):
        mgr.update(params_patch={"not_a_real_parameter": 1.0})
    with pytest.raises(ValueError, match="NaN|Infinity"):
        mgr.update(params_patch={"usd_to_rmb_fx": float("nan")})
    with pytest.raises(ValueError, match="超出允许范围"):
        mgr.update(params_patch={"usd_to_rmb_fx": 99.0})
    with pytest.raises(ValueError, match="未知 SKU"):
        mgr.update(skus_patch=[{"sku_code": "NOPE", "aov_usd": 99.0}])
    with pytest.raises(ValueError, match="超出允许范围"):
        mgr.update(skus_patch=[{"sku_code": "M9", "inventory_rate_pct": 140.0}])


def test_live_runtime_config_updates_gates_slots_l0_and_restores_snapshot(preserve_runtime_config):
    assert evaluate_sku_economics_gate("M5", "tiktok_shop")["margin_locked"] is True
    assert evaluate_sku_economics_gate("S12_PRO", "amazon_halo")["inventory_locked"] is True

    runtime_config.update(
        params_patch={"tiktok_min_margin_pct": 15.0, "scaling_budget_ratio": 0.70},
        skus_patch=[{"sku_code": "S12_PRO", "inventory_rate_pct": 93.0}],
    )

    assert evaluate_sku_economics_gate("M5", "tiktok_shop")["margin_locked"] is False
    assert evaluate_sku_economics_gate("S12_PRO", "amazon_halo")["inventory_locked"] is False

    plan = schedule_80_20_testing_slots(total_daily_budget_usd=1000.0, sku_code="M9", channel="shopify_dtc")
    assert plan["budget_split"]["scaling_80_daily_usd"] == 700.0
    assert plan["budget_split"]["testing_20_daily_usd"] == 300.0

    runtime_config.update(params_patch={"l0_purchase_eq_halt_min": 8.8})
    diag = generate_8gate_five_part_tickets()
    assert diag["l0_gate"]["p0_halt"] is True


def test_meta_csv_cny_normalization_follows_live_runtime_fx(preserve_runtime_config):
    raw_zh = Path("data/sample_meta_ads_manager_zh.csv").read_text(encoding="utf-8").encode("gb18030")
    runtime_config.update(params_patch={"usd_to_rmb_fx": 8.0})
    rows, report = parse_meta_ads_manager_csv(raw_zh, filename="zh.csv")
    assert rows
    assert report.detected_currency == "CNY"
    assert report.fx_rate_to_usd == 0.125


def test_v32_frontend_keeps_xss_helpers_and_unmeasured_metric_semantics():
    html = Path("static/index.html").read_text(encoding="utf-8")
    js = Path("static/warroom.js").read_text(encoding="utf-8")
    css = Path("static/warroom.css").read_text(encoding="utf-8")
    assert "/static/warroom.css" in html
    assert "/static/warroom.js" in html
    assert "function escapeHtml" in js
    assert "function jsStr" in js
    assert "pctOrUnmeasured" in js
    assert "未测" in js
    assert "escapeHtml(t.headline" in js or "escapeHtml((t.headline" in js
    assert "view-config" in html
    assert "meta-dropzone" in html
    assert "drawer-body" in html
    assert ".app-shell" in css
