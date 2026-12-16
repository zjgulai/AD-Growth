"""Step 22 / v4.8 provider normalization, cost governance, cache isolation, and budget-concurrency tests."""
import asyncio, hashlib, json, urllib.parse
from pathlib import Path
import pytest
from ad_growth import data_router as dr, data_hub_store as hub, provider_clients as pc
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def store(tmp_path):
    return AdGrowthStore(str(tmp_path / "v48.duckdb"))



def test_litescrape_and_dataforseo_paid_serp_rows_are_normalized_without_organic_contamination(monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")
    monkeypatch.setenv("DATAFORSEO_API_KEY", "login_valid:password_valid_123")
    seen_urls = []

    async def fake_fetch(url, headers=None, **kwargs):
        seen_urls.append(url)
        if "litescrape" in url:
            payload = {
                "ads": [{
                    "position": 1,
                    "title": "Momcozy Official Sale",
                    "link": "https://track.example.com/click?url=https%3A%2F%2Fmomcozy.com%2Fproducts%2Fm9",
                    "displayed_link": "www.momcozy.com",
                    "description": "Official wearable breast pump",
                }],
                "organic_results": [{"title": "organic must not leak", "link": "https://example.com"}],
            }
        else:
            payload = {"tasks": [{"cost": 0.0024, "result": [{"items": [
                {"type": "organic", "title": "organic must not leak", "url": "https://example.com"},
                {"type": "paid", "position": 2, "title": "Momcozy competitor ad", "url": "https://eufy.com/click", "description": "Compare pumps", "domain": "www.eufy.com"},
            ]}]}]}
        return json.dumps(payload).encode(), "application/json"

    lite = asyncio.run(pc.fetch_litescrape_google_paid_ads("momcozy wearable pump", "GB", fetcher=fake_fetch))
    assert lite["rows"] == [{
        "serp_item_type": "paid",
        "position": 1,
        "title": "Momcozy Official Sale",
        "description": "Official wearable breast pump",
        "display_url": "www.momcozy.com",
        "ad_url": "https://track.example.com/click?url=https%3A%2F%2Fmomcozy.com%2Fproducts%2Fm9",
        "advertiser_domain": "www.momcozy.com",
    }]
    lite_query = urllib.parse.parse_qs(urllib.parse.urlsplit(seen_urls[0]).query)
    assert lite_query["fast_mode"] == ["false"]
    assert lite_query["gl"] == ["uk"] and lite_query["hl"] == ["en"]

    dfs = asyncio.run(pc.fetch_dataforseo_serp("momcozy wearable pump", "US", fetcher=fake_fetch, serp_result_type="paid"))
    assert len(dfs["rows"]) == 1
    row = dfs["rows"][0]
    assert row["serp_item_type"] == "paid"
    assert row["title"] == "Momcozy competitor ad"
    assert "organic must not leak" not in json.dumps(dfs["rows"])



def test_force_refresh_paid_serp_bypasses_mixed_cache_and_uses_isolated_paid_cache_key(store, monkeypatch):
    base_key = hub.cache_key_for("serp_seo_geo", "momcozy wearable pump", "US")
    hub.cache_put(store, base_key, "stale mixed markdown", "litescrape_serp")

    cached = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "momcozy wearable pump", "US", max_cost_usd=0.0))
    assert cached["cache_hit"] is True

    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")
    calls = []

    async def fake_paid_ads(query, market):
        calls.append((query, market))
        return {
            "rows": [{"serp_item_type": "paid", "position": 1, "title": "paid", "description": "d", "display_url": "www.momcozy.com", "ad_url": "https://track.example.com/x", "advertiser_domain": "www.momcozy.com"}],
            "markdown": "paid markdown", "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "paid_coverage": True,
        }

    monkeypatch.setattr(dr, "fetch_litescrape_google_paid_ads", fake_paid_ads)
    fresh = asyncio.run(dr.execute_routed_collection(
        store, "serp_seo_geo", "momcozy wearable pump", "US", max_cost_usd=0.01,
        connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid",
    ))
    assert fresh["status"] == "COMPLETED"
    assert calls == [("momcozy wearable pump", "US")]
    assert fresh["cache_hit"] is False
    assert fresh["rows"][0]["serp_item_type"] == "paid"
    assert fresh["cache"]["cache_key"] == hashlib.sha256((base_key + ":paid").encode()).hexdigest()
    assert hub.cache_get(store, base_key)["markdown"] == "stale mixed markdown"


