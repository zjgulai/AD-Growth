"""
Step 18 / v4.4-causal-os acceptance tests.

Covers geo-DiD incrementality, Hill marginal ROAS allocation, T4 audience freshness,
click-fraud radar, cross-domain trigger arbitration, RBAC, MCP expansion and frontend containment.
"""
import asyncio
import inspect
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import daily_patrol
import mcp_server
from ad_growth.security import rate_limiter

from ad_growth.audience_defense import audit_t4_audience_packs, detect_click_fraud_and_hijack
from ad_growth.causal_incrementality import evaluate_geo_did_csv, optimize_hill_marginal_roas
from ad_growth.causal_store import CausalStore
from ad_growth.storage import AdGrowthStore
from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"


def test_geo_did_strips_contaminated_and_non_parallel_pairs_and_exposes_roas_inflation():
    result = evaluate_geo_did_csv((DATA / "sample_geo_did_experiment.csv").read_bytes())

    assert result["valid_pair_count"] == 4
    assert result["excluded_contaminated_pairs"] == ["NA_CONTAMINATED"]
    assert result["excluded_non_parallel_pairs"] == ["EU_NONPARALLEL"]
    assert result["iroas"] == pytest.approx(1.545, abs=0.001)
    assert result["weighted_platform_roas"] == pytest.approx(4.367, abs=0.001)
    assert result["attribution_inflation_pct"] > 150
    assert result["confidence_pct"] >= 95.0
    assert result["brand_crowding_out"] is True
    assert result["scale_verdict"] == "FREEZE_ATTRIBUTION_BUBBLE"
    assert result["auto_write_allowed"] is False


def test_geo_did_honest_low_sample_and_cannibalization_block_scaling():
    low_sample_csv = "\n".join((DATA / "sample_geo_did_experiment.csv").read_text(encoding="utf-8").splitlines()[:3])
    low = evaluate_geo_did_csv(low_sample_csv)
    assert low["valid_pair_count"] == 2
    assert low["honest_low_sample"] is True
    assert low["confidence_pct"] is None
    assert low["scale_verdict"] == "HOLD_INSUFFICIENT_EVIDENCE"

    rows = []
    for idx in range(3):
        rows.append(
            {
                "pair_id": f"P{idx}", "market": "NA", "channel": "meta", "treat_geo": f"T{idx}", "control_geo": f"C{idx}",
                "treat_pre_rev": 100000, "treat_post_rev": 112000, "control_pre_rev": 80000, "control_post_rev": 84000,
                "treat_pre_trend_pct": 4.0, "control_pre_trend_pct": 4.1, "incremental_ad_spend": 4000,
                "platform_attributed_roas": 4.0, "holdout_contaminated": False,
                "brand_cpc_change_pct": 20, "brand_organic_clicks_change_pct": -14,
                "total_brand_clicks_change_pct": 2, "brand_impression_share_pct": 88,
            }
        )
    crowded = evaluate_geo_did_csv(rows)
    assert crowded["iroas"] >= 1.5
    assert crowded["brand_crowding_out"] is True
    assert crowded["scale_verdict"] != "APPROVED_CONTROLLED_SCALE"

    for row in rows:
        row.update({
            "brand_cpc_change_pct": 2, "brand_organic_clicks_change_pct": 0,
            "total_brand_clicks_change_pct": 12, "brand_impression_share_pct": 50,
            "paid_orders_delta": 100, "organic_orders_delta": -70, "total_net_orders_growth_pct": 2.0,
        })
    cannibalized = evaluate_geo_did_csv(rows)
    assert cannibalized["organic_cannibalization"] is True
    assert cannibalized["scale_verdict"] != "APPROVED_CONTROLLED_SCALE"


def test_hill_marginal_roas_equalizer_preserves_total_budget_and_20pct_guardrail():
    channels = [
        {"channel": "meta_scaling", "vmax": 120000, "k": 1500, "alpha": 1.4, "current_budget": 800},
        {"channel": "tiktok_shop", "vmax": 70000, "k": 700, "alpha": 1.6, "current_budget": 300},
        {"channel": "amazon_ppc", "vmax": 90000, "k": 900, "alpha": 1.3, "current_budget": 400},
    ]
    result = optimize_hill_marginal_roas(channels, total_regular_budget=1500)

    assert result["total_budget_before"] == pytest.approx(1500, abs=0.001)
    assert result["total_budget_after"] == pytest.approx(1500, abs=0.001)
    assert result["mobility_reserve_untouched"] is True
    assert result["auto_write_allowed"] is False
    assert result["expected_net_revenue_gain"] > 0
    for row in result["channels"]:
        before = row["budget_before"]
        after = row["budget_after"]
        assert after >= before * 0.8 - 0.001
        assert after <= before * 1.2 + 0.001
        assert row["marginal_roas_after"] >= 0
    tiktok = next(x for x in result["channels"] if x["channel"] == "tiktok_shop")
    assert tiktok["budget_change_pct"] == pytest.approx(20.0, abs=0.01)
    assert tiktok["budget_after"] > tiktok["budget_before"]


