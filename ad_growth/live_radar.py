"""Entry-C micro-cost live competitor radar with a two-stage metadata-to-deep-dive cost funnel."""
from __future__ import annotations

import ipaddress
import json
import math
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from ad_growth.classifier import _deterministic_maternal_fallback, compute_longevity_tier, compute_signal_weight
from ad_growth.config import settings
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.multi_cut_topology import analyze_multi_cut_topology, build_one_shoot_three_cuts_pack
from ad_growth.runtime_config import runtime_config
from ad_growth.schema import AdRawRecord
from ad_growth.security import safe_fetch_bytes, validate_public_http_url

ENTRY_C_PROVIDERS = {"auto", "scrapecreators", "tikhub", "replay", "deterministic_replay"}
_METADATA_HOSTS = {"169.254.0.23", "169.254.169.254", "100.100.100.200"}

_REPLAY_ADS: list[dict[str, Any]] = [
    {"ad_id": "EUFY-HEAT-6S", "brand": "Eufy", "days_active": 62, "variant_count": 5, "media_type": "video", "duration_sec": 6, "aspect_ratio": "9:16", "shoot_group_hint": "thermal-proof", "headline": "Heat-free pumping proof in six seconds", "body_copy": "A thermal camera shows a cooler wearable pumping routine for workdays.", "visual_notes": "thermal camera contrast, office routine, no infant close-up", "cta_text": "Shop Now", "landing_page_url": "https://www.eufy.com/products/wearable-pump", "lp_hero_text": "Wearable pump with heat-management design and clear bundle offer"},
    {"ad_id": "EUFY-HEAT-15S", "brand": "Eufy", "days_active": 61, "variant_count": 4, "media_type": "video", "duration_sec": 15, "aspect_ratio": "1:1", "shoot_group_hint": "thermal-proof", "headline": "Heat-free pumping proof in six seconds", "body_copy": "A thermal camera shows a cooler wearable pumping routine for workdays.", "visual_notes": "same thermal proof cut with creator narration", "cta_text": "Learn More", "landing_page_url": "https://www.eufy.com/products/wearable-pump", "lp_hero_text": "Wearable pump with heat-management design and clear bundle offer"},
    {"ad_id": "EUFY-HEAT-30S", "brand": "Eufy", "days_active": 60, "variant_count": 3, "media_type": "video", "duration_sec": 30, "aspect_ratio": "4:5", "shoot_group_hint": "thermal-proof", "headline": "Heat-free pumping proof in six seconds", "body_copy": "A thermal camera shows a cooler wearable pumping routine for workdays and explains comfort proof.", "visual_notes": "same mother shoot, longer trust cut", "cta_text": "Shop Now", "landing_page_url": "https://www.eufy.com/products/wearable-pump", "lp_hero_text": "Wearable pump with heat-management design and clear bundle offer"},
    {"ad_id": "EUFY-NOISE-TEST", "brand": "Eufy", "days_active": 9, "variant_count": 2, "media_type": "video", "duration_sec": 12, "aspect_ratio": "9:16", "shoot_group_hint": "office-noise", "headline": "Quiet pumping during Zoom calls", "body_copy": "Low-noise routine for returning to work.", "visual_notes": "decibel meter on desk", "cta_text": "Shop Now", "landing_page_url": "https://www.eufy.com/products/quiet-pump", "lp_hero_text": "Quiet wearable pump for work"},
    {"ad_id": "EUFY-LEAK-48D", "brand": "Eufy", "days_active": 48, "variant_count": 3, "media_type": "video", "duration_sec": 15, "aspect_ratio": "9:16", "shoot_group_hint": "bend-over-leak", "headline": "Bend over without spill anxiety", "body_copy": "A parent picks up a diaper bag while wearing a leak-resistant pump.", "visual_notes": "bend-over leak test", "cta_text": "Shop Now", "landing_page_url": "https://www.eufy.com/products/leak-resistant", "lp_hero_text": "Leak-resistant wearable pump with sealed flange"},
    {"ad_id": "ELVIE-SLIM-72D", "brand": "Elvie", "days_active": 72, "variant_count": 6, "media_type": "video", "duration_sec": 18, "aspect_ratio": "9:16", "shoot_group_hint": "slim-office", "headline": "Invisible pumping under a silk blouse", "body_copy": "Slim discreet pumping for office routines.", "visual_notes": "office mirror silhouette", "cta_text": "Learn More", "landing_page_url": "https://www.elvie.com/stride", "lp_hero_text": "Slim discreet pump for work"},
    {"ad_id": "SPECTRA-PARTS-5D", "brand": "Spectra", "days_active": 5, "variant_count": 1, "media_type": "video", "duration_sec": 20, "aspect_ratio": "4:5", "shoot_group_hint": "parts-wash", "headline": "Hospital strength at home", "body_copy": "Many parts shown on the sink after a nighttime session.", "visual_notes": "parts washing sink montage", "cta_text": "Shop Now", "landing_page_url": "https://www.spectrababyusa.com/", "lp_hero_text": "Hospital-grade pump"},
    {"ad_id": "MEDELA-HOSPITAL-90D", "brand": "Medela", "days_active": 90, "variant_count": 4, "media_type": "video", "duration_sec": 30, "aspect_ratio": "4:5", "shoot_group_hint": "hospital-proof", "headline": "Hospital-grade emptying proof", "body_copy": "Clinical suction positioning for exclusive pumping routines.", "visual_notes": "comparison chart and pump motor", "cta_text": "Shop Now", "landing_page_url": "https://www.medela.us/", "lp_hero_text": "Hospital-grade portable pump"},
    {"ad_id": "EUFY-COBRAND-55D", "brand": "Eufy", "days_active": 55, "variant_count": 2, "media_type": "video", "duration_sec": 15, "aspect_ratio": "9:16", "shoot_group_hint": "ibclc-cobrand", "creator_type": "co_branded_creator", "creator_co_branded_handle": "@eufy.lactation.studio", "headline": "IBCLC co-branded pumping routine", "body_copy": "Co-branded educator explains a calm low-noise routine.", "visual_notes": "creator expert collaboration, paid partnership disclosure", "cta_text": "Learn More", "landing_page_url": "https://www.eufy.com/products/wearable-pump", "lp_hero_text": "Eufy wearable pump with educator-led routine"},
    {"ad_id": "EUFY-PRICE-3D", "brand": "Eufy", "days_active": 3, "variant_count": 1, "media_type": "image", "duration_sec": None, "aspect_ratio": "1:1", "shoot_group_hint": "price-offer", "headline": "Limited pump discount", "body_copy": "Short-lived price offer test.", "visual_notes": "static price card", "cta_text": "Shop Now", "landing_page_url": "https://www.eufy.com/products/pump-sale", "lp_hero_text": "Pump sale"},
    {"ad_id": "WILLOW-APP-50D", "brand": "Willow", "days_active": 50, "variant_count": 3, "media_type": "video", "duration_sec": 20, "aspect_ratio": "9:16", "shoot_group_hint": "app-control", "headline": "Control pumping from your phone", "body_copy": "App-controlled pumping while packing a work bag.", "visual_notes": "phone app control close-up", "cta_text": "Shop Now", "landing_page_url": "https://www.willowpump.com/", "lp_hero_text": "App-controlled wearable pump"},
    {"ad_id": "EUFY-EARLY-12D", "brand": "Eufy", "days_active": 12, "variant_count": 1, "media_type": "video", "duration_sec": 8, "aspect_ratio": "9:16", "shoot_group_hint": "comfort-test", "headline": "Soft flange comfort test", "body_copy": "Early comfort experiment.", "visual_notes": "flange macro", "cta_text": "Learn More", "landing_page_url": "https://www.eufy.com/products/comfort-pump", "lp_hero_text": "Comfort pump"},
]

