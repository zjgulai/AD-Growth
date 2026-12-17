"""Step 19 / v4.5-live-radar acceptance tests."""
import asyncio
import inspect
import json
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
import ad_growth.live_radar as live_radar_module
from ad_growth.compliance_gate import audit_creative_compliance
from ad_growth.live_radar import _normalize_scrapecreators_ad, _normalize_tikhub_ad, run_entry_c_two_stage_radar
from ad_growth.multi_cut_topology import analyze_multi_cut_topology, build_one_shoot_three_cuts_pack
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore
from ad_growth.voc_miner import parse_competitor_reviews_csv

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"


def test_entry_c_two_stage_funnel_separates_api_cost_from_llm_cost_and_filters_evergreen(tmp_path):
    store = AdGrowthStore(str(tmp_path / "entry-c.duckdb"))
    result = asyncio.run(run_entry_c_two_stage_radar(store, provider="replay", max_ads=12))

    assert result["provider_used"] == "deterministic_replay"
    assert result["scanned_ads"] == 12
    assert 0 < len(result["winners"]) < result["scanned_ads"]
    assert len(result["losers"]) == result["scanned_ads"] - len(result["winners"])
    assert all(ad["days_active"] >= result["evergreen_winner_min_days"] for ad in result["winners"])
    assert all(ad.get("classification_16d") and ad.get("landing_page_audit") for ad in result["winners"])
    receipt = result["cost_receipt"]
    assert receipt["data_api_calls"] == 0
    assert receipt["data_api_cost_usd"] == 0.0
    assert receipt["production_equivalent_data_api_calls"] > 0
    assert receipt["production_equivalent_cost_usd"] > 0
    assert receipt["estimated_llm_tokens"] > 0
    assert receipt["estimated_llm_cost_usd"] > 0
    assert receipt["multimodal_waste_saved_pct"] > 0
    assert receipt["data_api_cost_usd"] != receipt["estimated_llm_cost_usd"]
    assert receipt["actual_external_data_api_calls"] == 0
    assert receipt["actual_external_cost_usd"] == 0.0
    assert receipt["actual_external_data_api_calls"] == receipt["data_api_calls"]
    assert result["auto_write_allowed"] is False


def test_entry_c_enforces_ssrf_guard_on_private_and_tencent_metadata_targets():
    forbidden = ["http://169.254.0.23", "127.0.0.1", "http://192.168.1.10/admin", "http://100.64.0.1", "http://[::ffff:100.100.100.200]"]
    for target in forbidden:
        with pytest.raises(ValueError, match="内网|本机|metadata"):
            asyncio.run(run_entry_c_two_stage_radar(None, competitor_domain_or_brand=target, provider="replay", max_ads=4))


def test_multi_cut_topology_clusters_6s_15s_30s_and_generates_compliant_3cut_pack():
    ads = [
        {"ad_id": "A6", "brand": "Eufy", "headline": "Heat free pumping proof in six seconds", "duration_sec": 6, "aspect_ratio": "9:16", "days_active": 60, "shoot_group_hint": "heat-test"},
        {"ad_id": "A15", "brand": "Eufy", "headline": "Heat free pumping proof in real routines", "duration_sec": 15, "aspect_ratio": "1:1", "days_active": 61, "shoot_group_hint": "heat-test"},
        {"ad_id": "A30", "brand": "Eufy", "headline": "Heat free pumping proof with measured trust", "duration_sec": 30, "aspect_ratio": "4:5", "days_active": 62, "shoot_group_hint": "heat-test"},
    ]
    topo = analyze_multi_cut_topology(ads)
    assert topo["total_ad_instances"] == 3
    assert topo["unique_mother_shoots"] == 1
    assert topo["multi_cut_leverage_ratio"] == 3.0
    cluster = topo["clusters"][0]
    assert cluster["duration_matrix"] == {"cut_6s_bumper": 1, "cut_15s_core": 1, "cut_30s_trust": 1}
    assert cluster["aspect_coverage"] == ["9:16", "1:1", "4:5"]
    assert cluster["max_days_active"] == 62

    pack = build_one_shoot_three_cuts_pack()
    assert pack["all_cuts_compliance_not_blocked"] is True
    assert len(pack["cuts"]) == 3
    for cut in pack["cuts"]:
        assert len(cut["hook_en"].split()) <= 12
        assert cut["benefit_point_count"] <= 2
        assert cut["compliance_audit"]["verdict"] != "BLOCKED_VETO"
    assert pack["auto_write_allowed"] is False


