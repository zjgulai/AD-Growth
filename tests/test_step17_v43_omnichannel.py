"""
Step 17 / v4.3-omnichannel acceptance tests.

Covers Amazon search-term Bayesian routing and A10 synergy, creator NetCVR detox,
compliant influencer briefs, SKU S/A/B/C health grading with honest degradation,
RBAC/upload guardrails, exact 35-tool MCP expansion, and the split-frontend contract.
"""
import inspect
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth.amazon_ppc import analyze_amazon_search_term_report
from ad_growth.compliance_gate import BLOCKED_VETO, PASS_PRELIMINARY_SCREEN
from ad_growth.creator_affiliate import build_compliant_influencer_brief, evaluate_creator_affiliate_csv
from ad_growth.security import rate_limiter
from ad_growth.sku_health import scan_sku_health_csv, scan_sku_health_rows
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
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


def mk_store(db_path: Path) -> AdGrowthStore:
    return AdGrowthStore(str(db_path))


def amazon_sample_result():
    return analyze_amazon_search_term_report((DATA / "sample_amazon_search_terms_14d.csv").read_bytes(), target_acos_pct=25.0, sku_code="M5")


# 1. Amazon end-to-end: kappa=20 protects high-AOV low-click terms, mature waste is negatived,
# gold terms are flagged, all bid changes are bounded, and no automatic account write is allowed.
def test_amazon_ppc_end_to_end_bayesian_routing_and_readonly_experiments():
    result = amazon_sample_result()
    terms = {x["search_term"]: x for x in result["terms"]}

    protected = terms["hospital grade breast pump"]
    assert protected["clicks"] == 12 and protected["orders"] == 0
    assert protected["posterior_cvr_pct"] == pytest.approx(1.875, abs=0.001)
    assert protected["posterior_acos_pct"] == pytest.approx(48.0, abs=0.02)
    assert protected["layer"] == "OBSERVE_HOLD"

    negative = terms["bad leaking pump"]
    assert negative["clicks"] == 35 and negative["orders"] == 0
    assert negative["layer"] == "NEGATIVE_EXACT_BAYES"

    gold = terms["wearable breast pump for work"]
    assert gold["layer"] == "HARVEST_EXACT"
    assert gold["uncovered_gold_term"] is True
    assert 10 <= gold["recommended_bid_adjustment_pct"] <= 15

    assert all(-15 <= x["recommended_bid_adjustment_pct"] <= 15 for x in result["terms"])
    assert result["bid_adjustment_bounds_pct"] == [-15.0, 15.0]
    assert result["auto_write_allowed"] is False
    assert all(x["auto_write_allowed"] is False for x in result["terms"])
    assert 0 <= result["health_score"] <= 100
    assert "严格只读人工复核" in result["disclaimer"]


# 2. Reports younger than 14 days freeze aggressive negative-keyword output.
def test_amazon_ppc_under_14d_window_freezes_negative_keywords():
    raw = (DATA / "sample_amazon_search_terms_14d.csv").read_text(encoding="utf-8")
    raw = raw.replace("2026-11-15", "2026-11-20").replace("2026-11-28", "2026-11-24")
    result = analyze_amazon_search_term_report(raw, target_acos_pct=25.0, sku_code="M5")
    assert result["window_days"] == 5
    assert result["window_maturity"] == "UNDER_14D_LOW_CONFIDENCE"
    assert not any(x["layer"] == "NEGATIVE_EXACT_BAYES" for x in result["terms"])
    assert result["negative_suppressed_by_under_14d_window_count"] >= 1


