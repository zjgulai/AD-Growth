"""
Momcozy AD-Growth v3.1 Dual-Brain MCP Server (Claude Desktop / Cursor Ready)
Exposes 11 tools uniting Right-Brain Competitor Intelligence + Left-Brain Meta CSV G0-G8 Diagnostics.
"""
from dataclasses import asdict
import json
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.config import settings
from ad_growth.decision_engine import (
    TrackingHealthL0,
    generate_8gate_five_part_tickets,
    schedule_80_20_testing_slots,
)
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.ingestors import fetch_apify_brand_ads, load_seed_csv, parse_csv_content
from ad_growth.kb_bridge import propose_knowledge_card_to_staging
from ad_growth.meta_csv_parser import MAX_META_CSV_BYTES, parse_meta_ads_manager_csv
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.storage import AdGrowthStore

mcp = FastMCP("Momcozy-AD-Growth-v3.1")
store = AdGrowthStore()
classifier = HighThroughputAdClassifier()
enricher = MultimodalEnricher()
notifier = GrowthAlertNotifier(store)


@mcp.tool()
def import_meta_ads_manager_csv(csv_path: str, daily_budget_usd: float = 1500.0) -> str:
    """
    [AD-Agent Left-Brain] Import a real Meta Ads Manager exported CSV file (supports English & Chinese headers,
    UTF-8-BOM/GB18030, USD/CNY/HKD auto-currency conversion, summary-row filtering, and By-Day aggregation),
    persist into DuckDB, and output full G0-G8 8-Gate Five-Part Action Tickets.
    """
    target = Path(csv_path).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError("Only .csv Meta Ads Manager exports may be imported")
    if not target.is_file():
        raise ValueError(f"CSV file not found: {target}")
    if target.stat().st_size > MAX_META_CSV_BYTES:
        raise ValueError("Meta CSV exceeds the 10MB safety limit; split the export by date range")
    perf_rows, report = parse_meta_ads_manager_csv(
        raw_bytes_or_text=target.read_bytes(),
        filename=target.name,
        existing_message_match_map=store.lookup_message_match_map(),
        historical_peak_ctr_map=store.lookup_historical_peak_ctr_map(),
    )
    report_dict = {"mode": "uploaded_meta_csv", **asdict(report)}
    store.save_meta_performance_ads(perf_rows, report_dict)
    diag = generate_8gate_five_part_tickets(
        ads=perf_rows,
        daily_budget_usd=daily_budget_usd,
        data_source_meta=report_dict,
    )
    return json.dumps({"import_report": report_dict, "diagnosis": diag}, ensure_ascii=False, indent=2)


@mcp.tool()
async def ingest_and_analyze_ads(source: str = "seed_csv", csv_path_or_brands: str = "") -> str:
    """Run multimodal enrichment + 16-dimension maternal competitor ad breakdown."""
    if source == "csv_file" and csv_path_or_brands:
        records = parse_csv_content(Path(csv_path_or_brands).read_text(encoding="utf-8"))
    elif source == "apify_live":
        brands = [b.strip() for b in (csv_path_or_brands or "Momcozy,Eufy,Elvie,Medela,Spectra").split(",") if b.strip()]
        records = await fetch_apify_brand_ads(brands, settings.apify_api_token)
    else:
        records = load_seed_csv()
    enriched = await enricher.enrich_batch(records)
    rows, telemetry = await classifier.classify_batch(enriched)
    store.save_batch(rows, telemetry, replace=True)
    return json.dumps(telemetry.__dict__, ensure_ascii=False, indent=2)


@mcp.tool()
def check_sku_profit_and_inventory_gate(
    sku_code: str = "M5",
    channel: str = "tiktok_shop",
    proposed_discount_pct: float = 0.0,
) -> str:
    """
    [AD-Agent Left-Brain] Check Momcozy SKU gross margin redlines (e.g. TikTok >=20% & ROAS >=8.0),
    Amazon 90% inventory stockout lock, and C1-C23 Dual-Caliber (Exec USD vs CEO RMB) unit economics.
    """
    return json.dumps(evaluate_sku_economics_gate(sku_code, channel, proposed_discount_pct), ensure_ascii=False, indent=2)