def test_competitor_trademark_disparagement_is_vetoed_by_compliance_gate():
    bad = audit_creative_compliance(text="Eufy pump is dangerous garbage that leaks", market="NA", sku_code="M9")
    assert bad["verdict"] == "BLOCKED_VETO"
    assert bad["competitor_trademark_disparagement"]["rule_id"] == "COMPETITOR_TRADEMARK_DISPARAGEMENT"
    assert bad["competitor_trademark_disparagement"]["detected"] is True

    good = audit_creative_compliance(
        text="Many wearable pumps feel hot and heavy; compare measured heat and weight before you choose.",
        market="NA", sku_code="M9",
    )
    assert good["verdict"] != "BLOCKED_VETO"
    assert good["competitor_trademark_disparagement"]["detected"] is False


def test_voc_miner_strips_pii_reroutes_low_inventory_sku_and_outputs_counter_pack():
    csv_text = "\n".join([
        "review_id,competitor,product_name,source,rating,review_date,title,body,verified_purchase,market",
        'v1,Eufy,S1,amazon,1,2026-02-01,Costly warranty pain,"Too expensive and warranty refused my refund. Email mom@example.com or call 415-555-0199.",yes,NA',
        'v2,Elvie,Stride,trustpilot,2,2026-02-02,Support friction,"Premium price and warranty support is impossible. Ask @pumpingmom for proof.",yes,NA',
    ])
    result = parse_competitor_reviews_csv(csv_text, filename="voc.csv")
    serialized = json.dumps(result, ensure_ascii=False)
    assert "mom@example.com" not in serialized
    assert "415-555-0199" not in serialized
    assert "@pumpingmom" not in serialized
    assert result["summary"]["pii_redaction_count"] >= 3

    packs = [p for p in result["counter_packs"] if p["failure_cluster"] == "PRICE_WARRANTY_FRICTION"]
    assert packs
    assert any(p["primary_sku"] == "S12_PRO" and p["inventory_rerouted"] is True and p["selected_sku"] != "S12_PRO" for p in packs)
    pack = packs[0]
    assert pack["recommended_testing_slot"]["slot_id"].startswith("T20-VOC-")
    assert pack["amazon_objection_neutralizers"]["step3_4_6s_proof_trust"]
    assert pack["amazon_listing_persuasion"]["bullets_5_slot"]
    assert pack["compliance"]["anti_trademark_disparagement"] is True
    assert pack["auto_write_allowed"] is False


ADMIN = {"username": "rootadmin", "password": "<test-only-admin-password>", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "<test-only-operator-password>", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "<test-only-guest-password>", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}


