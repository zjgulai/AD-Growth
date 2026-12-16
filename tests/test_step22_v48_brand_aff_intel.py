"""Step 22 / v4.8-brand-aff-intel acceptance tests."""
import asyncio, hashlib, json, urllib.parse
from pathlib import Path
import pytest
from ad_growth import data_router as dr, data_hub_store as hub, provider_clients as pc
from ad_growth.storage import AdGrowthStore
REPO_ROOT = Path(__file__).resolve().parent.parent
def test_redirect_uncloaker_extracts_12_affiliate_networks_and_catches_direct_link_hijack():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad, extract_affiliate_fingerprint, uncloak_redirect_chain
    cases = [
        ("https://pxf.io/c/482910/123/456?irclickid=abc", "Impact", "482910"),
        ("https://shareasale.com/r.cfm?u=12345&urllink=https%3A%2F%2Fmomcozy.com", "ShareASale", "12345"),
        ("https://www.awin1.com/cread.php?awinaffid=777", "Awin", "777"),
        ("https://www.anrdoezrs.net/click-9012345-111?cjevent=evt", "CJ Affiliate", "9012345"),
        ("https://click.linksynergy.com/fs-bin/click?id=abc123", "Rakuten", "abc123"),
        ("https://partnerboost.com/click?uid=pb123", "PartnerBoost", "pb123"),
        ("https://linkbux.com/click?aff_id=lb88", "Linkbux", "lb88"),
        ("https://brandreward.com/track?uid=br99", "BrandReward", "br99"),
        ("https://momcozy.com/products/m9?rfsn=ref123", "Refersion", "ref123"),
        ("https://track.everflow.io/click?ef_tid=ev55", "Everflow", "ev55"),
        ("https://levanta.io/click/lev123", "Levanta", "lev123"),
        ("https://archeraffiliates.com/track/arch1", "Archer Affiliates", "arch1"),
        ("https://www.amazon.com/dp/B0ABC12345?tag=momcozy0a-20", "Amazon Associates", ""),
        ("https://go.redirectingat.com/?id=skim123&url=https%3A%2F%2Fmomcozy.com", "Skimlinks", "skim123"),
        ("https://redirect.viglink.com/?u=sov123", "Sovrn", ""),
        ("https://momcozy.com/products/m9?utm_medium=affiliate&utm_campaign=pub77", "Generic UTM Affiliate", "pub77"),
    ]
    seen_networks = set()
    for url, network, publisher in cases:
        fp = extract_affiliate_fingerprint(url)
        assert fp["is_affiliate"] is True, url
        assert fp["network"] == network
        if publisher:
            assert fp["publisher_id"] == publisher
        seen_networks.add(fp["network"])
    assert len(seen_networks) >= 12
    assert extract_affiliate_fingerprint("https://momcozy.com/m9?IRCLICKID=abc")["network"] == "Impact"
    assert extract_affiliate_fingerprint("https://momcozy.com/m9?UTM_MEDIUM=affiliate&utm_campaign=pub77")["network"] == "Generic UTM Affiliate"
    duplicate_param = "https://tracker.example/click?url=https%3A%2F%2Fbenign.example%2F&url=" + urllib.parse.quote("https://pxf.io/c/482910/123/456?irclickid=abc", safe="")
    assert asyncio.run(uncloak_redirect_chain(duplicate_param, allow_network=False))["fingerprint"]["network"] == "Impact"
    wrapped = "https://ad-network.example/click?u=" + urllib.parse.quote("https://pxf.io/c/482910/123/456?irclickid=abc", safe="")
    deeply_wrapped = "https://ad-network.example/click?u=" + urllib.parse.quote(urllib.parse.quote(urllib.parse.quote(urllib.parse.quote("https://pxf.io/c/482910/123/456?irclickid=abc", safe=""), safe=""), safe=""), safe="")
    assert asyncio.run(uncloak_redirect_chain(deeply_wrapped, allow_network=False))["fingerprint"]["network"] == "Impact"
    result = asyncio.run(uncloak_redirect_chain(wrapped, allow_network=False))
    assert result["network_used"] is False
    assert result["final_url_basis"] == "static_innermost_unverified"
    assert result["fingerprint"]["network"] == "Impact"
    assert result["verdict"] == "P0_AFFILIATE_TM_HIJACK"
    incident = evaluate_brand_ad({
        "keyword": "momcozy m9", "market": "US", "position": 1,
        "title": "Momcozy M9 Official Sale", "description": "Shop the official pump",
        "display_url": "www.momcozy.com",
        "ad_url": "https://pxf.io/c/482910/123/456?irclickid=abc",
    })
    assert incident["verdict"] == "P0_AFFILIATE_TM_HIJACK"
    assert incident["fingerprint"]["publisher_id"] == "482910"
    assert incident["estimation_mode"] == "heuristic_prior_not_financial_actual"