@mcp.tool()
def plan_tcpl_80_20_testing_slots(
    total_daily_budget_usd: float = 1500.0,
    sku_code: str = "M9",
    channel: str = "shopify_dtc",
    active_testing_ads: int = 2,
) -> str:
    """
    [AD-Agent Left-Brain] Calculate 80/20 Scaling-Testing budget split, max concurrent Testing slots
    floor((Testing*14)/(2*TCPL)), Day 7 Fair Share kill threshold, and slot-ranked counter-creative queue.
    """
    persisted_ads, _ = store.load_meta_performance_ads()
    active_cnt = (
        sum(1 for a in persisted_ads if a.campaign_role == "testing_20")
        if persisted_ads is not None
        else active_testing_ads
    )
    plan = schedule_80_20_testing_slots(
        total_daily_budget_usd=total_daily_budget_usd,
        sku_code=sku_code,
        channel=channel,
        active_testing_ads=active_cnt,
        whitespace_opportunities=store.discover_whitespace(),
    )
    return json.dumps(plan, ensure_ascii=False, indent=2)


@mcp.tool()
def run_g0_g8_eight_gate_diagnosis(daily_budget_usd: float = 1500.0, simulate_p0_halt: bool = False) -> str:
    """
    [AD-Agent Left-Brain] Run G0-G8 funnel tree + 8 write-safety gates (<50 conv sample lock, 24h-72h cooldown,
    p0-halt circuit breaker) on uploaded Meta Ads Manager data (or the default snapshot), then output standardized Five-Part Action Tickets.
    """
    health = TrackingHealthL0(report_delay_hours=7.5, purchase_eq=3.1) if simulate_p0_halt else TrackingHealthL0()
    persisted_ads, audit_meta = store.load_meta_performance_ads()
    return json.dumps(
        generate_8gate_five_part_tickets(
            ads=persisted_ads,
            l0_health=health,
            daily_budget_usd=daily_budget_usd,
            data_source_meta=audit_meta,
        ),
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def propose_winning_card_to_ad_agent_staging(competitor: str = "Eufy") -> str:
    """
    [AD-Agent Governance Bridge] Distill verified maternal counter-strategy into a 9-field Frontmatter
    Markdown card + Ontology JSON passing kb_audit.py checks, staged safely in data/ad_agent_staging/.
    """
    return json.dumps(propose_knowledge_card_to_staging(store=store, competitor=competitor), ensure_ascii=False, indent=2)


@mcp.tool()
async def enrich_video_or_image_ad(media_url: str, media_type: str = "video", context_hint: str = "") -> str:
    """Extract 0.5s/1.5s/2.8s keyframes + 15s audio via FFmpeg and summarize via Gemini Vision."""
    return json.dumps(await enricher.inspect_media(media_url, media_type, context_hint), ensure_ascii=False, indent=2)


@mcp.tool()
def audit_landing_page_mismatches(brand: str = "all") -> str:
    """Audit landing page leaks (BREAKS_INSURANCE_PATH, BREAKS_OFFER, DEAD_LINK) & FDA risks."""
    return json.dumps(store.get_mismatches(brand=brand), ensure_ascii=False, indent=2)


@mcp.tool()
def compare_maternal_brands(brand_a: str = "Momcozy", brand_b: str = "Eufy") -> str:
    """Compare longevity-weighted maternal strategy fingerprints between two brands."""
    return json.dumps(
        {"brand_a": store.get_brand_fingerprint(brand_a), "brand_b": store.get_brand_fingerprint(brand_b)},
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
def discover_category_whitespace() -> str:
    """Rank high-longevity competitor PainPoint x Persona cells where Momcozy is under-indexed."""
    return json.dumps(store.discover_whitespace(), ensure_ascii=False, indent=2)


@mcp.tool()
async def push_feishu_dingtalk_alert(dry_run: bool = False) -> str:
    """Push or preview signed interactive ROAS leak & evergreen radar cards to Feishu/DingTalk."""
    return json.dumps(await notifier.push_alert(dry_run=dry_run), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    mcp.run()