@pytest.fixture()
def prod_env(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v45-session-secret-32chars-minimum!")
    monkeypatch.setenv("SKILL_DISCOVERY_TOKEN", "v45-skill-token-secret-991")
    monkeypatch.setenv("PROXY_API_KEY", "v45-proxy-secret-should-never-leak")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([ADMIN, OPERATOR, GUEST]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def test_skill_md_protocol_auth_header_and_zero_secret_leakage(prod_env):
    secrets = ["v45-session-secret-32chars-minimum!", "v45-skill-token-secret-991", "v45-proxy-secret-should-never-leak"]
    with TestClient(app_module.app) as client:
        assert client.get("/skills/momcozy-ad-growth/SKILL.md").status_code in {401, 302}
        assert client.get("/skills/momcozy-ad-growth/SKILL.md?token=v45-skill-token-secret-991").status_code in {401, 302, 403}
        header_resp = client.get("/skills/momcozy-ad-growth/SKILL.md", headers={"X-Skill-Token": "v45-skill-token-secret-991"})
        assert header_resp.status_code == 200
        bearer_resp = client.get("/skills/momcozy-ad-growth/SKILL.md", headers={"Authorization": "Bearer v45-skill-token-secret-991"})
        assert bearer_resp.status_code == 200
        manifest_resp = client.get("/api/v4/skill-manifest", headers={"X-Skill-Token": "v45-skill-token-secret-991"})
        assert manifest_resp.status_code == 200
        assert manifest_resp.json()["protocol_version"] == "5.0.1-live-collection"
        assert manifest_resp.json()["mcp_tool_count"] == 60
        for workflow in ["morning-patrol", "competitor-raid", "voc-counter", "causal-arbitration"]:
            resp = client.get(f"/skills/momcozy-ad-growth/workflows/{workflow}.md", headers={"X-Skill-Token": "v45-skill-token-secret-991"})
            assert resp.status_code == 200
            assert "SOP State Machine" in resp.text
        assert client.get("/skills/momcozy-ad-growth/workflows/unknown.md", headers={"X-Skill-Token": "v45-skill-token-secret-991"}).status_code == 404
        body = header_resp.text + bearer_resp.text + manifest_resp.text
        assert "name: momcozy-ad-growth" in header_resp.text
        assert "mcp_tools_count: 60" in header_resp.text
        for secret in secrets:
            assert secret not in body

    with TestClient(app_module.app) as cookie_client:
        assert cookie_client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]}).status_code == 200
        cookie_resp = cookie_client.get("/skills/momcozy-ad-growth/SKILL.md")
        assert cookie_resp.status_code == 200
        for secret in secrets:
            assert secret not in cookie_resp.text


def test_rbac_guest_readonly_vs_operator_on_v45_endpoints_and_10mb_csv_cap(prod_env, tmp_path, monkeypatch):
    st = AdGrowthStore(str(tmp_path / "v45-rbac.duckdb"))
    monkeypatch.setattr(app_module, "store", st)
    sample = DATA / "sample_competitor_reviews_1_2_star.csv"
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": GUEST["username"], "password": GUEST["password"]}).status_code == 200
        assert client.get("/api/v4/voc/summary").status_code == 200
        assert client.get("/api/v4/skill-manifest").status_code == 200
        scan = client.post("/api/v4/radar/scan", json={"provider": "replay", "max_ads": 12, "persist_winners": True})
        assert scan.status_code == 403
        upload = client.post("/api/v4/voc/upload-csv", files={"file": (sample.name, sample.read_bytes(), "text/csv")})
        assert upload.status_code == 403
        assert client.post("/api/v4/voc/reset").status_code == 403

    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": OPERATOR["username"], "password": OPERATOR["password"]}).status_code == 200
        scan = client.post("/api/v4/radar/scan", json={"provider": "replay", "max_ads": 12, "persist_winners": True})
        assert scan.status_code == 200, scan.text
        assert scan.json()["persist"]["persisted"] is True
        upload = client.post("/api/v4/voc/upload-csv", files={"file": (sample.name, sample.read_bytes(), "text/csv")})
        assert upload.status_code == 200, upload.text
        assert upload.json()["data_source_mode"] == "uploaded_csv"
        bad_ext = client.post("/api/v4/voc/upload-csv", files={"file": ("bad.txt", b"not csv", "text/plain")})
        assert bad_ext.status_code == 400
        too_large = client.post("/api/v4/voc/upload-csv", files={"file": ("big.csv", b"x" * (10 * 1024 * 1024 + 1), "text/csv")})
        assert too_large.status_code in {400, 413}


