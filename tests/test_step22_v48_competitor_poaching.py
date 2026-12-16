"""Step 22 / v4.8 competitor touchpoint, signal, watchlist, and margin-safe poaching tests."""
import asyncio, hashlib, json, urllib.parse
from pathlib import Path
import pytest
from ad_growth import data_router as dr, data_hub_store as hub, provider_clients as pc
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def store(tmp_path):
    return AdGrowthStore(str(tmp_path / "v48.duckdb"))



def test_competitor_aff_market_is_restricted_to_na_eu_even_for_csv_and_poach_plans(store):
    import pytest
    from ad_growth.brand_aff_service import scan_competitor_aff
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer

    csv_text = "competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url\nEufy,US,A,a.com,https://levanta.io/click/x\n"
    with pytest.raises(ValueError, match="market"):
        asyncio.run(scan_competitor_aff(store, market="US", csv_text=csv_text, persist=False))
    with pytest.raises(ValueError, match="market"):
        plan_momcozy_affiliate_poaching_counter_offer(market="US")


def test_competitor_csv_boolean_and_optional_columns_are_normalized_honestly(store):
    import pytest
    from ad_growth.brand_aff_service import scan_competitor_aff

    csv_text = "\n".join([
        "competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url,momcozy_present,est_commission_pct,cookie_days,content_url,destination_type",
        "Eufy,US,BabyGearLab,babygearlab.com,https://levanta.io/click/x,maybe,12,30,https://babygearlab.com/x,editorial",
    ])
    result = asyncio.run(scan_competitor_aff(store, market="NA", csv_text=csv_text, persist=False))
    row = result["touchpoints"][0]
    assert row["momcozy_present"] is None
    assert row["comp_comm_pct"] == 12.0
    assert row["cookie_days"] == 30
    assert row["content_url"] == "https://babygearlab.com/x"
    assert row["destination_type"] == "editorial"
    assert any("momcozy_present" in x for x in result["normalization_warnings"])


def test_unknown_momcozy_presence_does_not_create_false_gap_signal_or_watchlist():
    from ad_growth.competitor_affiliate_intel import analyze_competitor_touchpoints

    rows, warnings = __import__("ad_growth.competitor_affiliate_intel", fromlist=["parse_competitor_aff_csv"]).parse_competitor_aff_csv(
        "competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url,momcozy_present,rank_position_in_article,momcozy_rank,monthly_traffic_or_views\n"
        "Eufy,NA,BabyGearLab,babygearlab.com,https://levanta.io/click/eufy123,maybe,1,0,90000\n"
    )
    assert warnings
    result = analyze_competitor_touchpoints(rows, market="NA")
    assert result["touchpoints"][0]["momcozy_present"] is None
    assert not [s for s in result["signals"] if s["signal_type"] == "EDITORIAL_AUTHORITY_GAP"]
    assert result["watchlist"] == []


def test_poaching_planner_rejects_non_finite_negative_and_unknown_channel_inputs():
    import pytest
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer as plan

    for kwargs in [
        {"monthly_traffic_or_views": float("nan")},
        {"comp_comm_pct": float("inf")},
        {"discount_pct": -1.0},
        {"planned_fan_discount_pct": 101.0},
        {"channel_type": "MADE_UP_CHANNEL"},
    ]:
        with pytest.raises(ValueError):
            plan(**kwargs)


def test_generated_monid_and_serp_touchpoints_do_not_fabricate_momcozy_absence():
    import ad_growth.brand_aff_service as svc
    from ad_growth.brand_aff_service import _serp_rows_to_touchpoints
    from ad_growth.competitor_affiliate_intel import normalize_touchpoint

    serp = _serp_rows_to_touchpoints("Eufy", "US", [{"title": "Best pumps", "url": "https://babylist.com/x", "position": 1}])[0]
    assert serp["momcozy_present"] == ""
    assert normalize_touchpoint(serp)["momcozy_present"] is None
    social = svc._social_item_to_touchpoint("Eufy", "US", {"source": "youtube", "title": "review", "url": "https://youtube.com/watch?v=abc", "description": "Affiliate link: https://levanta.io/click/eufy123"})
    assert social["outbound_aff_url"] == "https://levanta.io/click/eufy123"
    assert social["content_url"] == "https://youtube.com/watch?v=abc"


