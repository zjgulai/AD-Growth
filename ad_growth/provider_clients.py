"""Shared data-provider clients: hoisted ScrapeCreators/TikHub ad fetchers plus the Monid gateway client.

Single source of truth for external collection HTTP so the v4.5 radar and the v4.6 data router
never diverge. Fetch functions accept an injectable `fetcher` defaulting to safe_fetch_bytes so
existing monkeypatch-based contracts keep working through the live_radar re-export shims.
"""
from __future__ import annotations

import base64
import json
import math
import re
import time
import urllib.parse
from typing import Any, Awaitable, Callable

from ad_growth.credential_vault import pinned_https_base_url, resolve_secret
from ad_growth.paid_serp_normalize import (
    normalize_paid_serp_item as _normalize_paid_serp_item,
    paid_rows_markdown as _paid_rows_markdown,
)
from ad_growth.security import safe_fetch_bytes

FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]


def _as_dict(value: Any) -> dict[str, Any]: return value if isinstance(value, dict) else {}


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


async def _fetch_scrapecreators(brand: str, max_ads: int, market: str, fetcher: FetchFn = safe_fetch_bytes) -> tuple[list[dict[str, Any]], int]:
    key = resolve_secret(None, "SCRAPECREATORS_API_KEY")
    if not key:
        raise ValueError("SCRAPECREATORS_API_KEY is not configured")
    base = pinned_https_base_url("SCRAPECREATORS_API_KEY", "SCRAPECREATORS_API_BASE", "https://api.scrapecreators.com")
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
            body, _ = await fetcher(endpoint, headers={"x-api-key": key, "Content-Type": "application/json"}, method="POST", json_payload=params, max_bytes=5 * 1024 * 1024)
        else:
            body, _ = await fetcher(url, headers={"x-api-key": key}, max_bytes=5 * 1024 * 1024)
        calls += 1
        payload = json.loads(body.decode("utf-8"))
        batch = payload.get("searchResults") or payload.get("ads") or payload.get("data") or []
        rows.extend(x if isinstance(x, dict) else {} for x in batch)
        cursor = str(payload.get("cursor") or "")
        if not batch or not cursor:
            break
    return [_normalize_scrapecreators_ad(x, brand, i + 1) for i, x in enumerate(rows[:max_ads])], calls


async def _fetch_tikhub(brand: str, max_ads: int, market: str, fetcher: FetchFn = safe_fetch_bytes) -> tuple[list[dict[str, Any]], int]:
    key = resolve_secret(None, "TIKHUB_API_KEY")
    if not key:
        raise ValueError("TIKHUB_API_KEY is not configured")
    base = pinned_https_base_url("TIKHUB_API_KEY", "TIKHUB_API_BASE", "https://api.tikhub.io")
    endpoint = f"{base}/api/v1/tiktok/ads/search_ads"
    rows: list[dict[str, Any]] = []
    calls = 0
    page = 1
    has_more = True
    while len(rows) < max_ads and has_more and calls < math.ceil(max_ads / 50) + 1:
        payload_in = {"keyword": brand, "period": 180, "page": page, "limit": min(50, max_ads - len(rows)), "order_by": "likes", "country_code": "US" if market == "NA" else "DE"}
        body, _ = await fetcher(endpoint, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, method="POST", json_payload=payload_in, max_bytes=5 * 1024 * 1024)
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