def test_brand_guard_whitelist_exempts_clean_momcozy_and_aeroflow_ads():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad
    def row(url, display="www.momcozy.com"):
        return {"keyword": "momcozy m9", "market": "US", "position": 1, "title": "Momcozy M9", "description": "Official pump", "display_url": display, "ad_url": url}
    for url, display in [
        ("https://momcozy.com/products/m9", "www.momcozy.com"),
        ("https://de.momcozy.com/products/m9", "de.momcozy.com"),
        ("https://aeroflowbreastpumps.com/momcozy-m9", "www.aeroflowbreastpumps.com"),
        ("https://www.amazon.com/stores/momcozy/page/official", "www.amazon.com"),
    ]:
        incident = evaluate_brand_ad(row(url, display))
        assert incident["verdict"] == "PASS_OFFICIAL_OR_AUTHORIZED", url
        assert incident["fingerprint"]["is_affiliate"] is False
    tagged = evaluate_brand_ad(row("https://www.amazon.com/stores/momcozy/page/official?tag=thirdparty-20", "www.amazon.com"))
    assert tagged["verdict"] == "P0_AFFILIATE_TM_HIJACK"
    assert tagged["fingerprint"]["network"] == "Amazon Associates"
    for domain in ("https://notmomcozy.com/products/m9", "https://momcozyvip.shop/products/m9"):
        incident = evaluate_brand_ad(row(domain, domain))
        assert incident["verdict"] != "PASS_OFFICIAL_OR_AUTHORIZED"

def test_brand_guard_distinguishes_trademark_infringement_copycat_and_legal_conquest():
    from ad_growth.brand_bidding_guard import evaluate_brand_ad
    def evaluate(url, title, description="", keyword="momcozy breast pump"):
        return evaluate_brand_ad({"keyword": keyword, "market": "US", "position": 1, "title": title, "description": description, "display_url": url, "ad_url": url})
    assert evaluate("https://momcozyvip.shop/checkout", "Momcozy official outlet")["verdict"] == "P0_COPYCAT_PHISHING"
    assert evaluate("https://eufy.com/products/s1", "Momcozy vs Eufy wearable pump")["verdict"] == "P0_COMPETITOR_TM_INFRINGEMENT"
    assert evaluate("https://eufy.com/products/s1", "Eufy S1 wearable pump")["verdict"] == "P2_COMPETITOR_CONQUEST_LEGAL"
    coupon = evaluate("https://slickdeals.net/f/momcozy-code", "Momcozy coupon codes", keyword="momcozy m9 coupon")
    assert coupon["verdict"] == "P1_COUPON_PARASITE_ARBITRAGE"
    unknown = evaluate("https://comparison-shopping.example/best-pumps", "Best wearable breast pumps")
    assert unknown["verdict"] == "P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW"