def test_competitor_scan_all_live_attempts_failed_is_failed_not_sample_success(store, monkeypatch):
    from ad_growth.brand_aff_service import scan_competitor_aff
    import ad_growth.brand_aff_service as svc

    monkeypatch.setattr(svc, "resolve_secret", lambda store_arg, key: "")

    async def fake_routed(*args, **kwargs):
        return {"status": "BLOCKED_MAX_COST_ZERO_QUOTA_REACHED", "blocker": "pool exhausted", "charged_data_api_cost_usd": 0.0, "cost_receipt": {"calls": 0}, "waterfall_trace": [], "rows": []}

    monkeypatch.setattr(svc, "execute_routed_collection", fake_routed)
    result = asyncio.run(scan_competitor_aff(store, market="NA", max_cost_usd=0.0, refresh=True, persist=False))
    assert result["status"] == "FAILED"
    assert result["data_source_mode"] == "deterministic_replay"


def test_competitor_csv_non_finite_or_negative_numeric_fields_are_blanked_with_warnings():
    from ad_growth.brand_aff_service import scan_competitor_aff

    csv_text = "\n".join([
        "competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url,monthly_traffic_or_views,comp_comm_pct,discount_pct,cookie_days,rank_position_in_article,momcozy_rank",
        "Eufy,US,BadStats,babygearlab.com,https://levanta.io/click/eufy,nan,inf,-5,-1,-2,-3",
    ])
    result = asyncio.run(scan_competitor_aff(store=None, market="NA", csv_text=csv_text, persist=False))
    row = result["touchpoints"][0]
    assert row["monthly_traffic_or_views"] == 0.0
    assert row["comp_comm_pct"] == 0.0
    assert row["discount_pct"] == 0.0
    assert row["cookie_days"] == 0
    assert row["rank_position_in_article"] == 0
    assert row["momcozy_rank"] == 0
    assert any("numeric_invalid_blanked" in item for item in result["normalization_warnings"])


def test_poaching_planner_rejects_non_finite_rank_inputs_instead_of_zeroing():
    import pytest
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer

    for field in ("rank_position_in_article", "momcozy_rank"):
        with pytest.raises(ValueError):
            plan_momcozy_affiliate_poaching_counter_offer(**{field: float("nan")})
        with pytest.raises(ValueError):
            plan_momcozy_affiliate_poaching_counter_offer(**{field: float("inf")})


def test_competitor_unknown_zero_rank_does_not_fabricate_momcozy_gap():
    from ad_growth.competitor_affiliate_intel import analyze_competitor_touchpoints

    rows = [{"competitor": "Eufy", "market": "US", "publisher_name": "BabyGearLab", "publisher_domain_or_channel": "babygearlab.com", "outbound_aff_url": "https://pxf.io/c/123/456/789", "monthly_traffic_or_views": "90000", "rank_position_in_article": "0", "momcozy_present": "true", "momcozy_rank": "5"}]
    result = analyze_competitor_touchpoints(rows, market="NA")
    assert result["watchlist"] == []
    assert not [s for s in result["signals"] if s["signal_type"] == "EDITORIAL_AUTHORITY_GAP"]


def test_social_touchpoint_preserves_real_view_metrics_without_inventing_missing_counts():
    from ad_growth.brand_aff_service import _social_item_to_touchpoint

    row = _social_item_to_touchpoint("Eufy", "US", {"source": "youtube", "title": "review", "statistics": {"viewCount": "32,000"}, "url": "https://youtube.com/watch?v=x"})
    assert row["monthly_traffic_or_views"] == 32000.0
    missing = _social_item_to_touchpoint("Eufy", "US", {"source": "reddit", "title": "post", "score": 900})
    assert missing["monthly_traffic_or_views"] == 0.0


def test_poaching_margin_floor_uses_unrounded_capacity_not_display_rounding(monkeypatch):
    from ad_growth import competitor_affiliate_intel as cai

    skus = cai.runtime_config.get_skus()
    original = dict(skus["M9"])
    patched = dict(skus)
    patched["M9"] = {**original, "base_gross_margin_pct": 37.499}
    monkeypatch.setattr(cai.runtime_config, "get_skus", lambda: patched)
    plan = cai.plan_momcozy_affiliate_poaching_counter_offer(competitor="Eufy", market="NA", planned_fan_discount_pct=10.0)
    assert plan["finance"]["raw_capacity_pct"] == 5.0
    assert plan["finance"]["margin_floor_passed"] is False
    assert plan["finance"]["max_safe_commission_pct"] == 0.0
    assert plan["strategy"] == "POACH_BY_HIGHER_AOV_AND_CONVERSION"


