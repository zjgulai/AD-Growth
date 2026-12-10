"""
Momcozy AD-Growth v2.1 MCP Server (Claude Desktop / Cursor Ready)
Exposes 7 high-leverage maternal ad intelligence, multimodal video perception & Feishu/DingTalk alerting tools.
"""
import json
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.config import settings
from ad_growth.ingestors import fetch_apify_brand_ads, load_seed_csv, parse_csv_content
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.storage import AdGrowthStore

mcp = FastMCP("Momcozy-AD-Growth")
store = AdGrowthStore()
classifier = HighThroughputAdClassifier()
enricher = MultimodalEnricher()
notifier = GrowthAlertNotifier(store)


@mcp.tool()
async def ingest_and_analyze_ads(source: str = "seed_csv", csv_path_or_brands: str = "") -> str:
    """
    Run full multimodal enrichment + 16-dimension maternal ad intelligence pipeline.
    - source='seed_csv': runs built-in 5-brand benchmark (Momcozy, Eufy, Elvie, Medela, Spectra).
    - source='csv_file': pass local file path in csv_path_or_brands.
    - source='apify_live': pass comma-separated brand names in csv_path_or_brands.
    """
    if source == "csv_file" and csv_path_or_brands:
        records = parse_csv_content(Path(csv_path_or_brands).read_text(encoding="utf-8"))
    elif source == "apify_live":
        brands = [
            b.strip() for b in (csv_path_or_brands or "Momcozy,Eufy,Elvie,Medela,Spectra").split(",") if b.strip()
        ]
        records = await fetch_apify_brand_ads(brands, settings.apify_api_token)
    else:
        records = load_seed_csv()

    enriched = await enricher.enrich_batch(records)
    rows, telemetry = await classifier.classify_batch(enriched)
    store.save_batch(rows, telemetry, replace=True)
    return json.dumps(telemetry.__dict__, ensure_ascii=False, indent=2)


@mcp.tool()
async def enrich_video_or_image_ad(media_url: str, media_type: str = "video", context_hint: str = "") -> str:
    """
    Extract first-3-second hook keyframes (0.5s, 1.5s, 2.8s) + 15s audio transcript via FFmpeg
    and compress into a factual maternal visual digest via Gemini Vision.
    """
    digest = await enricher.inspect_media(media_url=media_url, media_type=media_type, context_hint=context_hint)
    return json.dumps(digest, ensure_ascii=False, indent=2)


@mcp.tool()
def audit_landing_page_mismatches(brand: str = "all") -> str:
    """
    Surface active ads suffering from Landing Page Mismatches (BREAKS_INSURANCE_PATH, BREAKS_OFFER,
    BREAKS_PAIN_POINT, DEAD_LINK) or High FDA Medical Claim Risk, ordered with Momcozy leaks first.
    """
    return json.dumps(store.get_mismatches(brand=brand), ensure_ascii=False, indent=2)


@mcp.tool()
def compare_maternal_brands(brand_a: str = "Momcozy", brand_b: str = "Eufy") -> str:
    """
    Head-to-head longevity-weighted strategy fingerprint across Pain Points, Hooks, Creative Formats,
    and Aeroflow/FSA Insurance levers between two maternal brands.
    """
    comparison = {
        "brand_a": store.get_brand_fingerprint(brand_a, weighted=True),
        "brand_b": store.get_brand_fingerprint(brand_b, weighted=True),
    }
    return json.dumps(comparison, ensure_ascii=False, indent=2)


@mcp.tool()
def discover_category_whitespace() -> str:
    """
    Discover mathematical white-space opportunities where competitors have proven evergreen longevity
    (>=45d active) while Momcozy share is under-indexed.
    """
    return json.dumps(store.discover_whitespace(), ensure_ascii=False, indent=2)


@mcp.tool()
def generate_momcozy_counter_brief(competitor: str = "Eufy", pain_point: str = "") -> str:
    """
    Generate an actionable Momcozy counter-creative brief (first 3s visual hook, voiceover,
    landing page match requirement, and FDA compliance guardrail) against a competitor's winning cluster.
    """
    return json.dumps(
        store.generate_counter_brief(competitor=competitor, pain_point=pain_point or None),
        ensure_ascii=False,
        indent=2,
    )


@mcp.tool()
async def push_feishu_dingtalk_alert(dry_run: bool = False) -> str:
    """
    Push or preview interactive ROAS leak tickets & competitor evergreen radar cards to Feishu and DingTalk.
    """
    report = await notifier.push_alert(dry_run=dry_run)
    return json.dumps(report, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    mcp.run()
