import asyncio
import json
from pathlib import Path
from ad_growth.category_streamer import stream_category_steal_events
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.decision_engine import (
    TrackingHealthL0,
    generate_8gate_five_part_tickets,
    schedule_80_20_testing_slots,
)
from ad_growth.economics import compute_aggregate_roas, evaluate_sku_economics_gate
from ad_growth.ingestors import load_seed_csv
from ad_growth.kb_bridge import propose_knowledge_card_to_staging, validate_ad_agent_card
from ad_growth.storage import AdGrowthStore


def test_roas_sum_iron_law_and_tiktok_margin_and_inventory_locks():
    # SUM(sales) / SUM(ABS(cost)) = (400 + 200) / (100 + 200) = 2.0 (NOT average of 4.0 and 1.0 = 2.5!)
    assert compute_aggregate_roas([400.0, 200.0], [100.0, -200.0]) == 2.0

    # M5 on TikTok Shop has 16.7% baseline net margin (< 20% OGSM redline) -> must trigger margin_locked
    m5_tt = evaluate_sku_economics_gate("M5", "tiktok_shop")
    assert m5_tt["margin_locked"] is True
    assert m5_tt["gate_passed"] is False
    assert "FORBID PRICE DISCOUNT" in m5_tt["prescribed_pivot"]

    # S12_PRO has 87.5% inventory (< 90% Amazon safety floor) -> must trigger inventory_locked
    s12_amz = evaluate_sku_economics_gate("S12_PRO", "amazon_halo")
    assert s12_amz["inventory_locked"] is True
    assert s12_amz["gate_passed"] is False

    # M9 on Shopify DTC passes all gates and exposes both Exec USD and CEO RMB calibers
    m9_dtc = evaluate_sku_economics_gate("M9", "shopify_dtc")
    assert m9_dtc["gate_passed"] is True
    assert m9_dtc["caliber_ceo_rmb"]["ltv_compliant"] is True


def test_tcpl_80_20_slot_scheduler_and_p0_halt_and_8gate_tickets():
    plan = schedule_80_20_testing_slots(total_daily_budget_usd=1500.0, sku_code="M9", channel="shopify_dtc", active_testing_ads=1)
    assert plan["budget_split"]["scaling_80_daily_usd"] == 1200.0
    assert plan["budget_split"]["testing_20_daily_usd"] == 300.0
    assert plan["slot_math"]["max_testing_slots"] >= 1
    assert plan["slot_math"]["day7_fair_share_min_spend_usd"] > 0

    # Normal L0 health -> evaluates individual ads & locks MC-007-NEW (<50 conv learning + <24h cooldown)
    normal = generate_8gate_five_part_tickets(daily_budget_usd=1500.0)
    assert normal["l0_gate"]["p0_halt"] is False
    by_ad = {t["ad_id"]: t for t in normal["tickets"]}
    assert by_ad["MC-007-NEW"]["priority"] == "LOCKED_LEARNING_GUARD"
    assert by_ad["MC-007-NEW"]["safety_gate_passed"] is False
    assert by_ad["MC-002"]["priority"] == "P0_L4_FUNNEL_LEAK"
    assert by_ad["MC-001"]["priority"] == "P1_L3_CREATIVE_FATIGUE"
    assert "FORBID editing live ad" in by_ad["MC-001"]["five_part_contract"]["4_smallest_action"]

    # Broken L0 tracking (Purchase EQ = 2.5 < 4.0) -> triggers P0-HALT freezing all ad writes!
    broken = generate_8gate_five_part_tickets(l0_health=TrackingHealthL0(purchase_eq=2.5, report_delay_hours=8.0))
    assert broken["l0_gate"]["p0_halt"] is True
    assert len(broken["tickets"]) == 1
    assert broken["tickets"][0]["automation_level"] == "L1_FREEZE_ALL_WRITES"


def test_ad_agent_9_field_staging_bridge_and_category_sse_stream(tmp_path: Path):
    store = AdGrowthStore(db_path=str(tmp_path / "v3.duckdb"))
    clf = HighThroughputAdClassifier()
    clf.client = None
    rows, tel = asyncio.run(clf.classify_batch(load_seed_csv()))
    store.save_batch(rows, tel, replace=True)

    staged = propose_knowledge_card_to_staging(store=store, competitor="Eufy", staging_dir=str(tmp_path / "staging"))
    assert staged["kb_audit_passed"] is True
    assert staged["kb_audit_errors"] == []
    assert validate_ad_agent_card(staged["card_markdown_preview"])["passed"] is True

    # Idempotency check: second call hits content-hash lock
    staged_again = propose_knowledge_card_to_staging(store=store, competitor="Eufy", staging_dir=str(tmp_path / "staging"))
    assert staged_again["status"] == "idempotent_hit"

    # Real-time SSE streamer check
    async def _collect_stream():
        pkts = []
        async for chunk in stream_category_steal_events(mode="seed", pace_ms=0):
            if chunk.startswith("data: "):
                pkts.append(json.loads(chunk[6:].strip()))
        return pkts

    events = asyncio.run(_collect_stream())
    assert events[0]["type"] == "init"
    assert events[-1]["type"] == "complete"
    assert events[-1]["completed"] == 25
    assert any(e.get("ad", {}).get("tile_state") == "leak" for e in events if e["type"] == "ad_judged")
