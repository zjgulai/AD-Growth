import os
import subprocess
import sys
import pytest
from dataclasses import asdict
from pathlib import Path
from ad_growth.decision_engine import TrackingHealthL0, generate_8gate_five_part_tickets
from ad_growth.meta_csv_parser import parse_meta_ads_manager_csv
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_english_meta_ads_manager_csv_strips_summary_and_triggers_all_g5_g6_gates():
    en_csv = (REPO_ROOT / "data" / "sample_meta_ads_manager_en.csv").read_bytes()
    perf_rows, report = parse_meta_ads_manager_csv(
        en_csv,
        filename="sample_meta_ads_manager_en.csv",
        existing_message_match_map={"mc-002": "BREAKS_INSURANCE_PATH"},
    )

    # Top 'Total' summary row must be stripped automatically!
    assert report.summary_or_empty_rows_skipped == 1
    assert report.unique_ads_loaded == 7
    assert report.detected_currency == "USD"

    diag = generate_8gate_five_part_tickets(ads=perf_rows, daily_budget_usd=1500.0)
    by_id = {t["ad_id"]: t for t in diag["tickets"]}

    # 1. Learning & Cooldown Lock (<50 conv & 3d & edited 16h ago)
    assert by_id["23859001"]["priority"] == "LOCKED_LEARNING_GUARD"
    assert by_id["23859001"]["sku_code"] == "AIR_1"
    # 2. L4 Insurance Checkout Leak (inherited from Right-Brain + IC/ATC 35.5% < 60%)
    assert by_id["MC-002"]["priority"] == "P0_L4_FUNNEL_LEAK"
    # 3. L4 Landing Page Arrival Drop (Link CTR 1.44% >= 0.8%, but LPV 332/590 = 56.3% < 70%)
    assert by_id["23859003"]["priority"] == "P1_L4_LPV_DROP"
    assert by_id["23859003"]["sku_code"] == "M9"
    # 4. L3 Evergreen Creative Fatigue (Freq 5.7 > 5.0 & CTR 0.76% / Peak 1.42% = 53% < 70%)
    assert by_id["MC-001"]["priority"] == "P1_L3_CREATIVE_FATIGUE"
    assert by_id["MC-001"]["campaign_role"] == "scaling_80"
    # 5. L3 Weak 3s Video Hook (3s play 7050/39200 = 17.98% < 25% & CTR 0.60% < 0.80%)
    assert by_id["23859005"]["priority"] == "P1_L3_WEAK_3S_HOOK"
    assert by_id["23859005"]["sku_code"] == "V2"
    # 6. Stage-2 14-Day Graduation Winner (17d, 23 purchases, CPA $26.96 <= M9 TCPL $67.50)
    assert by_id["MC-003"]["priority"] == "P1_GRADUATE_WINNER"
    # 7. 2D ROAS Execution Stop-Loss (Spend $380, Revenue $199.99 -> ROAS 0.526x < 0.70x stop-loss)
    assert by_id["23859007"]["priority"] == "P0_2D_ROAS_STOPLOSS"


def test_chinese_gb18030_cny_by_day_csv_merges_daily_rows_and_persists_peak_ctr(tmp_path: Path):
    zh_text = (REPO_ROOT / "data" / "sample_meta_ads_manager_zh.csv").read_text(encoding="utf-8")
    # Encode as GB18030 to simulate Chinese Windows Excel export!
    zh_gbk_bytes = zh_text.encode("gb18030")

    perf_rows, report = parse_meta_ads_manager_csv(zh_gbk_bytes, filename="momcozy_cn_excel.csv")
    assert report.encoding_used == "gb18030"
    assert report.detected_currency == "CNY"
    assert report.summary_or_empty_rows_skipped == 1
    assert report.daily_breakdown_rows_merged == 2
    assert report.unique_ads_loaded == 4

    store = AdGrowthStore(db_path=str(tmp_path / "meta_v31.duckdb"))
    store.save_meta_performance_ads(perf_rows, asdict(report))

    loaded_rows, loaded_audit = store.load_meta_performance_ads()
    assert loaded_rows is not None and len(loaded_rows) == 4
    assert loaded_audit["detected_currency"] == "CNY"

    diag = generate_8gate_five_part_tickets(ads=loaded_rows, daily_budget_usd=1500.0)
    by_id = {t["ad_id"]: t for t in diag["tickets"]}

    # ZH-M5-SCALE had Day 1 CTR = 2610/180000 = 1.45%, Day 2 CTR = 0.76%, Aggregate CTR = 1.09%
    # Combined Spend = (18000 + 19440) / 7.20 = $5,200.00 USD!
    scale_ad = next(a for a in loaded_rows if a.ad_id == "ZH-M5-SCALE")
    assert scale_ad.spend_usd == 5200.0
    assert scale_ad.peak_link_ctr_pct >= 1.45

    # ZH-M5-INS mentions 医保$0免费领 with ATC 31/548 = 5.66% (>=3%) and IC/ATC = 11/31 = 35.5% (<55%) -> L4 Leak!
    assert by_id["ZH-M5-INS"]["priority"] == "P0_L4_FUNNEL_LEAK"
    assert by_id["ZH-M5-INS"]["safety_gate_passed"] is False
    assert any("SampleLock" in gate for gate in by_id["ZH-M5-INS"]["gates_locked"])
    # ZH-BRA-NEW edited 12h ago (<24h cooldown) & 3 purchases (<50 conv) -> Locked Learning Guard + JELLY_BRA SKU
    assert by_id["ZH-BRA-NEW"]["sku_code"] == "JELLY_BRA"
    assert by_id["ZH-BRA-NEW"]["priority"] == "LOCKED_LEARNING_GUARD"

    # P0-Halt Circuit Breaker overrides all uploaded Meta CSV ads when L0 EMQ collapses
    halted = generate_8gate_five_part_tickets(ads=loaded_rows, l0_health=TrackingHealthL0(purchase_eq=2.9))
    assert halted["l0_gate"]["p0_halt"] is True
    assert halted["tickets"][0]["automation_level"] == "L1_FREEZE_ALL_WRITES"


