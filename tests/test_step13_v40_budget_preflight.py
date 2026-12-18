import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ad_growth.budget_constitution import calibrate_tcpl_three_step, compute_budget_constitution, largest_remainder_round, run_t6_dual_track_monitor
from ad_growth.meta_preflight import audit_meta_object_names, build_and_validate_meta_preflight, compile_tcpl_meta_automated_rules
from app import app

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_budget_constitution_exact_rounding_binding_and_inventory_guardrail():
    rounded = largest_remainder_round({"a": 0.333, "b": 0.333, "c": 0.334}, 1000)
    assert sum(rounded.values()) == 1000
    res = compute_budget_constitution(market="NA", cash_cap=120000, prev_month_spend=95000, mom_growth_multiplier=1.25, target_gmv=480000, target_roi=4.2)
    assert res["binding_constraint"] == "roi_implied_cap"
    assert res["reserve_pool"]["ratio_pct"] == 12.0
    assert res["active_matrix_budget"] + res["reserve_pool"]["total"] == res["monthly_total_cap"]
    assert sum(b["amount"] for b in res["reserve_pool"]["buckets"]) == res["reserve_pool"]["total"]
    assert sum(p["budget"] for p in res["platform_allocation"]) == res["active_matrix_budget"]
    assert sum(p["budget"] for p in res["phase_schedule"]) == res["active_matrix_budget"]
    locked = compute_budget_constitution(inventory_coverage_ratio=1.05)
    assert locked["inventory_gate_passed"] is False
    assert any("冻结效果加码" in x for x in locked["guardrail_alerts"])
    with pytest.raises(ValueError):
        compute_budget_constitution(market="APAC")
    with pytest.raises(ValueError):
        compute_budget_constitution(cash_cap=math.nan)


def test_na_eu_tcpl_vat_under_attribution_and_ltv_gate():
    na = calibrate_tcpl_three_step(sku_code="M5", market="NA", refund_rate_pct=6.0, under_attribution_rate_pct=50.0)
    assert na["market"]["currency"] == "USD"
    assert na["steps"]["step2_dynamic_tolerance_band_pct"] == 100.0
    assert na["steps"]["step2_platform_display_cpa_ceiling"] == round(na["steps"]["step1_real_tcpl"] * 2.0, 2)
    assert na["ltv_credit_applied"] is False
    # u 口径修正：默认 20%（平台欠归因），S107 的 50% 点击→到站丢失走独立参数不进数学
    defaulted = calibrate_tcpl_three_step(sku_code="M5", market="NA")
    assert defaulted["inputs"]["under_attribution_rate_pct"] == 20.0
    assert defaulted["click_to_site_loss_note"] is None
    with_loss = calibrate_tcpl_three_step(sku_code="M5", market="NA", click_to_site_loss_pct=50.0)
    assert with_loss["inputs"]["click_to_site_loss_pct"] == 50.0
    assert "不同层级" in with_loss["click_to_site_loss_note"]
    # click loss 不得改变 TCPL 数学结果
    assert with_loss["steps"]["step1_real_tcpl"] == defaulted["steps"]["step1_real_tcpl"]
    eu = calibrate_tcpl_three_step(sku_code="M5", market="EU", refund_rate_pct=6.0, under_attribution_rate_pct=40.0)
    assert eu["market"]["currency"] == "EUR"
    assert eu["steps"]["step0_tax_net_aov"] < eu["inputs"]["gross_aov"]
    credited = calibrate_tcpl_three_step(sku_code="M5", market="NA", ltv_repeat_multiplier=1.25, observed_ltv_cac_ratio=3.2)
    assert credited["ltv_credit_applied"] is True
    assert credited["steps"]["step3_ltv_calibrated_real_tcpl"] > credited["steps"]["step1_real_tcpl"]
    uncredited = calibrate_tcpl_three_step(sku_code="M5", market="NA", ltv_repeat_multiplier=1.25, observed_ltv_cac_ratio=2.9)
    assert uncredited["ltv_credit_applied"] is False
    with pytest.raises(ValueError):
        calibrate_tcpl_three_step(market="XX")
    with pytest.raises(ValueError):
        calibrate_tcpl_three_step(refund_rate_pct=99)


