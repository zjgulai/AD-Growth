"""Step 20 / v4.6-data-hub acceptance tests: circuit breakers, shared-pool quotas, cache, RBAC, contracts."""
import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth import data_hub_store as hub
from ad_growth import data_router as dr
from ad_growth.data_catalog import PRICE_TRAP_RATIO_THRESHOLD, calculate_acquisition_cost_comparison, get_connector, list_connectors
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN = {"username": "rootadmin", "password": "AdminPass#9982", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "BuyerPass#5521", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "GuestPass#3310", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}


@pytest.fixture()
def prod_env(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v46-session-secret-32chars-minimum!")
    monkeypatch.setenv("SKILL_DISCOVERY_TOKEN", "v46-skill-token-secret-991")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([ADMIN, OPERATOR, GUEST]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture()
def store(tmp_path):
    return AdGrowthStore(str(tmp_path / "data-hub.duckdb"))


def _fake_monid(payload_rows=None):
    async def fake(provider, endpoint, input_body, **kw):
        rows = payload_rows if payload_rows is not None else [{"title": "t", "body": "it leaks and i hate it"}]
        return {"status": "COMPLETED", "output": {"results": rows, "markdown": "# md\npayload"}, "cost_usd": 0.0, "run_id": "r1", "no_data": False}
    return fake


def test_catalog_covers_all_7_scenarios_and_flags_price_trap_by_ratio(store):
    scenarios = {c["scenario"] for c in list_connectors()}
    assert scenarios == {"competitor_ads", "social_video_voc", "landing_page_markdown", "ecommerce_reviews_bsr", "serp_seo_geo", "tech_pixel_b2b", "first_party_truth"}
    assert len(list_connectors()) >= 24
    for scenario in scenarios:
        primary = [c for c in list_connectors(scenario) if c["recommended_waterfall_rank"] == 1]
        assert primary, f"{scenario} missing rank-1 primary route"
    comp = calculate_acquisition_cost_comparison()
    wf = comp["ad_growth_waterfall_optimal"]
    assert wf["data_api_cost_usd"] != wf["estimated_host_llm_cost_usd"]
    assert wf["estimated_host_llm_cost_usd"] > 0
    assert comp["savings_vs_saas_pct"] > 90
    trap_insp = dr.inspect_connector_run(store, "ai_extractor_trap", 10)
    assert trap_insp["verdict"] == "WARN_PRICE_TRAP"
    assert trap_insp["price_trap_ratio_vs_cheapest"] >= PRICE_TRAP_RATIO_THRESHOLD


def test_discover_inspect_run_enforces_max_cost_zero_hard_lock(store, monkeypatch):
    monkeypatch.setenv("MONID_API_KEY", "test-monid-key")
    monkeypatch.setattr(dr, "monid_run_and_wait", _fake_monid())
    for i in range(200):
        hub.save_ledger_entry(store, {"run_id": f"fill{i}", "connector_id": "monid_sft_youtube", "status": "COMPLETED", "billing_type": "FREE_QUOTA", "cost_usd": 0.0, "pool_key": "sft_social"})
    blocked = asyncio.run(dr.execute_routed_collection(store, "social_video_voc", "topic-quota", "NA", max_cost_usd=0.0))
    assert blocked["status"] == "BLOCKED_MAX_COST_ZERO_QUOTA_REACHED"
    assert blocked["charged_data_api_cost_usd"] == 0.0
    assert hub.spend_today_usd(store) == 0.0
    hub.update_policy(store, {"max_cost_zero_lock": True})
    paid_insp = dr.inspect_connector_run(store, "scrapecreators_fb_ads", 10)
    assert paid_insp["verdict"] == "BLOCKED_MAX_COST_ZERO_LOCK"


def test_per_run_and_daily_workspace_budget_circuit_breakers(store):
    hub.update_policy(store, {"per_run_cap_usd": 0.10})
    out = asyncio.run(dr.execute_routed_collection(store, "ecommerce_reviews_bsr", "B0BTEST", "NA", max_cost_usd=5.0, planned_calls=200))
    assert out["status"] == "BLOCKED_BUDGET_CAP"
    assert out["charged_data_api_cost_usd"] == 0.0
    assert hub.spend_today_usd(store) == 0.0
    hub.update_policy(store, {"per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 0.0001})
    out2 = asyncio.run(dr.execute_routed_collection(store, "ecommerce_reviews_bsr", "B0BTEST2", "NA", max_cost_usd=5.0, planned_calls=200))
    assert out2["status"] == "BLOCKED_BUDGET_CAP"
    assert hub.spend_today_usd(store) == 0.0


def test_sha256_markdown_disk_cache_hit_zero_cost_and_7day_ttl_purge(store, tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_HUB_CACHE_DIR", str(tmp_path / "md_cache"))
    key = hub.cache_key_for("social_video_voc", "cached-topic", "NA")
    hub.cache_put(store, key, "# cached markdown", "monid_sft_reddit", ttl_days=7)
    out = asyncio.run(dr.execute_routed_collection(store, "social_video_voc", "cached-topic", "NA", max_cost_usd=0.0))
    assert out["cache_hit"] is True
    assert out["charged_data_api_cost_usd"] == 0.0
    assert hub.pool_usage(store, "sft_social")["pool_daily_used"] == 0
    with store._conn() as con:
        con.execute("UPDATE data_hub_md_cache SET created_at=? WHERE cache_key=?", ["2020-01-01T00:00:00+00:00", out.get("cache", {}).get("cache_key") or hub.cache_get(store, key)["cache_key"]])
    purged = hub.purge_expired_raw_cache(store, ttl_days=7)
    assert purged >= 1
    assert hub.cache_get(store, key) is None


def test_quota_ledger_tracks_shared_pool_not_per_endpoint(store, monkeypatch):
    monkeypatch.setenv("MONID_API_KEY", "test-monid-key")
    monkeypatch.setattr(dr, "monid_run_and_wait", _fake_monid())
    asyncio.run(dr.execute_routed_collection(store, "social_video_voc", "topic-yt", "NA", max_cost_usd=0.0, connector_id="monid_sft_youtube"))
    asyncio.run(dr.execute_routed_collection(store, "social_video_voc", "topic-rd", "NA", max_cost_usd=0.0, connector_id="monid_sft_reddit"))
    usage = hub.pool_usage(store, "sft_social")
    assert usage["pool_daily_used"] == 2, "shared pool must deduct 2 across endpoints, not 1 per endpoint"
    assert usage["pool_hourly_used"] == 2
    assert usage["sft_global_daily_used"] == 2, "sft_global pool deducts in lockstep"


def test_free_youtube_reddit_voc_pipeline_strips_pii_reroutes_stock_and_passes_veto_gate(store):
    result = asyncio.run(dr.ingest_free_youtube_reddit_to_voc_pack(store, "Eufy S1 Pro wearable pump", "NA"))
    assert result["status"] == "COMPLETED"
    assert result["charged_data_api_cost_usd"] == 0.0
    summary = result["summary"]
    assert summary["pii_redaction_count"] >= 2
    assert set(summary["sources"]) == {"youtube", "reddit"}
    packs = result["counter_packs"]
    assert packs
    assert any(pk["selected_sku"] for pk in packs)
    for pk in packs:
        assert pk["compliance"]["all_cuts_not_blocked"] is True
        assert pk["compliance"]["anti_trademark_disparagement"] is True
    serialized = json.dumps(result, ensure_ascii=False)
    assert "tiredmomma2026@gmail.com" not in serialized
    assert "415-555-0132" not in serialized
    assert "@pumpingmomma" not in serialized


def test_data_router_ssrf_guard_blocks_internal_ips_and_zero_key_leakage(store, monkeypatch, prod_env):
    for target in ["http://169.254.0.23", "127.0.0.1", "http://192.168.1.10/admin"]:
        with pytest.raises(ValueError, match="内网|本机|metadata"):
            asyncio.run(dr.execute_routed_collection(store, "landing_page_markdown", target, "NA", max_cost_usd=0.0))
    monkeypatch.setenv("MONID_API_KEY", "secret-monid-999")
    monkeypatch.setattr(app_module, "store", store)
    with TestClient(app_module.app) as client:
        client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]})
        catalog_text = client.get("/api/v4/data-hub/catalog").text
        inspect_text = client.post("/api/v4/data-hub/inspect", json={"connector_id": "monid_sft_youtube", "planned_calls": 5}).text
    assert "secret-monid-999" not in catalog_text
    assert "secret-monid-999" not in inspect_text


def test_standalone_tools_page_auth_and_three_role_rbac(prod_env, tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "rbac.duckdb")))
    with TestClient(app_module.app, follow_redirects=False) as client:
        anon = client.get("/tools")
        assert anon.status_code in {302, 401}
        client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]})
        assert client.get("/tools").status_code == 200
        assert client.get("/api/v4/data-hub/catalog").status_code == 200
        assert client.post("/api/v4/data-hub/inspect", json={"connector_id": "monid_sft_youtube"}).status_code == 200
        assert client.post("/api/v4/data-hub/run", json={"scenario": "social_video_voc", "target_query": "x"}).status_code == 403
        assert client.put("/api/v4/data-hub/policy", json={"per_run_cap_usd": 0.5}).status_code == 403
    with TestClient(app_module.app) as client:
        client.post("/api/auth/login", json={"username": OPERATOR["username"], "password": OPERATOR["password"]})
        assert client.post("/api/v4/data-hub/run", json={"scenario": "social_video_voc", "target_query": "x"}).status_code == 200
        assert client.put("/api/v4/data-hub/policy", json={"per_run_cap_usd": 0.5}).status_code == 403
    with TestClient(app_module.app) as client:
        client.post("/api/auth/login", json={"username": ADMIN["username"], "password": ADMIN["password"]})
        assert client.put("/api/v4/data-hub/policy", json={"per_run_cap_usd": 0.5}).status_code == 200


