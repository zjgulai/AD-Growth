import asyncio
from pathlib import Path
from ad_growth.classifier import HighThroughputAdClassifier, deduplicate_creative_variants
from ad_growth.ingestors import load_seed_csv, parse_csv_content
from ad_growth.schema import AdRawRecord
from ad_growth.storage import AdGrowthStore


def test_csv_ingestor_supports_meta_export_aliases():
    csv_sample = (
        "ad_archive_id,page_name,active_days,collation_count,link_title,ad_creative_body,video_url,link_url\n"
        "9901,Momcozy,60,4,Pain-Free Flange,Soft silicone comfort,https://cdn.example.com/m5.mp4,https://momcozy.com/m5\n"
    )
    rows = parse_csv_content(csv_sample)
    assert len(rows) == 1
    assert rows[0].ad_id == "9901"
    assert rows[0].brand == "Momcozy"
    assert rows[0].days_active == 60
    assert rows[0].variant_count == 4
    assert rows[0].media_url == "https://cdn.example.com/m5.mp4"


def test_ab_variant_deduplication_folds_counts_and_max_days():
    ads = [
        AdRawRecord(
            ad_id="A1",
            brand="Momcozy",
            days_active=20,
            variant_count=2,
            headline="Zero Flange Pain DoubleFit Silicone Comfort",
            body_copy="Over 500,000 moms switched to Momcozy M5 wearable breast pump",
        ),
        AdRawRecord(
            ad_id="A2",
            brand="Momcozy",
            days_active=75,
            variant_count=4,
            headline="Zero Flange Pain DoubleFit Silicone Comfort",
            body_copy="Over 500,000 moms switched to Momcozy M5 wearable breast pump!",
        ),
        AdRawRecord(
            ad_id="B1",
            brand="Eufy",
            days_active=30,
            variant_count=1,
            headline="Zero Flange Pain DoubleFit Silicone Comfort",
            body_copy="Over 500,000 moms switched to Momcozy M5 wearable breast pump",
        ),
    ]
    unique_ads, saved = deduplicate_creative_variants(ads)
    assert len(unique_ads) == 2
    assert saved == 1
    mc = next(a for a in unique_ads if a.brand == "Momcozy")
    assert mc.variant_count == 6
    assert mc.days_active == 75


def test_16d_maternal_leak_and_fda_detection_plus_duckdb_whitespace(tmp_path: Path):
    records = load_seed_csv()
    clf = HighThroughputAdClassifier()
    clf.client = None

    rows, telemetry = asyncio.run(clf.classify_batch(records))
    assert telemetry.unique_analyzed_ads == 25
    assert telemetry.typed_judgements == 25 * 16

    by_id = {r.raw.ad_id: r for r in rows}
    assert by_id["MC-002"].judgement.message_match == "BREAKS_INSURANCE_PATH"
    assert by_id["EF-005"].judgement.claim_risk == "high_fda_medical_risk"
    assert by_id["EF-005"].judgement.pain_point_cluster == "cold_shield_heating"
    assert by_id["MD-005"].judgement.message_match == "DEAD_LINK"

    store = AdGrowthStore(db_path=str(tmp_path / "ci_test.duckdb"))
    store.save_batch(rows, telemetry, replace=True)

    mismatches = store.get_mismatches()
    assert len(mismatches) >= 5
    assert mismatches[0]["brand"] == "Momcozy"

    ws = store.discover_whitespace()
    assert len(ws) > 0
    assert ws[0]["opportunity_score"] >= ws[-1]["opportunity_score"]

    brief = store.generate_counter_brief("Eufy", "cold_shield_heating")
    assert "Momcozy" in brief["momcozy_hero_sku"]
    assert "fda_compliance_guardrail" in brief