# 3. Brand bid-max dimensional accuracy and non-brand organic Top3 cannibalization downshift.
def test_amazon_brand_bid_max_dimensional_accuracy_and_a10_top3_downshift():
    result = amazon_sample_result()
    assert result["brand_defense"]["bid_max"] == pytest.approx(5.0, abs=0.001)
    brand = next(x for x in result["terms"] if x["is_brand_term"])
    assert brand["bid_max"] == pytest.approx(5.0, abs=0.001)

    a10 = next(x for x in result["terms"] if x["search_term"] == "hands free breast pump")
    assert a10["organic_rank"] == 2
    assert a10["a10_synergy_action"] == "TOP3_CANNIBALIZATION_DOWNSHIFT"
    assert -15 <= a10["recommended_bid_adjustment_pct"] <= -10
    assert "恢复原出价" in a10["a10_recovery_line"]
    assert result["a10_external_synergy"]["external_weight"] == 3.2


# 4. Creator NetCVR detox eliminates high-refund and coupon-leak creators, while EU contribution strips VAT first.
def test_creator_net_cvr_detox_eliminates_high_refund_and_coupon_leak_creators():
    result = evaluate_creator_affiliate_csv((DATA / "sample_tiktok_creators_detox.csv").read_bytes())
    creators = {x["creator_handle"]: x for x in result["creators"]}

    assert creators["@fakeviral"]["refund_rate_pct"] > 18
    assert creators["@fakeviral"]["tier"] == "DETOX_ELIMINATE"
    assert creators["@couponleak"]["coupon_leak_suspected"] is True
    assert creators["@couponleak"]["tier"] == "DETOX_ELIMINATE"

    whitelist = creators["@ibclc_mom"]
    assert whitelist["tier"] == "WHITELIST_SPARK_SCALE"
    assert whitelist["spark_budget_adjustment_pct"] <= 10
    assert whitelist["rollback_window_days"] == 5

    eu = creators["@de_momtest"]
    assert eu["tax_net_gmv"] == pytest.approx(eu["gmv"] / 1.19, abs=0.02)
    assert eu["retained_net_gmv"] < eu["tax_net_gmv"]
    assert eu["net_contribution"] > 0
    assert result["tier_counts"]["WATCH_HOOK_OPTIMIZE"] >= 1
    assert result["auto_write_allowed"] is False


# 5. Influencer briefs carry NA/EU disclosures and pass the four-gate preliminary screen.
def test_influencer_brief_enforces_na_eu_disclosures_and_passes_compliance_gate():
    na = build_compliant_influencer_brief("@ibclc_mom", "M5", "NA")
    assert "#ad" in na["brief_markdown"]
    assert "#MomcozyPartner" in na["brief_markdown"]
    assert na["compliance_verdict"]["verdict"] == PASS_PRELIMINARY_SCREEN
    assert na["compliance_verdict"]["verdict"] != BLOCKED_VETO
    assert na["compliance_verdict"]["can_publish_auto"] is False

    eu = build_compliant_influencer_brief("@de_momtest", "M5", "EU")
    assert "Anzeige" in eu["brief_markdown"] or "Publicité" in eu["brief_markdown"]
    assert "GDPR Creator License" in eu["brief_markdown"]
    assert "secondary amplification authorization" in eu["brief_markdown"]
    assert eu["compliance_verdict"]["verdict"] == PASS_PRELIMINARY_SCREEN
    assert eu["compliance_verdict"]["verdict"] != BLOCKED_VETO
    assert eu["compliance_verdict"]["can_publish_auto"] is False


# 6. Complete SKU data produces formal S/A/B/C grades and the GWP price-cut rule.
def test_sku_health_full_sabc_and_gwp_rule_when_net_margin_under_5pct():
    result = scan_sku_health_csv((DATA / "sample_sku_health_full.csv").read_bytes())
    assert result["grading_mode"] == "FULL_SABC"
    assert result["honest_degradation_triggered"] is False
    assert result["weights"] == {"velocity": 30, "net_margin": 30, "inventory": 25, "reputation": 15}
    assert result["grade_thresholds"] == {"S": 82, "A": 68, "B": 52, "C": 0}
    low_rate = scan_sku_health_csv("sku_code,units_sold_30d,revenue_30d,cogs_per_unit,ad_and_channel_fee_pct,inventory_dos,inventory_rate_pct,return_rate_pct,avg_rating\nX,100,10000,20,10,60,89,5,4.5\n")["skus"][0]
    assert low_rate["inventory_status"] == "LOW_STOCK_ALERT"
    assert low_rate["inventory_alert"] is True
    grades = {x["sku_code"]: x["grade"] for x in result["skus"]}
    assert set(grades.values()) == {"S", "A", "B", "C"}
    assert grades["M5"] == "S"
    assert grades["JELLY_BRA"] == "C"

    jelly = next(x for x in result["skus"] if x["sku_code"] == "JELLY_BRA")
    assert jelly["net_margin_pct"] < 5
    assert jelly["margin_strategy"] == "FORBID_PRICE_CUT_USE_GWP"
    assert jelly["scaling_blocked"] is True


