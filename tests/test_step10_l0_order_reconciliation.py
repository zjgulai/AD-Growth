import json
from pathlib import Path
from ad_growth.decision_engine import generate_8gate_five_part_tickets
from ad_growth.order_reconciler import (
    build_live_l0_health,
    parse_third_party_orders_csv,
    reconcile_meta_vs_real_orders,
)
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_shopify_healthy_summary_passes_g2_gate(tmp_path: Path):
    # Default Momcozy snapshot has 8 + 162 + 8 + 2 + 10 = 190 Meta attributed conversions
    # Healthy Shopify CSV has 178 net paid orders (Top 'Total' row stripped) -> |190-178|/178 = 6.74% (<= 20% GREEN)
    raw = (REPO_ROOT / "data" / "sample_shopify_orders_healthy.csv").read_bytes()
    snap = parse_third_party_orders_csv(raw, filename="sample_shopify_orders_healthy.csv")
    assert snap["platform"] == "shopify"
    assert snap["summary_rows_skipped"] == 1
    assert snap["real_orders_count"] == 178

    rec = reconcile_meta_vs_real_orders(snap)
    assert rec["meta_orders_count"] == 190
    assert rec["order_discrepancy_pct"] == 6.74
    assert rec["g2_status"] == "G2_HEALTHY"
    assert rec["p0_halt_triggered"] is False

    store = AdGrowthStore(db_path=str(tmp_path / "g2_ok.duckdb"))
    store.save_l0_reconciliation(rec)
    health, live_rec = build_live_l0_health(store)
    assert live_rec is not None
    diag = generate_8gate_five_part_tickets(l0_health=health)
    assert diag["l0_gate"]["p0_halt"] is False


def test_shopify_detail_dedup_excludes_cancelled_and_triggers_overreport_p0_halt(tmp_path: Path):
    # sample_shopify_orders_broken_g2.csv has:
    # #MC2001 (2 line items -> 1 order, facebook), #MC2002 (instagram), #MC2003 (meta), #MC2004 (fb), #MC2005 (facebook)
    # #MC2006 (refunded -> excluded), #MC2007 (cancelled_at -> excluded), #MC2008 (google_organic -> excluded by auto UTM!)
    raw = (REPO_ROOT / "data" / "sample_shopify_orders_broken_g2.csv").read_bytes()
    snap = parse_third_party_orders_csv(raw, filename="sample_shopify_orders_broken_g2.csv")
    assert snap["parse_mode"] == "order_detail_dedup"
    assert snap["multi_line_items_deduped"] == 1
    assert snap["cancelled_or_refunded_excluded"] == 2
    assert snap["store_total_paid_orders"] == 6
    assert snap["effective_scope"] == "auto_meta_utm_filtered"
    assert snap["real_orders_count"] == 5

    rec = reconcile_meta_vs_real_orders(snap)
    assert rec["direction"] == "META_OVER_REPORTING"
    assert rec["order_discrepancy_pct"] > 30.0
    assert rec["p0_halt_triggered"] is True

    store = AdGrowthStore(db_path=str(tmp_path / "g2_halt.duckdb"))
    store.save_l0_reconciliation(rec)
    health, _ = build_live_l0_health(store)
    diag = generate_8gate_five_part_tickets(l0_health=health)
    assert diag["l0_gate"]["p0_halt"] is True
    assert len(diag["tickets"]) == 1
    assert diag["tickets"][0]["automation_level"] == "L1_FREEZE_ALL_WRITES"


