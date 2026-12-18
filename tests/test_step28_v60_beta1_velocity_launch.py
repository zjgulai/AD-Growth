"""Step 28 / v6.0.0-beta1: Momcozy 7-network 11 production-schema links 1:1 calibration,
2.1.1 dual-caliber Creative Velocity, 2.1.2 Dual-Source Product Launch Radar & Stitch 08.2.
"""
from __future__ import annotations

import asyncio, datetime as dt, io, json, os, shutil, subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth import data_hub_store as hub
from ad_growth.brand_guard_cases import ingest_ad_observation_to_case, list_brand_cases
from ad_growth.brand_guard_evidence import build_v6_enforcement_dossier
from ad_growth.brand_guard_v6_rules import MOMCOZY_SUBDOMAINS, scan_v6_fingerprint_chain, triage_serp_ad_zero_click
from ad_growth.creative_velocity import analyze_creative_velocity, ingest_competitor_ad_snapshots, normalize_landing_page_url
from ad_growth.mcp_catalog_meta import HEAVY_ASYNC_TOOLS, TOOL_METADATA, build_public_manifest
from ad_growth.mcp_jobs import DEFAULT_WAIT_BUDGET_SEC, get_job_registry
from ad_growth.product_launch_radar import parse_sitemap_products_xml, scan_competitor_launches
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
STATIC = REPO_ROOT / "static"

# 11 canonical Momcozy production-schema affiliate links matching Section 2.1 & 2.2 parameter contracts 1:1.
ELEVEN_PRODUCTION_LINKS: tuple[tuple[str, str, str, str, str, bool], ...] = (
    ("https://uk.momcozy.com/products/momcozy-m5?utm_source=webgains_uk&utm_medium=affiliate&utm_campaign=webgains&wgu=310992_1710328_1766012000_a8f91c22d1&wgexpiry=1781564000&siteid=1710328&source=webgains", "Webgains", "1710328", "310992", "310992_1710328_1766012000_a8f91c22d1", False),
    ("https://es.momcozy.com/products/sacaleches-m5?utm_source=webgains_es&utm_medium=affiliate&wgu=311208_186581_1766012300_c41e09b772&wgexpiry=1781564300&siteid=186581&source=webgains", "Webgains", "186581", "311208", "311208_186581_1766012300_c41e09b772", False),
    ("https://momcozy.com/products/m9-mobile-flow?utm_source=fosho&utm_medium=affiliate&utm_campaign=38340&_ef_transaction_id=ef91a038340us01&uid=1024&oid=57&affid=38340", "Fosho", "38340", "36099", "ef91a038340us01", False),
    ("https://momcozy.com/collections/best-sellers?utm_source=FOSHO&utm_medium=affiliate&utm_campaign=36794&_ef_transaction_id=ef91b036794us02&uid=1025&oid=57&affid=36794", "Fosho", "36794", "36099", "ef91b036794us02", False),
    ("https://sea.momcozy.com/products/kleanpal-pro?utm_source=fosho&utm_medium=affiliate&utm_campaign=34614&_ef_transaction_id=ef91c034614sea3&uid=1088&oid=310&affid=34614", "Fosho", "34614", "39642", "ef91c034614sea3", False),
    ("https://me.momcozy.com/products/nursing-bra?utm_source=fosho&utm_medium=affiliate&utm_campaign=37728&_ef_transaction_id=ef91d037728me04&uid=1092&oid=311&affid=37728", "Fosho", "37728", "39656", "ef91d037728me04", False),
    ("https://momcozy.com/products/baby-monitor-bm04?utm_source=recomsale&utm_medium=affiliate&utm_campaign=383223&rs_ref=AUZ4spua&from_collection=baby-monitor", "Recomsale", "383223", "", "AUZ4spua", False),
    ("https://momcozy.com/products/portable-milk-warmer?utm_source=Recomsale&utm_medium=affiliate&utm_campaign=367854&rs_ref=VttjOKob&ref=aff", "Recomsale", "367854", "", "VttjOKob", False),
    ("https://de.momcozy.com/products/m5-milchpumpe?utm_source=awin_82541&utm_medium=affiliate&utm_campaign=332633&sv1=affiliate&sv_campaign_id=332633&awc=82541_1766015000_99e21f44b8c7", "Awin", "332633", "82541", "82541_1766015000_99e21f44b8c7", False),
    ("https://momcozy.com/products/s12-pro?utm_source=awin&utm_medium=affiliate&utm_campaign=2016491&sscid=75884_1766015600_77b10d33a9e1&sv1=affiliate&sv_campaign_id=2016491", "Awin", "2016491", "75884", "75884_1766015600_77b10d33a9e1", False),
    ("https://au.momcozy.com/products/m5-wearable-pump?utm_source=impact_au&utm_medium=affiliate&utm_campaign=3429347&utm_content=Online%20Tracking%20Link_3911330&utm_term=imp_au_term&im_ref=IM-AU-7788991&irgwc=1&afsrc=1", "Impact", "3429347", "53375", "IM-AU-7788991", False),
)