def test_t4_audience_exclusion_priority_and_4day_expired_hard_block():
    result = audit_t4_audience_packs((DATA / "sample_t4_audience_packs.csv").read_bytes())
    packs = {x["pack_id"]: x for x in result["packs"]}

    expired_exclusion = packs["E01_REFUND_CA"]
    assert expired_exclusion["freshness_status"] == "P0_GLOBAL_EXCLUSION_BLOCK"
    assert expired_exclusion["exclusion_priority"] == 2
    assert expired_exclusion["rfm_operational_score"] == pytest.approx(20.0, abs=0.01)
    assert expired_exclusion["ltv_strategic_value"] == pytest.approx(11.2, abs=0.01)

    fresh_exclusion = packs["E03_RECENT_30D"]
    assert fresh_exclusion["freshness_status"] == "STALE_WARN_1_3D"
    positive = packs["SEED_IBCLC"]
    assert positive["freshness_status"] == "P1_POSITIVE_PACK_FROZEN"
    assert positive["effective_size"] == 4000
    assert packs["LAL_M5"]["effective_size"] == 26950
    assert result["global_exclusion_block"] is True
    assert result["positive_pack_frozen_count"] == 1
    assert result["auto_write_allowed"] is False


def test_b7_click_fraud_three_signatures_and_listing_hijack_detection():
    result = detect_click_fraud_and_hijack((DATA / "sample_click_fraud_hourly.csv").read_bytes())
    rows = {x["campaign_id"]: x for x in result["campaigns"]}

    suspect = rows["TT-M5-MORNINGSPIKE"]
    assert suspect["hit_count"] == 3
    assert set(suspect["signals"]) == {"SIG1_STAT_OUTLIER", "SIG2_MORNING_EXHAUSTION", "SIG3_09_11_SPIKE"}
    assert suspect["verdict"] == "P0_CLICK_FRAUD_SUSPECTED"
    assert suspect["recommended_action"] == "FREEZE_BID_ESCALATION_EXPORT_EVIDENCE_APPEAL_INVALID_CLICKS"

    healthy = rows["META-M5-HEALTHY"]
    assert healthy["hit_count"] == 0
    assert healthy["verdict"] == "CLEAN_TRAFFIC"

    hijack = rows["AMZ-S12-HIJACK"]
    assert hijack["listing_hijack_alert"] is True
    assert hijack["hijack_verdict"] == "P0_LISTING_HIJACK_ALERT"
    assert result["p0_click_fraud_count"] == 1
    assert result["listing_hijack_count"] == 1
    assert result["auto_write_allowed"] is False