def test_uncloaker_enforces_per_hop_ssrf_guard_blocking_private_and_tencent_metadata(monkeypatch):
    import socket
    import ad_growth.brand_bidding_guard as guard
    import ad_growth.redirect_uncloaker as uncloaker
    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "safe.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        if host == "private-dns.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)
    class FakeResponse:
        def __init__(self, status_code=200, headers=None, body=b""):
            self.status_code = status_code
            self.headers = headers or {}
            self._body = body
        async def aiter_bytes(self, chunk_size=4096):
            yield self._body
    class FakeStream:
        def __init__(self, response):
            self.response = response
        async def __aenter__(self):
            return self.response
        async def __aexit__(self, *args):
            return False
    requested = []
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None):
            requested.append(url)
            if url == "https://safe.example/start":
                return FakeStream(FakeResponse(302, {"location": "http://169.254.169.254/latest/meta-data"}))
            return FakeStream(FakeResponse(200, {"content-type": "text/html"}, b"final"))
    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(uncloaker.httpx, "AsyncClient", FakeClient)
    direct = asyncio.run(guard.uncloak_redirect_chain("http://169.254.169.254/latest/meta-data", allow_network=True))
    assert direct["hops"][0]["guard_result"] == "BLOCKED_SSRF_GUARD"
    assert "169.254.169.254" in direct["hops"][0]["block_reason"]
    assert requested == []
    dns_blocked = asyncio.run(guard.uncloak_redirect_chain("https://private-dns.example/path", allow_network=True))
    assert dns_blocked["hops"][0]["guard_result"] == "BLOCKED_SSRF_GUARD"
    assert "169.254.169.254" in dns_blocked["hops"][0]["block_reason"]
    assert requested == []
    chain = asyncio.run(guard.uncloak_redirect_chain("https://safe.example/start", allow_network=True))
    assert requested == ["https://safe.example/start"]
    assert len(chain["hops"]) == 2
    assert chain["hops"][0]["status"] == 302
    assert chain["hops"][1]["guard_result"] == "BLOCKED_SSRF_GUARD"
    assert chain["blocked_reason"]

def test_competitor_aff_four_tier_classification_and_amazon_levanta_blitz_signal():
    from ad_growth.competitor_affiliate_intel import analyze_competitor_touchpoints, classify_affiliate_channel
    assert classify_affiliate_channel({"channel_type": "editorial_authority", "publisher_domain_or_channel": "unknown.example"}) == "EDITORIAL_AUTHORITY"
    assert classify_affiliate_channel({"publisher_domain_or_channel": "babylist.com"}) == "EDITORIAL_AUTHORITY"
    assert classify_affiliate_channel({"publisher_domain_or_channel": "youtube.com", "publisher_name": "IBCLC lactation consultant"}) == "NICHE_CREATOR_IBCLC"
    assert classify_affiliate_channel({"publisher_domain_or_channel": "top5-best-breast-pump-reviews.com"}) == "PAID_SEARCH_COMPARISON_ARB"
    assert classify_affiliate_channel({"publisher_domain_or_channel": "slickdeals.net"}) == "DEAL_COUPON_VELOCITY"
    assert classify_affiliate_channel({"publisher_domain_or_channel": "unclear.example", "publisher_name": "unknown"}) == "UNKNOWN_REVIEW"
    rows = [
        {"competitor": "eufy", "market": "US", "publisher_name": "Creator A", "publisher_domain_or_channel": "youtube.com", "outbound_aff_url": "https://track.example/out?u=https%3A%2F%2Flevanta.io%2Fclick%2Feufy123", "monthly_traffic_or_views": 30000},
        {"competitor": "Eufy", "market": "US", "publisher_name": "Creator B", "publisher_domain_or_channel": "youtube.com", "outbound_aff_url": "https://www.amazon.com/dp/B0EUFY?tag=eufy-20", "monthly_traffic_or_views": 25000},
        {"competitor": "Eufy", "market": "US", "publisher_name": "Blog C", "publisher_domain_or_channel": "babygearlab.com", "outbound_aff_url": "https://pxf.io/c/123/456/789", "monthly_traffic_or_views": 60000},
        {"competitor": "Elvie", "market": "US", "publisher_name": "Blog D", "publisher_domain_or_channel": "babylist.com", "outbound_aff_url": "https://elvie.com/product", "monthly_traffic_or_views": 55000},
    ]
    snapshot = analyze_competitor_touchpoints(rows, market="NA", data_source_mode="uploaded_csv")
    eufy = snapshot["competitors"]["Eufy"]
    assert eufy["amazon_attribution_share_pct"] >= 40.0
    assert eufy["amazon_attributed_affiliate_links"] == 2
    assert eufy["affiliate_links_total"] == 3
    assert any(sig["signal_type"] == "AMAZON_OFFSITE_A10_BLITZ" and sig["competitor"] == "Eufy" for sig in snapshot["signals"])
    signal = next(sig for sig in snapshot["signals"] if sig["signal_type"] == "AMAZON_OFFSITE_A10_BLITZ")
    assert "Levanta" in signal["evidence"]["networks"]
    assert "Amazon Associates" in signal["evidence"]["networks"]