def test_mcp_43_tools_registered_and_v45_tools_functional(tmp_path, monkeypatch):
    st = AdGrowthStore(str(tmp_path / "mcp-v45.duckdb"))
    monkeypatch.setattr(mcp_server, "store", st)
    assert len(mcp_server.mcp._tool_manager._tools) == 60
    for name in ["run_entry_c_micro_cent_radar", "build_one_shoot_three_cuts_production_pack", "mine_competitor_negative_reviews_to_counter_pack", "export_agent_skill_md_bundle"]:
        assert callable(getattr(mcp_server, name))

    sig = inspect.signature(mcp_server.run_entry_c_micro_cent_radar)
    assert list(sig.parameters)[:4] == ["competitor_domain_or_brand", "market", "provider", "max_ads"]
    radar = json.loads(mcp_server.run_entry_c_micro_cent_radar(provider="replay", max_ads=12))
    assert radar["status"] == "ok"
    assert radar["cost_receipt"]["estimated_llm_cost_usd"] > 0
    pack = json.loads(mcp_server.build_one_shoot_three_cuts_production_pack())
    assert pack["status"] == "ok"
    assert pack["counter_production_pack"]["all_cuts_compliance_not_blocked"] is True
    voc = json.loads(mcp_server.mine_competitor_negative_reviews_to_counter_pack(csv_path=str(DATA / "sample_competitor_reviews_1_2_star.csv")))
    assert voc["status"] == "ok"
    assert voc["counter_packs"]
    assert all(row["market"] == "NA" for row in voc["counter_packs"])
    bundle = json.loads(mcp_server.export_agent_skill_md_bundle())
    assert bundle["skill_manifest"]["mcp_tool_count"] == 60
    assert "name: momcozy-ad-growth" in bundle["skill_markdown"]


def test_replay_covers_five_competitor_brands_and_detects_co_branded_creator():
    result = asyncio.run(run_entry_c_two_stage_radar(None, provider="replay", max_ads=12))
    brands = {ad["brand"] for ad in result["winners"] + result["losers"]}
    assert {"Eufy", "Elvie", "Medela", "Spectra", "Willow"}.issubset(brands)
    assert result["detected_co_branded_creators"]
    assert all("creator" not in row or row.get("ad_id") for row in result["detected_co_branded_creators"])


def test_voc_bilingual_columns_negative_hint_and_verbatim_quote_limits():
    csv_text = "\n".join([
        "评论编号,竞品品牌,竞品型号,来源,星级,日期,标题,评论内容,已验证购买,市场",
        "c1,Eufy,S1,amazon,5,2026-02-01,糟糕售后,保修推诿而且价格太贵 contact buyer@example.com,是,NA",
        "c2,Medela,Swing,amazon,4,2026-02-02,正常评价,家用吸力稳定,yes,NA",
    ])
    result = parse_competitor_reviews_csv(csv_text, filename="cn.csv")
    assert result["summary"]["total_rows"] == 2
    assert result["summary"]["negative_review_count"] == 1
    row = result["reviews"][0]
    assert row["failure_cluster"] == "PRICE_WARRANTY_FRICTION"
    assert "buyer@example.com" not in row["body"]
    chinese = "这是一个非常长的中文差评，" * 8
    long_row = parse_competitor_reviews_csv(f"review_id,competitor,body,rating\n1,Eufy,{chinese},1")["reviews"][0]
    assert len(long_row["verbatim_quote_20w"].rstrip("…")) <= 35
    english = " ".join(["bad"] * 30)
    en_row = parse_competitor_reviews_csv(f'review_id,competitor,body,rating\n1,Eufy,"{english}",1')["reviews"][0]
    assert len(en_row["verbatim_quote_20w"].rstrip("…").split()) <= 20


def test_live_provider_normalizers_preserve_run_time_duration_lp_and_co_branding():
    start = 1700000000
    scrape_row = {
        "ad_archive_id": "1234567890", "start_date": start, "end_date": start + 35 * 86400, "collation_count": 4, "collation_id": "coll-1",
        "snapshot": {
            "body": {"text": "A cooler wearable pump routine for workdays."}, "title": "Heat-free pumping proof", "cta_text": "Shop Now", "link_url": "https://www.eufy.com/products/pump",
            "cards": [{"title": "Card title", "video_hd_url": "https://cdn.example.com/video.mp4", "cta_text": "Shop Now"}], "branded_content": {"username": "creator.partner"},
        },
    }
    scrape = _normalize_scrapecreators_ad(scrape_row, "Eufy", 1)
    assert (scrape["ad_id"], scrape["variant_count"], scrape["media_type"], scrape["creator_type"], scrape["creator_co_branded_handle"]) == ("1234567890", 4, "video", "co_branded_creator", "creator.partner")
    assert 34 <= scrape["days_active"] <= 36
    assert scrape["landing_page_url"].startswith("https://www.eufy.com/")

    now = int(time.time())
    tikhub_row = {
        "id": "tt-1", "desc": "Office pumping proof\nsecond line", "create_time": now - 20 * 86400, "author": {"unique_id": "eufy.partner"},
        "video_info": {"duration": 15, "cover": "https://cdn.example.com/cover.jpg"}, "statistics": {"digg_count": 10, "comment_count": 2, "share_count": 1},
        "ads_info": {"landing_page": "https://www.eufy.com/products/tt", "is_spark_ads": True},
    }
    tikhub = _normalize_tikhub_ad(tikhub_row, "Eufy", 1)
    assert (tikhub["duration_sec"], tikhub["landing_page_url"], tikhub["creator_type"], tikhub["creator_co_branded_handle"]) == (15, "https://www.eufy.com/products/tt", "spark_or_co_branded_creator", "eufy.partner")
    assert 19 <= tikhub["days_active"] <= 21