def test_mcp_data_hub_4_new_tools_registered_and_functional(tmp_path, monkeypatch):
    st = AdGrowthStore(str(tmp_path / "mcp-v46.duckdb"))
    monkeypatch.setattr(mcp_server, "store", st)
    tools = mcp_server.mcp._tool_manager._tools
    assert len(tools) == 47
    for name in ["discover_and_inspect_data_connectors", "execute_budget_guarded_data_collection", "ingest_free_youtube_reddit_voc_to_counter_pack", "calculate_data_stack_unit_economics"]:
        assert callable(getattr(mcp_server, name))
    disc = json.loads(mcp_server.discover_and_inspect_data_connectors(scenario="social_video_voc"))
    assert disc["connector_count"] >= 5
    insp = json.loads(mcp_server.discover_and_inspect_data_connectors(connector_id="monid_sft_youtube", planned_calls=5))
    assert insp["verdict"] in {"ALLOW_FREE", "QUOTA_EXHAUSTED_WILL_WATERFALL"}
    run = json.loads(mcp_server.execute_budget_guarded_data_collection(scenario="social_video_voc", target_query="mcp-test-topic", max_cost_usd=0.0))
    assert run["status"] in {"COMPLETED", "BLOCKED_MAX_COST_ZERO_QUOTA_REACHED"}
    voc = json.loads(mcp_server.ingest_free_youtube_reddit_voc_to_counter_pack(topic_or_competitor="Eufy S1 Pro"))
    assert voc["status"] == "COMPLETED"
    assert voc["charged_data_api_cost_usd"] == 0.0
    econ = json.loads(mcp_server.calculate_data_stack_unit_economics())
    assert econ["ad_growth_waterfall_optimal"]["data_api_cost_usd"] >= 0