def test_poaching_calculator_enforces_margin_floor_eu_vat_and_90pct_inventory_reroute():
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer
    result = plan_momcozy_affiliate_poaching_counter_offer(
        competitor="Eufy", publisher_name="BabyGearLab", publisher_domain_or_channel="babygearlab.com",
        channel_type="EDITORIAL_AUTHORITY", market="EU", monthly_traffic_or_views=80000,
        comp_comm_pct=12.0, planned_fan_discount_pct=10.0,
    )
    assert result["selected_sku"] == "M9"
    assert result["finance"]["vat_stripped_gm_pct"] == 47.64
    assert result["finance"]["effective_gm_pct"] == 41.14
    assert result["finance"]["raw_capacity_pct"] == 15.14
    assert result["finance"]["margin_floor_passed"] is True
    assert result["finance"]["max_safe_commission_pct"] == 15.14
    assert result["strategy"] == "POACH_FEASIBLE_OUTBID"
    assert result["compliance_gate"]["verdict"] != "BLOCKED_VETO"
    rerouted = plan_momcozy_affiliate_poaching_counter_offer(
        competitor="BabyBuddha", publisher_name="Creator", publisher_domain_or_channel="youtube.com",
        channel_type="NICHE_CREATOR_IBCLC", market="NA", monthly_traffic_or_views=30000,
        comp_comm_pct=10.0, planned_fan_discount_pct=10.0,
    )
    assert rerouted["primary_sku"] == "S12_PRO"
    assert rerouted["selected_sku"] == "M5"
    assert rerouted["inventory"]["inventory_rerouted"] is True
    assert "90%" in rerouted["inventory"]["reroute_reason"]
    low_margin = plan_momcozy_affiliate_poaching_counter_offer(
        competitor="Eufy", publisher_name="Creator", publisher_domain_or_channel="youtube.com",
        channel_type="NICHE_CREATOR_IBCLC", market="EU", monthly_traffic_or_views=30000,
        comp_comm_pct=12.0, planned_fan_discount_pct=45.0,
    )
    assert low_margin["finance"]["margin_floor_passed"] is False
    assert low_margin["finance"]["max_safe_commission_pct"] == 0.0
    assert low_margin["strategy"] == "POACH_BY_HIGHER_AOV_AND_CONVERSION"
    assert "硬拼佣金" not in low_margin["bd_brief_zh"]