def test_live_provider_fetchers_paginate_with_documented_contracts(monkeypatch):
    calls = []

    async def fake_scrape(url, **kwargs):
        calls.append(("scrape", url, kwargs))
        if kwargs.get("method") == "POST":
            rows = [{"ad_archive_id": f"post-{i}", "start_date": 1700000000, "end_date": 1700000000 + 40 * 86400, "snapshot": {"body": {"text": "proof"}}} for i in range(10)]
            payload = {"searchResults": rows, "cursor": None}
        else:
            assert "query=Eufy" in url and "country=US" in url
            rows = [{"ad_archive_id": f"get-{i}", "start_date": 1700000000, "end_date": 1700000000 + 40 * 86400, "snapshot": {"body": {"text": "proof"}}} for i in range(30)]
            payload = {"searchResults": rows, "cursor": "x" * 1900}
        return json.dumps(payload).encode(), "application/json"

    monkeypatch.setenv("SCRAPECREATORS_API_KEY", "scrape-test-key")
    monkeypatch.setattr(live_radar_module, "safe_fetch_bytes", fake_scrape)
    rows, page_calls = asyncio.run(live_radar_module._fetch_scrapecreators("Eufy", 35, "NA"))
    assert len(rows) == 35
    assert page_calls == 2
    assert calls[0][2].get("method") in (None, "GET")
    assert calls[1][2]["method"] == "POST"
    assert calls[1][2]["json_payload"]["cursor"] == "x" * 1900
    assert rows[0]["days_active"] >= 39

    calls.clear()

    async def fake_tikhub(url, **kwargs):
        calls.append(("tikhub", url, kwargs))
        page = kwargs["json_payload"]["page"]
        limit = kwargs["json_payload"]["limit"]
        batch = [{"id": f"tt-{page}-{i}", "desc": "pump proof", "create_time": int(time.time()) - 20 * 86400, "video_info": {"duration": 15}, "ads_info": {"landing_page": "https://example.com"}} for i in range(limit)]
        return json.dumps({"data": {"materials": batch, "pagination": {"page": page, "limit": limit, "has_more": page == 1}}}).encode(), "application/json"

    monkeypatch.setenv("TIKHUB_API_KEY", "tikhub-test-key")
    monkeypatch.setattr(live_radar_module, "safe_fetch_bytes", fake_tikhub)
    rows, page_calls = asyncio.run(live_radar_module._fetch_tikhub("Eufy", 55, "EU"))
    assert len(rows) == 55
    assert page_calls == 2
    assert calls[0][1].endswith("/api/v1/tiktok/ads/search_ads")
    assert calls[0][2]["json_payload"]["keyword"] == "Eufy"
    assert calls[0][2]["json_payload"]["country_code"] == "DE"
    assert calls[0][2]["json_payload"]["limit"] == 50
    assert calls[1][2]["json_payload"]["limit"] == 5
    assert rows[0]["duration_sec"] == 15

    async def failing_fetch(url, **kwargs):
        raise RuntimeError("provider outage")

    monkeypatch.setattr(live_radar_module, "safe_fetch_bytes", failing_fetch)
    fallback = asyncio.run(run_entry_c_two_stage_radar(None, provider="scrapecreators", max_ads=12))
    assert fallback["provider_used"] == "deterministic_replay"
    assert fallback["provider_selected"] == "scrapecreators"
    assert "provider outage" in fallback["provider_fallback_reason"]

    start = int(time.time()) - 50 * 86400
    live_row = {"ad_archive_id": "lp-order", "start_date": start, "end_date": start + 45 * 86400, "snapshot": {"body": {"text": "heat proof"}, "link_url": "https://example.com/pump"}}

    async def live_fetch(url, **kwargs):
        if "adLibrary" in url:
            return json.dumps({"searchResults": [live_row], "cursor": None}).encode(), "application/json"
        return b"<html>Heat-free landing proof</html>", "text/html"

    seen_lp = []
    monkeypatch.setattr(live_radar_module, "safe_fetch_bytes", live_fetch)
    monkeypatch.setattr(live_radar_module, "_classification", lambda rec: seen_lp.append(rec.lp_hero_text) or {"message_match": "captured", "pain_point_cluster": "cold_shield_heating"})
    scan = asyncio.run(run_entry_c_two_stage_radar(None, provider="scrapecreators", max_ads=1))
    assert seen_lp == ["Heat-free landing proof"]
    assert scan["winners"][0]["landing_page_audit"]["message_match"] == "captured"