def test_trigger_hub_deduplicates_root_causes_orders_priorities_and_flags_conflicts(tmp_path):
    store = AdGrowthStore(str(tmp_path / "trigger-hub.duckdb"))
    causal_store = CausalStore(store)
    causal_store.save_causal_geo_analysis(
        {
            "geo_did": evaluate_geo_did_csv((DATA / "sample_geo_did_experiment.csv").read_bytes()),
            "hill_allocation": optimize_hill_marginal_roas(),
        },
        filename="sample_geo_did_experiment.csv",
    )
    causal_store.save_audience_pack_analysis(
        audit_t4_audience_packs((DATA / "sample_t4_audience_packs.csv").read_bytes()),
        filename="sample_t4_audience_packs.csv",
    )
    causal_store.save_traffic_defense_analysis(
        detect_click_fraud_and_hijack((DATA / "sample_click_fraud_hourly.csv").read_bytes()),
        filename="sample_click_fraud_hourly.csv",
    )

    hub = synthesize_cross_domain_trigger_hub(store)
    assert hub["raw_signal_count"] >= hub["deduplicated_count"]
    assert hub["folded_symptom_count"] >= len(hub["incidents"])
    tier_order = {"TIER1_COMPLIANCE": 1, "TIER2_SAFETY_TRACKING_DEFENSE": 2, "TIER3_INVENTORY_MARGIN": 3, "TIER4_GROWTH_CAUSAL_OPT": 4}
    tiers = [tier_order[x["tier"]] for x in hub["incidents"]]
    assert tiers == sorted(tiers)
    assert any(x["root_cause"].startswith("RC_T4_EXCLUSION_STALE") for x in hub["incidents"])
    assert any(x["root_cause"].startswith("RC_CLICK_FRAUD") for x in hub["incidents"])
    assert any(x["folded_symptom_count"] >= 1 for x in hub["incidents"])

    conflicts = {x["conflict_type"] for x in hub["conflicts"]}
    assert "PLATFORM_ROAS_VS_CAUSAL_IROAS" in conflicts
    causal_conflict = next(x for x in hub["conflicts"] if x["conflict_type"] == "PLATFORM_ROAS_VS_CAUSAL_IROAS")
    assert causal_conflict["winning_rule"] == "CAUSAL_INCREMENTALITY_VETOES_PLATFORM_ATTRIBUTION"
    assert "冻结追加预算" in causal_conflict["arbitration_decision"]
    assert causal_conflict["conflict_id"].startswith("CONF-")
    assert causal_conflict["sku_or_channel"]
    assert "平台自报加权 ROAS" in causal_conflict["side_a_growth_claim"]
    assert "geo-DiD iROAS" in causal_conflict["side_b_constraint_claim"]
    assert hub["auto_write_allowed"] is False


ADMIN = {"username": "rootadmin", "password": "<test-only-admin-password>", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "<test-only-operator-password>", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "<test-only-guest-password>", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}


@pytest.fixture()
def prod_env(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-key-32chars-minimum-length!")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([ADMIN, OPERATOR, GUEST]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def test_rbac_guest_readonly_vs_operator_uploads_and_10mb_csv_guard(prod_env, tmp_path, monkeypatch):
    st = AdGrowthStore(str(tmp_path / "causal-rbac.duckdb"))
    monkeypatch.setattr(app_module, "store", st)
    uploads = [
        ("/api/v4/causal/upload-geo-csv", DATA / "sample_geo_did_experiment.csv"),
        ("/api/v4/defense/upload-audience-csv", DATA / "sample_t4_audience_packs.csv"),
        ("/api/v4/defense/upload-fraud-csv", DATA / "sample_click_fraud_hourly.csv"),
    ]
    reads = ["/api/v4/trigger-hub", "/api/v4/causal/summary", "/api/v4/defense/summary"]
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]}).status_code == 200
        for path in reads:
            assert client.get(path).status_code == 200, path
        assert client.get("/api/v4/causal/sample-geo-csv").status_code == 200
        assert client.get("/api/v4/defense/sample-csv?kind=audience").status_code == 200
        assert client.get("/api/v4/defense/sample-csv?kind=fraud").status_code == 200
        assert client.get("/api/v4/defense/sample-csv?kind=bad").status_code == 422
        for path, csv_file in uploads:
            resp = client.post(path, files={"file": (csv_file.name, csv_file.read_bytes(), "text/csv")})
            assert resp.status_code == 403, path
        for path in ("/api/v4/causal/reset", "/api/v4/defense/reset"):
            assert client.post(path).status_code == 403, path

    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": OPERATOR["username"], "password": OPERATOR["password"]}).status_code == 200
        for path, csv_file in uploads:
            resp = client.post(path, files={"file": (csv_file.name, csv_file.read_bytes(), "text/csv")})
            assert resp.status_code == 200, (path, resp.text)
        bad_ext = client.post("/api/v4/causal/upload-geo-csv", files={"file": ("bad.txt", b"not csv", "text/plain")})
        assert bad_ext.status_code == 400
        too_large = client.post("/api/v4/defense/upload-fraud-csv", files={"file": ("big.csv", b"x" * (10 * 1024 * 1024 + 1), "text/csv")})
        assert too_large.status_code in {400, 413}

    causal_store = CausalStore(st)
    assert causal_store.load_causal_geo_analysis()[0] is not None
    assert causal_store.load_audience_pack_analysis()[0] is not None
    assert causal_store.load_traffic_defense_analysis()[0] is not None


