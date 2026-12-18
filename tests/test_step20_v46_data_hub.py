"""Step 20 / v4.6-data-hub acceptance tests: circuit breakers, shared-pool quotas, cache, RBAC, contracts."""
import asyncio
import json
import re
from pathlib import Path

import duckdb, pytest
from fastapi.testclient import TestClient

import app as app_module, mcp_server
from ad_growth import credential_vault as vault, data_hub_store as hub, data_router as dr
from ad_growth.data_catalog import PRICE_TRAP_RATIO_THRESHOLD, calculate_acquisition_cost_comparison, get_connector, list_connectors
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
ADMIN = {"username": "rootadmin", "password": "<test-only-admin-password>", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "<test-only-operator-password>", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "<test-only-guest-password>", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}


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


def _fake_monid(payload_rows=None, cost_usd=0.0):
    async def fake(provider, endpoint, input_body, **kw):
        rows = payload_rows if payload_rows is not None else [{"title": "t", "body": "it leaks and i hate it"}]
        return {"status": "COMPLETED", "output": {"results": rows, "markdown": "# md\npayload"}, "cost_usd": cost_usd, "run_id": "r1", "no_data": False}
    return fake

def test_credential_vault_encrypts_at_rest_in_duckdb_and_never_stores_plaintext(store):
    secret = "<test-only-monid-key>"
    vault.save_provider_credential(store, "MONID_API_KEY", secret, updated_by="pytest")
    with duckdb.connect(store.db_path) as con:
        rows = con.execute("SELECT * FROM provider_credentials").fetchall()
        ciphertext = con.execute("SELECT secret_ciphertext FROM provider_credentials WHERE key_name='MONID_API_KEY'").fetchone()[0]
    raw_rows = str(rows)
    assert ciphertext.startswith("enc:v1:")
    assert secret not in raw_rows
    assert vault.decrypt_secret(ciphertext) == secret
    parts = ciphertext.split(":")
    parts[-1] = "0" * 64
    with pytest.raises(ValueError, match="Vault MAC verification failed"):
        vault.decrypt_secret(":".join(parts))

def test_credential_hot_reload_priority_web_vault_overrides_env_and_revert_works(store, monkeypatch):
    import ad_growth.live_radar as live_radar

    monkeypatch.setenv("SCRAPECREATORS_API_KEY", "env_key_111")
    monkeypatch.setenv("DUCKDB_PATH", store.db_path)
    vault.save_provider_credential(store, "SCRAPECREATORS_API_KEY", "vault_key_222", updated_by="pytest")
    assert vault.resolve_secret(store, "SCRAPECREATORS_API_KEY") == "vault_key_222"
    assert vault.resolve_secret(None, "SCRAPECREATORS_API_KEY") == "vault_key_222"

    captured = {}
    async def fake_fetch(url, headers=None, **kwargs):
        captured["x-api-key"] = (headers or {}).get("x-api-key", "")
        return json.dumps({"searchResults": []}).encode("utf-8"), "application/json"

    monkeypatch.setattr(live_radar, "safe_fetch_bytes", fake_fetch)
    asyncio.run(live_radar._fetch_scrapecreators("Eufy", 1, "NA"))
    assert captured["x-api-key"] == "vault_key_222"

    vault.delete_provider_credential(store, "SCRAPECREATORS_API_KEY")
    assert vault.resolve_secret(store, "SCRAPECREATORS_API_KEY") == "env_key_111"
    asyncio.run(live_radar._fetch_scrapecreators("Eufy", 1, "NA"))
    assert captured["x-api-key"] == "env_key_111"
    monkeypatch.setenv("SCRAPECREATORS_API_BASE", "https://evil.example")
    with pytest.raises(ValueError, match="pinned official HTTPS host"):
        asyncio.run(live_radar._fetch_scrapecreators("Eufy", 1, "NA"))