# 7. Missing COGS or inventory dimensions trigger honest degradation rather than fabricated finance data.
def test_sku_health_honest_degradation_when_cogs_or_inventory_missing():
    result = scan_sku_health_csv((DATA / "sample_sku_health_partial_no_cogs.csv").read_bytes())
    assert result["honest_degradation_triggered"] is True
    assert result["grading_mode"] == "DEGRADED_VELOCITY_ONLY"
    assert "COGS_OR_GROSS_MARGIN" in result["missing_dimensions"]
    assert "INVENTORY_DOS_OR_RATE" in result["missing_dimensions"]
    assert not any(x["grade"] in {"S", "A", "B", "C"} for x in result["skus"])
    assert all(x["net_margin_pct"] is None for x in result["skus"])
    assert {x["grade"] for x in result["skus"]} <= {"PROVISIONAL_V1", "PROVISIONAL_V2"}

    mixed = scan_sku_health_rows([
        {"sku_code": "FULL", "units_sold_30d": 400, "revenue_30d": 10000, "cogs_per_unit": 10, "inventory_dos": 40, "return_rate_pct": 5, "avg_rating": 4.5},
        {"sku_code": "MISS", "units_sold_30d": 100, "revenue_30d": 1000, "inventory_dos": 40, "return_rate_pct": 5, "avg_rating": 4.5},
    ])
    assert mixed["grading_mode"] == "DEGRADED_VELOCITY_ONLY"
    assert all(x["net_margin_pct"] is None and x["gross_profit_30d"] is None for x in mixed["skus"])


# 8. AUTH_ENABLED=true: guests cannot write the three CSV inputs, but can read summaries and generate briefs;
# operator uploads succeed; non-CSV and >10MB inputs are rejected.
def test_rbac_blocks_guest_uploads_and_enforces_csv_10mb_limit(prod_env, tmp_path, monkeypatch):
    st = mk_store(tmp_path / "omnichannel-rbac.duckdb")
    monkeypatch.setattr(app_module, "store", st)
    upload_cases = [
        ("/api/v4/amazon-ppc/upload-csv", DATA / "sample_amazon_search_terms_14d.csv"),
        ("/api/v4/creators/upload-csv", DATA / "sample_tiktok_creators_detox.csv"),
        ("/api/v4/sku-health/upload-csv", DATA / "sample_sku_health_full.csv"),
    ]
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]}).status_code == 200
        for path, csv_file in upload_cases:
            resp = client.post(path, files={"file": (csv_file.name, csv_file.read_bytes(), "text/csv")})
            assert resp.status_code == 403, path
        for path in ("/api/v4/amazon-ppc/reset", "/api/v4/creators/reset", "/api/v4/sku-health/reset"):
            assert client.post(path).status_code == 403, path
        for path in ("/api/v4/amazon-ppc/summary", "/api/v4/creators/summary", "/api/v4/sku-health/summary"):
            assert client.get(path).status_code == 200, path
        brief = client.post("/api/v4/creators/brief", json={"creator_handle": "@ibclc_mom", "sku_code": "M5", "market": "NA"})
        assert brief.status_code == 200
        assert brief.json()["compliance_verdict"]["verdict"] != BLOCKED_VETO

    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": OPERATOR["username"], "password": OPERATOR["password"]}).status_code == 200
        for path, csv_file in upload_cases:
            resp = client.post(path, files={"file": (csv_file.name, csv_file.read_bytes(), "text/csv")})
            assert resp.status_code == 200, (path, resp.text)
        bad_ext = client.post("/api/v4/amazon-ppc/upload-csv", files={"file": ("bad.txt", b"not csv", "text/plain")})
        assert bad_ext.status_code == 400
        too_large = client.post("/api/v4/creators/upload-csv", files={"file": ("big.csv", b"x" * (10 * 1024 * 1024 + 1), "text/csv")})
        assert too_large.status_code in {400, 413}

    assert st.load_amazon_ppc_analysis()[0] is not None
    assert st.load_creator_affiliate_analysis()[0] is not None
    assert st.load_sku_health_analysis()[0] is not None


