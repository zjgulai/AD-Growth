"""Shared paid-SERP placement normalization for direct provider clients."""
from __future__ import annotations

import math
import urllib.parse
from typing import Any


def host_from_url_or_domain(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    return (urllib.parse.urlsplit(text if "://" in text else "https://" + text).hostname or "").strip(".")


def normalize_paid_serp_item(item: dict[str, Any]) -> dict[str, Any]:
    ad_url = str(item.get("tracking_link") or item.get("ad_url") or item.get("link") or item.get("url") or item.get("redirect_url") or "")
    display_url = str(item.get("displayed_link") or item.get("display_url") or item.get("displayed_url") or item.get("domain") or "")
    position = 0
    for candidate in (item.get("position"), item.get("position_absolute"), item.get("rank_group"), item.get("rank_absolute")):
        try:
            numeric = float(candidate)
        except (TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(numeric) and numeric > 0:
            position = int(numeric)
            break
    return {"serp_item_type": "paid", "position": position, "title": str(item.get("title") or ""), "description": str(item.get("description") or item.get("text") or item.get("snippet") or ""), "display_url": display_url, "ad_url": ad_url, "advertiser_domain": host_from_url_or_domain(display_url or ad_url)}


def paid_rows_markdown(rows: list[dict[str, Any]]) -> str:
    return "\n\n".join(f"## {r.get('title','paid ad')}\n{r.get('ad_url','')}\n{r.get('description','')}" for r in rows)
