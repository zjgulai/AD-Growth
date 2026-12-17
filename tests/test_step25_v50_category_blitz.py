import asyncio
import inspect
import json
from collections import Counter
from copy import deepcopy
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

import app as app_module
from ad_growth import category_blitz as service, category_corpus as corpus
from ad_growth.category_blitz_mcp import register_category_blitz_mcp_tools
from ad_growth.category_queries import is_authorized_brand_landing_domain
from ad_growth.category_registry import COMPETITOR_REGISTRY
from ad_growth.runtime_config import DEFAULT_SKU_PROFILES
from ad_growth.workspace_slots import reset_current_slot, set_current_slot

BASE = "/api/v5/category-blitz"
EXPECTED_DOMAINS_BY_ZONE = {
    "breast_pump": {"eufy.com", "elvie.com", "medela.com", "onewillow.com",
                   "spectrababyusa.com", "babybuddhaproducts.com", "lansinoh.com", "mommed.com",
                   "motifmedical.com", "zomee.com", "pumpables.co", "legendairymilk.com",
                   "perifit.co", "lolalykke.com", "fraupow.com", "ardomedical.com"},
    "nursing_bra": {"kindredbravely.com", "itsbodily.com", "cakematernity.com", "knix.com",
                   "shoplarken.com", "davinandadley.com", "simplewishes.com", "seraphine.com"},
    "nursing_appliance": {"babybrezza.com", "papablic.com", "grownsy.com", "cereschill.com",
                         "philips.com", "tommeetippee.com", "drbrownsbaby.com", "babymoov.com"},
}


def payloads(response) -> list[dict]:
    assert response.status_code == 200, response.text
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def items(frames: list[dict]) -> list[dict]:
    return [item for frame in frames if frame["type"] == "batch" for item in frame["batch_items"]]


@pytest.fixture
def client():
    from ad_growth.security import rate_limiter
    rate_limiter.reset()
    with TestClient(app_module.app) as test_client:
        yield test_client
    rate_limiter.reset()


@pytest.fixture
def inventory(monkeypatch):
    skus = deepcopy(DEFAULT_SKU_PROFILES)
    monkeypatch.setattr(service.runtime_config, "get_skus", lambda: deepcopy(skus))
    return skus


def test_registry_is_single_source(client):
    response = client.get(BASE + "/registry")
    assert response.status_code == 200
    registry = response.json()
    assert registry["data_source_mode"] == "synthetic_corpus"
    assert registry["supported_modes"] == ["turbo_corpus", "live_tri_key"]
    assert registry["locales"] == ["US", "UK", "DE", "FR"]
    brands = registry["brands"]
    assert len(brands) == len(COMPETITOR_REGISTRY) == len(corpus.BRANDS) == 32
    assert [b["id"] for b in brands] == [f"{i:02d}" for i in range(1, 33)]
    assert Counter(b["zone"] for b in brands) == {
        "breast_pump": 16, "nursing_bra": 8, "nursing_appliance": 8,
    }
    assert {zone: {b["domain"] for b in brands if b["zone"] == zone}
            for zone in EXPECTED_DOMAINS_BY_ZONE} == EXPECTED_DOMAINS_BY_ZONE
    assert len({b["domain"] for b in brands}) == 32
    assert not any(term in b["name"].lower() for b in brands for term in ("momcozy", "bravado"))
    assert registry["momcozy_anchor"]["id"] == "00"
    for brand in brands:
        source = COMPETITOR_REGISTRY[brand["brand_id"]]
        assert brand["stock_anchor_sku"] == source["stock_anchor_sku"]
        assert brand["negative_terms"] == list(source["negative_terms"])
        assert brand["display_product_line"]
        assert brand["anchor"] in corpus.build_search_query(brand)
    assert "trainer" in corpus.get_brand("elvie")["negative_terms"]
    assert "shaver" in corpus.get_brand("philips")["negative_terms"]