def test_missing_funnel_measurements_stay_unknown_instead_of_healthy_fallbacks():
    rows, report = parse_meta_ads_manager_csv(
        "Ad ID,Ad name,Amount spent (USD),Impressions,Link clicks,Purchases,Purchases conversion value (USD)\n"
        "A1,M5 test,100,1000,12,2,199.98\n"
    )
    assert len(rows) == 1
    row = rows[0]
    assert row.lpv_rate_pct == 0.0
    assert row.atc_rate_pct == 0.0
    assert row.ic_to_atc_rate_pct == 0.0
    assert row.pur_to_ic_rate_pct == 0.0
    assert row.frequency == 0.0
    assert any("缺少漏斗对账列" in warning for warning in report.warnings)

    diag = generate_8gate_five_part_tickets(ads=rows, daily_budget_usd=1500.0)
    assert diag["tickets"][0]["priority"] != "P0_L4_FUNNEL_LEAK"


def test_results_column_without_purchase_indicator_is_not_counted_as_conversion():
    rows, _ = parse_meta_ads_manager_csv(
        "Ad ID,Ad name,Amount spent (USD),Impressions,Results,Purchases conversion value (USD)\n"
        "A2,M5 ambiguous objective,100,1000,50,199.98\n"
    )
    assert rows[0].conversions == 0


def test_by_day_frequency_uses_reach_lower_bound_and_elapsed_time_window():
    rows, report = parse_meta_ads_manager_csv(
        "Day,Ad ID,Ad name,Amount spent (USD),Impressions,Reach,Frequency,Link clicks,LPV dummy\n"
        "2026-01-01,A3,M5 frequency proof,100,100,100,1.0,10,10\n"
        "2026-01-08,A3,M5 frequency proof,100,100,1,100.0,10,10\n"
    )
    assert len(rows) == 1
    assert rows[0].frequency == 1.98
    assert rows[0].days_running == 8
    assert any("跨日去重 Reach" in warning for warning in report.warnings)


def test_single_row_export_preserves_reported_frequency_when_reach_is_absent():
    rows, _ = parse_meta_ads_manager_csv(
        "Ad ID,Ad name,Amount spent (USD),Impressions,Frequency,Link clicks\n"
        "A6,M5 frequency column only,100,1000,5.7,14\n"
    )
    assert rows[0].frequency == 5.7


def test_mixed_currency_rows_are_rejected_instead_of_misconverted():
    with pytest.raises(ValueError, match="混合币种"):
        parse_meta_ads_manager_csv(
            "Ad ID,Ad name,Currency,Amount spent,Impressions\n"
            "A4,M5 usd row,USD,100,1000\n"
            "A5,M5 cny row,CNY,100,1000\n"
        )


def test_non_finite_numeric_cells_are_rejected_as_zero_instead_of_breaking_json():
    rows, _ = parse_meta_ads_manager_csv(
        "Ad ID,Ad name,Amount spent (USD),Impressions,Link clicks\n"
        "A7,M5 nan injection,NaN,Infinity,NaN\n"
    )
    assert rows == []


def test_meta_csv_parser_rejects_missing_spend_column():
    try:
        parse_meta_ads_manager_csv("Ad ID,Ad name,Impressions\n1,No spend,100\n")
    except ValueError as exc:
        assert "花费" in str(exc)
    else:
        raise AssertionError("missing spend column must be rejected")


def test_meta_csv_parser_warns_when_funnel_columns_are_missing():
    rows, report = parse_meta_ads_manager_csv(
        "Ad ID,Ad name,Amount spent (USD),Impressions,Link clicks,Purchases,Purchases conversion value (USD)\n"
        "A1,M5 test,100,1000,12,2,199.98\n"
    )
    assert len(rows) == 1
    assert report.detected_currency == "USD"
    assert any("缺少漏斗对账列" in warning for warning in report.warnings)


def test_mcp_server_imports_and_registers_expected_tools(tmp_path: Path):
    env = os.environ.copy()
    env["DUCKDB_PATH"] = str(tmp_path / "mcp_regression.duckdb")
    script = (
        "import asyncio, mcp_server; "
        "tools=sorted(t.name for t in asyncio.run(mcp_server.mcp.list_tools())); "
        "print(len(tools)); "
        "print('\\n'.join(tools))"
    )
    res = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert res.returncode == 0, res.stderr
    lines = res.stdout.strip().splitlines()
    assert int(lines[0]) == 35
    assert "import_meta_ads_manager_csv" in lines[1:]
    assert "audit_meta_object_names_tool" in lines[1:]
    assert "get_runtime_config" in lines[1:]
    assert "update_runtime_config" in lines[1:]
    assert "list_config_presets" in lines[1:]
    assert "apply_config_preset" in lines[1:]
    assert "save_custom_preset" in lines[1:]
    assert "delete_custom_preset" in lines[1:]
    assert "export_weekly_executive_snapshot" in lines[1:]
    assert "check_ad_agent_bridge_status" in lines[1:]
    assert "reconcile_third_party_orders_csv" in lines[1:]