def _target_is_forbidden(raw_target: str) -> bool:
    text = str(raw_target or "").strip().lower()
    if not text:
        return False
    candidate = text if "://" in text else f"https://{text}"
    host = (urllib.parse.urlparse(candidate).hostname or text.split("/")[0]).strip().lower()
    if host in {"localhost", "metadata.google.internal"} or host in _METADATA_HOSTS or host.endswith((".internal", ".local")):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return bool(ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified)
    except ValueError:
        return False


def _brand_hint(target: str) -> str:
    text = str(target or "eufy").strip()
    host = (urllib.parse.urlparse(text if "://" in text else f"https://{text}").hostname or text).lower().removeprefix("www.")
    parts = [x for x in host.split(".") if x]
    stem = parts[-3] if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net"} and len(parts[-1]) == 2 else (parts[-2] if len(parts) >= 2 else (parts[0] if parts else ""))
    aliases = {"eufy": "Eufy", "elvie": "Elvie", "medela": "Medela", "spectra": "Spectra", "spectrababyusa": "Spectra", "willow": "Willow", "willowpump": "Willow", "momcozy": "Momcozy"}
    return aliases.get(stem, stem[:1].upper() + stem[1:] if stem else "Eufy")


def _record(ad: dict[str, Any]) -> AdRawRecord:
    return AdRawRecord(
        ad_id=str(ad.get("ad_id") or "unknown"),
        brand=str(ad.get("brand") or "unknown"),
        days_active=int(ad.get("days_active") or 0),
        variant_count=int(ad.get("variant_count") or 1),
        media_type=str(ad.get("media_type") or "video"),
        media_url=str(ad.get("media_url") or ""),
        headline=str(ad.get("headline") or ""),
        body_copy=str(ad.get("body_copy") or ""),
        cta_text=str(ad.get("cta_text") or "Shop Now"),
        visual_notes=str(ad.get("visual_notes") or ""),
        landing_page_url=str(ad.get("landing_page_url") or ""),
        lp_hero_text=str(ad.get("lp_hero_text") or ""),
    )


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _days_since(start_ts: Any, end_ts: Any = None) -> int:
    try:
        start = float(start_ts or 0)
        if start <= 0:
            return 1
        now = time.time()
        end = min(float(end_ts or now), now)
        return max(1, int(math.ceil((end - start) / 86400)))
    except (TypeError, ValueError):
        return 1