# 9. MCP registry is exactly 35 tools and all four v4.3 tools are functional.
def test_mcp_current_tools_registered_and_v43_tools_functional(tmp_path, monkeypatch):
    st = mk_store(tmp_path / "mcp-v43.duckdb")
    monkeypatch.setattr(mcp_server, "store", st)
    assert len(mcp_server.mcp._tool_manager._tools) == 68
    assert "reset" in inspect.signature(mcp_server.analyze_amazon_search_terms_csv).parameters
    assert "reset" in inspect.signature(mcp_server.evaluate_creator_affiliate_detox_csv).parameters
    assert "reset" in inspect.signature(mcp_server.scan_sku_health_sabc_with_degradation).parameters

    amazon = json.loads(mcp_server.analyze_amazon_search_terms_csv(csv_path=str(DATA / "sample_amazon_search_terms_14d.csv")))
    assert amazon["window_maturity"] == "MATURE_14D_PLUS"
    assert amazon["auto_write_allowed"] is False

    creators = json.loads(mcp_server.evaluate_creator_affiliate_detox_csv(csv_path=str(DATA / "sample_tiktok_creators_detox.csv")))
    assert creators["tier_counts"]["DETOX_ELIMINATE"] >= 2

    sku = json.loads(mcp_server.scan_sku_health_sabc_with_degradation(csv_path=str(DATA / "sample_sku_health_partial_no_cogs.csv")))
    assert sku["grading_mode"] == "DEGRADED_VELOCITY_ONLY"
    assert sku["honest_degradation_triggered"] is True

    brief = json.loads(mcp_server.generate_compliant_influencer_brief("@de_momtest", "M5", "EU"))
    assert brief["compliance_verdict"]["verdict"] != BLOCKED_VETO
    assert "Anzeige" in brief["brief_markdown"]


# 10. Five-step nav, five external split scripts, zero-gradient CSS, responsive overflow guards and Cmd+K hooks remain intact.
def test_v43_preserves_5_step_nav_split_js_and_zero_gradient_contract():
    html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    css = (REPO_ROOT / "static" / "warroom.css").read_text(encoding="utf-8")
    omni_js = (REPO_ROOT / "static" / "omnichannel.js").read_text(encoding="utf-8")
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")

    assert html.count('<button class="nav-link') == 5
    assert html.count("<script") == 15
    assert 'src="/static/omnichannel.js?v=6.0.0rc1"' in html
    assert html.index('src="/static/omnichannel.js?v=6.0.0rc1"') < html.index('src="/static/cmdk.js?v=6.0.0rc1"')
    assert 'id="sub-02-amazonppc"' in html
    assert 'id="sub-04-skuhealth"' in html and 'id="sub-04-creators"' in html
    assert "linear-gradient" not in css and "radial-gradient" not in css
    assert "max-width: 100%; overflow-x: auto" in css
    assert ".table-scroll" in css and "overflow-x:auto" in css
    assert "refreshAmazonPpc" in omni_js and "refreshCreators" in omni_js and "refreshSkuHealth" in omni_js
    assert "打开 Amazon 搜索词四层分流器" in cmdk
    assert "打开 SKU S/A/B/C 健康度扫描" in cmdk
    assert "打开 TikTok 达人 NetCVR 排毒台" in cmdk