def test_mcp_39_tools_registered_and_v44_tools_functional(tmp_path, monkeypatch):
    st = AdGrowthStore(str(tmp_path / "mcp-v44.duckdb"))
    monkeypatch.setattr(mcp_server, "store", st)
    assert len(mcp_server.mcp._tool_manager._tools) == 68
    assert "reset" in inspect.signature(mcp_server.evaluate_geo_did_incrementality_csv).parameters
    assert "reset" in inspect.signature(mcp_server.audit_t4_audience_freshness_and_click_fraud).parameters

    geo = json.loads(mcp_server.evaluate_geo_did_incrementality_csv(csv_path=str(DATA / "sample_geo_did_experiment.csv")))
    assert geo["geo_did"]["valid_pair_count"] == 4
    assert geo["geo_did"]["iroas"] == pytest.approx(1.545, abs=0.001)

    hill = json.loads(mcp_server.optimize_hill_marginal_roas_allocation(total_regular_budget=1500))
    assert hill["total_budget_after"] == pytest.approx(1500, abs=0.001)
    assert hill["mobility_reserve_untouched"] is True

    defense = json.loads(mcp_server.audit_t4_audience_freshness_and_click_fraud(
        audience_csv_path=str(DATA / "sample_t4_audience_packs.csv"),
        fraud_csv_path=str(DATA / "sample_click_fraud_hourly.csv"),
    ))
    assert defense["audience"]["positive_pack_frozen_count"] == 1
    assert defense["fraud"]["p0_click_fraud_count"] == 1

    hub = json.loads(mcp_server.run_cross_domain_trigger_hub())
    assert hub["engine_count"] == 10
    assert hub["strategic_conflict_count"] >= 1
    assert hub["auto_write_allowed"] is False


def test_daily_patrol_includes_trigger_hub_overview_without_breaking_exit_codes(tmp_path):
    store = AdGrowthStore(str(tmp_path / "patrol-v44.duckdb"))
    summary_json = tmp_path / "patrol-summary.json"
    result = asyncio.run(daily_patrol.run_daily_patrol(
        source="seed_csv", report_path=str(tmp_path / "patrol.html"), json_summary_out=str(summary_json),
        dry_run=True, skip_notify=True, store=store,
    ))
    assert result["status"] in {"ok", "p0_halt_alert"}
    overview = result["trigger_hub_overview"]
    assert overview["engine_count"] == 10
    assert overview["deduplicated_count"] >= 1
    assert "strategic_conflict_count" in overview
    persisted = json.loads(summary_json.read_text(encoding="utf-8"))
    assert persisted["trigger_hub_overview"]["engine_count"] == 10
    assert daily_patrol.main(["--source", "not_a_source"]) == 1


def test_v44_preserves_5_step_nav_zero_gradient_and_kander_modularity():
    html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    css = (REPO_ROOT / "static" / "warroom.css").read_text(encoding="utf-8")
    causal_js = (REPO_ROOT / "static" / "causal_os.js").read_text(encoding="utf-8")
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")

    assert html.count('<button class="nav-link') == 5
    assert html.count("<script") == 15
    assert 'src="/static/causal_os.js?v=6.0.0rc1"' in html
    assert html.index('src="/static/omnichannel.js?v=6.0.0rc1"') < html.index('src="/static/causal_os.js?v=6.0.0rc1"') < html.index('src="/static/cmdk.js?v=6.0.0rc1"')
    assert 'id="sub-01-overview"' in html and 'id="sub-01-trigger"' in html and 'id="sub-01-causal"' in html
    assert 'id="sub-02-defense"' in html
    assert "linear-gradient" not in css and "radial-gradient" not in css
    assert ".table-scroll" in css and "overflow-x:auto" in css
    assert "refreshTriggerHub" in causal_js and "refreshCausalSummary" in causal_js and "refreshDefenseSummary" in causal_js
    assert '"/api/v4/trigger-hub"' in causal_js and '"/api/v4/causal/summary"' in causal_js and '"/api/v4/defense/summary"' in causal_js
    assert "打开跨域异常路由与冲突仲裁 (Trigger Hub)" in cmdk
    assert "打开 geo-DiD 真实增量与 Hill 边际实验室" in cmdk
    assert "打开 T4 人群新鲜度锁与反欺诈雷达" in cmdk
    assert len((REPO_ROOT / "static" / "causal_os.js").read_text(encoding="utf-8").splitlines()) <= 420
    assert len((REPO_ROOT / "ad_growth" / "causal_incrementality.py").read_text(encoding="utf-8").splitlines()) <= 420
    assert len((REPO_ROOT / "ad_growth" / "trigger_hub.py").read_text(encoding="utf-8").splitlines()) <= 420
    assert len((REPO_ROOT / "app.py").read_text(encoding="utf-8").splitlines()) <= 1000