class MonidRunError(Exception):
    """Deterministic Monid gateway failure carrying the terminal status so callers can classify."""

    def __init__(self, status: str, message: str, *, http_status: int = 0, controls: list | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.http_status = http_status
        self.controls = controls or []


def monid_key_configured() -> bool:
    return bool(resolve_secret(None, "MONID_API_KEY"))


async def monid_run_and_wait(
    provider: str,
    endpoint: str,
    input_body: dict[str, Any] | None = None,
    *,
    timeout_sec: float = 25.0,
    poll_sec: float = 1.2,
    fetcher: FetchFn = safe_fetch_bytes,
) -> dict[str, Any]:
    """POST /v1/run then poll until a terminal status. Returns {status, output, cost_usd, run_id, no_data}.

    Zero-charge contract: FAILED/BLOCKED/TIME_OUT raises MonidRunError with charged cost forced to 0
    by the caller; HTTP 404 maps to status NO_DATA_TARGET_UNAVAILABLE (private/deleted/no-caption).
    """
    key = resolve_secret(None, "MONID_API_KEY")
    if not key:
        raise ValueError("MONID_API_KEY is not configured")
    base = pinned_https_base_url("MONID_API_KEY", "MONID_API_BASE", "https://api.monid.ai")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "X-Monid-Client": "ad-growth-data-hub"}
    req_body: dict[str, Any] = {"provider": provider, "endpoint": endpoint, "input": {"body": input_body or {}}}
    try:
        raw, _ = await fetcher(f"{base}/v1/run", headers=headers, method="POST", json_payload=req_body, max_bytes=5 * 1024 * 1024, timeout_sec=timeout_sec)
    except ValueError as exc:
        if "404" in str(exc):
            return {"status": "NO_DATA_TARGET_UNAVAILABLE", "output": {}, "cost_usd": 0.0, "run_id": "", "no_data": True}
        raise
    run = json.loads(raw.decode("utf-8"))
    run_id = str(run.get("runId") or run.get("run_id") or "")
    status = str(run.get("status") or "RUNNING")
    deadline = time.monotonic() + timeout_sec
    while status in {"RUNNING", "READY"} and run_id and time.monotonic() < deadline:
        raw, _ = await fetcher(f"{base}/v1/runs/{urllib.parse.quote(run_id, safe='')}", headers=headers, max_bytes=5 * 1024 * 1024, timeout_sec=min(10.0, timeout_sec))
        run = json.loads(raw.decode("utf-8"))
        status = str(run.get("status") or "FAILED")
    cost = float((run.get("cost") or {}).get("value") or 0.0)
    provider_resp = run.get("providerResponse") if isinstance(run.get("providerResponse"), dict) else {}
    http_status = provider_resp.get("httpStatus")
    if status == "COMPLETED":
        if http_status is not None:
            try:
                hs = int(http_status)
            except (TypeError, ValueError):
                hs = 500
            if not (200 <= hs < 300):
                raise MonidRunError("UPSTREAM_PROVIDER_HTTP_ERROR", f"monid upstream provider returned HTTP {hs}; zero charge enforced", http_status=hs)
        output = run.get("output") or run.get("result")
        if output is None:
            raise MonidRunError("UPSTREAM_PROVIDER_EMPTY_OUTPUT", "monid returned COMPLETED with null output; zero charge enforced")
        return {"status": "COMPLETED", "output": output, "cost_usd": cost, "run_id": run_id, "no_data": False}
    if status in {"FAILED", "BLOCKED", "STOPPED", "TIME_OUT"}:
        raise MonidRunError(status, f"monid run {status}: {run.get('error') or run_id}", controls=list(run.get("controls") or []))
    raise MonidRunError("TIME_OUT", f"monid run did not finish within {timeout_sec}s", controls=[])

def _payload(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw.decode("utf-8"))
    return value if isinstance(value, dict) else {}