def _first_url(*values: Any) -> str:
    return str(next((x for x in values if isinstance(x, str) and x.startswith("http")), ""))


def _normalize_scrapecreators_ad(item: dict[str, Any], brand: str, idx: int) -> dict[str, Any]:
    snapshot = _as_dict(item.get("snapshot"))
    cards = [x for x in snapshot.get("cards") or [] if isinstance(x, dict)]
    card = cards[0] if cards else {}
    videos = [x for x in snapshot.get("videos") or [] if isinstance(x, dict)]
    video = videos[0] if videos else {}
    body_obj = _as_dict(snapshot.get("body"))
    body_text = str(body_obj.get("text") or "")
    branded_raw = snapshot.get("branded_content")
    branded_item = branded_raw[0] if isinstance(branded_raw, list) and branded_raw else branded_raw
    branded = {"handle": branded_item} if isinstance(branded_item, str) else _as_dict(branded_item)
    branded_handle = str(branded.get("handle") or branded.get("username") or branded.get("page_name") or branded.get("name") or "")
    media_url = _first_url(video.get("video_hd_url"), video.get("video_sd_url"), card.get("video_hd_url"), card.get("video_sd_url"), video.get("video_preview_image_url"), card.get("video_preview_image_url"), card.get("resized_image_url"), card.get("original_image_url"))
    title = str(snapshot.get("title") or card.get("title") or body_text[:100] or item.get("page_name") or f"{brand} ad")
    try:
        total_active = float(item.get("total_active_time") or 0)
    except (TypeError, ValueError):
        total_active = 0.0
    days_active = max(1, int(math.ceil(total_active / 86400))) if total_active > 0 else _days_since(item.get("start_date"), item.get("end_date"))
    return {
        "ad_id": str(item.get("ad_archive_id") or item.get("ad_id") or f"{brand.lower()}-{idx}"),
        "brand": brand, "days_active": days_active,
        "variant_count": int(item.get("collation_count") or 1),
        "media_type": "video" if video or card.get("video_hd_url") or card.get("video_sd_url") else "image",
        "media_url": media_url, "duration_sec": None, "aspect_ratio": "9:16" if media_url else "1:1",
        "shoot_group_hint": str(item.get("collation_id") or ""),
        "headline": title[:180],
        "body_copy": body_text[:1200],
        "visual_notes": str(snapshot.get("link_description") or card.get("link_description") or snapshot.get("caption") or "")[:500],
        "cta_text": str(snapshot.get("cta_text") or card.get("cta_text") or "Shop Now"),
        "landing_page_url": str(snapshot.get("link_url") or card.get("link_url") or item.get("url") or ""),
        "lp_hero_text": "", "creator_type": "co_branded_creator" if branded else "",
        "creator_co_branded_handle": branded_handle, "provider_raw_kind": "scrapecreators_meta_ad_library", "days_active_basis": "meta_total_active_time_or_start_end_epoch",
    }


