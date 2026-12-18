"""Step 27 / v6.0.0-alpha2 Brand Guard 9-Market 7-Platform 5-State Cases, Dossiers & $220 Monthly Cap."""
from __future__ import annotations

import asyncio, datetime as dt, json, os, shutil, subprocess
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth import data_hub_store as hub, data_router as dr
from ad_growth.brand_guard_cases import ingest_ad_observation_to_case, list_brand_cases
from ad_growth.brand_guard_evidence import build_v6_enforcement_dossier, resolve_country_proxy_config
from ad_growth.brand_guard_v6_rules import MOMCOZY_7_NETWORKS, NINE_MARKETS, list_9market_patrol_matrix, normalize_market_code, scan_v6_fingerprint_chain, triage_serp_ad_zero_click
from ad_growth.mcp_catalog_meta import HEAVY_ASYNC_TOOLS, TOOL_METADATA, build_public_manifest
from ad_growth.mcp_jobs import get_job_registry
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC = REPO_ROOT / "static"


def _fresh_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    monkeypatch.setenv("AD_GROWTH_EVIDENCE_DIR", str(tmp_path / "evidence_shots"))
    st = AdGrowthStore(str(tmp_path / "v60a2.duckdb"))
    monkeypatch.setattr(app_module, "store", st)
    rate_limiter.reset()
    return st