@pytest.mark.parametrize("brand,url,locale,expected", [
    ("eufy", "https://eufy.com/uk/pump", "UK", True),
    ("eufy", "https://eufy.com/eu-de/pump", "DE", True),
    ("eufy", "https://eufy.com/ukulele", "UK", False),
    ("eufy", "https://eufy.com/uk/pump", "US", False),
    ("eufy", "https://eufy.com/eu-de/pump", "UK", False),
    ("medela", "https://www.medela.de/pump", "DE", True),
    ("medela", "https://medela.co.uk/pump", "DE", False),
    ("elvie", "https://elvie.de/pump", "DE", False),
    ("seraphine", "https://seraphine.com/de-de/bra", "DE", True),
    ("seraphine", "https://seraphine.com/de-deevil/bra", "DE", False),
    ("seraphine", "https://seraphine.com/en-gb/bra", "DE", False),
    ("medela", "https://medela.de.evil.example/pump", "DE", False),
    ("medela", "https://evilmedela.de/pump", "DE", False),
    ("medela", "https://medela.de@evil.example/pump", "DE", False),
    ("medela", "https://evil@medela.de/pump", "DE", False),
    ("medela", "ftp://medela.de/pump", "DE", False),
    ("medela", "javascript:medela.de", "DE", False),
    ("medela", "https://medela.de:9999/pump", "DE", False),
    ("medela", "https://medela.de\\@evil.example/pump", "DE", False),
    ("seraphine", "https://seraphine.com/de-de/../en-gb/bra", "DE", False),
    ("seraphine", "https://seraphine.com/de-de/%2e%2e/en-gb", "DE", False),
    ("elvie", "https://elvie.com/pump", "DE", True),
    ("willow", "https://onewillow.com/pump", "DE", False),
    ("tommee", "https://uk.tommeetippee.com/de-de/warmer", "DE", False),
    ("eufy", "https://eufy.com/uk/%01pump", "UK", False),
    ("unknown", "https://elvie.com/pump", "US", False),
    *[(checked_brand, f"https://{domain}/product", checked_locale, expected)
      for brand, sites in [
          ("perifit", [("eu.perifit.co", "DE"), ("uk.perifit.co", "UK")]),
          ("ardo", [("ardomedical.de", "DE"), ("ardomedical.co.uk", "UK")]),
          ("brezza", [("babybrezza.eu", "DE"), ("babybrezza.co.uk", "UK"), ("babybrezza.de", "DE"), ("babybrezza.fr", "FR")]),
          ("babymoov", [("babymoov.fr", "FR"), ("babymoov.de", "DE"), ("babymoov.co.uk", "UK")]),
          ("cake", [("eu.cakematernity.com", "DE"), ("uk.cakematernity.com", "UK")]),
      ] for domain, locale in sites
      for checked_brand, checked_locale, expected in [(brand, locale, True), (brand, "US", False), ("medela", locale, False)]],
])
def test_locale_authorization_boundaries(brand, url, locale, expected):
    assert is_authorized_brand_landing_domain(url, brand, locale) is expected


def test_derived_compatibility_helpers():
    assert corpus.validate_regional_lp_url("Medela", "https://medela.fr/pump", "EU")
    assert not corpus.validate_regional_lp_url("Elvie", "https://elvie.de/pump", "EU")
    assert len(corpus.exa_include_domains()) == 32
    assert set(corpus.exa_exclude_domains()) == set(corpus.exa_include_domains()) | {"momcozy.com"}
    assert len(corpus.live_search_terms("NA")) == 30
    with pytest.raises(ValueError):
        corpus.validate_regional_lp_url("elvie", "https://elvie.com", "APAC")