def test_explicit_dataforseo_serp_connector_is_not_filtered_out_by_auto_waterfall_rank():
    from ad_growth.data_router import _waterfall_candidates

    candidates = _waterfall_candidates("serp_seo_geo", "dataforseo_serp")
    assert [c["connector_id"] for c in candidates] == ["dataforseo_serp"]


def test_live_scans_do_not_mislabel_deterministic_replay_rows_as_live_provider(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard, scan_competitor_aff
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {
            "status": "COMPLETED", "provider_mode": "deterministic_replay", "charged_data_api_cost_usd": 0.0,
            "cost_receipt": {"calls": 0}, "waterfall_trace": [],
            "rows": [{"title": "synthetic offline evidence", "url": "https://example.com", "position": 1}],
        }

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    brand = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert brand["data_source_mode"] == "deterministic_replay"
    assert brand["incidents"] == []
    aff = asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=0.01, refresh=True, persist=False))
    assert aff["data_source_mode"] == "deterministic_replay"


def test_brand_scan_enforces_cumulative_max_cost_budget_across_keywords(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    caps = []

    async def fake_routed(store, scenario, target_query, market, max_cost_usd=0.0, **kwargs):
        caps.append(max_cost_usd)
        return {
            "status": "COMPLETED", "provider_mode": "litescrape_paid_direct", "charged_data_api_cost_usd": 0.0009,
            "cost_receipt": {"calls": 1}, "waterfall_trace": [],
            "rows": [{"serp_item_type": "paid", "position": 1, "title": "ad", "description": "d", "display_url": "www.momcozy.com", "ad_url": "https://momcozy.com/m9", "advertiser_domain": "momcozy.com"}],
        }

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy,momcozy m9", max_cost_usd=0.001, provider="litescrape", persist=False))
    assert result["status"] in {"OK", "PARTIAL_SUCCESS", "BLOCKED_MAX_COST_CAP"}
    assert caps == [0.001, 0.0001]


def test_zero_cost_refresh_competitor_scan_skips_paid_serp_and_returns_honest_replay(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_competitor_aff
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "deterministic_replay", "charged_data_api_cost_usd": 0.0, "cost_receipt": {"calls": 0}, "waterfall_trace": [], "rows": []}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=0.0, refresh=True, persist=False))
    assert result["status"] == "OK"
    assert result["data_source_mode"] == "deterministic_replay"
    assert result["cost_receipt"]["actual_cost_usd"] == 0.0