def test_tian_yu_impact_2501885_banner_2939095_full_forensic_reconstruction(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    lp = (
        "https://momcozy.com/pages/mothers-day-sale?utm_source=impact_radius&utm_medium=affiliate"
        "&utm_campaign=2501885&utm_content=920*300.jpg_2939095&im_ref=IM-9928173-US&gad_source=1&gad_campaignid=24584705420"
    )
    obs = {
        "market": "US", "keyword": "momcozy", "position": 1, "display_domain": "www.momcozy.com",
        "ad_url": lp, "headline": "Momcozy Official Store - 30% Off",
        "verified_payer_name": "TIAN, YU", "verified_payer_country": "China",
    }
    triage = triage_serp_ad_zero_click(store, obs)
    assert triage["triage_verdict"] == "P0_AD_HIJACKING_DIRECT"
    assert triage["zero_click_flagged"] is True and triage["official_payer_verified"] is False
    out = asyncio.run(ingest_ad_observation_to_case(store, obs))
    assert out["case_created"] is True
    case = out["case"]
    assert (case["network"], case["publisher_id"], case["click_ref"], case["gad_campaign_id"]) == ("Impact", "2501885", "IM-9928173-US", "24584705420")
    assert case["banner_misuse_detected"] is True and case["creative_id"] == "2939095"
    dossier = build_v6_enforcement_dossier(case)
    assert "DISPLAY BANNER LINK LAUNDERING" in dossier["network_clawback_letter_en"]
    assert "2501885" in dossier["network_clawback_letter_en"] and "2939095" in dossier["network_clawback_letter_en"]
    assert "TIAN, YU" in dossier["network_clawback_letter_en"] and "24584705420" in dossier["network_clawback_letter_en"]


def test_zero_click_payer_triage_skips_official_momcozy_without_wasting_clicks(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    for payer in ("深圳市路特创新科技有限公司", "Hong Kong Lute Technology Co., Limited"):
        row = {"market": "US", "keyword": "momcozy m5", "display_domain": "www.momcozy.com", "ad_url": "https://momcozy.com/products/m5", "headline": "Momcozy Official M5", "verified_payer_name": payer}
        triage = triage_serp_ad_zero_click(store, row)
        assert triage["triage_verdict"] == "OFFICIAL_CLEAN" and triage["zero_click_flagged"] is False and triage["needs_stage2_uncloak"] is False
        ing = asyncio.run(ingest_ad_observation_to_case(store, row))
        assert ing["status"] == "SKIPPED_OFFICIAL_CLEAN" and ing["case_created"] is False and ing["zero_click_saved"] is True


def test_shopping_card_unauthorized_reseller_disorderly_pricing_flagged_p1(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    grey = {"market": "CA", "keyword": "momcozy m5", "ad_slot_type": "shopping_card", "display_domain": "desertcart.ca", "ad_url": "https://www.desertcart.ca/p/momcozy-m5", "verified_payer_name": "Desertcart Seller", "price_text": "$289.00", "benchmark_price_usd": 199.0}
    tr = triage_serp_ad_zero_click(store, grey)
    assert tr["triage_verdict"] == "P1_UNAUTHORIZED_RESELLER_SHOPPING" and tr["zero_click_flagged"] is True
    assert "高于官方基准" in tr["price_anomaly_note"]
    clean_shop = {"market": "US", "keyword": "momcozy m5", "ad_slot_type": "shopping_card", "display_domain": "momcozy.com", "ad_url": "https://momcozy.com/products/m5", "verified_payer_name": "ROOT INNOVATION TECHNOLOGY CO.,LTD", "price_text": "$199.99"}
    assert triage_serp_ad_zero_click(store, clean_shop)["triage_verdict"] == "OFFICIAL_CLEAN"


def test_seven_active_networks_and_sub_id_triple_protect_parent_account(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    samples = [
        ("https://pxf.io/c/2501885/2939095/123?subId1=imp_s1&irclickid=ir99", "Impact", "2501885", "imp_s1"),
        ("https://www.awin1.com/cread.php?awinmid=1&awinaffid=774120&clickref=aw_sub2", "Awin", "774120", "aw_sub2"),
        ("https://www.anrdoezrs.net/click-9012345-555?sid=cj_sub3&cjevent=cje1", "CJ", "9012345", "cj_sub3"),
        ("https://click.linksynergy.com/fs-bin/click?id=rk881&u1=rk_sub4&ranSiteID=rs1", "Rakuten", "rk881", "rk_sub4"),
        ("https://track.webgains.com/click.html?wgcampaignid=154920&clickref=wg_sub5", "Webgains", "154920", "wg_sub5"),
        ("https://momcozy.com/?utm_source=fosho_aff&aff_id=FS3091&sub_id=fs_sub6&foshoref=fr1", "Fosho", "FS3091", "fs_sub6"),
        ("https://momcozy.com/?utm_source=recomsale&pub_id=RC512&sub_id=rc_sub7&rc_ref=rr1", "Recomsale", "RC512", "rc_sub7"),
    ]
    assert len(MOMCOZY_7_NETWORKS) == 7
    for url, net, pub, sub in samples:
        fp = scan_v6_fingerprint_chain([url])
        assert (fp["is_affiliate"], fp["network"], fp["publisher_id"], fp["sub_id"], fp["parent_account_protected"]) == (True, net, pub, sub, True)
    c1 = asyncio.run(ingest_ad_observation_to_case(store, {"market": "UK", "keyword": "momcozy", "display_domain": "uk.momcozy.com", "ad_url": "https://track.webgains.com/click.html?wgcampaignid=154920&clickref=rogue_a", "verified_payer_name": "Rogue A"}))["case"]
    c2 = asyncio.run(ingest_ad_observation_to_case(store, {"market": "FR", "keyword": "momcozy", "display_domain": "fr.momcozy.com", "ad_url": "https://track.webgains.com/click.html?wgcampaignid=154920&clickref=other_b", "verified_payer_name": "Rogue B"}))["case"]
    assert c1["parent_account_protected"] is True and c1["repeat_count"] == 1 and c2["repeat_count"] == 1
    dos = build_v6_enforcement_dossier(c1)
    assert dos["sub_id_surgical_mode"] is True and "SURGICAL SUB-ID ACTION REQUIRED" in dos["network_clawback_letter_en"]


def test_nine_markets_three_tiers_patrol_matrix_with_localized_gl_hl(monkeypatch):
    matrix = {row["market"]: row for row in list_9market_patrol_matrix()}
    assert tuple(matrix) == NINE_MARKETS and len(matrix) == 9
    assert matrix["US"]["tier"] == "T0" and matrix["US"]["night_weekend_boost"] is True
    assert {m for m, r in matrix.items() if r["tier"] == "T1"} == {"UK", "DE", "FR", "CA"}
    assert {m for m, r in matrix.items() if r["tier"] == "T2"} == {"AU", "PL", "IT", "ES"}
    assert (matrix["PL"]["gl"], matrix["PL"]["hl"]) == ("pl", "pl")
    assert (matrix["IT"]["gl"], matrix["IT"]["hl"]) == ("it", "it")
    assert (matrix["ES"]["gl"], matrix["ES"]["hl"]) == ("es", "es")
    assert normalize_market_code("gb") == "UK"
    monkeypatch.setenv("RESIDENTIAL_PROXY_URL_TEMPLATE", "http://u:secret@gate.proxy.example:7000")
    cfg = resolve_country_proxy_config("PL")
    assert cfg and cfg["server"] == "http://gate.proxy.example:7000" and cfg["username"] == "u"


def test_five_state_case_lifecycle_and_clawback_recovered_usd_accounting(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    created = client.post("/api/v6/brand-cases/triage-create", json={"market": "US", "keyword": "momcozy", "display_domain": "www.momcozy.com", "ad_url": "https://pxf.io/c/8811/11/22?irclickid=x1", "verified_payer_name": "Hijack LLC"}).json()
    cid = created["case"]["case_id"]
    for st in ("PENDING_VERIFY", "CONFIRMED_VIOLATION", "NOTICE_SENT"):
        r = client.post(f"/api/v6/brand-cases/{cid}/transition", json={"status": st})
        assert r.status_code == 200 and r.json()["case"]["status"] == st
    resolved = client.post(f"/api/v6/brand-cases/{cid}/transition", json={"status": "CLAWBACK_RESOLVED", "recovered_usd": 1280.5, "note": "Impact 已冲回"}).json()
    assert resolved["case"]["status"] == "CLAWBACK_RESOLVED" and resolved["case"]["recovered_usd"] == 1280.5
    summary = client.get("/api/v6/brand-cases/summary").json()
    assert summary["kpis"]["recovered_clawback_usd"] == 1280.5
    dismissed = client.post(f"/api/v6/brand-cases/{cid}/transition", json={"status": "WHITELIST_DISMISSED"}).json()
    assert dismissed["case"]["recovered_usd"] == 0.0


def test_cross_market_repeat_offender_linking_by_triple_gad_campaign_or_payer(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    u1 = asyncio.run(ingest_ad_observation_to_case(store, {"market": "US", "keyword": "momcozy", "display_domain": "www.momcozy.com", "ad_url": "https://momcozy.com/?utm_source=impact&utm_campaign=2501885&gad_campaignid=24584705420", "verified_payer_name": "TIAN, YU"}))["case"]
    u2 = asyncio.run(ingest_ad_observation_to_case(store, {"market": "DE", "keyword": "momcozy m5", "display_domain": "de.momcozy.com", "ad_url": "https://www.awin1.com/cread.php?awinaffid=9911&gad_campaignid=24584705420", "verified_payer_name": "Alias Shell GmbH"}))["case"]
    u3 = asyncio.run(ingest_ad_observation_to_case(store, {"market": "UK", "keyword": "momcozy official", "display_domain": "uk.momcozy.com", "ad_url": "https://momcozy.com/?utm_source=fosho&aff_id=FS99", "verified_payer_name": "TIAN, YU"}))["case"]
    assert u1["repeat_count"] == 1 and u2["repeat_count"] == 2 and u3["repeat_count"] == 3
    cases = {c["case_id"]: c for c in list_brand_cases(store)["cases"]}
    assert all(cases[cid]["repeat_count"] == 3 for cid in (u1["case_id"], u2["case_id"], u3["case_id"]))


def test_workspace_slot_isolation_for_cases_dual_screenshots_and_dossier_export(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    c_na = client.post("/api/v6/brand-cases/triage-create", headers={"X-ADG-Workspace": "na_main"}, json={"market": "US", "keyword": "momcozy", "display_domain": "www.momcozy.com", "ad_url": "https://pxf.io/c/2501885/1/2", "verified_payer_name": "TIAN, YU"}).json()["case"]
    cid = c_na["case_id"]
    assert (tmp_path / "evidence_shots" / "na_main" / f"{cid}_serp.svg").is_file()
    assert (tmp_path / "evidence_shots" / "na_main" / f"{cid}_payer.svg").is_file()
    html_res = client.get(f"/api/v6/brand-cases/{cid}/dossier?format=html&workspace=na_main")
    assert html_res.status_code == 200 and "data:image/svg+xml;base64," in html_res.text and cid in html_res.text
    cross_slot = client.get(f"/api/v6/brand-cases/{cid}/dossier?workspace=eu_main")
    assert cross_slot.status_code == 404
    csv_res = client.get("/api/v6/brand-cases/export-csv?workspace=na_main")
    assert csv_res.status_code == 200 and csv_res.content.startswith(b"\xef\xbb\xbf") and cid.encode() in csv_res.content


def test_rbac_guest_read_only_and_alert_ssrf_guard(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    users = [
        {"username": "a2admin", "password": "<test-admin-pw>", "role": "admin"},
        {"username": "a2op", "password": "<test-op-pw>", "role": "operator"},
        {"username": "a2guest", "password": "<test-guest-pw>", "role": "guest", "expires": "2099-12-31"},
    ]
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v60a2-session-secret-minimum-32chars!")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps(users))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": "a2guest", "password": "<test-guest-pw>"}).status_code == 200
        assert client.get("/api/v6/brand-cases/summary").status_code == 200
        assert client.get("/api/v6/brand-cases/CASE-202612-0018/dossier").status_code == 200
        assert client.post("/api/v6/brand-cases/triage-create", json={"market": "US"}).status_code == 403
        assert client.post("/api/v6/brand-cases/sweep-9markets", json={}).status_code == 403
        assert client.post("/api/v6/brand-cases/CASE-202612-0018/transition", json={"status": "NOTICE_SENT"}).status_code == 403
    rate_limiter.reset()
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": "a2admin", "password": "<test-admin-pw>"}).status_code == 200
        preview = client.post("/api/v6/brand-cases/alert", json={"case_id": "CASE-202612-0018", "dry_run": True})
        assert preview.status_code == 200 and preview.json()["status"] == "preview_only"
        ssrf = client.post("/api/v6/brand-cases/alert", json={"case_id": "CASE-202612-0018", "webhook_url": "http://169.254.169.254/latest/meta-data", "dry_run": False})
        assert ssrf.status_code == 400


def test_monthly_220_usd_hard_budget_circuit_breaker_and_tools_policy_migration(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy_policy.duckdb"
    with duckdb.connect(str(legacy_db)) as con:
        con.execute("CREATE TABLE data_hub_policy (policy_id INTEGER PRIMARY KEY, max_cost_zero_lock BOOLEAN, allow_monid_paid_wallet BOOLEAN, per_run_cap_usd DOUBLE, daily_workspace_cap_usd DOUBLE, cache_ttl_days INTEGER, updated_at VARCHAR)")
        con.execute("INSERT INTO data_hub_policy VALUES (1, FALSE, TRUE, 5.0, 20.0, 7, '2026-12-01T00:00:00Z')")
    store = AdGrowthStore(str(legacy_db))
    monkeypatch.setattr(app_module, "store", store)
    pol = hub.get_policy(store)
    assert pol["monthly_workspace_cap_usd"] == 220.0
    five_days_ago = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=5)).isoformat()
    hub.save_ledger_entry(store, {"run_id": "m1", "connector_id": "scrapecreators_fb_ads", "ts": five_days_ago, "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": 219.98})
    assert hub.spend_today_usd(store) == 0.0 and hub.spend_month_usd(store) == 219.98
    insp = dr.inspect_connector_run(store, "scrapecreators_fb_ads", planned_calls=20)
    assert insp["verdict"] == "BLOCKED_MONTHLY_BUDGET_CAP"
    monkeypatch.setenv("SCRAPECREATORS_API_KEY", "sc-test-key")
    routed = asyncio.run(dr.execute_routed_collection(store, "competitor_ads", "momcozy", "NA", max_cost_usd=1.0, connector_id="scrapecreators_fb_ads", planned_calls=20))
    assert routed["status"] == "BLOCKED_MONTHLY_BUDGET_CAP"
    client = TestClient(app_module.app)
    sweep = client.post("/api/v6/brand-cases/sweep-9markets", json={"markets": list(NINE_MARKETS), "keywords": ",".join([f"momcozy {i}" for i in range(25)]), "max_cost_usd": 1.0}).json()
    assert sweep["status"] == "BLOCKED_MONTHLY_BUDGET_CAP"
    assert 'id="tools-monthly-cap"' in (STATIC / "tools.html").read_text(encoding="utf-8")


def test_mcp_64_tools_annotations_and_async_job_handoff_for_9market_triage(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    mcp_server.compose_local_mcp()
    tools = mcp_server.mcp._tool_manager._tools
    assert len(tools) == len(TOOL_METADATA) == build_public_manifest()["tool_count"] == 68
    for name, tool in tools.items():
        ann = tool.annotations
        assert all(isinstance(getattr(ann, k), bool) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")), name
    assert "triage_brand_bidding_cases_9markets" in HEAVY_ASYNC_TOOLS
    registry = get_job_registry()
    asyncio.run(registry.reset())
    tool = tools["triage_brand_bidding_cases_9markets"]
    orig = tool.fn

    async def _slow_triage(**_kwargs):
        await asyncio.sleep(0.18)
        return '{"status":"OK","cases_created":2}'

    try:
        tool.fn = _slow_triage
        with TestClient(app_module.app) as client:
            resp = client.post("/mcp", headers={"X-MCP-Wait-Budget-Sec": "0.03"}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "triage_brand_bidding_cases_9markets", "arguments": {"markets": "US,UK"}}})
            env = json.loads(resp.json()["result"]["content"][0]["text"])
            assert env["status"] == "ACCEPTED_ASYNC_RUNNING"
            polled = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_mcp_job_status", "arguments": {"job_id": env["job_id"], "wait_up_to_sec": 2.0}}})
            done = json.loads(polled.json()["result"]["content"][0]["text"])
            assert done["status"] == "COMPLETED" and "cases_created" in done["result"]
    finally:
        tool.fn = orig
        asyncio.run(registry.reset())


def test_stitch_08_1_ui_anti_slop_kander_line_caps_and_zero_impeccable():
    limits = {
        "ad_growth/brand_guard_v6_rules.py": 300,
        "ad_growth/brand_guard_evidence.py": 315,
        "ad_growth/brand_guard_cases.py": 320,
        "ad_growth/brand_guard_cases_router.py": 230,
        "ad_growth/brand_guard_cases_mcp.py": 150,
        "static/brand_cases_v6.js": 325,
        "tests/test_step27_v60_alpha2_brand_cases.py": 325,
        "mcp_server.py": 200,
        "app.py": 974,
    }
    for rel, cap in limits.items():
        cnt = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        assert cnt <= cap, f"{rel} has {cnt} lines > {cap}"
    js = (STATIC / "brand_cases_v6.js").read_text(encoding="utf-8")
    for hook in ("brandcases-v6-mount", "/api/v6/brand-cases/summary", "/api/v6/brand-cases/sweep-9markets", "生成英文拒付清退函", "Sub-ID 保母号"):
        assert hook in js
    for banned in ("FORENSICS DRAWER", "TODAY'S TOP 3 DECISIONS", "。</h2>", "。</h3>"):
        assert banned not in js
    imp_bin = os.getenv("IMPECCABLE_BIN") or shutil.which("impeccable") or str(Path.home() / ".agents/skills/impeccable/scripts/impeccable")
    if Path(imp_bin).exists():
        proc = subprocess.run([imp_bin, "detect", str(STATIC), "--json"], capture_output=True, text=True, cwd=REPO_ROOT)
        assert proc.returncode == 0 and json.loads(proc.stdout or "[]") == []
