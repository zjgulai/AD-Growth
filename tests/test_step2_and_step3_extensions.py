import asyncio
from pathlib import Path
from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.ingestors import load_seed_csv
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.notifier import GrowthAlertNotifier, compute_dingtalk_sign, compute_feishu_sign
from ad_growth.schema import AdRawRecord
from ad_growth.storage import AdGrowthStore


def test_multimodal_disk_cache_and_fallback(tmp_path: Path):
    enricher = MultimodalEnricher(cache_dir=str(tmp_path / "mm_cache"))
    enricher.client = None

    rec = AdRawRecord(
        ad_id="MM-01",
        brand="Eufy",
        media_type="video",
        headline="98F Warmth Boosts Letdown",
        media_url="https://cdn.example.com/eufy_heatflow_demo.mp4",
        visual_notes="",
    )
    first = asyncio.run(enricher.enrich_record(rec))
    assert "0-3s Hook" in first.visual_notes
    assert enricher.cache_hits == 0

    rec_again = AdRawRecord(
        ad_id="MM-02",
        brand="Eufy",
        media_type="video",
        headline="98F Warmth Boosts Letdown",
        media_url="https://cdn.example.com/eufy_heatflow_demo.mp4",
        visual_notes="",
    )
    second = asyncio.run(enricher.enrich_record(rec_again))
    assert second.visual_notes == first.visual_notes
    assert enricher.cache_hits == 1


def test_feishu_and_dingtalk_signatures_and_dry_run_card(tmp_path: Path):
    f_sign = compute_feishu_sign(1700000000, "feishu_secret_demo")
    d_sign = compute_dingtalk_sign(1700000000000, "SEC_dingtalk_demo")
    assert len(f_sign) > 20
    assert len(d_sign) > 20

    store = AdGrowthStore(db_path=str(tmp_path / "notify_test.duckdb"))
    clf = HighThroughputAdClassifier()
    clf.client = None
    rows, tel = asyncio.run(clf.classify_batch(load_seed_csv()))
    store.save_batch(rows, tel, replace=True)

    notifier = GrowthAlertNotifier(store)
    report = asyncio.run(notifier.push_alert(dry_run=True))
    assert report["dry_run"] is True
    assert report["summary"]["momcozy_p0_leaks"] >= 2
    assert report["feishu_card"]["msg_type"] == "interactive"
    assert report["dingtalk_card"]["msgtype"] == "markdown"