def test_amazon_chinese_gb18030_business_report_triggers_underreport_p0_halt():
    zh_text = (REPO_ROOT / "data" / "sample_amazon_orders_broken_g2.csv").read_text(encoding="utf-8")
    snap = parse_third_party_orders_csv(zh_text.encode("gb18030"), filename="amz_cn_biz.csv")
    assert snap["platform"] == "amazon"
    assert snap["encoding_used"] == "gb18030"
    assert snap["summary_rows_skipped"] == 1
    assert snap["real_orders_count"] == 340

    # Meta 190 vs Amazon 340 -> |190-340|/340 = 44.12% (> 30% -> P0_HALT, META_UNDER_REPORTING)
    rec = reconcile_meta_vs_real_orders(snap)
    assert rec["direction"] == "META_UNDER_REPORTING"
    assert rec["order_discrepancy_pct"] == 44.12
    assert rec["p0_halt_triggered"] is True


def test_mcp_reconcile_third_party_orders_csv_tool():
    from mcp_server import reconcile_third_party_orders_csv, run_g0_g8_eight_gate_diagnosis

    broken_csv = str(REPO_ROOT / "data" / "sample_shopify_orders_broken_g2.csv")
    try:
        res = json.loads(reconcile_third_party_orders_csv(csv_path=broken_csv))
        assert res["status"] == "reconciled"
        assert res["reconciliation"]["p0_halt_triggered"] is True
        assert res["l0_gate"]["p0_halt"] is True

        # Subsequent diagnosis call automatically stays frozen by persisted real G2 discrepancy!
        diag = json.loads(run_g0_g8_eight_gate_diagnosis())
        assert diag["l0_gate"]["p0_halt"] is True
        assert diag["tickets"][0]["priority"] == "P0_CIRCUIT_BREAKER"
    finally:
        cleared = json.loads(reconcile_third_party_orders_csv(reset=True))
        assert cleared["status"] == "cleared_to_default_l0"



def test_mixed_currency_order_csv_rejected():
    import pytest
    mixed = b"Name,Financial Status,Currency,Total\n#MC1,paid,USD,100\n#MC2,paid,CNY,700\n"
    with pytest.raises(ValueError, match="混用多种币种"):
        parse_third_party_orders_csv(mixed, filename="mixed.csv")



def test_orders_upload_api_rejects_non_csv_and_oversize():
    from fastapi.testclient import TestClient
    from app import app

    client = TestClient(app)
    bad_ext = client.post("/api/upload-orders-csv", files={"file": ("orders.txt", b"Name,Total\n#1,10\n", "text/plain")})
    assert bad_ext.status_code == 400
    assert ".csv" in bad_ext.json()["error"]

    oversized = client.post("/api/upload-orders-csv", files={"file": ("orders.csv", b"x" * (10 * 1024 * 1024 + 1), "text/csv")})
    assert oversized.status_code == 400
    assert "10MB" in oversized.json()["error"]



def test_reconciliation_recomputes_when_meta_ads_change(tmp_path: Path):
    from dataclasses import replace
    from ad_growth.decision_engine import DEFAULT_MOMCOZY_ACCOUNT_SNAPSHOT

    raw = (REPO_ROOT / "data" / "sample_shopify_orders_broken_g2.csv").read_bytes()
    snap = parse_third_party_orders_csv(raw, filename="sample_shopify_orders_broken_g2.csv")
    initial_rec = reconcile_meta_vs_real_orders(snap)
    assert initial_rec["meta_orders_count"] == 190
    assert initial_rec["p0_halt_triggered"] is True

    store = AdGrowthStore(db_path=str(tmp_path / "g2_dynamic.duckdb"))
    store.save_l0_reconciliation(initial_rec)
    one_ad = replace(DEFAULT_MOMCOZY_ACCOUNT_SNAPSHOT[0], conversions=5, revenue_usd=1099.95)
    store.save_meta_performance_ads([one_ad], {"mode": "test_dynamic_meta"})

    health, live_rec = build_live_l0_health(store)
    assert live_rec is not None
    assert live_rec["meta_orders_count"] == 5
    assert live_rec["order_discrepancy_pct"] == 0.0
    assert live_rec["p0_halt_triggered"] is False
    assert health.order_discrepancy_pct == 0.0