def test_t6_anomalies_act_matrix_and_data_source_contract():
    report = run_t6_dual_track_monitor(market_filter="ALL")
    assert report["data_source"] == "demo_t6_snapshot"
    by_id = {t["channel_id"]: t for t in report["tracks"]}
    assert by_id["NA_META_SCALE_M5"]["act_code"] == "ACT_IMMEDIATE_PAUSE"
    assert any("ANO_SURGE" in a for a in by_id["NA_META_SCALE_M5"]["anomalies"])
    assert any("ANO_FRONT_LOAD" in a for a in by_id["NA_META_SCALE_M5"]["anomalies"])
    assert by_id["NA_META_TEST_M9"]["act_code"] == "ACT_BID_UP_5_TO_12_PCT"
    assert by_id["EU_DE_META_AIR1"]["act_code"] == "ACT_2H_TROUBLESHOOT"
    assert any("ANO_STALL" in a for a in by_id["EU_DE_META_AIR1"]["anomalies"])
    assert by_id["NA_TT_SHOP_M5"]["act_code"] == "ACT_FORBID_BUDGET_ADD"
    assert any("ANO_NIGHT_SPIKE" in a for a in by_id["NA_TT_SHOP_M5"]["anomalies"])
    custom = run_t6_dual_track_monitor(channels=[{"channel_id":"X","market":"NA","phase":"peak","expected_daily_spend":100,"actual_daily_spend":100,"spend_by_14h_pct":40,"spend_00_06h_pct":5,"rolling_7d_roi":4,"target_roi":4}])
    assert custom["data_source"] == "caller_supplied_channels"


def test_meta_preflight_and_rules_compile_contract():
    pf = build_and_validate_meta_preflight(market="EU", country_code="DE", pool="SCALE", sku_code="Air 1", hook="Quiet Office 38dB")
    assert pf["all_checks_passed"] is True
    assert pf["generation_mode"] == "generated_compliant_names_not_existing_account_audit"
    # S105 spec: [池子]_[TCPL锚点]_[市场-国家]_[产品线]_[目标]_[预算类型]_[日期]
    camp = pf["names"]["campaign_name"]
    assert camp.startswith("[SCALE]_[TCPL") and "_EU-DE_" in camp and camp.endswith("_Purchase_CBO_" + camp[-8:])
    assert pf["tcpl_anchor"].startswith("[TCPL")
    # S105 spec: Ad = AD###_[状态]_[形式]_[Hook]_[尺寸]_[设计师]；SCALE 池默认 [WINNER]
    assert pf["names"]["ad_name"].startswith("AD") and "_[WINNER]_" in pf["names"]["ad_name"]
    # S105 spec: AdSet = [受众类型]_[受众描述]_[版位]_[归因窗口]_[批次]
    assert pf["names"]["adset_name"].startswith("[BROAD]_") and pf["names"]["adset_name"].endswith("_B01")
    assert "{{campaign.name}}" in pf["meta_dynamic_utm_params"]
    assert "{{ad.id}}" in pf["meta_dynamic_utm_params"] and "{{placement}}" in pf["meta_dynamic_utm_params"]
    assert "mc_mkt=eu_de" in pf["meta_dynamic_utm_params"]
    assert all(v <= 60 for v in pf["name_lengths"].values())
    with pytest.raises(ValueError):
        build_and_validate_meta_preflight(landing_page_url="javascript:alert(1)")
    with pytest.raises(ValueError):
        build_and_validate_meta_preflight(material_id="素材A")
    with pytest.raises(ValueError):
        build_and_validate_meta_preflight(pool="HOLD")
    # legacy alias 兼容：pain_angle → hook
    legacy = build_and_validate_meta_preflight(market="NA", pain_angle="DoubleFit-Comfort")
    assert "DoubleFit-Comfort" in legacy["names"]["ad_name"]

    rules = compile_tcpl_meta_automated_rules(sku_code="M9", market="EU", under_attribution_rate_pct=40.0)
    assert rules["rules_count"] == 6
    assert rules["threshold_profile"] == "s104_playbook"
    assert "C25/C26" in rules["conflict_warning"]
    # [HOLD] 豁免只强制于 Ad 层动作规则；Campaign 层预算规则按 S105 §7 用池标签隔离
    ad_rules = [r for r in rules["rules"] if r["entity_level"] == "Ad"]
    assert all("[HOLD]" in r["name_filter"] for r in ad_rules)
    assert all("[SCALE]" in r["name_filter"] or "[TEST]" in r["name_filter"] for r in rules["rules"])
    # 池隔离在 Campaign 名，HOLD 豁免在 Ad 名——两套词汇不再混用
    assert all("Campaign Name contains" in r["name_filter"] for r in rules["rules"])

    s25 = compile_tcpl_meta_automated_rules(sku_code="M9", market="EU", threshold_profile="s25_aligned")
    assert s25["threshold_profile"] == "s25_aligned"
    assert all(r["risk_level"] == "L1_NOTIFY_ONLY" for r in s25["rules"])
    assert all("NOTIF" in r["action"] for r in s25["rules"])
    with pytest.raises(ValueError):
        compile_tcpl_meta_automated_rules(threshold_profile="bogus")


