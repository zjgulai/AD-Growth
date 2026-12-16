import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
from ad_growth import category_corpus as corpus

EXPECTED_DOMAINS = {
    "breast_pump": {
        "eufy.com", "elvie.com", "medela.com", "onewillow.com", "spectrababyusa.com",
        "babybuddhaproducts.com", "lansinoh.com", "mommed.com", "motifmedical.com",
        "zomee.com", "pumpables.co", "legendairymilk.com", "perifit.co", "lolalykke.com",
        "fraupow.com", "ardomedical.com",
    },
    "nursing_bra": {
        "kindredbravely.com", "itsbodily.com", "cakematernity.com", "knix.com",
        "shoplarken.com", "davinandadley.com", "simplewishes.com", "seraphine.com",
    },
    "nursing_appliance": {
        "babybrezza.com", "papablic.com", "grownsy.com", "cereschill.com", "philips.com",
        "tommeetippee.com", "drbrownsbaby.com", "babymoov.com",
    },
}


def _sse_payloads(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_v500_nav_occlusion_and_blitz_api():
    client = TestClient(app_module.app)

    resp = client.get("/api/v5/category-blitz/stream?brand_count=1&ads_per_brand=1")
    assert resp.status_code == 200
    assert "ad_id" in resp.text

    resp = client.get("/")
    assert resp.status_code == 200
    assert 'class="nav-link"' in resp.text
    assert "更多工具" not in resp.text


def test_competitor_registry_matches_32_pure_competitors():
    brands = corpus.COMPETITOR_BRANDS
    assert len(brands) == 32 and len(corpus.BRANDS) == 32
    assert [b["id"] for b in brands] == [f"{i:02d}" for i in range(1, 33)]

    domains_by_zone = {zone: set() for zone in EXPECTED_DOMAINS}
    for brand in brands:
        assert brand["zone"] in domains_by_zone
        assert brand["priority"] in {"P0", "P1", "P2"}
        assert set(brand["markets"]) <= {"NA", "EU"} and brand["markets"]
        domains_by_zone[brand["zone"]].add(brand["domain"])
    assert domains_by_zone == EXPECTED_DOMAINS
    assert len({b["name"] for b in brands}) == 32
    assert len({b["domain"] for b in brands}) == 32

    # Momcozy is the #00 anchor and retired Bravado must not burn API quota.
    names = " ".join(b["name"].lower() for b in brands)
    assert "momcozy" not in names and "bravado" not in names
    assert corpus.MOMCOZY_ANCHOR["id"] == "00"
    assert corpus.MOMCOZY_ANCHOR["domains"] == ("momcozy.com", "uk.momcozy.com", "de.momcozy.com")


def test_multi_brand_search_queries_always_include_category_anchor():
    assert corpus.build_search_query("Eufy Baby") == "eufy breast pump"
    assert corpus.build_search_query("knix.com") == "knix nursing bra"
    assert corpus.build_search_query("philips.com") == "philips avent bottle warmer"
    assert corpus.build_search_query("Baby Brezza") == "baby brezza bottle washer"

    for brand in corpus.COMPETITOR_BRANDS:
        query = corpus.build_search_query(brand)
        assert brand["anchor"] in query
        assert len(query.split()) >= 3
        assert query != brand["name"].lower()

    na_terms = corpus.live_search_terms("NA")
    assert len(na_terms) == sum("NA" in b["markets"] for b in corpus.COMPETITOR_BRANDS)
    assert "eufy breast pump" in na_terms and "knix nursing bra" in na_terms


def test_eu_regional_domain_whitelist_prevents_false_lp_mismatch():
    eu_cases = [
        ("Eufy Baby", "https://eufy.com/uk/pump", True),
        ("Eufy Baby", "https://eufy.com/eu-de/pump", True),
        ("Medela", "https://www.medela.de/pump", True),
        ("Medela", "https://medela.co.uk/pump", True),
        ("Medela", "https://www.medela.fr/pump", True),
        ("Perifit", "https://eu.perifit.co/pump", True),
        ("Baby Brezza", "https://babybrezza.co.uk/washer", True),
        ("Tommee Tippee", "https://tommeetippee.com/warmer", True),
        ("Babymoov", "https://babymoov.fr/warmer", True),
        ("Dr. Brown's", "https://www.drbrowns.co.uk/sterilizer", True),
        ("Cake Maternity", "https://uk.cakematernity.com/bra", True),
        ("Lola&Lykke", "https://lolalykke.com/pump", True),
        ("Elvie", "https://elvie.de/pump", True),
    ]
    for brand, url, expected in eu_cases:
        assert corpus.validate_regional_lp_url(brand, url, "EU") is expected, (brand, url)

    na_cases = [
        ("Eufy Baby", "https://eufy.com/pump", True),
        ("Medela", "https://www.medela.com/pump", True),
        ("Knix", "https://knix.com/bra", True),
        ("Eufy Baby", "https://eufy.com/uk/pump", False),
        ("Medela", "https://www.medela.de/pump", False),
        ("Babymoov", "https://babymoov.fr/warmer", False),
        ("Lola&Lykke", "https://lolalykke.com/pump", False),
        ("Unknown Brand", "https://example.com", False),
        ("Eufy Baby", "", False),
    ]
    for brand, url, expected in na_cases:
        assert corpus.validate_regional_lp_url(brand, url, "NA") is expected, (brand, url)
    with pytest.raises(ValueError):
        corpus.validate_regional_lp_url("Elvie", "https://elvie.com", "APAC")


def test_exa_dual_mode_domain_filters_exclude_brand_owned_sites():
    all_domains = set().union(*EXPECTED_DOMAINS.values())
    forward = corpus.exa_domain_filter("landing_page")
    assert set(forward["includeDomains"]) == all_domains
    assert len(forward["includeDomains"]) == 32
    assert "momcozy.com" not in forward["includeDomains"]

    reverse = corpus.exa_domain_filter("affiliate")
    assert set(reverse["excludeDomains"]) == all_domains | {"momcozy.com"}
    assert len(reverse["excludeDomains"]) == 33
    assert corpus.exa_domain_filter("brand_sites") == forward
    assert corpus.exa_domain_filter("editorial") == reverse
    with pytest.raises(ValueError):
        corpus.exa_domain_filter("unknown")


def test_stream_endpoint_filters_zone_market_and_validates_regions():
    client = TestClient(app_module.app)

    all_resp = client.get("/api/v5/category-blitz/stream?brand_count=32&ads_per_brand=1")
    assert all_resp.status_code == 200
    payloads = _sse_payloads(all_resp)
    assert len(payloads) == 32
    assert len({p["ad_id"] for p in payloads}) == 32
    assert all(p["awareness_stage"] == "PROBLEM_AWARE" for p in payloads)
    assert all("region_valid" in p and "priority" in p for p in payloads)
    assert sum(1 for p in payloads if p["region_valid"]) == 30  # two EU-only brands

    eu_resp = client.get("/api/v5/category-blitz/stream?brand_count=32&ads_per_brand=1&market=EU")
    eu_payloads = _sse_payloads(eu_resp)
    assert len(eu_payloads) == 32
    assert any(p["region_valid"] for p in eu_payloads)
    assert any("/uk" in p["lp_url"] or ".de" in p["lp_url"] or "eu." in p["lp_url"] for p in eu_payloads)

    bra_resp = client.get("/api/v5/category-blitz/stream?brand_count=32&ads_per_brand=1&zone=nursing_bra")
    bra_payloads = _sse_payloads(bra_resp)
    assert len(bra_payloads) == 8
    assert all(p["zone"] == "nursing_bra" for p in bra_payloads)

    bump_resp = client.get("/api/v5/category-blitz/stream?brand_count=32&ads_per_brand=1&zone=breast_pump")
    assert len(_sse_payloads(bump_resp)) == 16

    assert client.get("/api/v5/category-blitz/stream?market=APAC").status_code == 400
    assert client.get("/api/v5/category-blitz/stream?zone=unknown").status_code == 400

    one = _sse_payloads(client.get("/api/v5/category-blitz/stream?brand_count=1&ads_per_brand=2"))
    assert len(one) == 2 and all(p["brand"] == corpus.COMPETITOR_BRANDS[0]["name"] for p in one)