def test_empty_but_successful_paid_serp_response_is_live_zero_coverage_not_replay(store, monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_paid_ads(query, market):
        return {"rows": [], "markdown": "", "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "paid_coverage": True, "empty_success": True}

    monkeypatch.setattr(dr, "fetch_litescrape_google_paid_ads", fake_paid_ads)
    outcome = asyncio.run(dr.execute_routed_collection(
        store, "serp_seo_geo", "momcozy no ads keyword", "US", max_cost_usd=0.01,
        connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid",
    ))
    assert outcome["status"] == "COMPLETED"
    assert outcome["provider_mode"] == "litescrape_paid_direct"
    assert outcome["rows_count"] == 0
    assert outcome["empty_success"] is True
    assert outcome["provider_paid_coverage"] is True


def test_empty_paid_serp_response_with_nonzero_upstream_cost_is_ledgered_not_replayed(store, monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_paid_ads(query, market):
        return {"rows": [], "markdown": "", "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "paid_coverage": False, "empty_success": False}

    monkeypatch.setattr(dr, "fetch_litescrape_google_paid_ads", fake_paid_ads)
    outcome = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "momcozy empty uncertain serp", "US", max_cost_usd=0.01, connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid"))
    assert outcome["status"] == "COMPLETED"
    assert outcome["provider_mode"] == "litescrape_paid_direct"
    assert outcome["rows_count"] == 0
    assert outcome["charged_data_api_cost_usd"] == 0.00015
    assert outcome["cost_receipt"]["data_api_cost_usd"] == 0.00015


def test_brand_scan_marks_empty_live_paid_serp_as_live_provider_with_complete_coverage(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "litescrape_paid_direct", "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": [], "empty_success": True, "provider_paid_coverage": True}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert result["status"] == "OK"
    assert result["data_source_mode"] == "live_provider"
    assert result["incidents"] == []
    assert result["paid_coverage"]["is_complete_paid_serp_coverage"] is True


def test_auto_brand_provider_selects_paid_capable_dataforseo_conservatively_when_litescrape_missing(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    def fake_secret(store_arg, key):
        return "login:password" if key == "DATAFORSEO_API_KEY" else ""

    captured = {}

    async def fake_routed(store, scenario, target_query, market, max_cost_usd=0.0, connector_id="", **kwargs):
        captured["connector_id"] = connector_id
        return {"status": "COMPLETED", "provider_mode": "dataforseo_paid_direct", "charged_data_api_cost_usd": 0.0024, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": [], "empty_success": True, "provider_paid_coverage": True}

    monkeypatch.setattr(svc, "resolve_secret", fake_secret)
    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.003, provider="auto", persist=False))
    assert result["cost_receipt"]["estimated_cost_usd"] == 0.0024
    assert captured["connector_id"] == "dataforseo_serp"
    assert result["data_source_mode"] == "live_provider"


def test_competitor_serp_scan_uses_dataforseo_conservatively_when_it_is_only_serp_key(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_competitor_aff
    import ad_growth.brand_aff_service as svc

    def fake_secret(store_arg, key):
        return "login:password" if key == "DATAFORSEO_API_KEY" else ""

    captured = []

    async def fake_routed(store, scenario, target_query, market, max_cost_usd=0.0, connector_id="", **kwargs):
        if scenario == "serp_seo_geo":
            captured.append(connector_id)
        return {"status": "COMPLETED", "provider_mode": "dataforseo_direct", "charged_data_api_cost_usd": 0.0024, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": []}

    monkeypatch.setattr(svc, "resolve_secret", fake_secret)
    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=0.1, refresh=True, include_monid_zero_cost=False, include_serp=True, persist=False))
    assert result["cost_receipt"]["estimated_cost_usd"] == 0.0864
    assert captured and set(captured) == {"dataforseo_serp"}


def test_dataforseo_empty_paid_items_still_counts_as_paid_coverage_when_items_schema_returned(monkeypatch):
    monkeypatch.setenv("DATAFORSEO_API_KEY", "login_valid:password_valid_123")

    async def fake_fetch(url, headers=None, **kwargs):
        payload = {"tasks": [{"cost": 0.0024, "result": [{"items": [{"type": "organic", "title": "organic", "url": "https://example.com"}]}]}]}
        return json.dumps(payload).encode(), "application/json"

    result = asyncio.run(pc.fetch_dataforseo_serp("momcozy", "US", fetcher=fake_fetch, serp_result_type="paid"))
    assert result["rows"] == []
    assert result["paid_coverage"] is True
    assert result["empty_success"] is True


def test_data_router_rejects_non_finite_or_negative_max_cost_before_budget_logic(store):
    import pytest
    from ad_growth.data_router import execute_routed_collection

    for bad in (-0.01, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="max_cost_usd"):
            asyncio.run(execute_routed_collection(store, "serp_seo_geo", "momcozy", "US", max_cost_usd=bad))


def test_live_scan_with_zero_paid_rows_but_successful_coverage_is_not_failed(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "litescrape_paid_direct", "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": [{"position": 1, "title": "organic-looking row", "description": "not paid evidence", "url": "https://eufy.com", "display_url": "eufy.com"}], "provider_paid_coverage": True}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert result["status"] == "PARTIAL_SUCCESS"
    assert result["data_source_mode"] == "live_provider"
    assert result["incidents"] == []
    assert result["scan_errors"][0]["status"] == "NON_PAID_ROWS_EXCLUDED"


def test_competitor_scan_without_serp_keys_does_not_block_on_estimated_cost(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_competitor_aff
    import ad_growth.brand_aff_service as svc

    monkeypatch.setattr(svc, "resolve_secret", lambda store_arg, key: "")

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "deterministic_replay", "charged_data_api_cost_usd": 0.0, "cost_receipt": {"calls": 0}, "waterfall_trace": [], "rows": []}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=0.0001, refresh=True, include_monid_zero_cost=False, include_serp=True, persist=False))
    assert result["status"] != "BLOCKED_MAX_COST_CAP"
    assert result["cost_receipt"]["estimated_cost_usd"] == 0.0
    assert result["data_source_mode"] == "deterministic_replay"


def test_dataforseo_real_paid_schema_preserves_rank_group_when_position_is_left(monkeypatch):
    monkeypatch.setenv("DATAFORSEO_API_KEY", "login_valid:password_valid_123")

    async def fake_fetch(url, headers=None, **kwargs):
        payload = {"tasks": [{"cost": 0.0024, "result": [{"items": [{"type": "paid", "rank_group": 1, "rank_absolute": 1, "position": "left", "title": "Ad", "domain": "www.eufy.com", "breadcrumb": "https://www.eufy.com", "url": "https://eufy.com/landing", "description": "Compare"}]}]}]}
        return json.dumps(payload).encode(), "application/json"

    result = asyncio.run(pc.fetch_dataforseo_serp("momcozy m9", "US", fetcher=fake_fetch, serp_result_type="paid"))
    assert result["rows"][0]["position"] == 1
    assert result["rows"][0]["display_url"] == "www.eufy.com"


def test_dataforseo_missing_task_cost_still_reports_conservative_serp_charge(monkeypatch):
    monkeypatch.setenv("DATAFORSEO_API_KEY", "login_valid:password_valid_123")

    async def fake_fetch(url, headers=None, **kwargs):
        payload = {"tasks": [{"result": [{"items": []}]}]}
        return json.dumps(payload).encode(), "application/json"

    result = asyncio.run(pc.fetch_dataforseo_serp("momcozy", "US", fetcher=fake_fetch, serp_result_type="paid"))
    assert result["empty_success"] is True
    assert result["cost_usd"] == 0.0024


def test_live_scan_without_provider_paid_coverage_confirmation_is_failed_not_partial_success(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_brand_guard
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "unexpected_generic_serp", "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": [{"position": 1, "title": "organic row", "description": "not paid evidence", "url": "https://eufy.com", "display_url": "eufy.com"}]}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    monkeypatch.setattr(svc, "_provider_key_available", lambda provider: True)
    result = asyncio.run(scan_brand_guard(store, market="US", keywords="momcozy", max_cost_usd=0.01, provider="litescrape", persist=False))
    assert result["status"] == "FAILED"
    assert result["paid_coverage"]["successful_provider_queries"] == 0
    assert result["paid_coverage"]["is_complete_paid_serp_coverage"] is False


def test_paid_litescrape_serp_never_falls_back_to_generic_monid_serp_rows(store, monkeypatch):
    monkeypatch.setenv("MONID_API_KEY", "<test-only-monid-key>")
    monkeypatch.delenv("LITESCRAPE_API_KEY", raising=False)
    called = {"monid": False}

    async def fake_monid(*args, **kwargs):
        called["monid"] = True
        return {"output": {"results": [{"title": "generic organic row", "url": "https://example.com"}]}, "cost_usd": 0.00015}

    monkeypatch.setattr(dr, "monid_run_and_wait", fake_monid)
    outcome = asyncio.run(dr.execute_routed_collection(
        store, "serp_seo_geo", "momcozy", "US", max_cost_usd=0.01,
        connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid",
    ))
    assert called["monid"] is False
    assert outcome["provider_mode"] == "deterministic_replay"


def test_paid_serp_position_normalization_rejects_non_finite_and_negative_values():
    from ad_growth.paid_serp_normalize import normalize_paid_serp_item
    row = normalize_paid_serp_item({"position": float("inf"), "rank_group": -2, "title": "x", "url": "https://example.com"})
    assert row["position"] == 0
    row = normalize_paid_serp_item({"position": "3.0", "title": "x", "url": "https://example.com"})
    assert row["position"] == 3


def test_litescrape_real_tracking_link_shape_is_preserved_as_paid_ad_url(monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_fetch(url, headers=None, **kwargs):
        payload = {"ads": [{"position": 1, "title": "Momcozy Official", "tracking_link": "https://www.google.com/aclick?url=https%3A%2F%2Fmomcozy.com%2Fm9", "displayed_link": "www.momcozy.com", "description": "Official pump"}]}
        return json.dumps(payload).encode(), "application/json"

    result = asyncio.run(pc.fetch_litescrape_google_paid_ads("momcozy", "US", fetcher=fake_fetch))
    assert result["rows"][0]["ad_url"].startswith("https://www.google.com/aclick")
    assert result["rows"][0]["advertiser_domain"] == "www.momcozy.com"
    assert result["paid_coverage"] is True


def test_competitor_scan_cache_hit_without_rows_is_not_mislabeled_live_provider(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_competitor_aff
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "COMPLETED", "provider_mode": "cache", "cache_hit": True, "charged_data_api_cost_usd": 0.0, "cost_receipt": {"calls": 0}, "waterfall_trace": [], "rows": []}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=0.0, refresh=True, persist=False))
    assert result["data_source_mode"] == "deterministic_replay"
    assert any(row.get("status") == "CACHE_HIT_ROWS_UNAVAILABLE" for row in result["scan_errors"])


def test_brand_paid_coverage_ratio_tracks_successful_queries_not_row_self_ratio(store, monkeypatch):
    import ad_growth.brand_aff_service as svc

    async def fake_execute(store_obj, domain, query, market, **kwargs):
        if query == "momcozy":
            return {"status": "COMPLETED", "provider_mode": "litescrape", "rows": [{"serp_item_type": "paid", "position": 1, "title": "Momcozy", "description": "official", "display_url": "momcozy.com", "ad_url": "https://momcozy.com", "advertiser_domain": "momcozy.com"}], "waterfall_trace": [], "charged_data_api_cost_usd": 0.00015, "cost_receipt": {"calls": 1}, "provider_paid_coverage": True, "cache_hit": False}
        return {"status": "BLOCKED_CONNECTOR_QUOTA", "blocker": "simulated failure", "waterfall_trace": [], "charged_data_api_cost_usd": 0.0, "cost_receipt": {"calls": 0}, "cache_hit": False}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_execute)
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")
    result = asyncio.run(svc.scan_brand_guard(store, market="US", keywords="momcozy,momcozy m9", max_cost_usd=1.0, provider="litescrape", persist=False))
    assert result["paid_coverage"]["successful_provider_queries"] == 1
    assert result["paid_coverage"]["requested_serp_items"] == 2
    assert result["paid_coverage"]["coverage_ratio"] == 0.5
    assert result["paid_coverage"]["is_complete_paid_serp_coverage"] is False