@pytest.mark.parametrize("market,locale,expected", [
    ("EU", "DE", {"DE-001": True, "US-001": False}),
    ("NA", "US", {"DE-001": False, "US-001": True}),
])
def test_engine_marks_region_validity_per_ad(market: str, locale: str, expected: dict[str, bool]) -> None:
    ads = [
        {"ad_id": "DE-001", "brand": "Medela", "lp_url": "https://medela.de/pump", "days_active": 10, "locale": locale},
        {"ad_id": "US-001", "brand": "Medela", "lp_url": "https://medela.com/pump", "days_active": 10, "locale": locale},
    ]
    async def classify() -> list[dict]:
        return [row async for row in service.CategoryBlitzEngine().classify_batch(ads, market=market)]
    assert {row["ad_id"]: row["region_valid"] for row in asyncio.run(classify())} == expected


def test_640_items_32_brands_truthful_six_tags(client):
    frames = payloads(client.get(BASE + "/stream"))
    assert frames[0]["type"] == "init" and frames[0]["total_ads"] == 640
    rows = items(frames)
    assert len(rows) == len({row["ad_id"] for row in rows}) == 640
    assert len({row["brand"] for row in rows}) == 32
    assert all(1 <= len(frame["batch_items"]) <= 32 for frame in frames if frame["type"] == "batch")
    for row in rows:
        assert urlsplit(row["lp_url"]).hostname == corpus.get_brand(row["brand"])["primary_domain"]
        assert row["awareness_stage"] in service.AWARENESS_STAGES
        assert row["is_evergreen"] == (row["days_active"] >= 45)
        assert row["data_source_mode"] == "synthetic_corpus"
        for tag in ("hook_type", "creative_format", "offer_type", "cta_type"):
            assert "示例" in row[tag]
        mismatch = row["lp_mismatch"]
        assert "示例" in mismatch["ad_promise_summary"]
        assert "示例" in mismatch["lp_delivered_summary"]
        assert mismatch["est_cvr_leak_pct"] is None
        assert row["cost_usd"] == 0
    assert sum(row["region_valid"] for row in rows) == 600
    complete = frames[-1]
    assert complete["type"] == "complete"
    assert complete["processed_ads"] == complete["total_ads"] == 640
    assert complete["covered_brands"] == 32 and complete["elapsed_sec"] > 0
    assert complete["ads_per_sec"] > 0
    assert complete["cost_receipt"] == dict(data_api_cost_usd=0, llm_cost_usd=0, total_cost_usd=0)
    assert "实测" not in json.dumps(frames, ensure_ascii=False)
    assert "在投" not in json.dumps(frames, ensure_ascii=False)


@pytest.mark.parametrize("zone,total", [("breast_pump", 16), ("nursing_bra", 8), ("nursing_appliance", 8)])
def test_category_locale_examples(client, zone, total):
    frames = payloads(client.get(BASE + "/stream", params={"zone": zone, "locale": "DE", "ads_per_brand": 1}))
    rows = items(frames)
    assert len(rows) == total
    assert all(row["zone"] == zone and row["market"] == "EU" and row["locale"] == "DE" for row in rows)
    text = json.dumps(rows, ensure_ascii=False).lower()
    assert "医保" not in text and "insurance" not in text
    if zone != "breast_pump":
        assert "吸力" not in text and "suction" not in text
    bounded = payloads(client.get(BASE + "/stream?max_ads=3&ads_per_brand=100"))
    assert len(items(bounded)) == bounded[0]["total_ads"] == 3


@pytest.mark.parametrize("query", ["brand_count=0", "brand_count=33", "ads_per_brand=0", "max_ads=641",
    "max_ads=-1", "zone=unknown", "locale=CA", "market=APAC", "locale=DE&market=NA", "mode=live_tri_key"])
def test_invalid_query_rejected_before_stream(client, query):
    response = client.get(BASE + "/stream?" + query)
    assert response.status_code == 422
    assert "text/event-stream" not in response.headers["content-type"]
    if "live_tri_key" in query:
        assert "live_tri_key" in response.text