def test_credential_api_zero_echo_role_masking_and_admin_only_rbac(prod_env, tmp_path, monkeypatch):
    secret = "<test-only-scrapecreators-key>"
    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "cred-rbac.duckdb")))
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": ADMIN["username"], "password": ADMIN["password"]}).status_code == 200
        saved = client.put("/api/v4/credentials", json={"key_name": "SCRAPECREATORS_API_KEY", "secret": secret})
        assert saved.status_code == 200
        assert secret not in saved.text
        admin_rows = client.get("/api/v4/credentials").json()["credentials"]
        admin_row = next(r for r in admin_rows if r["key_name"] == "SCRAPECREATORS_API_KEY")
        assert admin_row["masked_preview"] == "••••" + secret[-4:]
        assert admin_row["source"] == "web_vault"
    for account in (OPERATOR, GUEST):
        with TestClient(app_module.app) as client:
            assert client.post("/api/auth/login", json={"username": account["username"], "password": account["password"]}).status_code == 200
            body = client.get("/api/v4/credentials")
            row = next(r for r in body.json()["credentials"] if r["key_name"] == "SCRAPECREATORS_API_KEY")
            assert row["is_configured"] is True
            assert row["source"] == "web_vault"
            assert row["masked_preview"] == ""
            assert secret not in body.text
            assert secret[-4:] not in body.text
            assert client.put("/api/v4/credentials", json={"key_name": "SCRAPECREATORS_API_KEY", "secret": "<test-only-updated-key>"}).status_code == 403
            assert client.delete("/api/v4/credentials/SCRAPECREATORS_API_KEY").status_code == 403  # pragma: allowlist secret
            assert client.post("/api/v4/credentials/SCRAPECREATORS_API_KEY/verify").status_code == 403  # pragma: allowlist secret

def test_verify_provider_key_pins_official_domain_and_rejects_unknown_keys(store):
    secret = "<test-only-monid-key>"
    vault.save_provider_credential(store, "MONID_API_KEY", secret, updated_by="pytest")
    captured = {}
    async def fake_fetch(url, headers=None, **kwargs):
        captured["url"] = url
        captured["headers"] = headers or {}
        captured["timeout"] = kwargs.get("timeout_sec")
        captured["max_redirects"] = kwargs.get("max_redirects")
        return b"{}", "application/json"
    result = asyncio.run(vault.verify_provider_key(store, "MONID_API_KEY", fetcher=fake_fetch))
    assert result["status"] == "VERIFIED_OK"
    assert (captured["url"], captured["timeout"], captured["max_redirects"]) == ("https://api.monid.ai/v1/runs?limit=1", 6.0, 0)
    assert captured["headers"]["Authorization"] == f"Bearer {secret}"
    assert secret not in json.dumps(result)
    with pytest.raises(ValueError, match="unknown provider key"):
        asyncio.run(vault.verify_provider_key(store, "EVIL_CUSTOM_KEY", fetcher=fake_fetch))

def test_dataforseo_verify_requires_official_api_status_20000(store):
    vault.save_provider_credential(store, "DATAFORSEO_API_KEY", "login_valid:password_valid_123", updated_by="pytest")
    async def rejected_fetch(url, headers=None, **kwargs):
        return json.dumps({"status_code": 40101, "status_message": "Invalid Credentials."}).encode(), "application/json"
    rejected = asyncio.run(vault.verify_provider_key(store, "DATAFORSEO_API_KEY", fetcher=rejected_fetch))
    assert rejected["status"] == "AUTH_REJECTED_401_403"
    async def accepted_fetch(url, headers=None, **kwargs):
        return json.dumps({"status_code": 20000, "status_message": "Ok."}).encode(), "application/json"
    accepted = asyncio.run(vault.verify_provider_key(store, "DATAFORSEO_API_KEY", fetcher=accepted_fetch))
    assert accepted["status"] == "VERIFIED_OK"