def test_csv_text_inline_bridge_works_for_remote_sage_mcp_calls():
    import json
    import mcp_server
    mcp_server.compose_local_mcp()
    brand_csv = "\n".join([
        "keyword,market,position,ad_url,display_url,title,description",
        "momcozy m9,US,1,https://pxf.io/c/482910/123/456?irclickid=abc,www.momcozy.com,Momcozy M9 Official Sale,Shop official",
    ])
    brand = json.loads(mcp_server.scan_offsite_brand_bidding_violations(csv_text=brand_csv))
    assert brand["data_source_mode"] == "uploaded_csv"
    assert brand["incidents"][0]["verdict"] == "P0_AFFILIATE_TM_HIJACK"
    uncloak_csv = "url\nhttps://pxf.io/c/482910/123/456?irclickid=abc\n"
    uncloaked = json.loads(mcp_server.uncloak_and_attribute_suspicious_ad_url(csv_text=uncloak_csv, allow_network=False))
    assert uncloaked["batch_mode"] == "mcp_csv_text"
    assert uncloaked["results"][0]["fingerprint"]["network"] == "Impact"
    aff_csv = "\n".join([
        "competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url,monthly_traffic_or_views,comp_comm_pct,rank_position_in_article,momcozy_present",
        "Eufy,US,BabyGearLab,babygearlab.com,https://levanta.io/click/eufy123,68000,12,1,false",
    ])
    landscape = json.loads(mcp_server.analyze_competitor_affiliate_landscape(csv_text=aff_csv, market="NA"))
    assert landscape["data_source_mode"] == "uploaded_csv"
    assert landscape["touchpoints"][0]["fingerprint"]["network"] == "Levanta"
    plan_batch = json.loads(mcp_server.plan_momcozy_affiliate_poaching_counter_offer(csv_text=aff_csv))
    assert plan_batch["batch_mode"] == "mcp_csv_text"
    assert plan_batch["plans"][0]["selected_sku"] == "M9"
    bad_batch = json.loads(mcp_server.plan_momcozy_affiliate_poaching_counter_offer(csv_text=aff_csv.replace("68000,12,1,false", "68000,12,Infinity,false")))
    assert bad_batch["status"] == "error"

def test_mcp_55_tools_annotations_and_async_handoff_for_new_scanners():
    import asyncio, json, time
    from fastapi.testclient import TestClient
    import app as app_module, mcp_server
    from ad_growth.mcp_catalog_meta import HEAVY_ASYNC_TOOLS, TOOL_METADATA, build_public_manifest
    from ad_growth.mcp_http_router import _dynamic_required_role
    from ad_growth.mcp_jobs import get_job_registry
    mcp_server.compose_local_mcp()
    registered = set(mcp_server.mcp._tool_manager._tools)
    assert len(TOOL_METADATA) == 60
    assert registered == set(TOOL_METADATA)
    expected = {
        "scan_offsite_brand_bidding_violations": ("causal_defense", "operator", False, False, True, True),
        "uncloak_and_attribute_suspicious_ad_url": ("causal_defense", "guest", True, False, True, True),
        "analyze_competitor_affiliate_landscape": ("omnichannel", "operator", False, False, True, True),
        "plan_momcozy_affiliate_poaching_counter_offer": ("omnichannel", "guest", True, False, True, False),
    }
    for name, (toolset, role, ro, destructive, idem, openworld) in expected.items():
        meta = TOOL_METADATA[name]
        assert meta["toolset"] == toolset
        assert meta["required_role"] == role
        ann = meta["annotations"]
        assert (ann["readOnlyHint"], ann["destructiveHint"], ann["idempotentHint"], ann["openWorldHint"]) == (ro, destructive, idem, openworld)
    assert {"scan_offsite_brand_bidding_violations", "analyze_competitor_affiliate_landscape"}.issubset(HEAVY_ASYNC_TOOLS)
    assert build_public_manifest()["tool_count"] == 60
    assert _dynamic_required_role("uncloak_and_attribute_suspicious_ad_url", {"allow_network": False}) == "guest"
    assert _dynamic_required_role("uncloak_and_attribute_suspicious_ad_url", {"allow_network": True}) == "operator"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"csv_text": "", "refresh": False, "max_cost_usd": 0}) == "guest"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"csv_text": "x", "refresh": False, "max_cost_usd": 0}) == "operator"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"csv_text": "", "refresh": False, "max_cost_usd": 0.1}) == "operator"
    registry = get_job_registry()
    asyncio.run(registry.reset())
    tool = mcp_server.mcp._tool_manager._tools["scan_offsite_brand_bidding_violations"]
    original = tool.fn
    def slow_scan(market="US", keywords="", max_cost_usd=0.0, provider="auto", allow_network=False, csv_text=""):
        time.sleep(0.2)
        return '{"status":"slow_brand_scan_done"}'
    try:
        tool.fn = slow_scan
        with TestClient(app_module.app) as client:
            tools = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).json()["result"]["tools"]
            assert len(tools) == 60
            response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "scan_offsite_brand_bidding_violations", "arguments": {}}}, headers={"X-MCP-Wait-Budget-Sec": "0.05"})
            envelope = json.loads(response.json()["result"]["content"][0]["text"])
            assert envelope["status"] == "ACCEPTED_ASYNC_RUNNING"
            status_response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_mcp_job_status", "arguments": {"job_id": envelope["job_id"], "wait_up_to_sec": 2.0}}})
            payload = json.loads(status_response.json()["result"]["content"][0]["text"])
            assert payload["status"] == "COMPLETED"
            assert payload["result"] == '{"status":"slow_brand_scan_done"}'
    finally:
        tool.fn = original
        asyncio.run(registry.reset())