def test_cancellation_and_error_do_not_complete(monkeypatch):
    async def check():
        options = service.BlitzRequest(brand_count=1, ads_per_brand=2)
        stream = service.stream_blitz(options)
        assert (await anext(stream))["type"] == "init"
        await stream.aclose()
        with pytest.raises(StopAsyncIteration):
            await anext(stream)
        async def failed(*args, **kwargs):
            yield {"ad_id": "partial", "brand": "Elvie"}
            raise RuntimeError("private diagnostic must not escape")
        monkeypatch.setattr(service.CategoryBlitzEngine, "classify_batch", failed)
        frames = [frame async for frame in service.stream_blitz(options)]
        assert frames[-1]["type"] == "error"
        assert frames[-1]["processed_ads"] == 1
        assert "private diagnostic" not in json.dumps(frames)
        assert not any(frame["type"] == "complete" for frame in frames)
        async def cancelled(*args, **kwargs):
            raise asyncio.CancelledError
            yield
        monkeypatch.setattr(service.CategoryBlitzEngine, "classify_batch", cancelled)
        with pytest.raises(asyncio.CancelledError):
            _ = [frame async for frame in service.stream_blitz(options)]
    asyncio.run(check())


def test_latest_isolated_by_workspace_locale_zone(client):
    params = {"brand_count": 1, "ads_per_brand": 1, "zone": "nursing_bra", "locale": "FR"}
    response = client.get(BASE + "/stream", params=params, headers={"x-adg-workspace": "sandbox"})
    assert len(items(payloads(response))) == 1
    latest = client.get(BASE + "/latest", params=params, headers={"x-adg-workspace": "sandbox"}).json()
    assert latest["result"]["workspace_slot"] == "sandbox"
    assert latest["result"]["locale"] == "FR"
    assert client.get(BASE + "/latest", params=params, headers={"x-adg-workspace": "eu_main"}).json()["result"] is None


def test_stock_reroute_and_all_blocked(client, inventory):
    inventory["AIR_1"]["inventory_rate_pct"] = 80
    body = {"brand": "Elvie", "market": "EU", "awareness_stage": "PROBLEM_AWARE"}
    response = client.post(BASE + "/steal-counter", json=body)
    assert response.status_code == 200
    result = response.json()
    assert result["requested_sku"] == "AIR_1" and result["selected_sku"] == "M9"
    assert result["rerouted"] and result["inventory_verified"]
    assert "M9" in result["display_product_line"]
    assert result["inventory_rate_pct"] >= 90 and len(result["cuts"]) == 3
    assert result["human_review_required"] and not result["auto_write_allowed"]
    assert result["compliance_verdict"]["cut_audits"]
    assert all("compliance_audit" in cut for cut in result["cuts"])
    for sku in inventory.values():
        sku["inventory_rate_pct"] = 0
    blocked = client.post(BASE + "/steal-counter", json=body).json()
    assert blocked["status"] == "blocked" and blocked["cuts"] == []
    assert blocked["selected_sku"] is None and not blocked["inventory_verified"]


def test_appliance_and_unknown_sku_fail_closed(client, inventory, monkeypatch):
    response = client.post(BASE + "/steal-counter", json={"brand": "Baby Brezza", "market": "NA"}).json()
    assert response["status"] == "blocked" and response["cuts"] == []
    assert not response["inventory_verified"] and response["inventory_rate_pct"] is None
    assert response["selected_sku"] is None and response["display_product_line"] != "M9"
    monkeypatch.setitem(COMPETITOR_REGISTRY["elvie"], "stock_anchor_sku", "UNKNOWN")
    result = service.generate_counter_play(service.CounterRequest(brand="elvie", market="NA"))
    assert result["status"] == "blocked" and not result["cuts"]
    bra = client.post(BASE + "/steal-counter", json={"brand": "Knix", "market": "EU"}).json()
    text = json.dumps([{key: value for key, value in cut.items() if key != "compliance_audit"} for cut in bra["cuts"]]).lower()
    assert "suction" not in text and "pumping" not in text and "fda" not in text
    assert bra["selected_sku"] == "JELLY_BRA"