def _normalize_tikhub_ad(item: dict[str, Any], brand: str, idx: int) -> dict[str, Any]:
    video = _as_dict(item.get("video_info"))
    ads = _as_dict(item.get("ads_info"))
    stats = _as_dict(item.get("statistics"))
    author = _as_dict(item.get("author") or item.get("aweme_author") or ads.get("author"))
    handle = str(author.get("unique_id") or author.get("nickname") or item.get("author_name") or ads.get("author_name") or "")
    desc = str(item.get("desc") or item.get("text") or "")
    is_spark = bool(item.get("ad_format") == 1 or ads.get("is_spark_ads") or ads.get("spark_ads"))
    return {
        "ad_id": str(item.get("id") or item.get("aweme_id") or f"{brand.lower()}-{idx}"),
        "brand": brand, "days_active": _days_since(item.get("create_time")),
        "variant_count": 1, "media_type": "video", "aspect_ratio": "9:16",
        "media_url": _first_url(video.get("cover"), video.get("play_addr"), video.get("download_addr")),
        "duration_sec": video.get("duration"), "shoot_group_hint": str(item.get("group_id") or ""),
        "headline": desc.split("\n", 1)[0][:180] or str(ads.get("advertiser_name") or f"{brand} TikTok ad"),
        "body_copy": desc[:1200],
        "visual_notes": f"likes={stats.get('digg_count', 0)} comments={stats.get('comment_count', 0)} shares={stats.get('share_count', 0)}"[:500],
        "cta_text": str(ads.get("call_to_action") or "Open TikTok"),
        "landing_page_url": str(ads.get("landing_page") or ads.get("landing_page_url") or ""),
        "lp_hero_text": "", "creator_type": "spark_or_co_branded_creator" if is_spark else "",
        "creator_co_branded_handle": handle if is_spark else "", "provider_raw_kind": "tikhub_tiktok_creative_center", "days_active_basis": "material_create_time_proxy_not_verified_active_runtime",
    }


async def _fetch_scrapecreators(brand: str, max_ads: int, market: str) -> tuple[list[dict[str, Any]], int]:
    key = os.getenv("SCRAPECREATORS_API_KEY", "").strip()
    if not key:
        raise ValueError("SCRAPECREATORS_API_KEY is not configured")
    base = os.getenv("SCRAPECREATORS_API_BASE", "https://api.scrapecreators.com").rstrip("/")
    endpoint = f"{base}/v1/facebook/adLibrary/search/ads"
    country = "US" if market == "NA" else "DE"
    rows: list[dict[str, Any]] = []
    cursor = ""
    calls = 0
    max_calls = max(1, math.ceil(max_ads / 10) + 1)
    while len(rows) < max_ads and calls < max_calls:
        params: dict[str, Any] = {"query": brand, "status": "ACTIVE", "country": country, "trim": "true"}
        if cursor:
            params["cursor"] = cursor
        url = f"{endpoint}?{urllib.parse.urlencode(params)}"
        if cursor and len(url) > 1800:
            body, _ = await safe_fetch_bytes(endpoint, headers={"x-api-key": key, "Content-Type": "application/json"}, method="POST", json_payload=params, max_bytes=5 * 1024 * 1024)
        else:
            body, _ = await safe_fetch_bytes(url, headers={"x-api-key": key}, max_bytes=5 * 1024 * 1024)
        calls += 1
        payload = json.loads(body.decode("utf-8"))
        batch = payload.get("searchResults") or payload.get("ads") or payload.get("data") or []
        rows.extend(x if isinstance(x, dict) else {} for x in batch)
        cursor = str(payload.get("cursor") or "")
        if not batch or not cursor:
            break
    return [_normalize_scrapecreators_ad(x, brand, i + 1) for i, x in enumerate(rows[:max_ads])], calls