def test_rbac_three_roles_and_10mb_csv_guard_on_v48_routes(tmp_path, monkeypatch):
    import json
    from fastapi.testclient import TestClient
    import app as app_module
    from ad_growth.security import rate_limiter
    from ad_growth.storage import AdGrowthStore
    admin = {"username": "v48admin", "password": "<test-only-admin-password>", "role": "admin", "label": "Admin"}
    operator = {"username": "v48operator", "password": "<test-only-operator-password>", "role": "operator", "label": "Operator"}
    guest = {"username": "v48guest", "password": "<test-only-guest-password>", "role": "guest", "label": "Guest", "expires": "2099-12-31"}
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v48-session-secret-32chars-minimum!")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([admin, operator, guest]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "v48-rbac.duckdb")))
    rate_limiter.reset()
    brand_csv = b"keyword,market,position,ad_url,display_url,title,description\nmomcozy m9,US,1,https://pxf.io/c/482910/123/456?irclickid=abc,www.momcozy.com,Momcozy M9 Official Sale,Shop official\n"
    aff_csv = b"competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url\nEufy,US,BabyGearLab,babygearlab.com,https://levanta.io/click/eufy123\n"
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": guest["username"], "password": guest["password"]}).status_code == 200
        assert client.get("/api/v4/brand-guard/summary").status_code == 200
        assert client.get("/api/v4/competitor-aff/summary").status_code == 200
        assert client.post("/api/v4/competitor-aff/poach-brief", json={"competitor": "Eufy"}).status_code == 200
        assert client.post("/api/v4/brand-guard/scan", json={"provider": "replay"}).status_code == 403
        assert client.post("/api/v4/brand-guard/uncloak", json={"url": "https://pxf.io/c/1/2/3", "allow_network": False}).status_code == 403
        assert client.post("/api/v4/brand-guard/upload-csv", files={"file": ("brand.csv", brand_csv, "text/csv")}).status_code == 403
        assert client.post("/api/v4/brand-guard/reset").status_code == 403
        assert client.post("/api/v4/competitor-aff/scan", json={}).status_code == 403
        assert client.post("/api/v4/competitor-aff/upload-csv", files={"file": ("aff.csv", aff_csv, "text/csv")}).status_code == 403
        assert client.post("/api/v4/competitor-aff/reset").status_code == 403
    rate_limiter.reset()
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": operator["username"], "password": operator["password"]}).status_code == 200
        scan = client.post("/api/v4/brand-guard/scan", json={"provider": "replay", "market": "US"})
        assert scan.status_code == 200, scan.text
        assert scan.json()["data_source_mode"] == "deterministic_replay"
        uncloak = client.post("/api/v4/brand-guard/uncloak", json={"url": "https://pxf.io/c/482910/123/456", "allow_network": False})
        assert uncloak.status_code == 200
        assert uncloak.json()["network_used"] is False
        upload = client.post("/api/v4/brand-guard/upload-csv", files={"file": ("brand.csv", brand_csv, "text/csv")})
        assert upload.status_code == 200, upload.text
        assert upload.json()["data_source_mode"] == "uploaded_csv"
        aff_upload = client.post("/api/v4/competitor-aff/upload-csv", files={"file": ("aff.csv", aff_csv, "text/csv")})
        assert aff_upload.status_code == 200, aff_upload.text
        assert aff_upload.json()["data_source_mode"] == "uploaded_csv"
        assert client.post("/api/v4/brand-guard/reset").status_code == 200
        assert client.post("/api/v4/competitor-aff/reset").status_code == 200
        assert client.post("/api/v4/brand-guard/upload-csv", files={"file": ("bad.txt", brand_csv, "text/plain")}).status_code == 400
        too_large = client.post("/api/v4/brand-guard/upload-csv", files={"file": ("big.csv", b"x" * (10 * 1024 * 1024 + 1), "text/csv")})
        assert too_large.status_code == 413
    rate_limiter.reset()
    with TestClient(app_module.app) as client:
        assert client.post("/api/auth/login", json={"username": admin["username"], "password": admin["password"]}).status_code == 200
        assert client.post("/api/v4/brand-guard/scan", json={"provider": "replay", "market": "US"}).status_code == 200
        evidence = client.get("/api/v4/brand-guard/export-evidence-csv")
        assert evidence.status_code == 200
        assert evidence.content.startswith(b"\xef\xbb\xbf")
    rate_limiter.reset()