def test_competitor_scan_preserves_cost_receipt_when_zero_cost_route_returns_blocked_nonzero_charge(store, monkeypatch):
    import ad_growth.brand_aff_service as svc

    async def fake_routed(*args, **kwargs):
        return {"status": "BLOCKED_MAX_COST_ZERO_LOCK", "provider_mode": "monid_gateway", "charged_data_api_cost_usd": 0.01, "cost_receipt": {"calls": 1}, "waterfall_trace": [], "rows": [], "blocker": "test nonzero cost"}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(svc.scan_competitor_aff(store, market="NA", max_cost_usd=0.0, refresh=True, include_serp=False, persist=False))
    assert result["cost_receipt"]["actual_cost_usd"] == 0.12
    assert result["cost_receipt"]["calls"] == 12
    assert any(row.get("status") == "BLOCKED_MAX_COST_ZERO_LOCK" for row in result["scan_errors"])


def test_data_router_rejects_invalid_upstream_cost_receipts_without_ledger_credit(store, monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_connector(*args, **kwargs):
        return {"rows": [{"title": "paid", "url": "https://momcozy.com"}], "markdown": "paid", "calls": 1, "cost_usd": fake_connector.cost, "mode": "litescrape_paid_direct", "paid_coverage": True}

    monkeypatch.setattr(dr, "_execute_connector", fake_connector)
    for bad_cost in (-0.01, float("nan"), float("inf"), True):
        fake_connector.cost = bad_cost
        outcome = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", f"invalid cost {bad_cost}", "US", max_cost_usd=0.01, connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid"))
        assert outcome["status"] == "BLOCKED_UPSTREAM_CONTRACT_INVALID"
        assert outcome["charged_data_api_cost_usd"] == 0.0
        assert outcome["cost_receipt"]["ledgered"] is False
    assert hub.cost_summary(store)["total_cost_usd"] == 0.0