def test_provider_clients_hoisting_zero_regression():
    import ad_growth.live_radar as live_radar
    import ad_growth.provider_clients as pc
    assert live_radar._normalize_scrapecreators_ad is pc._normalize_scrapecreators_ad
    assert live_radar._normalize_tikhub_ad is pc._normalize_tikhub_ad
    assert callable(live_radar._fetch_scrapecreators) and callable(live_radar._fetch_tikhub)
    radar_lines = len((REPO_ROOT / "ad_growth" / "live_radar.py").read_text(encoding="utf-8").splitlines())
    assert radar_lines < 390


def test_kander_line_limits_impeccable_zero_border_left_and_5_step_nav_contract():
    new_files = ["ad_growth/provider_clients.py", "ad_growth/data_catalog.py", "ad_growth/data_hub_store.py", "ad_growth/data_router.py", "ad_growth/data_hub_router.py", "ad_growth/data_hub_mcp_tools.py", "static/data_hub.js", "static/tools.html", "static/tools.js", "tests/test_step20_v46_data_hub.py"]
    for rel in new_files:
        lines = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        assert lines <= 380, f"{rel} has {lines} lines"
    assert len((REPO_ROOT / "app.py").read_text(encoding="utf-8").splitlines()) < 980
    assert len((REPO_ROOT / "mcp_server.py").read_text(encoding="utf-8").splitlines()) < 980
    index_text = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert index_text.count('<button class="nav-link') == 5
    assert "35 个 MCP 工具" not in index_text
    for rel in ["static/tools.html", "static/tools.js", "static/data_hub.js"]:
        content = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "linear-gradient" not in content and "radial-gradient" not in content
        assert "border-left" not in content
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")
    assert "sub05:datahub" in cmdk and "action:open_tools" in cmdk
    assert "activateSub05" in cmdk