def test_kander_line_budget_impeccable_zero_new_warnings_and_5_step_nav():
    import re
    budgets = {
        "ad_growth/brand_bidding_guard.py": 360, "ad_growth/competitor_affiliate_intel.py": 360,
        "ad_growth/brand_aff_store.py": 220, "ad_growth/brand_aff_router.py": 290,
        "ad_growth/brand_aff_mcp_tools.py": 210, "static/brand_aff_intel.js": 340,
        "data/sample_momcozy_brand_serp_ads.csv": 40, "data/sample_competitor_aff_footprints.csv": 45,
        "tests/test_step22_v48_brand_aff_intel.py": 365, "mcp_server.py": 200, "app.py": 964,
    }
    for rel, limit in budgets.items():
        assert sum(1 for _ in (REPO_ROOT / rel).open(encoding="utf-8")) <= limit, rel
    html = (REPO_ROOT / "static/index.html").read_text(encoding="utf-8")
    assert html.count('<button class="nav-link') == 5
    assert html.index("data_hub.js") < html.index("brand_aff_intel.js") < html.index("cmdk.js")
    assert all(x in html for x in ('id="sub-02-brandguard"', 'id="brandguard-panel-mount"', 'id="sub-04-competitor-aff"', 'id="compaff-panel-mount"'))
    new_ui = (REPO_ROOT / "static/brand_aff_intel.js").read_text(encoding="utf-8")
    assert "gradient" not in new_ui and "border-left" not in new_ui
    assert not re.search(r"font-size:\s*(?:[0-9]|1[01])(?:\.\d)?px", new_ui)
    assert "table-scroll" in new_ui and "escapeHtml" in new_ui
    assert "BRAND_GUARD_PANEL_HTML" in new_ui and "COMPETITOR_AFF_PANEL_HTML" in new_ui
    from ad_growth.credential_vault import PROVIDER_KEY_SPECS
    assert len(PROVIDER_KEY_SPECS) == 9
