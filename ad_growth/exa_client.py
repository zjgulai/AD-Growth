"""Exa.ai REST API client: semantic search, highlights and extras.links extraction with exact cost receipting."""
from __future__ import annotations

import json
import math
import re
import urllib.parse
from typing import Any, Awaitable, Callable

from ad_growth.credential_vault import pinned_https_base_url, resolve_secret
from ad_growth.security import safe_fetch_bytes, validate_public_http_url

FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]

EXA_SEARCH_ENDPOINT = "https://api.exa.ai/search"
EXA_CONTENTS_ENDPOINT = "https://api.exa.ai/contents"
DEFAULT_LITE_COST = 0.004
DEFAULT_AUTO_COST = 0.007
DEFAULT_CONTENTS_PAGE_COST = 0.001


def _extract_links_from_text(text: str) -> list[str]:
    raw_urls = re.findall(r"https?://[^\s<>\"')\]]+", text or "")
    clean: list[str] = []
    for u in raw_urls:
        u_clean = u.rstrip(".,;!?)\"]'")
        if u_clean.startswith(("http://", "https://")):
            clean.append(u_clean)
    return list(dict.fromkeys(clean))


async def search_editorial_and_affiliate_pages(
    query: str,
    *,
    mode: str = "auto",
    num_results: int = 8,
    start_published_date: str | None = None,
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    fetcher: FetchFn | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Execute Exa POST /search with official auto (highlights+links) or lite payload."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "EXA_API_KEY")
    if not key:
        raise ValueError("EXA_API_KEY is not configured")
    base = pinned_https_base_url("EXA_API_KEY", "EXA_API_BASE", "https://api.exa.ai")
    endpoint = f"{base}/search"
    validate_public_http_url(endpoint)

    clean_mode = "lite" if str(mode or "").strip().lower() == "lite" else "auto"
    clamped_num = max(1, min(10, int(num_results or 8)))

    payload: dict[str, Any] = {
        "query": str(query or "").strip(),
        "type": clean_mode,
        "numResults": clamped_num,
    }
    if start_published_date:
        payload["startPublishedDate"] = str(start_published_date).strip()
    if include_domains:
        payload["includeDomains"] = [str(d).strip() for d in include_domains if str(d).strip()]
    if exclude_domains:
        payload["excludeDomains"] = [str(d).strip() for d in exclude_domains if str(d).strip()]

    if clean_mode == "auto":
        payload["contents"] = {
            "highlights": True,
            "extras": {"links": 25},
        }
    else:
        payload["contents"] = {
            "highlights": True,
        }

    headers = {
        "x-api-key": key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    raw_bytes, _ = await fetcher(
        endpoint,
        headers=headers,
        method="POST",
        json_payload=payload,
        timeout_sec=25.0,
        max_bytes=10 * 1024 * 1024,
        max_redirects=0,
    )

    data_raw = json.loads(raw_bytes.decode("utf-8")) if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes
    data = data_raw if isinstance(data_raw, dict) else {}

    raw_cost = data.get("costDollars")
    cost_info: dict[str, Any] = raw_cost if isinstance(raw_cost, dict) else {}
    fallback_cost = DEFAULT_AUTO_COST if clean_mode == "auto" else DEFAULT_LITE_COST
    try:
        total_cost = float(cost_info.get("total", fallback_cost))
        if not math.isfinite(total_cost) or total_cost < 0.0:
            total_cost = fallback_cost
    except (TypeError, ValueError):
        total_cost = fallback_cost

    raw_results = data.get("results") if isinstance(data.get("results"), list) else []
    normalized_results: list[dict[str, Any]] = []
    all_outbound_links: list[str] = []

    for item in raw_results or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        author = str(item.get("author") or "").strip()
        published_date = str(item.get("publishedDate") or "").strip()
        highlights_raw = item.get("highlights") or []
        highlights = [str(h).strip() for h in highlights_raw if str(h).strip()] if isinstance(highlights_raw, list) else []
        text_snippet = str(item.get("text") or "")[:2000]

        raw_extras = item.get("extras")
        extras: dict[str, Any] = raw_extras if isinstance(raw_extras, dict) else {}
        extras_links = [str(x).strip() for x in (extras.get("links") or []) if str(x).strip()] if isinstance(extras.get("links"), list) else []
        if not extras_links and text_snippet:
            extras_links = _extract_links_from_text(text_snippet)

        all_outbound_links.extend(extras_links)
        normalized_results.append({
            "id": str(item.get("id") or ""),
            "title": title,
            "url": url,
            "author": author,
            "published_date": published_date,
            "highlights": highlights,
            "text": text_snippet,
            "extras_links": extras_links,
            "domain": urllib.parse.urlparse(url).netloc.lower() if url else "",
        })

    return {
        "status": "COMPLETED",
        "provider": "exa",
        "mode": clean_mode,
        "query": query,
        "results_count": len(normalized_results),
        "results": normalized_results,
        "extracted_links_count": len(all_outbound_links),
        "cost_usd": round(total_cost, 6),
        "cost_receipt": {
            "total_usd": round(total_cost, 6),
            "is_estimate": True,
            "details": cost_info,
        },
    }


async def extract_contents(
    urls: list[str],
    *,
    fetcher: FetchFn | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Execute Exa POST /contents for safe fallback landing page text extraction."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "EXA_API_KEY")
    if not key:
        raise ValueError("EXA_API_KEY is not configured")
    base = pinned_https_base_url("EXA_API_KEY", "EXA_API_BASE", "https://api.exa.ai")
    endpoint = f"{base}/contents"
    validate_public_http_url(endpoint)

    clean_urls = [str(u).strip() for u in urls if str(u).strip()][:5]
    if not clean_urls:
        return {"status": "COMPLETED", "results": [], "cost_usd": 0.0}

    payload = {"urls": clean_urls, "text": {"maxCharacters": 3000}}
    headers = {"x-api-key": key, "Content-Type": "application/json", "Accept": "application/json"}
    raw_bytes, _ = await fetcher(endpoint, headers=headers, method="POST", json_payload=payload, timeout_sec=20.0, max_bytes=5 * 1024 * 1024, max_redirects=0)
    data_raw = json.loads(raw_bytes.decode("utf-8")) if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes
    data = data_raw if isinstance(data_raw, dict) else {}

    raw_cost = data.get("costDollars")
    cost_info: dict[str, Any] = raw_cost if isinstance(raw_cost, dict) else {}
    fallback_cost = round(len(clean_urls) * DEFAULT_CONTENTS_PAGE_COST, 6)
    try:
        total_cost = float(cost_info.get("total", fallback_cost))
    except (TypeError, ValueError):
        total_cost = fallback_cost

    return {
        "status": "COMPLETED",
        "provider": "exa_contents",
        "results": data.get("results") or [],
        "cost_usd": round(total_cost, 6),
    }