def test_data_router_rejects_non_list_upstream_rows_instead_of_caching_type_confusion(store, monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_connector(*args, **kwargs):
        return {"rows": {"title": "type-confused"}, "markdown": "paid", "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "paid_coverage": True}

    monkeypatch.setattr(dr, "_execute_connector", fake_connector)
    outcome = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "type confused rows", "US", max_cost_usd=0.01, connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid"))
    assert outcome["status"] == "BLOCKED_UPSTREAM_CONTRACT_INVALID"
    async def fake_scalar_rows(*args, **kwargs):
        return {"rows": ["type-confused"], "markdown": "paid", "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "paid_coverage": True}
    monkeypatch.setattr(dr, "_execute_connector", fake_scalar_rows)
    scalar = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "scalar confused rows", "US", max_cost_usd=0.01, connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid"))
    assert scalar["status"] == "BLOCKED_UPSTREAM_CONTRACT_INVALID"
    assert outcome["rows_count"] == 0
    assert "rows_not_list" in outcome["blocker"]
    assert outcome["charged_data_api_cost_usd"] == 0.00015
    assert outcome["cost_receipt"]["ledgered"] is True
    assert hub.cost_summary(store)["total_cost_usd"] == 0.0003


def test_litescrape_paid_coverage_rejects_malformed_ads_key(monkeypatch):
    import ad_growth.provider_clients as pc

    monkeypatch.setenv("LITESCRAPE_API_KEY", "ls_test_key")

    async def fake_fetch(*args, **kwargs):
        return json.dumps({"ads": "malformed-not-a-list"}).encode(), "application/json"

    result = asyncio.run(pc.fetch_litescrape_google_paid_ads("momcozy", "US", fetcher=fake_fetch))
    assert result["rows"] == []
    assert result["paid_coverage"] is False
    assert result["empty_success"] is False


def test_data_router_rejects_missing_upstream_rows_key_as_contract_invalid(store, monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_connector(*args, **kwargs):
        return {"markdown": "paid", "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "paid_coverage": True}

    monkeypatch.setattr(dr, "_execute_connector", fake_connector)
    outcome = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "missing rows key", "US", max_cost_usd=0.01, connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid"))
    assert outcome["status"] == "BLOCKED_UPSTREAM_CONTRACT_INVALID"
    assert "rows_not_list" in outcome["blocker"]
    assert outcome["rows_count"] == 0


def test_data_router_rejects_missing_or_null_upstream_cost_receipt(store, monkeypatch):
    monkeypatch.setenv("LITESCRAPE_API_KEY", "<test-only-litescrape-key>")

    async def fake_connector(*args, **kwargs):
        outcome = {"rows": [{"title": "paid", "url": "https://momcozy.com"}], "markdown": "paid", "calls": 1, "mode": "litescrape_paid_direct", "paid_coverage": True}
        if hasattr(fake_connector, "cost"):
            outcome["cost_usd"] = fake_connector.cost
        return outcome

    monkeypatch.setattr(dr, "_execute_connector", fake_connector)
    for index, bad_cost in enumerate(("missing", None, "")):
        if bad_cost != "missing":
            fake_connector.cost = bad_cost
        elif hasattr(fake_connector, "cost"):
            delattr(fake_connector, "cost")
        outcome = asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", f"missing cost {index}", "US", max_cost_usd=0.01, connector_id="litescrape_serp", force_refresh=True, serp_result_type="paid"))
        assert outcome["status"] == "BLOCKED_UPSTREAM_CONTRACT_INVALID"
        assert outcome["charged_data_api_cost_usd"] == 0.0
        assert outcome["cost_receipt"]["ledgered"] is False


def test_execute_routed_collection_rejects_bool_max_cost_and_nonpositive_planned_calls(store):
    for bad_max_cost in (True, False):
        with pytest.raises(ValueError, match="max_cost_usd"):
            asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "momcozy", "US", max_cost_usd=bad_max_cost))
    for bad_calls in (0, -1, True, "not-an-int"):
        with pytest.raises(ValueError, match="planned_calls"):
            asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "momcozy", "US", planned_calls=bad_calls))


def test_execute_routed_collection_rejects_unknown_explicit_connector_instead_of_replay_masquerade(store):
    with pytest.raises(ValueError, match="unknown connector_id"):
        asyncio.run(dr.execute_routed_collection(store, "serp_seo_geo", "momcozy", "US", connector_id="does_not_exist"))


def test_data_hub_daily_budget_cap_is_enforced_across_concurrent_paid_executions(store, monkeypatch):
    import asyncio as aio
    from ad_growth import data_hub_store as hub

    monkeypatch.setenv("SCRAPECREATORS_API_KEY", "<test-only-scrapecreators-key>")
    hub.update_policy(store, {"max_cost_zero_lock": False, "per_run_cap_usd": 1.0, "daily_workspace_cap_usd": 0.02, "cache_ttl_days": 7})

    async def fake_connector(conn, target_query, market, planned_calls, serp_result_type="mixed"):
        await aio.sleep(0.05)
        return {"rows": [{"title": target_query}], "markdown": "paid evidence", "calls": planned_calls, "cost_usd": 0.0188, "latency_ms": 1, "mode": "direct_key"}

    monkeypatch.setattr(dr, "_execute_connector", fake_connector)

    async def run_two():
        return await aio.gather(
            dr.execute_routed_collection(store, "competitor_ads", "eufy-a", "NA", max_cost_usd=0.5, connector_id="scrapecreators_fb_ads", planned_calls=10, force_refresh=True),
            dr.execute_routed_collection(store, "competitor_ads", "eufy-b", "NA", max_cost_usd=0.5, connector_id="scrapecreators_fb_ads", planned_calls=10, force_refresh=True),
        )

    results = asyncio.run(run_two())
    assert sorted(r["status"] for r in results) == ["BLOCKED_BUDGET_CAP", "COMPLETED"]
    assert hub.spend_today_usd(store) <= 0.02
