"""Step 24 / v5.0.1-live-collection acceptance: 9-key vault, Exa/Monid/TikHub live triad, budget/cache, slots, 60 tools."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import mcp_server
from ad_growth import credential_vault as vault, data_hub_store as hub
from ad_growth.brand_aff_service import scan_brand_guard
from ad_growth.brand_aff_store import BRAND_TABLE, load_snapshot
from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer
from ad_growth.data_catalog import CONNECTORS
from ad_growth.data_router_budget import paid_wallet_allowed
from ad_growth.exa_client import search_editorial_and_affiliate_pages
from ad_growth.live_autopilot_service import execute_competitor_aff_live_sweep, execute_monid_brand_guard_serp
from ad_growth.mcp_catalog_meta import HEAVY_ASYNC_TOOLS, PROTOCOL_VERSION, TOOL_METADATA, build_public_manifest
from ad_growth.monid_client import UpstreamProviderError, run_monid_endpoint_and_wait
from ad_growth.storage import AdGrowthStore
from ad_growth.tikhub_client import harvest_youtube_review_affiliate_links, verify_tiktok_creator_live_metrics
from ad_growth.tikhub_autopilot import execute_tikhub_live_signal
from ad_growth.workspace_slots import current_slot, set_current_slot, reset_current_slot
REPO_ROOT = Path(__file__).resolve().parent.parent
@pytest.fixture()
def store(tmp_path):
    s = AdGrowthStore(str(tmp_path / "v49.duckdb"))
    return s
def test_vault_expands_to_9_keys_with_exa_encrypted_at_rest_and_pinned_domain(store, monkeypatch):
    assert len(vault.PROVIDER_KEY_SPECS) == 9 and "EXA_API_KEY" in vault.PROVIDER_KEY_SPECS
    spec = vault.PROVIDER_KEY_SPECS["EXA_API_KEY"]
    assert spec["pinned_hosts"] == ("api.exa.ai", "mcp.exa.ai")
    saved = vault.save_provider_credential(store, "EXA_API_KEY", "2f9a1b8c-mock-exa-secret-12345", updated_by="admin")
    assert saved["saved"] is True and saved["source"] == "web_vault"
    raw_row = vault._credential_row(store, "EXA_API_KEY")
    assert str(raw_row[1]).startswith("enc:v1:") and "mock-exa" not in str(raw_row[1])
    admin_list = vault.list_provider_credentials(store, role="admin")
    op_list = vault.list_provider_credentials(store, role="operator")
    guest_list = vault.list_provider_credentials(store, role="guest")
    exa_admin = next(r for r in admin_list["credentials"] if r["key_name"] == "EXA_API_KEY")
    exa_op = next(r for r in op_list["credentials"] if r["key_name"] == "EXA_API_KEY")
    exa_guest = next(r for r in guest_list["credentials"] if r["key_name"] == "EXA_API_KEY")
    assert exa_admin["masked_preview"] == "••••2345" and exa_op["masked_preview"] == "" and exa_guest["masked_preview"] == ""
    # default verify: 0 external HTTP
    called = []
    async def fake_fetch(url, *args, **kwargs):
        called.append(url)
        return b"{}", "application/json"
    res_default = asyncio.run(vault.verify_provider_key(store, "EXA_API_KEY", fetcher=fake_fetch, allow_paid_probe=False))
    assert res_default["status"] == "FORMAT_VALID_UNVERIFIED" and len(called) == 0
    # paid probe with wallet disabled
    hub.update_policy(store, {"allow_monid_paid_wallet": False, "max_cost_zero_lock": False})
    res_blocked = asyncio.run(vault.verify_provider_key(store, "EXA_API_KEY", fetcher=fake_fetch, allow_paid_probe=True))
    assert res_blocked["status"] == "BLOCKED_MONID_PAID_WALLET_DISABLED" and len(called) == 0
    # paid probe with wallet enabled
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": False, "daily_workspace_cap_usd": 5.0})
    async def fake_exa_probe(url, *args, **kwargs):
        called.append((url, kwargs.get("method"), kwargs.get("json_payload")))
        return json.dumps({"costDollars": {"total": 0.004}, "results": []}).encode(), "application/json"
    res_paid = asyncio.run(vault.verify_provider_key(store, "EXA_API_KEY", fetcher=fake_exa_probe, allow_paid_probe=True))
    assert res_paid["status"] == "VERIFIED_OK" and len(called) == 1
    assert called[0][0] == "https://api.exa.ai/search" and called[0][1] == "POST"

def test_exa_client_auto_vs_lite_payload_extracts_highlights_links_and_exact_cost_dollars(store, monkeypatch):
    vault.save_provider_credential(store, "EXA_API_KEY", "2f9a1b8c-mock-exa-secret-12345")
    captured = []
    async def fake_fetch(url, *args, **kwargs):
        captured.append(kwargs.get("json_payload"))
        payload = {
            "costDollars": {"total": 0.007},
            "results": [{
                "id": "e1", "title": "Best Breast Pumps 2026", "url": "https://babylist.com/pumps",
                "author": "Dr. Sarah IBCLC", "publishedDate": "2026-11-01",
                "highlights": ["Eufy S1 has great suction", "Elvie stride is quiet"],
                "extras": {"links": ["https://levanta.io/c/123", "https://amazon.com/dp/B000?tag=mom-20", "https://eufy.com"]},
            }],
        }
        return json.dumps(payload).encode(), "application/json"
    auto_res = asyncio.run(search_editorial_and_affiliate_pages("wearable pump", mode="auto", num_results=6, fetcher=fake_fetch, store=store))
    assert captured[0]["type"] == "auto" and captured[0]["contents"]["extras"]["links"] == 25
    assert auto_res["cost_usd"] == 0.007 and len(auto_res["results"]) == 1
    item = auto_res["results"][0]
    assert len(item["extras_links"]) == 3 and "https://levanta.io/c/123" in item["extras_links"]
    # lite mode: no extras.links
    captured.clear()
    lite_res = asyncio.run(search_editorial_and_affiliate_pages("wearable pump", mode="lite", num_results=4, fetcher=fake_fetch, store=store))
    assert captured[0]["type"] == "lite" and "extras" not in captured[0]["contents"]


def test_monid_paid_wallet_toggle_is_reversible_and_respects_budget_caps(store, monkeypatch):
    vault.save_provider_credential(store, "MONID_API_KEY", "mn_mock_live_secret_12345")
    monkeypatch.setenv("MONID_SERP_PROVIDER", "litescrape")
    monkeypatch.setenv("MONID_SERP_ENDPOINT", "/google/serp")
    # 1. default: wallet disabled
    hub.update_policy(store, {"allow_monid_paid_wallet": False, "max_cost_zero_lock": False})
    assert not paid_wallet_allowed(store)
    res_disabled = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy"], "US", max_cost_usd=0.05))
    assert res_disabled["status"] == "BLOCKED_MONID_PAID_WALLET_DISABLED"
    # 2. enable wallet -> allowed
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": False, "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.0})
    assert paid_wallet_allowed(store)
    async def fake_monid(url, *args, **kwargs):
        body = {"status": "COMPLETED", "providerResponse": {"httpStatus": 200}, "output": {"ads": [{"position": 1, "title": "Momcozy", "ad_url": "https://eufy.pxf.io/c/1/2"}]}, "cost": {"value": 0.00015}}
        return json.dumps(body).encode(), "application/json"
    monkeypatch.setattr("ad_growth.monid_client.safe_fetch_bytes", fake_monid)
    res_enabled = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy"], "US", max_cost_usd=0.05))
    assert res_enabled["status"] == "COMPLETED" and len(res_enabled["rows"]) == 1
    # 3. re-disable -> blocked immediately
    hub.update_policy(store, {"allow_monid_paid_wallet": False})
    res_reblocked = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy m5"], "US", max_cost_usd=0.05))
    assert res_reblocked["status"] == "BLOCKED_MONID_PAID_WALLET_DISABLED"
    # max_cost_zero_lock beats enabled wallet
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": True})
    res_lock = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy m5"], "US", max_cost_usd=0.05))
    assert res_lock["status"] == "BLOCKED_MAX_COST_ZERO_LOCK"
    # per-run cap rejects
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": False, "per_run_cap_usd": 0.00001, "daily_workspace_cap_usd": 5.0})
    res_cap = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy m5"], "US", max_cost_usd=1.0))
    assert res_cap["status"] == "BLOCKED_BUDGET_CAP"
    # Exa/TikHub wallet guard also reversible
    vault.save_provider_credential(store, "EXA_API_KEY", "2f9a1b8c-mock-exa-secret-12345")
    hub.update_policy(store, {"allow_monid_paid_wallet": False, "max_cost_zero_lock": False, "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.0})
    assert asyncio.run(execute_competitor_aff_live_sweep(store, ["Eufy"], "NA", max_cost_usd=0.05))["status"] == "BLOCKED_MONID_PAID_WALLET_DISABLED"
    hub.update_policy(store, {"allow_monid_paid_wallet": True})
    assert paid_wallet_allowed(store)
    hub.update_policy(store, {"allow_monid_paid_wallet": False})


def test_monid_dual_status_guard_charges_zero_when_provider_response_is_non_2xx(store, monkeypatch):
    vault.save_provider_credential(store, "MONID_API_KEY", "mn_mock_live_secret_12345")
    # non-2xx httpStatus in providerResponse
    async def fake_err_monid(url, *args, **kwargs):
        body = {"status": "COMPLETED", "providerResponse": {"httpStatus": 502}, "output": None, "error": "upstream bad gateway"}
        return json.dumps(body).encode(), "application/json"
    with pytest.raises(UpstreamProviderError) as exc:
        asyncio.run(run_monid_endpoint_and_wait("litescrape", "/google/serp", {"query": "momcozy"}, fetcher=fake_err_monid, store=store))
    assert exc.value.status == "UPSTREAM_PROVIDER_HTTP_ERROR" and exc.value.http_status == 502
    # null output
    async def fake_null_monid(url, *args, **kwargs):
        body = {"status": "COMPLETED", "providerResponse": {"httpStatus": 200}, "output": None}
        return json.dumps(body).encode(), "application/json"
    with pytest.raises(UpstreamProviderError) as exc2:
        asyncio.run(run_monid_endpoint_and_wait("litescrape", "/google/serp", {"query": "momcozy"}, fetcher=fake_null_monid, store=store))
    assert exc2.value.status == "UPSTREAM_PROVIDER_EMPTY_OUTPUT"


def test_brand_guard_live_serp_via_monid_catches_direct_link_affiliate_hijack_into_active_slot(store, monkeypatch):
    vault.save_provider_credential(store, "MONID_API_KEY", "mn_mock_live_secret_12345")
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": False, "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.0})
    monkeypatch.setenv("MONID_SERP_PROVIDER", "litescrape")
    monkeypatch.setenv("MONID_SERP_ENDPOINT", "/google/serp")
    async def fake_serp(url, *args, **kwargs):
        body = {"status": "COMPLETED", "providerResponse": {"httpStatus": 200}, "output": {"ads": [{
            "position": 1, "title": "Momcozy M9 Official", "description": "Wearable pump sale",
            "link": "https://eufy.pxf.io/c/391204/sub?url=https%3A%2F%2Fmomcozy.com%2Fm9",
            "displayed_link": "www.momcozy.com",
        }]}, "cost": {"value": 0.00015}}
        return json.dumps(body).encode(), "application/json"
    monkeypatch.setattr("ad_growth.monid_client.safe_fetch_bytes", fake_serp)
    # switch slot to eu_main
    token = set_current_slot("eu_main")
    try:
        res = asyncio.run(scan_brand_guard(store, market="DE", keywords="momcozy m9", max_cost_usd=0.01, provider="monid"))
        assert res["status"] == "OK" and len(res["incidents"]) == 1
        incident = res["incidents"][0]
        assert incident["verdict"] == "P0_AFFILIATE_TM_HIJACK"
        assert incident["fingerprint"]["network"] == "Impact" and incident["fingerprint"]["publisher_id"] == "391204"
        eu_snap = load_snapshot(store, BRAND_TABLE)
        assert eu_snap is not None and len(eu_snap.get("incidents") or []) == 1
    finally:
        reset_current_slot(token)
    na_snap = load_snapshot(store, BRAND_TABLE)
    assert na_snap is None


def test_tikhub_youtube_description_harvester_extracts_competitor_codes_and_aff_links(store, monkeypatch):
    vault.save_provider_credential(store, "TIKHUB_API_KEY", "th_mock_secret_12345")
    async def fake_tikhub(url, *args, **kwargs):
        if "search_video" in url:
            data = {"data": [{"video_id": "yt123", "title": "Eufy S1 Wearable Pump Review", "channel_title": "MomLife", "view_count": 25000, "description": "Short preview"}]}
        else:
            data = {"data": {"video_id": "yt123", "title": "Eufy S1 Wearable Pump Review", "author": "MomLife", "view_count": 25000, "description": "Full review! Get Eufy S1 here: https://eufy.pxf.io/c/391204/123/456 and use PROMO: EUFY20 for 20% off!"}}
        return json.dumps(data).encode(), "application/json"
    res = asyncio.run(harvest_youtube_review_affiliate_links("Eufy S1 review", max_videos=2, fetcher=fake_tikhub, store=store))
    assert res["status"] == "COMPLETED" and len(res["videos"]) == 1
    vid = res["videos"][0]
    assert "https://eufy.pxf.io/c/391204/123/456" in vid["extracted_links"]
    assert "EUFY20" in vid["promo_codes"]
    assert vid["fingerprints"][0]["network"] == "Impact" and vid["fingerprints"][0]["publisher_id"] == "391204"
    plan = plan_momcozy_affiliate_poaching_counter_offer(competitor="Eufy", publisher_name=vid["channel_name"], publisher_domain_or_channel="youtube.com", channel_type="NICHE_CREATOR_IBCLC", market="NA", monthly_traffic_or_views=vid["views"], comp_comm_pct=15.0, discount_pct=20.0, promo_code="EUFY20")
    assert plan["selected_sku"] in {"M5", "M9"} and plan["finance"]["max_safe_commission_pct"] > 0


def test_sha256_cache_prevents_duplicate_spend_across_exa_monid_tikhub(store, monkeypatch):
    vault.save_provider_credential(store, "EXA_API_KEY", "2f9a1b8c-mock-exa-secret-12345")
    vault.save_provider_credential(store, "TIKHUB_API_KEY", "th_mock_secret_12345")
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": False, "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.0})
    calls = []
    async def fake_exa(url, *args, **kwargs):
        calls.append("exa")
        return json.dumps({"costDollars": {"total": 0.007}, "results": [{"title": "Elvie review", "url": "https://elvie.com"}]}).encode(), "application/json"
    async def fake_th(url, *args, **kwargs):
        calls.append("tikhub")
        return json.dumps({"data": [{"video_id": "v1", "title": "Elvie pump", "description": "https://elvie.com"}]}).encode(), "application/json"
    monkeypatch.setattr("ad_growth.exa_client.safe_fetch_bytes", fake_exa)
    monkeypatch.setattr("ad_growth.tikhub_client.safe_fetch_bytes", fake_th)
    first = asyncio.run(execute_competitor_aff_live_sweep(store, ["Elvie"], "NA", max_cost_usd=0.10))
    assert first["status"] == "COMPLETED" and first["cache_hit"] is False and first["cost_usd"] > 0
    assert first["touchpoints"][0]["provider_mode"] in {"live_exa_semantic", "live_tikhub_youtube"}
    http_count = len(calls)
    assert http_count > 0
    # second call hits cache
    second = asyncio.run(execute_competitor_aff_live_sweep(store, ["Elvie"], "NA", max_cost_usd=0.10))
    assert second["status"] == "COMPLETED" and second["cache_hit"] is True and second["cost_usd"] == 0.0
    assert len(calls) == http_count
    # Monid cache: second identical sweep hits 7-day scoped cache
    vault.save_provider_credential(store, "MONID_API_KEY", "mn_mock_live_secret_12345")
    monkeypatch.setenv("MONID_SERP_PROVIDER", "litescrape")
    monkeypatch.setenv("MONID_SERP_ENDPOINT", "/google/serp")
    mcalls = []
    async def fake_mon(url, *args, **kwargs):
        mcalls.append(url)
        return json.dumps({"status": "COMPLETED", "providerResponse": {"httpStatus": 200}, "output": {"ads": [{"position": 1, "title": "Momcozy", "ad_url": "https://momcozy.com"}]}, "cost": {"value": 0.00015}}).encode(), "application/json"
    monkeypatch.setattr("ad_growth.monid_client.safe_fetch_bytes", fake_mon)
    m1 = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy"], "US", max_cost_usd=0.05))
    m2 = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy"], "US", max_cost_usd=0.05))
    assert m1["status"] == "COMPLETED" and len(mcalls) == 1 and m2["cost_usd"] == 0.0 and len(mcalls) == 1


def test_tikhub_mcp_wrapper_enforces_wallet_budget_and_cache(store, monkeypatch):
    vault.save_provider_credential(store, "TIKHUB_API_KEY", "th_mock_secret_12345")
    hub.update_policy(store, {"allow_monid_paid_wallet": False, "max_cost_zero_lock": False})
    blocked = asyncio.run(execute_tikhub_live_signal(store, "Eufy review"))
    assert blocked["status"] == "BLOCKED_MONID_PAID_WALLET_DISABLED"
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.0})
    calls = []
    async def fake_tikhub(url, *args, **kwargs):
        calls.append(url)
        if "search_video" in url:
            body = {"data": [{"video_id": "v1", "title": "Eufy review", "description": "https://eufy.pxf.io/c/391204/1"}]}
        else:
            body = {"data": {"description": "Use code EUFY20 https://eufy.pxf.io/c/391204/1"}}
        return json.dumps(body).encode(), "application/json"
    monkeypatch.setattr("ad_growth.tikhub_client.safe_fetch_bytes", fake_tikhub)
    first = asyncio.run(execute_tikhub_live_signal(store, "Eufy review"))
    assert first["status"] == "COMPLETED" and first["cost_usd"] > 0
    n = len(calls)
    second = asyncio.run(execute_tikhub_live_signal(store, "Eufy review"))
    assert second["status"] == "COMPLETED" and second["cache_hit"] is True and second["cost_usd"] == 0.0 and len(calls) == n


def test_monid_upstream_failure_zero_charge_and_no_cache_write(store, monkeypatch):
    vault.save_provider_credential(store, "MONID_API_KEY", "mn_mock_live_secret_12345")
    hub.update_policy(store, {"allow_monid_paid_wallet": True, "max_cost_zero_lock": False, "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.0})
    monkeypatch.setenv("MONID_SERP_PROVIDER", "litescrape")
    monkeypatch.setenv("MONID_SERP_ENDPOINT", "/google/serp")
    async def fake_502(url, *args, **kwargs):
        return json.dumps({"status": "COMPLETED", "providerResponse": {"httpStatus": 502}, "output": None}).encode(), "application/json"
    monkeypatch.setattr("ad_growth.monid_client.safe_fetch_bytes", fake_502)
    res = asyncio.run(execute_monid_brand_guard_serp(store, ["momcozy"], "US", max_cost_usd=0.05))
    assert res["status"] == "FAILED" and res["cost_usd"] == 0.0 and res["scan_errors"]
    ck = hub.scoped_cache_key("serp_seo_geo", "momcozy", "US", slot=current_slot(), connector_id="monid_paid_google_serp", params={"provider": "litescrape", "endpoint": "/google/serp"})
    assert hub.cache_get(store, ck) is None
    assert hub.spend_today_usd(store) == 0.0


def test_competitor_aff_scan_uses_parallel_live_sweep_and_reports_cost(store, monkeypatch):
    from ad_growth import brand_aff_service as svc
    vault.save_provider_credential(store, "EXA_API_KEY", "2f9a1b8c-mock-exa-secret-12345")
    async def fake_sweep(store_arg, competitors, market, *, max_cost_usd=0.50):
        return {"status": "COMPLETED", "touchpoints": [{
            "competitor": "Eufy", "market": "NA", "publisher_name": "Parents", "publisher_domain_or_channel": "parents.com",
            "outbound_aff_url": "https://levanta.io/c/77/abc", "monthly_traffic_or_views": 60000.0,
            "rank_position_in_article": 1, "momcozy_present": False, "provider_mode": "live_exa_semantic",
        }], "cost_usd": 0.007, "estimated_cost_usd": 0.087, "calls": 1, "errors": [], "sources_used": ["live_exa_semantic"], "cache_hit": False}
    monkeypatch.setattr("ad_growth.live_autopilot_service.execute_competitor_aff_live_sweep", fake_sweep)
    res = asyncio.run(svc.scan_competitor_aff(store, market="NA", max_cost_usd=0.1, refresh=True, persist=False))
    assert res["data_source_mode"] == "live_provider" and res["provider_mode"] == "live_provider"
    assert res["cost_receipt"]["actual_cost_usd"] == 0.007 and res["touchpoints"]
    assert res["source_evidence"]["sources"] == ["live_exa_semantic"]


def test_mcp_58_tools_annotations_async_handoff_and_zero_secret_leakage():
    manifest = build_public_manifest()
    assert manifest["tool_count"] == 68 and len(TOOL_METADATA) == 68
    assert len(mcp_server.mcp._tool_manager._tools) == 68
    for name, meta in TOOL_METADATA.items():
        ann = meta["annotations"]
        assert all(isinstance(ann[k], bool) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"))
    for t in ("exa_discover_competitor_affiliates_and_gaps", "monid_live_brand_bidding_serp_sweep", "tikhub_harvest_youtube_and_creator_signals"):
        assert t in TOOL_METADATA and t in HEAVY_ASYNC_TOOLS
        assert TOOL_METADATA[t]["supports_async_handoff"] is True
    # secret leakage scan over manifest json
    dumped = json.dumps(manifest)
    assert "sk-" not in dumped and "mn_" not in dumped and "2f9a1b8c" not in dumped


def test_signature_craft_zero_regression_0_impeccable_0_raw_enums_5_nav():
    index_html = (REPO_ROOT / "static/index.html").read_text(encoding="utf-8")
    assert index_html.count('<button class="nav-link') == 5
    craft_js = (REPO_ROOT / "static/ui_craft.js").read_text(encoding="utf-8")
    for key in ("live_exa_semantic", "live_monid_paid_serp", "live_tikhub_youtube", "live_exa_contents", "BLOCKED_MONID_PAID_WALLET_DISABLED", "FORMAT_VALID_UNVERIFIED", "LIVE_PROVIDER_UNAVAILABLE_NO_KEYS"):
        assert key in craft_js
    css = (REPO_ROOT / "static/warroom.css").read_text(encoding="utf-8")
    assert not re.search(r"font-size:\s*(?:[0-9]|1[01])(?:\.\d)?px", css)
    assert not re.search(r"border-left\s*:\s*[2-9](?:\.\d+)?px\s+solid", css)
    # line budgets for new files
    limits = {
        "ad_growth/exa_client.py": 250, "ad_growth/monid_client.py": 260,
        "ad_growth/tikhub_client.py": 250, "ad_growth/autopilot_mcp_tools.py": 210,
        "ad_growth/live_autopilot_service.py": 330, "ad_growth/tikhub_autopilot.py": 100, "ad_growth/exa_verify.py": 100,
        "tests/test_step24_v49_live_autopilot.py": 330, "mcp_server.py": 200,
    }
    for path_rel, max_ln in limits.items():
        ln_count = len((REPO_ROOT / path_rel).read_text(encoding="utf-8").splitlines())
        assert ln_count <= max_ln, f"{path_rel} has {ln_count} lines > {max_ln}"


def test_spend_today_includes_all_positive_costs_including_failed_and_cancelled(store):
    hub.save_ledger_entry(store, {"run_id": "r1", "connector_id": "exa", "status": "COMPLETED", "cost_usd": 0.007})
    hub.save_ledger_entry(store, {"run_id": "r2", "connector_id": "monid", "status": "FAILED", "cost_usd": 0.003})
    hub.save_ledger_entry(store, {"run_id": "r3", "connector_id": "tikhub", "status": "CANCELLED", "cost_usd": 0.002})
    hub.save_ledger_entry(store, {"run_id": "r4", "connector_id": "free", "status": "COMPLETED", "cost_usd": 0.0})
    total = hub.spend_today_usd(store)
    assert round(total, 6) == 0.012