async def _fetch_tikhub(brand: str, max_ads: int, market: str) -> tuple[list[dict[str, Any]], int]:
    key = os.getenv("TIKHUB_API_KEY", "").strip()
    if not key:
        raise ValueError("TIKHUB_API_KEY is not configured")
    base = os.getenv("TIKHUB_API_BASE", "https://api.tikhub.io").rstrip("/")
    endpoint = f"{base}/api/v1/tiktok/ads/search_ads"
    rows: list[dict[str, Any]] = []
    calls = 0
    page = 1
    has_more = True
    while len(rows) < max_ads and has_more and calls < math.ceil(max_ads / 50) + 1:
        payload_in = {"keyword": brand, "period": 180, "page": page, "limit": min(50, max_ads - len(rows)), "order_by": "likes", "country_code": "US" if market == "NA" else "DE"}
        body, _ = await safe_fetch_bytes(endpoint, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, method="POST", json_payload=payload_in, max_bytes=5 * 1024 * 1024)
        calls += 1
        payload = json.loads(body.decode("utf-8"))
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, dict) and isinstance(data.get("data"), dict):
            data = data["data"]
        batch = (data or {}).get("materials") or payload.get("materials") or []
        rows.extend(x if isinstance(x, dict) else {} for x in batch)
        pagination = _as_dict((data or {}).get("pagination"))
        has_more = bool(pagination.get("has_more")) and bool(batch)
        page += 1
    return [_normalize_tikhub_ad(x, brand, i + 1) for i, x in enumerate(rows[:max_ads])], calls


def _resolve_provider(provider: str) -> str:
    requested = (provider or "auto").strip().lower()
    if requested not in ENTRY_C_PROVIDERS:
        raise ValueError(f"provider must be one of {sorted(ENTRY_C_PROVIDERS)}")
    if requested != "auto":
        return "deterministic_replay" if requested == "replay" else requested
    if os.getenv("SCRAPECREATORS_API_KEY", "").strip():
        return "scrapecreators"
    if os.getenv("TIKHUB_API_KEY", "").strip():
        return "tikhub"
    return "deterministic_replay"


async def _fetch_stage1(provider: str, brand: str, max_ads: int, market: str) -> tuple[list[dict[str, Any]], int, str | None]:
    if provider == "deterministic_replay":
        return list(_REPLAY_ADS), 0, None
    try:
        fetcher = _fetch_scrapecreators if provider == "scrapecreators" else _fetch_tikhub
        rows, calls = await fetcher(brand, max_ads, market)
        return rows, calls, None
    except Exception as exc:
        return list(_REPLAY_ADS), 0, f"{type(exc).__name__}: {exc}"


def _classification(record: AdRawRecord) -> dict[str, Any]:
    judgement = _deterministic_maternal_fallback(record)
    return judgement.model_dump() if hasattr(judgement, "model_dump") else dict(judgement)


def _co_branded(ad: dict[str, Any]) -> bool:
    if str(ad.get("creator_co_branded_handle") or "").strip():
        return True
    blob = f"{ad.get('creator_type', '')} {ad.get('headline', '')} {ad.get('body_copy', '')} {ad.get('visual_notes', '')}".lower()
    return any(term in blob for term in ("co_branded", "co-branded", "co branded", "联名", "共创", "partnership"))