@pytest.mark.parametrize("body", [{"brand": "x" * 121, "market": "NA"}, {"brand": "unknown", "market": "NA"},
    {"brand": "Elvie", "market": "APAC"}, {"brand": "Elvie", "market": "NA", "awareness_stage": "anything"}])
def test_counter_input_boundaries(client, body):
    assert client.post(BASE + "/steal-counter", json=body).status_code == 422


def test_mcp_real_async_results(inventory):
    class MCP:
        def tool(self):
            return lambda fn: fn
    tools = register_category_blitz_mcp_tools(MCP(), None)
    assert set(tools) == {"run_category_blitz_teardown", "generate_category_whitespace_counter_play"}
    assert all(inspect.iscoroutinefunction(fn) for fn in tools.values())
    async def check():
        result = json.loads(await tools["run_category_blitz_teardown"](brand_count=1, ads_per_brand=2))
        assert result["processed_ads"] == 2 and len(result["items"]) == 2
        result = json.loads(await tools["generate_category_whitespace_counter_play"](brand="Elvie", market="NA"))
        assert result["selected_sku"] == "AIR_1" and len(result["cuts"]) == 3
        result = json.loads(await tools["run_category_blitz_teardown"](mode="live_tri_key"))
        assert result['status'] == 'error' and result['mode'] == 'live_tri_key'
        assert result['error'] == 'paid_wallet_disabled_or_zero_lock'
        result = json.loads(await tools["run_category_blitz_teardown"](brand_count=999))
        assert result["status"] == "error"
    asyncio.run(check())


def test_compliance_veto_blocks_cuts(client, inventory, monkeypatch):
    original = service.audit_creative_compliance
    def veto(*args, **kwargs):
        return {**original(*args, **kwargs), "verdict": "BLOCKED_VETO", "blocking_gates": ["fixture_veto"]}
    monkeypatch.setattr(service, "audit_creative_compliance", veto)
    result = client.post(BASE + "/steal-counter", json={"brand": "Elvie", "market": "NA"}).json()
    assert result["status"] == "blocked" and result["cuts"] == []
    assert result["compliance_verdict"]["verdict"] == "BLOCKED_VETO"
    assert all(audit["blocking_gates"] == ["fixture_veto"] for audit in result["compliance_verdict"]["cut_audits"].values())


def test_cache_bound_isolation_and_copy():
    engine = service.CategoryBlitzEngine()
    for slot in ("na_main", "eu_main", "sandbox"):
        for locale in ("US", "UK", "DE", "FR"):
            for zone in ("all", "breast_pump", "nursing_bra", "nursing_appliance"):
                options = service.BlitzRequest(locale=locale, zone=zone)
                engine.remember(options, {"workspace_slot": slot, "locale": locale, "zone": zone, "items": []})
    assert len(engine._latest) == 48
    options = service.BlitzRequest(locale="FR", zone="nursing_bra")
    token = set_current_slot("sandbox")
    try:
        saved = engine.latest(options)
        assert saved["workspace_slot"] == "sandbox" and saved["zone"] == "nursing_bra"
        saved["items"].append("tampered")
        assert engine.latest(options)["items"] == []
        engine.remember(options, {"workspace_slot": "sandbox", "items": ["replacement"]})
        assert len(engine._latest) == 48 and engine.latest(options)["items"] == ["replacement"]
    finally:
        reset_current_slot(token)


def test_scheduled_cancellation_stops_work_without_cache(monkeypatch):
    isolated = service.CategoryBlitzEngine()
    monkeypatch.setattr(service, "engine", isolated)
    async def check():
        options = service.BlitzRequest()
        started = asyncio.Event()
        async def consume():
            async for frame in service.stream_blitz(options):
                if frame["type"] == "init":
                    started.set()
        task = asyncio.create_task(consume())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert isolated.latest(options) is None
    asyncio.run(check())