def test_poach_brief_numeric_contract_rejects_bool_inputs():
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer

    for field in ("monthly_traffic_or_views", "comp_comm_pct", "discount_pct", "planned_fan_discount_pct"):
        with pytest.raises(ValueError, match=field):
            plan_momcozy_affiliate_poaching_counter_offer(**{field: True})
    for field in ("rank_position_in_article", "momcozy_rank"):
        with pytest.raises(ValueError, match=field):
            plan_momcozy_affiliate_poaching_counter_offer(**{field: False})


def test_watchlist_uses_each_touchpoint_market_for_eu_vat_not_aggregate_scan_market(store):
    from ad_growth.brand_aff_service import scan_competitor_aff

    csv_text = "\n".join([
        "competitor,market,publisher_name,publisher_domain_or_channel,outbound_aff_url,monthly_traffic_or_views,comp_comm_pct,rank_position_in_article,momcozy_present",
        "Eufy,DE,BabyGearLab DE,babygearlab.com,https://levanta.io/click/eufy-de,68000,10,1,false",
        "Eufy,US,BabyGearLab US,babygearlab.com,https://levanta.io/click/eufy-us,69000,10,1,false",
    ])
    result = asyncio.run(scan_competitor_aff(store, market="NA", csv_text=csv_text, persist=False))
    by_publisher = {row["publisher_name"]: row for row in result["watchlist"]}
    assert by_publisher["BabyGearLab DE"]["poach_plan"]["market"] == "EU"
    assert by_publisher["BabyGearLab DE"]["poach_plan"]["finance"]["eu_vat_stripping_applied"] is True
    assert by_publisher["BabyGearLab US"]["poach_plan"]["market"] == "NA"
    assert by_publisher["BabyGearLab US"]["poach_plan"]["finance"]["eu_vat_stripping_applied"] is False


def test_competitor_touchpoint_rejects_unknown_row_market_instead_of_mispricing_finance():
    from ad_growth.competitor_affiliate_intel import analyze_competitor_touchpoints

    for bad_market in ("XX", ""):
        rows = [{"competitor": "Eufy", "market": bad_market, "publisher_name": "Bad", "publisher_domain_or_channel": "babygearlab.com", "outbound_aff_url": "https://levanta.io/click/eufy", "monthly_traffic_or_views": "68000", "rank_position_in_article": "1", "momcozy_present": "false"}]
        with pytest.raises(ValueError, match="market"):
            analyze_competitor_touchpoints(rows, market="NA")


def test_compliance_veto_blocks_poach_brief_at_engine_http_and_mcp_boundaries():
    import json
    from fastapi.testclient import TestClient
    import app as app_module, mcp_server
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer

    kwargs = {"competitor": "Eufy", "publisher_name": "cure mastitis publisher", "channel_type": "EDITORIAL_AUTHORITY", "market": "NA", "monthly_traffic_or_views": 60000}
    plan = plan_momcozy_affiliate_poaching_counter_offer(**kwargs)
    assert plan["status"] == "BLOCKED_COMPLIANCE_VETO"
    assert plan["compliance_gate"]["verdict"] == "BLOCKED_VETO"
    assert plan["bd_brief_en"] == ""
    assert plan["bd_brief_zh"] == ""
    assert plan["compliance_block_reason"]
    assert "cure mastitis" not in plan["bd_brief_en"] + plan["bd_brief_zh"]

    with TestClient(app_module.app) as client:
        response = client.post("/api/v4/competitor-aff/poach-brief", json=kwargs)
    assert response.status_code == 200
    assert response.json()["status"] == "BLOCKED_COMPLIANCE_VETO"
    assert response.json()["bd_brief_en"] == ""

    mcp_server.compose_local_mcp()
    mcp_plan = json.loads(mcp_server.plan_momcozy_affiliate_poaching_counter_offer(**kwargs))
    assert mcp_plan["status"] == "BLOCKED_COMPLIANCE_VETO"
    assert mcp_plan["bd_brief_en"] == ""
