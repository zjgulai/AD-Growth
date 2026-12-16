"""TikHub integration client: YouTube search and video description affiliate extraction plus TikTok creator metrics."""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any, Awaitable, Callable

from ad_growth.credential_vault import pinned_https_base_url, resolve_secret
from ad_growth.redirect_uncloaker import scan_affiliate_fingerprint_chain, static_unwrap_url
from ad_growth.security import safe_fetch_bytes, validate_public_http_url

FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]

DEFAULT_TIKHUB_SEARCH_COST = 0.0015
DEFAULT_TIKHUB_INFO_COST = 0.0015


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _tikhub_base() -> str:
    base = pinned_https_base_url("TIKHUB_API_KEY", "TIKHUB_API_BASE", "https://api.tikhub.io")
    validate_public_http_url(base)
    return base


def _tikhub_headers(key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def extract_links_and_promos(text: str) -> tuple[list[str], list[str]]:
    """Extract candidate affiliate links and discount/promo codes from video descriptions."""
    raw_urls = re.findall(r"https?://[^\s<>\"')\]]+", text or "")
    urls = [u.rstrip(".,;!?)\"]'") for u in raw_urls if u.startswith(("http://", "https://"))]
    promo_matches = re.findall(r"\b(?:CODE|PROMO|USE CODE|DISCOUNT|OFF)[:\s]+([A-Z0-9_-]{3,20})\b", text or "", flags=re.IGNORECASE)
    return list(dict.fromkeys(urls)), list(dict.fromkeys(m.upper() for m in promo_matches))


async def harvest_youtube_review_affiliate_links(
    query: str,
    *,
    max_videos: int = 6,
    fetcher: FetchFn | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Search YouTube reviews and fetch full descriptions via /api/v1/youtube/web_v2/get_video_info_v2."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "TIKHUB_API_KEY")
    if not key:
        raise ValueError("TIKHUB_API_KEY is not configured")
    base = _tikhub_base()
    search_url = f"{base}/api/v1/youtube/web/search_video?{urllib.parse.urlencode({'search_query': query, 'language_code': 'en', 'order_by': 'this_month', 'country_code': 'us'})}"

    raw_bytes, _ = await fetcher(search_url, headers=_tikhub_headers(key), timeout_sec=20.0, max_bytes=5 * 1024 * 1024, max_redirects=0)
    search_data_raw = json.loads(raw_bytes.decode("utf-8")) if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes
    search_data = _as_dict(search_data_raw)

    raw_items = search_data.get("data") if isinstance(search_data.get("data"), list) else search_data.get("items") or []
    videos: list[dict[str, Any]] = []
    total_cost = DEFAULT_TIKHUB_SEARCH_COST
    calls_made = 1

    for item in (raw_items or [])[:max_videos]:
        if not isinstance(item, dict):
            continue
        v_id = str(item.get("video_id") or item.get("id") or "").strip()
        title = str(item.get("title") or "").strip()
        if not v_id:
            continue

        info_url = f"{base}/api/v1/youtube/web_v2/get_video_info_v2?{urllib.parse.urlencode({'video_id': v_id, 'need_format': 'true'})}"
        desc_text = str(item.get("description") or "")
        channel_name = str(item.get("channel_title") or item.get("author") or "")
        views = float(item.get("view_count") or item.get("views") or 0.0)

        try:
            info_bytes, _ = await fetcher(info_url, headers=_tikhub_headers(key), timeout_sec=15.0, max_bytes=5 * 1024 * 1024, max_redirects=0)
            info_data_raw = json.loads(info_bytes.decode("utf-8")) if isinstance(info_bytes, (bytes, bytearray)) else info_bytes
            info_data = _as_dict(info_data_raw)
            item_info = _as_dict(info_data.get("data")) if isinstance(info_data.get("data"), dict) else info_data
            desc_text = str(item_info.get("description") or desc_text)
            channel_name = str(item_info.get("author") or item_info.get("channel_title") or channel_name)
            views = float(item_info.get("view_count") or views)
            total_cost += DEFAULT_TIKHUB_INFO_COST
            calls_made += 1
        except Exception:
            pass

        links, promo_codes = extract_links_and_promos(desc_text)
        fingerprints = [scan_affiliate_fingerprint_chain([u] + static_unwrap_url(u)) for u in links]

        videos.append({
            "video_id": v_id,
            "title": title,
            "channel_name": channel_name,
            "views": views,
            "description": desc_text[:3000],
            "extracted_links": links,
            "promo_codes": promo_codes,
            "fingerprints": fingerprints,
        })

    return {
        "status": "COMPLETED",
        "provider": "tikhub_youtube",
        "query": query,
        "videos_count": len(videos),
        "videos": videos,
        "provider_mode": "live_tikhub_youtube",
        "calls_made": calls_made,
        "cost_usd": round(total_cost, 6),
    }


async def verify_tiktok_creator_live_metrics(
    creator_handle: str,
    *,
    fetcher: FetchFn | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Pull public recent video samples for a TikTok creator handle to compute engagement baselines."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "TIKHUB_API_KEY")
    if not key:
        raise ValueError("TIKHUB_API_KEY is not configured")
    base = _tikhub_base()
    handle = str(creator_handle or "").strip().lstrip("@")
    if not handle:
        return {"status": "FAILED", "error": "handle_empty", "cost_usd": 0.0}

    url = f"{base}/api/v1/tiktok/app/v3/get_user_id_and_sec_user_id_by_username?{urllib.parse.urlencode({'username': handle})}"
    raw_bytes, _ = await fetcher(url, headers=_tikhub_headers(key), timeout_sec=15.0, max_bytes=2 * 1024 * 1024, max_redirects=0)
    data_raw = json.loads(raw_bytes.decode("utf-8")) if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes
    data = _as_dict(data_raw)
    user_info = _as_dict(data.get("data")) if isinstance(data.get("data"), dict) else data

    sec_uid = str(user_info.get("sec_user_id") or "")
    post_url = f"{base}/api/v1/tiktok/app/v3/fetch_user_post_videos?{urllib.parse.urlencode({'sec_user_id': sec_uid, 'count': 10})}"
    post_bytes, _ = await fetcher(post_url, headers=_tikhub_headers(key), timeout_sec=15.0, max_bytes=5 * 1024 * 1024, max_redirects=0)
    post_data_raw = json.loads(post_bytes.decode("utf-8")) if isinstance(post_bytes, (bytes, bytearray)) else post_bytes
    post_data = _as_dict(post_data_raw)

    raw_posts = post_data.get("data") if isinstance(post_data.get("data"), list) else (post_data.get("aweme_list") or [])
    stats_list: list[dict[str, float]] = []
    for p in (raw_posts or [])[:10]:
        if not isinstance(p, dict):
            continue
        stats = _as_dict(p.get("statistics"))
        plays = float(stats.get("play_count") or 0.0)
        likes = float(stats.get("digg_count") or 0.0)
        comments = float(stats.get("comment_count") or 0.0)
        shares = float(stats.get("share_count") or 0.0)
        engagement = (likes + comments + shares) / max(1.0, plays)
        stats_list.append({"plays": plays, "engagement_rate": round(engagement, 4)})

    median_plays = sorted([x["plays"] for x in stats_list])[len(stats_list) // 2] if stats_list else 0.0
    avg_eng = sum(x["engagement_rate"] for x in stats_list) / max(1, len(stats_list)) if stats_list else 0.0

    return {
        "status": "COMPLETED",
        "handle": handle,
        "sample_size": len(stats_list),
        "median_plays": median_plays,
        "avg_engagement_rate": round(avg_eng, 4),
        "samples": stats_list,
        "provider_mode": "live_tikhub_youtube",
        "cost_usd": round(DEFAULT_TIKHUB_SEARCH_COST * 2, 6),
        "note": "基于近期公开视频播放与互动样本计算，不含未公开指标",
    }