def _dict_list(value: Any) -> list[dict[str, Any]]: return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _nested_dict_list(payload: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
    for key in keys:
        rows = _dict_list(payload.get(key))
        if rows:
            return rows
    data = _as_dict(payload.get("data"))
    for key in keys:
        rows = _dict_list(data.get(key))
        if rows:
            return rows
    return []


def _has_nested_list_key(payload: dict[str, Any], key: str) -> bool: return isinstance(payload.get(key), list) or isinstance(_as_dict(payload.get("data")).get(key), list)


def _serp_market_params(market: str) -> tuple[str, str]:
    return {"US": ("us", "en"), "NA": ("us", "en"), "CA": ("ca", "en"), "GB": ("uk", "en"), "UK": ("uk", "en"), "DE": ("de", "de"), "EU": ("de", "de"), "FR": ("fr", "fr")}.get((market or "NA").upper(), ("us", "en"))


async def fetch_firecrawl_markdown(target_query: str, *, fetcher: FetchFn | None = None) -> dict[str, Any]:
    """Direct Firecrawl v2 scrape used when FIRECRAWL_API_KEY overrides the Monid route."""
    key = resolve_secret(None, "FIRECRAWL_API_KEY")
    if not key:
        raise ValueError("FIRECRAWL_API_KEY is not configured")
    target = target_query.strip()
    if not target.startswith(("https://", "http://")):
        target = "https://" + target.strip("/")
    body, _ = await (fetcher or safe_fetch_bytes)(
        "https://api.firecrawl.dev/v2/scrape",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST", json_payload={"url": target, "formats": ["markdown"]}, max_bytes=5 * 1024 * 1024, timeout_sec=25.0,
    )
    payload = _payload(body)
    data = _as_dict(payload.get("data"))
    markdown = str(data.get("markdown") or payload.get("markdown") or data.get("content") or "")
    rows = [{"title": str(data.get("metadata", {}).get("title") or target), "body": markdown[:5000], "url": target, "source": "firecrawl"}] if markdown else []
    return {"rows": rows, "markdown": markdown, "calls": 1, "cost_usd": 0.001, "mode": "firecrawl_direct", "no_data": not bool(markdown)}


async def fetch_litescrape_google_search(target_query: str, market: str, *, fetcher: FetchFn | None = None) -> dict[str, Any]:
    """Direct Litescrape Google Search endpoint; one call per query, failures unbilled upstream."""
    key = resolve_secret(None, "LITESCRAPE_API_KEY")
    if not key:
        raise ValueError("LITESCRAPE_API_KEY is not configured")
    gl, hl = _serp_market_params(market)
    query = urllib.parse.urlencode({"q": target_query, "gl": gl, "hl": hl, "fast_mode": "true"})
    body, _ = await (fetcher or safe_fetch_bytes)(f"https://api.litescrape.com/api/google/search?{query}", headers={"Authorization": f"Bearer {key}"}, max_bytes=5 * 1024 * 1024, timeout_sec=20.0)
    payload = _payload(body)
    rows = _nested_dict_list(payload, "organic_results", "results", "items")
    markdown = "\n\n".join(f"## {r.get('title','result')}\n{r.get('link') or r.get('url','')}\n{r.get('snippet') or r.get('description','')}" for r in rows)
    return {"rows": rows, "markdown": markdown, "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_direct", "no_data": False}


async def fetch_litescrape_google_paid_ads(target_query: str, market: str, *, fetcher: FetchFn | None = None) -> dict[str, Any]:
    """Direct Litescrape paid Google ads extraction using the search endpoint's non-fast ads group."""
    key = resolve_secret(None, "LITESCRAPE_API_KEY")
    if not key: raise ValueError("LITESCRAPE_API_KEY is not configured")
    gl, hl = _serp_market_params(market)
    query = urllib.parse.urlencode({"q": target_query, "gl": gl, "hl": hl, "fast_mode": "false"})
    body, _ = await (fetcher or safe_fetch_bytes)(f"https://api.litescrape.com/api/google/search?{query}", headers={"Authorization": f"Bearer {key}"}, max_bytes=5 * 1024 * 1024, timeout_sec=20.0)
    payload = _payload(body)
    rows = [_normalize_paid_serp_item(item) for item in _nested_dict_list(payload, "ads")]
    rows = [row for row in rows if row["ad_url"] or row["display_url"]]
    return {"rows": rows, "markdown": _paid_rows_markdown(rows), "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_paid_direct", "no_data": False, "paid_coverage": _has_nested_list_key(payload, "ads"), "empty_success": _has_nested_list_key(payload, "ads")}


async def fetch_litescrape_shopify_products(target_query: str, *, fetcher: FetchFn | None = None) -> dict[str, Any]:
    """Direct Litescrape Shopify products endpoint for public storefront catalogs."""
    key = resolve_secret(None, "LITESCRAPE_API_KEY")
    if not key:
        raise ValueError("LITESCRAPE_API_KEY is not configured")
    store = re.sub(r"^https?://", "", target_query.strip()).split("/")[0].split(".")[0]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,61}[a-zA-Z0-9]", store):
        raise ValueError("Litescrape Shopify target must be a public store domain or subdomain")
    query = urllib.parse.urlencode({"store": store, "limit": 50})
    body, _ = await (fetcher or safe_fetch_bytes)(f"https://api.litescrape.com/api/shopify/products?{query}", headers={"Authorization": f"Bearer {key}"}, max_bytes=5 * 1024 * 1024, timeout_sec=20.0)
    rows = _nested_dict_list(_payload(body), "products", "results", "items")
    markdown = "\n\n".join(f"## {r.get('title','product')}\n{r.get('body_html') or r.get('description') or r.get('handle','')}" for r in rows)
    return {"rows": rows, "markdown": markdown, "calls": 1, "cost_usd": 0.00015, "mode": "litescrape_direct", "no_data": False}