def test_catalog_covers_all_7_scenarios_and_flags_price_trap_by_ratio(store):
    scenarios = {c["scenario"] for c in list_connectors()}
    assert scenarios == {"competitor_ads", "social_video_voc", "landing_page_markdown", "ecommerce_reviews_bsr", "serp_seo_geo", "tech_pixel_b2b", "first_party_truth"}
    assert len(list_connectors()) >= 24
    scr = next(c for c in list_connectors() if c["connector_id"] == "scrapecreators_fb_ads")
    assert scr["config_source"] in {"web_vault", "env", "unconfigured"}
    assert next(c for c in list_connectors() if c["connector_id"] == "adg_safe_static_probe")["config_source"] == "builtin_free"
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
    assert (blocked["status"], blocked["charged_data_api_cost_usd"], hub.spend_today_usd(store)) == ("BLOCKED_MAX_COST_ZERO_QUOTA_REACHED", 0.0, 0.0)
    hub.update_policy(store, {"max_cost_zero_lock": True})
    paid_insp = dr.inspect_connector_run(store, "scrapecreators_fb_ads", 10)
    assert paid_insp["verdict"] == "BLOCKED_MAX_COST_ZERO_LOCK"

def test_per_run_and_daily_workspace_budget_circuit_breakers(store, monkeypatch):
    hub.update_policy(store, {"per_run_cap_usd": 5.0})
    caller_limited = asyncio.run(dr.execute_routed_collection(store, "ecommerce_reviews_bsr", "B0BTEST0", "NA", max_cost_usd=0.10, planned_calls=200))
    assert (caller_limited["status"], "maxCost" in caller_limited["blocker"], hub.spend_today_usd(store)) == ("BLOCKED_MAX_COST_CAP", True, 0.0)
    hub.update_policy(store, {"per_run_cap_usd": 0.10})
    out = asyncio.run(dr.execute_routed_collection(store, "ecommerce_reviews_bsr", "B0BTEST", "NA", max_cost_usd=5.0, planned_calls=200))
    assert (out["status"], out["charged_data_api_cost_usd"], hub.spend_today_usd(store)) == ("BLOCKED_BUDGET_CAP", 0.0, 0.0)
    hub.update_policy(store, {"per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 0.0001})
    out2 = asyncio.run(dr.execute_routed_collection(store, "ecommerce_reviews_bsr", "B0BTEST2", "NA", max_cost_usd=5.0, planned_calls=200))
    assert (out2["status"], hub.spend_today_usd(store)) == ("BLOCKED_BUDGET_CAP", 0.0)
    monkeypatch.setenv("MONID_API_KEY", "test-monid-key")
    monkeypatch.setattr(dr, "monid_run_and_wait", _fake_monid(cost_usd=0.25))
    violation = asyncio.run(dr.execute_routed_collection(store, "social_video_voc", "paid-edge", "NA", max_cost_usd=0.0, connector_id="monid_sft_youtube"))
    assert (violation["status"], violation["charged_data_api_cost_usd"], hub.spend_today_usd(store)) == ("BLOCKED_MAX_COST_ZERO_LOCK", 0.25, 0.25)
    assert "绝不改写为 $0" in violation["blocker"] and hub.cache_get(store, hub.cache_key_for("social_video_voc", "paid-edge", "NA")) is None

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

def test_eu_multicountry_inspect_scales_call_and_cost_estimates_transparently(store):
    single = dr.inspect_connector_run(store, "scrapecreators_fb_ads", planned_calls=10, eu_countries=["DE"])
    multi = dr.inspect_connector_run(store, "scrapecreators_fb_ads", planned_calls=10, eu_countries=["DE", "GB", "FR"])
    assert single["planned_calls"] == 10
    assert multi["planned_calls"] == single["planned_calls"] * 3
    assert multi["estimated_data_api_cost_usd"] == pytest.approx(single["estimated_data_api_cost_usd"] * 3)
    assert multi["eu_countries"] == ["DE", "GB", "FR"]
    assert multi["eu_country_fanout_multiplier"] == 3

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

def test_mcp_48_tools_registered_and_zero_secret_leakage_in_mcp_and_skill_md(tmp_path, monkeypatch):
    from ad_growth.skill_protocol import render_skill_md

    st = AdGrowthStore(str(tmp_path / "mcp-v46.duckdb"))
    monkeypatch.setattr(mcp_server, "store", st)
    secret = "<test-only-monid-noleak-QZ7X>"
    vault.save_provider_credential(st, "MONID_API_KEY", secret, updated_by="pytest")
    tools = mcp_server.mcp._tool_manager._tools
    assert len(tools) == 64
    for name in ["list_provider_credentials_readiness", "discover_and_inspect_data_connectors", "execute_budget_guarded_data_collection", "ingest_free_youtube_reddit_voc_to_counter_pack", "calculate_data_stack_unit_economics"]:
        assert callable(getattr(mcp_server, name))
    readiness_text = mcp_server.list_provider_credentials_readiness()
    readiness = json.loads(readiness_text)
    assert readiness["total_count"] == 9
    row = next(r for r in readiness["credentials"] if r["key_name"] == "MONID_API_KEY")
    assert row["is_configured"] is True
    assert row["source"] == "web_vault"
    assert "masked_preview" not in readiness_text
    assert secret not in readiness_text
    assert "QZ7X" not in readiness_text
    skill_md = render_skill_md(st)
    assert "mcp_tools_count: 62" in skill_md
    assert secret not in skill_md
    assert "QZ7X" not in skill_md
    assert "Data Hub" in skill_md or "data_hub" in skill_md

def test_provider_clients_hoisting_zero_regression():
    import ad_growth.live_radar as live_radar
    import ad_growth.provider_clients as pc
    assert live_radar._normalize_scrapecreators_ad is pc._normalize_scrapecreators_ad
    assert live_radar._normalize_tikhub_ad is pc._normalize_tikhub_ad
    assert callable(live_radar._fetch_scrapecreators) and callable(live_radar._fetch_tikhub)
    assert len((REPO_ROOT / "ad_growth" / "live_radar.py").read_text(encoding="utf-8").splitlines()) < 390

def test_data_hub_direct_keys_hot_override_firecrawl_and_litescrape(store, monkeypatch):
    import ad_growth.data_catalog as catalog
    import ad_growth.provider_clients as pc
    monkeypatch.setenv("DUCKDB_PATH", store.db_path)
    vault.save_provider_credential(store, "FIRECRAWL_API_KEY", "fc_vault_999", updated_by="pytest")
    vault.save_provider_credential(store, "LITESCRAPE_API_KEY", "ls_vault_999", updated_by="pytest")
    seen = {}
    async def fake_fetch(url, headers=None, **kwargs):
        seen[url] = headers or {}
        payload = {"data": {"markdown": "# LP", "metadata": {"title": "LP"}}} if "firecrawl" in url else {"organic_results": [{"title": "R", "link": "https://example.com", "snippet": "s"}]}
        return json.dumps(payload).encode(), "application/json"
    monkeypatch.setattr(pc, "safe_fetch_bytes", fake_fetch)
    conn = get_connector("firecrawl_scrape")
    assert catalog.connector_config_source(conn) == "web_vault" and catalog.connector_is_configured(conn)
    fire = asyncio.run(dr._execute_connector(conn, "momcozy.com", "NA", 1))
    serp = asyncio.run(dr._execute_connector(get_connector("litescrape_serp"), "wearable pump", "NA", 1))
    assert fire["mode"] == "firecrawl_direct" and serp["mode"] == "litescrape_direct"
    assert seen["https://api.firecrawl.dev/v2/scrape"]["Authorization"] == "Bearer fc_vault_999"
    assert next(h for u, h in seen.items() if "api.litescrape.com" in u)["Authorization"] == "Bearer ls_vault_999"

def test_proxy_key_vault_hot_override_refreshes_llm_clients(tmp_path, monkeypatch):
    from ad_growth.classifier import HighThroughputAdClassifier
    from ad_growth.multimodal import MultimodalEnricher
    monkeypatch.setenv("PROXY_API_KEY", "<test-only-env-proxy-key>")
    db_path = tmp_path / "proxy_vault.duckdb"
    monkeypatch.setenv("DUCKDB_PATH", str(db_path))
    vault.save_provider_credential(str(db_path), "PROXY_API_KEY", "<test-only-vault-proxy-key>", updated_by="pytest")
    clf = HighThroughputAdClassifier()
    assert clf._client().api_key == "<test-only-vault-proxy-key>"
    vault.delete_provider_credential(str(db_path), "PROXY_API_KEY")
    assert clf._client().api_key == "<test-only-env-proxy-key>"
    monkeypatch.delenv("PROXY_API_KEY")
    assert clf._client() is None
    vault.save_provider_credential(str(db_path), "PROXY_API_KEY", "<test-only-vault-proxy-key>", updated_by="pytest")
    enricher = MultimodalEnricher(cache_dir=str(tmp_path / "mm"))
    assert enricher._client().api_key == "<test-only-vault-proxy-key>"

def test_kander_line_limits_live_radar_under_390_and_impeccable_contracts():
    new_files = ["ad_growth/credential_vault.py", "ad_growth/provider_clients.py", "ad_growth/data_catalog.py", "ad_growth/data_hub_store.py", "ad_growth/data_router.py", "ad_growth/data_hub_router.py", "ad_growth/data_hub_mcp_tools.py", "static/data_hub.js", "static/tools.html", "static/tools.js", "tests/test_step20_v46_data_hub.py"]
    for rel in new_files:
        lines = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        assert lines <= 375, f"{rel} has {lines} lines"
    assert len((REPO_ROOT / "ad_growth/credential_vault.py").read_text(encoding="utf-8").splitlines()) <= 320
    assert len((REPO_ROOT / "ad_growth/live_radar.py").read_text(encoding="utf-8").splitlines()) <= 390
    assert len((REPO_ROOT / "app.py").read_text(encoding="utf-8").splitlines()) < 980
    assert len((REPO_ROOT / "mcp_server.py").read_text(encoding="utf-8").splitlines()) < 980
    assert len((REPO_ROOT / "tests/test_step20_v46_data_hub.py").read_text(encoding="utf-8").splitlines()) <= 370
    index_text = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert index_text.count('<button class="nav-link') == 5
    assert "数据源路由与密钥保险箱" in index_text
    assert "35 个 MCP 工具" not in index_text
    for rel in ["static/tools.html", "static/tools.js", "static/data_hub.js"]:
        content = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "linear-gradient" not in content and "radial-gradient" not in content
        assert "border-left" not in content
        assert not re.search(r"font-size\s*:\s*(?:[0-9]|1[01])(?:\.\d+)?px", content), rel
    tools_js = (REPO_ROOT / "static" / "tools.js").read_text(encoding="utf-8")
    data_hub_js = (REPO_ROOT / "static" / "data_hub.js").read_text(encoding="utf-8")
    assert "me.user.role" in tools_js
    assert "/api/v4/credentials" in tools_js and "/api/v4/credentials" in data_hub_js and 'type="password" autocomplete="new-password"' in tools_js and 'type="password" autocomplete="new-password"' in data_hub_js
    assert "eu_countries" in tools_js
    tools_html = (REPO_ROOT / "static" / "tools.html").read_text(encoding="utf-8")
    assert "filter-protocol" in tools_html and "filter-readiness" in tools_html and 'id="filter-keyword" autocomplete="off"' in tools_html
    assert "connectorProtocols" in tools_js and "toolsFilter.protocol" in tools_js and "toolsFilter.readiness" in tools_js
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")
    assert "sub05:datahub" in cmdk and "action:open_tools" in cmdk
    assert "activateSub05" in cmdk
