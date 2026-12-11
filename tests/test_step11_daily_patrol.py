import asyncio
import json
from pathlib import Path

import pytest

import daily_patrol
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.ingestors import load_seed_csv
from ad_growth.runtime_config import runtime_config
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def preserve_runtime_config():
    snapshot = runtime_config.snapshot_state()
    yield
    runtime_config.restore_snapshot(snapshot)


def test_daily_patrol_end_to_end_healthy_pipeline_and_temporary_preset(tmp_path: Path, preserve_runtime_config):
    before_preset = runtime_config.get_active_preset_id()
    store = AdGrowthStore(db_path=str(tmp_path / "patrol_ok.duckdb"))
    report_html = tmp_path / "reports" / "patrol_ok.html"
    summary_json = tmp_path / "reports" / "summary_ok.json"

    res = asyncio.run(
        daily_patrol.run_daily_patrol(
            source="seed_csv",
            meta_csv_path=str(REPO_ROOT / "data" / "sample_meta_ads_manager_en.csv"),
            orders_csv_path=str(REPO_ROOT / "data" / "sample_shopify_orders_healthy.csv"),
            preset_id="peak_promo_scale",
            daily_budget_usd=2000.0,
            focus_sku="M9",
            focus_channel="shopify_dtc",
            report_path=str(report_html),
            json_summary_out=str(summary_json),
            dry_run=True,
            store=store,
        )
    )

    assert res["status"] == "ok"
    assert res["preset"]["active_preset_id"] == "peak_promo_scale"
    assert res["preset"]["temporary"] is True
    assert res["right_brain_telemetry"]["unique_analyzed_ads"] == 25
    assert res["l0_gate"]["p0_halt"] is False
    assert res["l0_reconciliation"]["order_discrepancy_pct"] == 19.1
    assert res["l0_reconciliation"]["g2_status"] == "G2_HEALTHY"
    assert report_html.exists() and report_html.stat().st_size > 8000
    assert "黑五 / Prime Day 大促放量模式" in report_html.read_text(encoding="utf-8")
    assert summary_json.exists()
    assert json.loads(summary_json.read_text(encoding="utf-8"))["status"] == "ok"
    assert res["notification"]["dry_run"] is True
    assert res["notification"]["summary"]["momcozy_p0_leaks"] >= 2
    assert res["notification"]["summary"]["l0_p0_halt"] is False

    # --preset is a bounded patrol override, not a persistent global mutation.
    assert runtime_config.get_active_preset_id() == before_preset
    assert runtime_config.get_params()["shopify_target_roas"] != 3.3


def test_daily_patrol_p0_halt_exit_code_2_and_red_alert_summary(tmp_path: Path, monkeypatch):
    iso_db = tmp_path / "patrol_halt.duckdb"
    monkeypatch.setattr(daily_patrol, "AdGrowthStore", lambda: AdGrowthStore(db_path=str(iso_db)))

    report_html = tmp_path / "patrol_halt.html"
    summary_json = tmp_path / "patrol_halt_summary.json"
    rc = daily_patrol.main(
        [
            "--source", "seed_csv",
            "--orders-csv", str(REPO_ROOT / "data" / "sample_shopify_orders_broken_g2.csv"),
            "--report-path", str(report_html),
            "--json-summary-out", str(summary_json),
            "--dry-run",
            "--fail-on-p0-halt",
        ]
    )

    assert rc == 2
    assert report_html.exists()
    data = json.loads(summary_json.read_text(encoding="utf-8"))
    assert data["status"] == "p0_halt_alert"
    assert data["l0_gate"]["p0_halt"] is True
    assert data["l0_reconciliation"]["p0_halt_triggered"] is True
    assert data["notification"]["summary"]["l0_p0_halt"] is True


def test_daily_patrol_usage_error_uses_exit_code_1_not_p0_code_2():
    assert daily_patrol.main(["--source", "not_a_source"]) == 1
    assert daily_patrol.main(["--daily-budget", "0"]) == 1


def test_daily_patrol_missing_orders_csv_is_fatal_exit_code_1(tmp_path: Path, monkeypatch):
    iso_db = tmp_path / "patrol_missing.duckdb"
    monkeypatch.setattr(daily_patrol, "AdGrowthStore", lambda: AdGrowthStore(db_path=str(iso_db)))
    summary_json = tmp_path / "missing_summary.json"

    rc = daily_patrol.main(
        [
            "--source", "seed_csv",
            "--orders-csv", str(tmp_path / "missing_orders.csv"),
            "--report-path", str(tmp_path / "missing.html"),
            "--json-summary-out", str(summary_json),
            "--dry-run",
        ]
    )
    assert rc == 1
    assert not summary_json.exists()


def test_daily_patrol_csv_file_source_requires_real_csv(tmp_path: Path):
    store = AdGrowthStore(db_path=str(tmp_path / "patrol_csv_source.duckdb"))
    with pytest.raises(ValueError, match="竞品素材 CSV 路径不能为空"):
        asyncio.run(
            daily_patrol.run_daily_patrol(
                source="csv_file",
                source_target="",
                skip_notify=True,
                store=store,
            )
        )

    bad = tmp_path / "ads.txt"
    bad.write_text("ad_id,brand\nA1,Eufy\n", encoding="utf-8")
    with pytest.raises(ValueError, match="仅支持 .csv"):
        asyncio.run(
            daily_patrol.run_daily_patrol(
                source="csv_file",
                source_target=str(bad),
                skip_notify=True,
                store=store,
            )
        )


def test_runtime_config_snapshot_restore_roundtrip(preserve_runtime_config):
    before = runtime_config.snapshot_state()
    runtime_config.apply_preset("peak_promo_scale")
    assert runtime_config.get_active_preset_id() == "peak_promo_scale"
    assert runtime_config.get_params()["shopify_target_roas"] == 3.3

    runtime_config.restore_snapshot(before)
    assert runtime_config.get_active_preset_id() == before["active_preset_id"]
    assert runtime_config.get_params() == before["params"]
    assert runtime_config.get_skus() == before["skus"]


def test_dynamic_evergreen_threshold_controls_winner_query(tmp_path: Path, preserve_runtime_config):
    store = AdGrowthStore(db_path=str(tmp_path / "evergreen.duckdb"))
    clf = HighThroughputAdClassifier()
    clf.client = None
    rows, tel = asyncio.run(clf.classify_batch(load_seed_csv()))
    store.save_batch(rows, tel, replace=True)

    runtime_config.update({"evergreen_winner_min_days": 45})
    default_count = len(store.list_ads(winners_only=True))
    runtime_config.update({"evergreen_winner_min_days": 90})
    strict_count = len(store.list_ads(winners_only=True))
    runtime_config.update({"evergreen_winner_min_days": 14})
    loose_count = len(store.list_ads(winners_only=True))

    assert strict_count <= default_count < loose_count


def test_daily_patrol_github_workflow_contract():
    text = (REPO_ROOT / ".github" / "workflows" / "daily_patrol.yml").read_text(encoding="utf-8")
    assert 'cron: "0 1 * * *"' in text
    assert "workflow_dispatch:" in text
    assert "actions/upload-artifact@v4" in text
    assert "retention-days: 30" in text
    assert "PATROL_FAIL_ON_P0_HALT" in text
    assert "python daily_patrol.py" in text