def test_meta_audit_existing_names_gate():
    # 合规存量命名 → GO
    ok = audit_meta_object_names(
        campaign_name="[TEST]_[TCPL55]_NA-US_M9_Purchase_CBO_20261211",
        adset_name="[BROAD]_US-F24-40-Open_Auto_7d1d_B01",
        ad_name="AD042_[TESTING]_VID_PainPoint-NightFeed_4x5_Alex",
        expected_tcpl_anchor=55,
        expected_pool="TEST",
    )
    assert ok["all_passed"] is True and ok["go_no_go"].startswith("GO")
    # 篡改/旧格式 → NO-GO
    bad = audit_meta_object_names(
        campaign_name="TEST_TCPL40_US_Pump_Purchase_20261211",
        adset_name="Broad US Auto",
        ad_name="MyAd_v2",
    )
    assert bad["all_passed"] is False and bad["go_no_go"].startswith("NO-GO")
    # SCALE 池 + [TESTING] 状态 → 跨层一致性拦截
    mismatch = audit_meta_object_names(
        campaign_name="[SCALE]_[TCPL55]_NA-US_M9_Purchase_CBO_20261211",
        adset_name="[BROAD]_US-F24-40-Open_Auto_7d1d_B01",
        ad_name="AD042_[TESTING]_VID_PainPoint-NightFeed_4x5_Alex",
        expected_pool="SCALE",
    )
    assert mismatch["all_passed"] is False
    assert any(c["check"] == "status_pool_consistency" and not c["passed"] for c in mismatch["cross_checks"])
    # TCPL 锚点过期 → 警示
    stale = audit_meta_object_names(
        campaign_name="[TEST]_[TCPL55]_NA-US_M9_Purchase_CBO_20261211",
        adset_name="[BROAD]_US-F24-40-Open_Auto_7d1d_B01",
        ad_name="AD042_[TESTING]_VID_PainPoint-NightFeed_4x5_Alex",
        expected_tcpl_anchor=62,
    )
    assert any(c["check"] == "tcpl_anchor_match" and not c["passed"] for c in stale["cross_checks"])


def test_v4_fastapi_and_mcp_surface():
    client = TestClient(app)
    r = client.post("/api/v4/budget-constitution", json={"market":"EU"})
    assert r.status_code == 200
    assert r.json()["market"]["currency"] == "EUR"
    assert client.post("/api/v4/budget-constitution", json={"market":"APAC"}).status_code == 400
    r = client.get("/api/v4/t6-monitor")
    assert r.status_code == 200 and r.json()["data_source"] == "demo_t6_snapshot"
    r = client.post("/api/v4/meta-preflight", json={"market":"NA","landing_page_url":"https://momcozy.com/products/mobile-flow-m9"})
    assert r.status_code == 200 and r.json()["all_checks_passed"] is True
    r = client.post("/api/v4/meta-rules-compile", json={"market":"NA"})
    assert r.status_code == 200 and r.json()["rules_count"] == 6
    r = client.post("/api/v4/meta-audit-names", json={
        "campaign_name": "[TEST]_[TCPL55]_NA-US_M9_Purchase_CBO_20261211",
        "adset_name": "[BROAD]_US-F24-40-Open_Auto_7d1d_B01",
        "ad_name": "AD042_[TESTING]_VID_PainPoint-NightFeed_4x5_Alex",
    })
    assert r.status_code == 200 and r.json()["all_passed"] is True
    from mcp_server import audit_meta_object_names_tool, calibrate_tcpl_three_step_tool, compile_meta_preflight_and_rules, compute_monthly_budget_constitution, run_t6_dual_track_monitor_tool
    assert json.loads(compute_monthly_budget_constitution(market="EU"))["reserve_pool"]["ratio_pct"] == 12.0
    assert json.loads(calibrate_tcpl_three_step_tool(market="NA"))["market"]["market"] == "NA"
    assert json.loads(run_t6_dual_track_monitor_tool(market="EU"))["channels_monitored"] >= 1
    assert json.loads(compile_meta_preflight_and_rules(market="NA"))["automated_rules"]["rules_count"] == 6
    assert json.loads(audit_meta_object_names_tool(
        campaign_name="[TEST]_[TCPL55]_NA-US_M9_Purchase_CBO_20261211",
        adset_name="[BROAD]_US-F24-40-Open_Auto_7d1d_B01",
        ad_name="AD042_[TESTING]_VID_PainPoint-NightFeed_4x5_Alex",
    ))["all_passed"] is True


def test_v40_frontend_split_architecture_and_gallery_containment():
    html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    js = (REPO_ROOT / "static" / "v4.js").read_text(encoding="utf-8")
    css = (REPO_ROOT / "static" / "warroom.css").read_text(encoding="utf-8")
    assert html.count('<button class="nav-link') == 5
    assert '<script src="/static/v4.js?v=6.0.0rc1"></script>' in html
    for hook in ("/api/v4/budget-constitution", "/api/v4/tcpl-calibrate", "/api/v4/t6-monitor", "/api/v4/meta-preflight", "/api/v4/meta-rules-compile"):
        assert hook in js
    assert "linear-gradient" not in css and "radial-gradient" not in css
    assert "示例快照" in js
    assert "sub-02-preflight" in html and "sub-04-budget" in html
