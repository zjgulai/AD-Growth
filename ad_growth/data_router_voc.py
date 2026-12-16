"""Social-video VoC normalization and zero-cost ingestion adapter for the executable data router."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

_REPLAY_SOCIAL_VOC: list[dict[str, Any]] = [
    {"source": "youtube", "title": "Eufy S1 Pro honest review - the leaking is real", "body": "every time i bend over to pick up the diaper bag it leaks, ruined two work blouses already. dm me @pumpingmomma if you found a fix", "competitor": "Eufy", "product_name": "S1 Pro", "market": "NA"},
    {"source": "youtube", "title": "Noise test during zoom calls", "body": "the motor whine is super awkward on zoom calls, my coworkers definitely heard it. i hate pumping at the office now, awful experience", "competitor": "Eufy", "product_name": "S1 Pro", "market": "NA"},
    {"source": "reddit", "title": "S1 Pro parts washing nightmare", "body": "the worst part: seven tiny parts to wash at 3am, the flange seams trap milk residue. terrible design. emailed me at tiredmomma2026@gmail.com if you want my cleaning spreadsheet", "competitor": "Eufy", "product_name": "S1 Pro", "market": "NA"},
    {"source": "reddit", "title": "Heating issue after 20 minutes", "body": "the shield gets uncomfortably warm after 15-20 min sessions, skin redness twice this week. so disappointed, seriously regret buying", "competitor": "Eufy", "product_name": "S1 Pro", "market": "NA"},
    {"source": "reddit", "title": "Suction drops mid-session", "body": "suction randomly drops halfway and i have to reseat everything, motor seems weaker after 2 months. worst purchase this year, call me 415-555-0132 for details", "competitor": "Eufy", "product_name": "S1 Pro", "market": "NA"},
    {"source": "youtube", "title": "Honestly love mine", "body": "works great for me, no complaints at all after three months", "competitor": "Eufy", "product_name": "S1 Pro", "market": "NA"},
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_social_voc_rows(items: list[dict[str, Any]], source: str) -> list[dict[str, Any]]:
    """Map social content (YT transcript segments/comments, Reddit posts) into voc canonical rows."""
    rows = []
    for idx, item in enumerate(items, start=1):
        body = str(item.get("body") or item.get("text") or item.get("content") or "").strip()
        title = str(item.get("title") or "").strip()
        if not body and not title:
            continue
        rows.append({
            "review_id": str(item.get("review_id") or f"{source}-{idx}"),
            "competitor": str(item.get("competitor") or "unknown"),
            "product_name": str(item.get("product_name") or "unknown"),
            "source": source, "rating": str(item.get("rating") or ""),
            "review_date": str(item.get("review_date") or ""),
            "title": title, "body": body or title,
            "verified_purchase": "", "market": str(item.get("market") or "NA"),
        })
    return rows


async def ingest_free_youtube_reddit_to_voc_pack(store: Any, topic_or_competitor: str, market: str = "NA", channel: str = "shopify_dtc") -> dict[str, Any]:
    """Zero-cost maternal loop: force maxCost=0 collection, normalize rows, reuse voc_miner downstream."""
    from ad_growth import data_router as router
    from ad_growth.voc_miner import parse_competitor_reviews_rows

    collections = []
    for explicit in ("monid_sft_youtube", "monid_sft_reddit"):
        collections.append(await router.execute_routed_collection(store, "social_video_voc", topic_or_competitor, market, max_cost_usd=0.0, connector_id=explicit))
    blocked = next((c for c in collections if c["status"] != "COMPLETED"), None)
    collections = [c for c in collections if c["status"] == "COMPLETED"]
    if not collections:
        return {"status": (blocked or {}).get("status") or "BLOCKED", "blocker": (blocked or {}).get("blocker") or "", "charged_data_api_cost_usd": 0.0, "generated_at": _now_iso()}
    source_items: list[dict[str, Any]] = []
    total_cost = 0.0
    trace: list[dict[str, Any]] = []
    provider_modes = set()
    for c in collections:
        source_items.extend(c.get("rows") or [])
        total_cost += float(c.get("charged_data_api_cost_usd") or 0.0)
        trace.extend(c.get("waterfall_trace") or [])
        provider_modes.add(str(c.get("provider_mode") or ""))
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in source_items:
        for row in router.normalize_social_voc_rows([item], str(item.get("source") or "youtube")):
            sig = (row["source"], row["title"][:80] + row["body"][:80])
            if sig in seen:
                continue
            seen.add(sig)
            rows.append(row)
    for row in rows:
        if row["competitor"] == "unknown":
            row["competitor"] = topic_or_competitor.split()[0].title() if topic_or_competitor else "Eufy"
        if row["product_name"] == "unknown":
            row["product_name"] = topic_or_competitor
        row["market"] = market
    voc_result = parse_competitor_reviews_rows(rows, channel=channel)
    return {
        "status": "COMPLETED", "charged_data_api_cost_usd": total_cost,
        "provider_mode": "+".join(sorted(m for m in provider_modes if m)), "collection_run_id": collections[0].get("run_id"),
        "normalized_social_rows": len(rows), "voc_result": voc_result,
        "summary": voc_result.get("summary"), "counter_packs": voc_result.get("counter_packs"),
        "waterfall_trace": trace,
        "cost_receipt": {"data_api_cost_usd": total_cost, "zero_cost_lock_enforced": True},
        "decision_support_only": True, "auto_write_allowed": False, "generated_at": _now_iso(),
    }