async def run_entry_c_two_stage_radar(
    store: Any = None,
    *,
    competitor_domain_or_brand: str = "eufy.com",
    market: str = "NA",
    provider: str = "auto",
    max_ads: int = 120,
    persist_winners: bool = False,
) -> dict[str, Any]:
    """Run the Entry-C two-stage funnel: cheap metadata scan first, expensive deep-dive only for evergreen winners."""
    if _target_is_forbidden(competitor_domain_or_brand):
        raise ValueError("SSRF 防护拦截：竞品目标不得指向内网、本机或云 metadata 地址")
    max_ads = max(1, min(int(max_ads or 120), 500))
    market = (market or "NA").upper()
    if market not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    resolved_provider = _resolve_provider(provider)
    brand = _brand_hint(competitor_domain_or_brand)
    ads, api_pages, fallback_reason = await _fetch_stage1(resolved_provider, brand, max_ads, market)
    provider_used = "deterministic_replay" if fallback_reason else resolved_provider
    scanned = [dict(ad) for ad in ads[:max_ads]]
    for ad in scanned:
        ad.setdefault("creator_co_branded_handle", "")
    scanned_count = len(scanned)
    evergreen_days = int(runtime_config.get_params()["evergreen_winner_min_days"])
    winners_raw = sorted((x for x in scanned if int(x.get("days_active") or 0) >= evergreen_days), key=lambda x: int(x.get("days_active") or 0), reverse=True)
    losers_raw = sorted((x for x in scanned if int(x.get("days_active") or 0) < evergreen_days), key=lambda x: int(x.get("days_active") or 0), reverse=True)
    winner_count = len(winners_raw)

    winners: list[dict[str, Any]] = []
    live_deep_dive = provider_used != "deterministic_replay"
    enricher = MultimodalEnricher() if live_deep_dive and settings.enable_multimodal_enrich else None
    for ad in winners_raw:
        rec = _record(ad)
        multimodal_error = ""
        if enricher and rec.media_url:
            try:
                rec = await enricher.enrich_record(rec, force=True)
                ad["visual_notes"] = rec.visual_notes
            except Exception as exc:
                multimodal_error = f"{type(exc).__name__}: {exc}"
        lp_source = "provider_snapshot" if ad.get("lp_hero_text") else "metadata_only"
        lp_fetch_error = ""
        lp_url = str(ad.get("landing_page_url") or "")
        if live_deep_dive and lp_url:
            try:
                validate_public_http_url(lp_url)
                lp_body, _lp_content_type = await safe_fetch_bytes(lp_url, max_bytes=256 * 1024, timeout_sec=8.0)
                lp_text = lp_body.decode("utf-8", errors="ignore")[:4000]
                ad["lp_hero_text"] = ad.get("lp_hero_text") or re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", lp_text, flags=re.I | re.S))).strip()[:500]
                lp_source = "safe_fetch_bytes_validated"
            except Exception as exc:
                lp_fetch_error = f"{type(exc).__name__}: {exc}"
        rec.lp_hero_text = str(ad.get("lp_hero_text") or "")
        classification = _classification(rec)
        winners.append({
            **{k: v for k, v in ad.items() if not k.startswith("_")},
            "longevity_tier": compute_longevity_tier(rec.days_active),
            "signal_weight": compute_signal_weight(rec.days_active, rec.variant_count),
            "classification_16d": classification,
            "multimodal_deep_dive": {
                "attempted": bool(enricher and rec.media_url), "visual_notes_updated": bool(enricher and rec.media_url and not multimodal_error), "error": multimodal_error,
            },
            "landing_page_audit": {
                "message_match": classification.get("message_match"), "claim_risk": classification.get("claim_risk"),
                "source": lp_source, "deep_dive_executed": True,
                "url_ssrf_validated": bool(live_deep_dive and lp_url and not lp_fetch_error),
                "fetch_error": lp_fetch_error,
            },
        })

    losers = [
        {
            "ad_id": str(ad.get("ad_id") or "unknown"), "brand": str(ad.get("brand") or "unknown"),
            "days_active": int(ad.get("days_active") or 0), "headline": str(ad.get("headline") or ""),
            "reason": "below_evergreen_threshold_no_multimodal_or_lp_cost", "waste_saved": True,
        }
        for ad in losers_raw
    ]
    co_branded = [
        {"ad_id": str(ad.get("ad_id")), "brand": str(ad.get("brand")), "headline": str(ad.get("headline")), "creator_co_branded_handle": str(ad.get("creator_co_branded_handle") or "")}
        for ad in scanned if _co_branded(ad)
    ]
    topology = analyze_multi_cut_topology(scanned)
    first_winner = winners[0] if winners else {}
    pain = (first_winner.get("classification_16d") or {}).get("pain_point_cluster", "cold_shield_heating")
    pain_map = {"leaking_spill": "bend_over_leakage", "cleaning_hassle": "parts_cleaning_nightmare", "cold_shield_heating": "cold_shield_heating"}
    counter_pack = build_one_shoot_three_cuts_pack(
        sku_code="M9",
        market=market,
        persona_slice="second_time_working",
        pain_cluster=pain_map.get(str(pain), "cold_shield_heating"),
        competitor=brand,
    )

    modeled_pages = math.ceil(scanned_count / (50 if resolved_provider == "tikhub" else 30)) if scanned_count else 0
    production_equivalent_data_api_calls = modeled_pages + winner_count
    production_equivalent_cost = round(production_equivalent_data_api_calls * 0.002, 6)
    live_external = provider_used != "deterministic_replay"
    data_api_calls = int(api_pages) if live_external else 0
    data_api_cost = round(data_api_calls * 0.002, 6)
    input_tokens = scanned_count * 80 + winner_count * 1100
    output_tokens = winner_count * 260
    llm_cost = round((input_tokens / 1_000_000) * settings.input_cost_per_1m + (output_tokens / 1_000_000) * settings.output_cost_per_1m, 8)
    cost_receipt = {
        "data_api_calls": data_api_calls, "data_api_cost_usd": data_api_cost,
        "production_equivalent_data_api_calls": production_equivalent_data_api_calls, "actual_external_data_api_calls": data_api_calls,
        "estimated_llm_tokens": input_tokens + output_tokens, "estimated_llm_input_tokens": input_tokens,
        "estimated_llm_output_tokens": output_tokens, "estimated_llm_cost_usd": llm_cost,
        "multimodal_waste_saved_pct": round((1 - winner_count / max(scanned_count, 1)) * 100, 1),
        "stage1_metadata_ads": scanned_count, "stage2_deep_dive_ads": winner_count,
        "pricing_model": "$0.002/page + $0.002/transcript-or-deep-detail; LLM priced from INPUT_COST_PER_1M/OUTPUT_COST_PER_1M",
        "cost_basis": "data_api_calls/data_api_cost_usd measure provider metadata traffic only; production_equivalent_* models the full transcript/deep-detail pipeline",
        "actual_external_cost_usd": data_api_cost, "production_equivalent_cost_usd": production_equivalent_cost,
    }

    run_id = f"radar-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    result = {
        "run_id": run_id,
        "target": {"input": competitor_domain_or_brand, "brand_hint": brand},
        "market": market, "provider": provider_used, "provider_used": provider_used,
        "market_coverage": {"requested_market": market, "provider_country_scope": "not_applicable_replay" if provider_used == "deterministic_replay" else ("US" if market == "NA" else "DE"), "coverage_note": "provider APIs accept one country per request; EU uses Germany as the cost-controlled proxy, not a full EU scan"},
        "provider_selected": resolved_provider, "provider_requested": provider, "provider_fallback_reason": fallback_reason,
        "evergreen_winner_min_days": evergreen_days, "scanned_ads": scanned_count,
        "evergreen_candidates": winner_count, "winners": winners, "losers": losers,
        "detected_co_branded_creators": co_branded,
        "topology": topology,
        "counter_production_pack": counter_pack,
        "cost_receipt": cost_receipt,
        "persist": {"persist_winners": bool(persist_winners), "persisted": False, "saved": False, "table": "entry_c_radar_runs"},
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "decision_support_only": True, "auto_write_allowed": False,
    }
    if persist_winners and store is not None and hasattr(store, "save_entry_c_radar_run"):
        result["persist"]["saved"] = True
        result["persist"]["persisted"] = True
        store.save_entry_c_radar_run(result)
    return result