def _dataforseo_auth() -> dict[str, str]:
    key = resolve_secret(None, "DATAFORSEO_API_KEY")
    if not key:
        raise ValueError("DATAFORSEO_API_KEY is not configured")
    if ":" not in key:
        raise ValueError("DATAFORSEO_API_KEY format invalid: expected login:password")
    token = base64.b64encode(key.encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


def _dataforseo_rows(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
    rows: list[dict[str, Any]] = []
    cost = 0.0
    for task in _dict_list(payload.get("tasks")):
        cost += float(task.get("cost") or 0.0)
        for result in _dict_list(task.get("result")):
            rows.extend(_dict_list(result.get("items")) + _dict_list(result.get("reviews")) + _dict_list(result.get("top_global_reviews")))
    return rows, cost


async def fetch_dataforseo_serp(target_query: str, market: str, *, fetcher: FetchFn | None = None, serp_result_type: str = "mixed") -> dict[str, Any]:
    """Direct DataForSEO live Google SERP using the login:password Basic credential."""
    if serp_result_type not in {"mixed", "organic", "paid"}:
        raise ValueError("serp_result_type must be mixed, organic or paid")
    headers = _dataforseo_auth()
    location_map = {"US": (2840, "en"), "NA": (2840, "en"), "CA": (2124, "en"), "GB": (2826, "en"), "UK": (2826, "en"), "DE": (2276, "de"), "EU": (2276, "de"), "FR": (2250, "fr")}
    location_code, language_code = location_map.get((market or "NA").upper(), (2840, "en"))
    payload_in = [{"language_code": language_code, "location_code": location_code, "keyword": target_query}]
    body, _ = await (fetcher or safe_fetch_bytes)("https://api.dataforseo.com/v3/serp/google/organic/live/advanced", headers=headers, method="POST", json_payload=payload_in, max_bytes=5 * 1024 * 1024, timeout_sec=25.0)
    payload = _payload(body)
    items_returned = any(isinstance(result.get("items"), list) for task in _dict_list(payload.get("tasks")) for result in _dict_list(task.get("result")))
    rows, cost = _dataforseo_rows(payload)
    if serp_result_type != "mixed":
        rows = [row for row in rows if str(row.get("type") or "organic") == serp_result_type]
    if serp_result_type == "paid":
        rows = [_normalize_paid_serp_item(row) for row in rows]
        rows = [row for row in rows if row["ad_url"] or row["display_url"]]
        markdown = _paid_rows_markdown(rows)
    else:
        markdown = "\n\n".join(f"## {r.get('title','result')}\n{r.get('url','')}\n{r.get('description','')}" for r in rows)
    return {"rows": rows, "markdown": markdown, "calls": 1, "cost_usd": cost or 0.0024, "mode": "dataforseo_paid_direct" if serp_result_type == "paid" else "dataforseo_direct", "no_data": False, "paid_coverage": items_returned if serp_result_type == "paid" else None, "empty_success": items_returned if serp_result_type == "paid" else False}


async def fetch_dataforseo_amazon_reviews(target_query: str, market: str, *, fetcher: FetchFn | None = None) -> dict[str, Any]:
    """Direct DataForSEO Amazon ASIN advanced endpoint; target must contain a valid ASIN."""
    headers = _dataforseo_auth()
    match = re.search(r"\bB0[A-Z0-9]{8}\b", target_query.upper())
    if not match:
        raise ValueError("DataForSEO Amazon target must contain an ASIN such as B0756FCPPN")
    payload_in = [{"language_code": "en", "location_code": 2840 if market == "NA" else 2276, "asin": match.group(0)}]
    body, _ = await (fetcher or safe_fetch_bytes)("https://api.dataforseo.com/v3/merchant/amazon/asin/live/advanced", headers=headers, method="POST", json_payload=payload_in, max_bytes=5 * 1024 * 1024, timeout_sec=25.0)
    rows, cost = _dataforseo_rows(_payload(body))
    markdown = "\n\n".join(f"## {r.get('title','review')}\n{r.get('review_text') or r.get('body') or r.get('description','')}" for r in rows)
    return {"rows": rows, "markdown": markdown, "calls": 1, "cost_usd": cost or 0.003, "mode": "dataforseo_direct", "no_data": False}