def _fresh_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AdGrowthStore:
    monkeypatch.setenv("AD_GROWTH_EVIDENCE_DIR", str(tmp_path / "evidence_shots"))
    st = AdGrowthStore(str(tmp_path / "v60b1.duckdb"))
    monkeypatch.setattr(app_module, "store", st)
    rate_limiter.reset()
    return st


def test_11_momcozy_production_affiliate_links_1_to_1_calibration(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    assert len(ELEVEN_PRODUCTION_LINKS) == 11
    for url, exp_net, exp_pub, exp_sub, exp_ref, exp_banner in ELEVEN_PRODUCTION_LINKS:
        fp = scan_v6_fingerprint_chain([url])
        assert fp["is_affiliate"] is True, url
        assert (fp["network"], fp["publisher_id"], fp["sub_id"], fp["click_ref"], fp["banner_misuse_detected"]) == (
            exp_net, exp_pub, exp_sub, exp_ref, exp_banner
        ), url
    assert scan_v6_fingerprint_chain(["https://momcozy.com/?utm_source=impact_us&utm_campaign=2501885&utm_content=920*300.jpg_2939095&im_ref=IM-US-1"])["sub_id"] == "16474"
    assert scan_v6_fingerprint_chain(["https://ca.momcozy.com/?utm_source=impact_ca&utm_campaign=3429347&im_ref=IM-CA-2"])["sub_id"] == "53372"
    assert scan_v6_fingerprint_chain(["https://momcozy.com/?utm_source=cj&utm_campaign=9901&cjevent=cj1"])["sub_id"] == ""
    assert scan_v6_fingerprint_chain(["https://momcozy.com/?utm_source=rakuten&raneaid=8802&ransiteid=rk1"])["sub_id"] == ""
    for sub_host in MOMCOZY_SUBDOMAINS:
        tr = triage_serp_ad_zero_click(store, {"market": "US", "keyword": "momcozy", "display_domain": sub_host, "ad_url": f"https://{sub_host}/", "verified_payer_name": "Hong Kong Lute Technology Co., Limited"})
        assert tr["triage_verdict"] == "OFFICIAL_CLEAN", sub_host


def test_stripped_utm_reverse_recovery_from_wgu_awc_sscid_and_sv_campaign_id():
    stripped_cases = [
        ("https://uk.momcozy.com/products/m5?wgu=310992_1710328_1766012000_a8f91c22d1&wgexpiry=1781564000", "Webgains", "1710328", "310992", "310992_1710328_1766012000_a8f91c22d1"),
        ("https://it.momcozy.com/products/m5?utm_source=webgains_it&wgu=311332_186581_1766012000_ff11", "Webgains", "186581", "311332", "311332_186581_1766012000_ff11"),
        ("https://de.momcozy.com/products/m5?awc=82541_1766015000_99e21f44b8c7&sv_campaign_id=332633", "Awin", "332633", "82541", "82541_1766015000_99e21f44b8c7"),
        ("https://momcozy.com/products/s12-pro?sscid=75884_1766015600_77b10d33a9e1&sv_campaign_id=2016491", "Awin", "2016491", "75884", "75884_1766015600_77b10d33a9e1"),
        ("https://sea.momcozy.com/products/m9?_ef_transaction_id=ef_sea_tx99&oid=310&affid=34614&uid=1088", "Fosho", "34614", "39642", "ef_sea_tx99"),
        ("https://momcozy.com/products/bm04?rs_ref=AUZ4spua&pub_id=383223", "Recomsale", "383223", "", "AUZ4spua"),
        ("https://au.momcozy.com/products/m5?im_ref=IM-AU-NOUTM&irgwc=1&mpid=3429347", "Impact", "3429347", "53375", "IM-AU-NOUTM"),
    ]
    for url, net, pub, sub, ref in stripped_cases:
        fp = scan_v6_fingerprint_chain([url])
        assert (fp["network"], fp["publisher_id"], fp["sub_id"], fp["click_ref"]) == (net, pub, sub, ref), url


def test_cross_regional_sub_id_same_publisher_repeat_offender_and_dossier_sub_id_line(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    c_de = asyncio.run(ingest_ad_observation_to_case(store, {
        "market": "DE", "keyword": "momcozy milchpumpe", "display_domain": "de.momcozy.com",
        "ad_url": "https://de.momcozy.com/products/m5?utm_source=awin_82541&utm_campaign=332633&awc=82541_1766015000_de1&gad_source=1",
        "verified_payer_name": "EuroArb GmbH",
    }))["case"]
    c_uk = asyncio.run(ingest_ad_observation_to_case(store, {
        "market": "UK", "keyword": "momcozy breast pump", "display_domain": "uk.momcozy.com",
        "ad_url": "https://uk.momcozy.com/products/m5?utm_source=awin_82545&utm_campaign=332633&awc=82545_1766016000_uk2&gad_source=1",
        "verified_payer_name": "BritShell Ltd",
    }))["case"]
    assert c_uk["repeat_count"] == 2
    by_id = {c["case_id"]: c for c in list_brand_cases(store)["cases"]}
    assert by_id[c_de["case_id"]]["repeat_count"] == 2 and by_id[c_uk["case_id"]]["repeat_count"] == 2
    dossier = build_v6_enforcement_dossier(by_id[c_de["case_id"]])
    letter = dossier["network_clawback_letter_en"]
    assert "Momcozy Regional Program / Merchant Sub-ID: 82541" in letter
    assert "82541_1766015000_de1" in letter


def test_normalize_landing_page_url_strips_all_30_plus_marketing_and_affiliate_params():
    dirty_variants = [
        "https://WWW.EUFY.COM/products/eufy-e21/?utm_source=fb&utm_medium=cpc&fbclid=IwAR1&gclid=Cj0&gbraid=gb1&wbraid=wb1&msclkid=ms1&ttclid=tt1",
        "http://eufy.com//products/eufy-e21?irclickid=ir1&im_ref=im1&irgwc=1&afsrc=1&gad_source=1&gad_campaignid=991&wgu=310992_1_2_3&wgexpiry=9&siteid=1",
        "https://www.eufy.com/products/eufy-e21/?_ef_transaction_id=ef1&uid=1&oid=57&affid=2&a_aid=a1&a_bid=b1&rs_ref=AUZ4spua",
        "https://eufy.com/products/eufy-e21?awc=82541_1_2&sscid=75884_1_2&source=webgains&sv1=affiliate&sv_campaign_id=332633&from_collection=new&ref=hero#top",
    ]
    assert {normalize_landing_page_url(u) for u in dirty_variants} == {"https://eufy.com/products/eufy-e21"}
    assert normalize_landing_page_url("https://www.eufy.com/products/eufy-e21/?color=white&utm_source=meta") == "https://eufy.com/products/eufy-e21?color=white"


def test_dual_caliber_creative_velocity_eliminates_reposted_duplicate_false_surge(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    rows = [
        {"period_key": "W01", "brand_name": "eufy Baby", "ad_id": f"W1-{i}", "media_url": f"https://cdn.eufy.com/v/clip_{i}.mp4?v=1", "copy_text": f"Angle {i}", "landing_page_url": "https://eufy.com/products/e20"}
        for i in range(6)
    ]
    # W02 reposts clip_0 across 30 brand-new Ad IDs + only 2 genuinely new creatives (2 vs 6 = -66.7%, NOT a surge!)
    rows.extend([
        {"period_key": "W02", "brand_name": "eufy Baby", "ad_id": f"REPOST-{i}", "media_url": f"https://cdn.eufy.com/v/clip_0.mp4?cb={i}", "copy_text": "Angle 0!", "landing_page_url": "https://eufy.com/products/e20?fbclid=x"}
        for i in range(30)
    ])
    rows.extend([
        {"period_key": "W02", "brand_name": "eufy Baby", "ad_id": f"REAL-{i}", "media_url": f"https://cdn.eufy.com/v/fresh_{i}.mp4", "copy_text": f"Fresh {i}", "landing_page_url": "https://eufy.com/products/e20"}
        for i in range(2)
    ])
    out = ingest_competitor_ad_snapshots(store, rows, category_id="baby_monitor_bm04", replace_category=True)["summary"]
    eufy_w2 = next(b for b in out["brands"] if b["brand_name"] == "eufy Baby")["latest"]
    assert eufy_w2["added_ad_instances"] == 32 and eufy_w2["added_unique_creatives"] == 2
    assert not any(a["alert_type"] == "SURGE_OVER_50PCT" for a in out["alerts"])

    # W03 launches 8 genuine new creatives (8 vs 2 = +300% > 50%) -> SURGE_OVER_50PCT fires!
    w3 = [{"period_key": "W03", "brand_name": "eufy Baby", "ad_id": f"W3-{i}", "media_url": f"https://cdn.eufy.com/v/w3_{i}.mp4", "copy_text": f"W3 new {i}", "landing_page_url": "https://eufy.com/products/e21"} for i in range(8)]
    out3 = ingest_competitor_ad_snapshots(store, w3, category_id="baby_monitor_bm04")["summary"]
    assert any(a["alert_type"] == "SURGE_OVER_50PCT" for a in out3["alerts"])


def test_lp_variant_blitz_20_and_capacity_gap_3x_alerts(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    rows = []
    for p in ("W01", "W02"):
        rows.extend([{"period_key": p, "brand_name": "Momcozy", "ad_id": f"M-{p}-{i}", "media_url": f"m_{i}.mp4", "landing_page_url": "https://momcozy.com/products/bm04"} for i in range(5)])
        rows.extend([
            {"period_key": p, "brand_name": "eufy Baby", "ad_id": f"E-{p}-{i}", "media_url": f"e_{p}_{i}.mp4", "active_days": 50 if i < 4 else 3, "landing_page_url": f"https://www.eufy.com/products/eufy-e21/?utm_source=meta&fbclid=fb_{p}_{i}"}
            for i in range(24)
        ])
    summary = ingest_competitor_ad_snapshots(store, rows, category_id="baby_monitor_bm04", replace_category=True)["summary"]
    types = {a["alert_type"] for a in summary["alerts"]}
    assert "LP_VARIANT_BLITZ_20" in types and "CAPACITY_GAP_3X" in types
    top_lp = summary["lp_concentration"][0]
    assert top_lp["normalized_lp"] == "https://eufy.com/products/eufy-e21" and top_lp["variant_count_7d"] == 24


def test_shopify_and_sitemap_product_launch_probe_with_negative_terms_and_dual_source_resonance(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    ingest_competitor_ad_snapshots(store, [
        {"period_key": "W01", "brand_name": "eufy Baby", "ad_id": "OLD-1", "landing_page_url": "https://eufy.com/products/spaceview"},
        *[{"period_key": "W02", "brand_name": "eufy Baby", "ad_id": f"E21-{i}", "landing_page_url": f"https://www.eufy.com/products/eufy-e21?fbclid={i}"} for i in range(24)],
        {"period_key": "W02", "brand_name": "Nanit", "ad_id": "NAN-1", "headline": "Nanit Pro Travel Bundle", "landing_page_url": "https://nanit.com/pages/nanit-pro-travel-bundle?utm_source=ig"},
    ], category_id="baby_monitor_bm04", replace_category=True)

    shopify_json = json.dumps({"products": [
        {"title": "eufy Baby Monitor E21", "handle": "eufy-e21", "product_type": "Baby Monitor", "variants": [{"price": "229.99"}]},
        {"title": "eufy RoboVac X10 Pro Omni", "handle": "robovac-x10", "product_type": "Vacuum", "variants": [{"price": "799.99"}]},
        {"title": "eufy Video Doorbell E340", "handle": "video-doorbell-e340", "product_type": "Security", "variants": [{"price": "179.99"}]},
    ]}).encode("utf-8")
    sitemap_xml = b"""<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://www.vtechphones.com/products/rm7768hd?utm_source=sitemap</loc><lastmod>2026-12-17</lastmod></url>
      <url><loc>https://www.vtechphones.com/products/cs6719-cordless-phone</loc></url>
    </urlset>"""

    async def fake_fetcher(url: str, **_kw):
        return (sitemap_xml, "application/xml") if url.endswith(".xml") else (shopify_json, "application/json")

    monkeypatch.setattr("ad_growth.product_launch_radar.validate_public_http_url", lambda _u: None)
    res = asyncio.run(scan_competitor_launches(store, category_id="baby_monitor_bm04", targets=[
        {"brand_name": "eufy Baby", "domain": "eufy.com", "site_type": "shopify", "negative_terms": ["robovac", "doorbell"], "stock_anchor_sku": "BM04"},
        {"brand_name": "VTech", "domain": "vtechphones.com", "site_type": "sitemap", "negative_terms": ["cordless phone"], "stock_anchor_sku": "BM04"},
    ], fetcher=fake_fetcher))
    assert res["status"] == "OK" and res["filtered_negative_count"] == 3
    by_url = {x["normalized_url"]: x for x in res["launches"]}
    assert by_url["https://eufy.com/products/eufy-e21"]["detection_source"] == "DUAL_SOURCE_CONFIRMED"
    assert by_url["https://vtechphones.com/products/rm7768hd"]["detection_source"] == "SITE_NEW_ONLY"
    assert by_url["https://nanit.com/pages/nanit-pro-travel-bundle"]["detection_source"] == "AD_NEW_LP_FIRST_SEEN"


def test_launch_radar_ssrf_guard_blocks_private_loopback_cgnat_and_cloud_metadata(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    for bad in ("http://127.0.0.1/products.json", "http://169.254.169.254/latest/meta-data", "http://169.254.0.23/meta", "http://100.64.0.1/sitemap.xml", "http://192.168.1.10/products.json"):
        resp = client.post("/api/v6/launch-radar/scan", json={"category_id": "baby_monitor_bm04", "targets": [{"brand_name": "Evil", "probe_url": bad}]})
        assert resp.status_code == 400, bad
    with pytest.raises(ValueError):
        parse_sitemap_products_xml("<!DOCTYPE foo [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]><urlset/>", base_domain="vtechphones.com", brand_name="VTech")


def test_launch_radar_enforces_220_monthly_and_15_daily_budget_locks(tmp_path, monkeypatch):
    store = _fresh_store(tmp_path, monkeypatch)
    monkeypatch.setattr("ad_growth.product_launch_radar.validate_public_http_url", lambda _u: None)
    targets = [{"brand_name": "eufy Baby", "domain": "eufy.com", "site_type": "shopify"}]
    hub.update_policy(store, {"max_cost_zero_lock": True})
    assert asyncio.run(scan_competitor_launches(store, targets=targets, use_exa=True))["status"] == "BLOCKED_MAX_COST_ZERO_LOCK"

    hub.update_policy(store, {"max_cost_zero_lock": False, "allow_monid_paid_wallet": True, "daily_workspace_cap_usd": 15.0, "monthly_workspace_cap_usd": 220.0})
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    hub.save_ledger_entry(store, {"run_id": "d15", "connector_id": "exa_launch_radar", "ts": now_iso, "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": 14.999})
    assert asyncio.run(scan_competitor_launches(store, targets=targets, use_exa=True))["status"] == "BLOCKED_DAILY_BUDGET_CAP"

    old_iso = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=5)).isoformat()
    hub.save_ledger_entry(store, {"run_id": "m220", "connector_id": "exa_launch_radar", "ts": old_iso, "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": 206.0})
    assert asyncio.run(scan_competitor_launches(store, targets=targets, use_exa=True))["status"] == "BLOCKED_MONTHLY_BUDGET_CAP"


def test_workspace_slot_isolation_for_velocity_csv_and_intercept_keyword_export(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    client = TestClient(app_module.app)
    csv_body = "period_key,brand_name,ad_id,media_url,copy_text,format_type,active_days,landing_page_url\nW50,eufy Baby,CSV-1,v1.mp4,Test E21,video,50,https://eufy.com/products/e21?utm_source=fb\n"
    up = client.post("/api/v6/velocity/upload-csv", headers={"X-ADG-Workspace": "na_main"}, data={"category_id": "baby_monitor_bm04", "cadence": "weekly"}, files={"file": ("snap.csv", io.BytesIO(csv_body.encode("utf-8")), "text/csv")})
    assert up.status_code == 200 and up.json()["ingested_rows"] == 1
    na_sum = client.get("/api/v6/velocity/summary?category_id=baby_monitor_bm04", headers={"X-ADG-Workspace": "na_main"}).json()
    eu_sum = client.get("/api/v6/velocity/summary?category_id=baby_monitor_bm04", headers={"X-ADG-Workspace": "eu_main"}).json()
    assert na_sum["data_source_mode"] == "persisted_snapshots" and eu_sum["data_source_mode"] == "demo_sandbox_benchmark"
    pump_sum = client.get("/api/v6/velocity/summary?category_id=pump_core", headers={"X-ADG-Workspace": "sandbox"}).json()
    assert pump_sum["category_id"] == "pump_core" and "S1 Pro" in pump_sum["launch_radar"]["launches"][0]["model_name"]

    kw_csv = client.get("/api/v6/launch-radar/export-keywords-csv?category_id=baby_monitor_bm04&workspace=sandbox")
    assert kw_csv.status_code == 200 and kw_csv.content.startswith(b"\xef\xbb\xbf")
    text = kw_csv.content.decode("utf-8-sig")
    assert "BM04" in text and "prevent SIDS" not in text
    feishu = client.post("/api/v6/launch-radar/feishu-push", json={"category_id": "baby_monitor_bm04", "dry_run": True}).json()
    assert feishu["status"] == "preview_only" and feishu["feishu_card"]["msg_type"] == "interactive"


def test_mcp_66_tools_complete_4bool_annotations_and_45s_async_job_handoff(tmp_path, monkeypatch):
    _fresh_store(tmp_path, monkeypatch)
    mcp_server.compose_local_mcp()
    tools = mcp_server.mcp._tool_manager._tools
    assert DEFAULT_WAIT_BUDGET_SEC == 45.0
    assert len(tools) == len(TOOL_METADATA) == build_public_manifest()["tool_count"] == 68
    for name, tool in tools.items():
        ann = tool.annotations
        assert all(isinstance(getattr(ann, k), bool) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")), name
    assert "analyze_competitor_creative_velocity" in tools and "scan_competitor_product_launches" in HEAVY_ASYNC_TOOLS
    registry = get_job_registry()
    asyncio.run(registry.reset())
    tool = tools["scan_competitor_product_launches"]
    orig = tool.fn

    async def _slow_scan(**_kw):
        await asyncio.sleep(0.18)
        return '{"status":"OK","launches_detected":3}'

    try:
        tool.fn = _slow_scan
        with TestClient(app_module.app) as client:
            resp = client.post("/mcp", headers={"X-MCP-Wait-Budget-Sec": "0.03"}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "scan_competitor_product_launches", "arguments": {"action": "scan", "category_id": "baby_monitor_bm04"}}})
            env = json.loads(resp.json()["result"]["content"][0]["text"])
            assert env["status"] == "ACCEPTED_ASYNC_RUNNING"
            polled = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_mcp_job_status", "arguments": {"job_id": env["job_id"], "wait_up_to_sec": 2.0}}})
            done = json.loads(polled.json()["result"]["content"][0]["text"])
            assert done["status"] == "COMPLETED" and "launches_detected" in done["result"]
    finally:
        tool.fn = orig
        asyncio.run(registry.reset())


def test_stitch_08_2_anti_slop_zero_touch_critical_files_and_line_caps():
    limits = {
        "ad_growth/brand_guard_v6_rules.py": 320,
        "ad_growth/brand_guard_cases.py": 320,
        "ad_growth/brand_guard_evidence.py": 320,
        "ad_growth/creative_velocity.py": 320,
        "ad_growth/product_launch_radar.py": 315,
        "ad_growth/velocity_launch_router.py": 225,
        "ad_growth/velocity_launch_mcp.py": 150,
        "static/velocity_launch_v6.js": 325,
        "tests/test_step28_v60_beta1_velocity_launch.py": 325,
    }
    for rel, cap in limits.items():
        cnt = len((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines())
        assert cnt <= cap, f"{rel} has {cnt} lines > {cap}"
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert html.count("<script") == 15 and "竞对风向与新品雷达" in html
    js = (STATIC / "velocity_launch_v6.js").read_text(encoding="utf-8")
    for hook in ("竞对投放变化率与新品雷达", "按周快照", "大促按日", "立即更新快照", "推送选品群", "生成截流词单"):
        assert hook in js
    for banned in ("3 NEW LAUNCHES DETECTED", "LAST 30D", "SURGE_OVER_50PCT", "。</h2>", "。</h3>"):
        assert banned not in js
    imp_bin = os.getenv("IMPECCABLE_BIN") or shutil.which("impeccable") or str(Path.home() / ".agents/skills/impeccable/scripts/impeccable")
    if Path(imp_bin).exists():
        proc = subprocess.run([imp_bin, "detect", str(STATIC), "--json"], capture_output=True, text=True, cwd=REPO_ROOT)
        assert proc.returncode == 0 and json.loads(proc.stdout or "[]") == []