def test_radar_api_persisted_summary_and_voc_reset_fallback(tmp_path, monkeypatch):
    st = AdGrowthStore(str(tmp_path / "api-v45.duckdb"))
    monkeypatch.setattr(app_module, "store", st)
    with TestClient(app_module.app) as client:
        scan = client.post("/api/v4/radar/scan", json={"provider": "replay", "max_ads": 12, "persist_winners": True})
        assert scan.status_code == 200
        summary = client.get("/api/v4/radar/summary")
        assert summary.status_code == 200
        assert summary.json()["data_source_mode"] == "persisted_entry_c_snapshot"
        assert summary.json()["persist"]["persisted"] is True
        sample = DATA / "sample_competitor_reviews_1_2_star.csv"
        upload = client.post("/api/v4/voc/upload-csv", files={"file": (sample.name, sample.read_bytes(), "text/csv")})
        assert upload.status_code == 200
        assert client.post("/api/v4/voc/reset").status_code == 200
        fallback = client.get("/api/v4/voc/summary")
        assert fallback.status_code == 200
        assert fallback.json()["data_source_mode"] == "sample_builtin"


def test_kander_line_budget_and_zero_new_border_left_and_5_step_nav_contract():
    app_lines = len((REPO_ROOT / "app.py").read_text(encoding="utf-8").splitlines())
    mcp_lines = len((REPO_ROOT / "mcp_server.py").read_text(encoding="utf-8").splitlines())
    assert app_lines < 980
    assert mcp_lines < 980
    new_files = [
        "ad_growth/v4_planning_router.py", "ad_growth/live_radar.py", "ad_growth/multi_cut_topology.py",
        "ad_growth/voc_miner.py", "ad_growth/skill_protocol.py", "ad_growth/live_radar_store.py",
        "ad_growth/live_radar_router.py", "ad_growth/live_radar_mcp_tools.py", "static/live_radar.js",
        "tests/test_step19_v45_live_radar.py",
    ]
    for rel in new_files:
        assert len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines()) <= 390, rel
    html = (REPO_ROOT / "static/index.html").read_text(encoding="utf-8")
    assert len(re.findall(r'<button class="nav-link', html)) == 5
    assert 'id="skill-md-btn"' in html
    live_js = (REPO_ROOT / "static/live_radar.js").read_text(encoding="utf-8")
    css = (REPO_ROOT / "static/warroom.css").read_text(encoding="utf-8")
    assert "border-left" not in live_js
    assert "linear-gradient" not in live_js and "radial-gradient" not in live_js
    assert "linear-gradient" not in css and "radial-gradient" not in css
    cmdk = (REPO_ROOT / "static/cmdk.js").read_text(encoding="utf-8")
    assert "打开 Entry-C 微美分雷达与一拍三剪拓扑" in cmdk
    assert "打开竞品 1-2 星差评 VoC 直通车" in cmdk
    assert "复制远程 Agent SKILL.md 挂载指令" in cmdk
