import csv
import io
import re
from pathlib import Path
from typing import Iterable
import httpx
from bs4 import BeautifulSoup
from ad_growth.credential_vault import resolve_secret
from ad_growth.schema import AdRawRecord
from ad_growth.security import safe_fetch_bytes

REPO_ROOT = Path(__file__).resolve().parent.parent


def _safe_int(val: str | int | None, default: int = 1) -> int:
    try:
        return max(1, int(float(str(val).strip())))
    except Exception:
        return default


def parse_csv_content(csv_text: str) -> list[AdRawRecord]:
    """Entry-A: Smart CSV parser supporting standard schema & Meta Ad Library exports."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    records: list[AdRawRecord] = []
    for idx, row in enumerate(reader, start=1):
        clean = {str(k).strip().lower(): (v or "").strip() for k, v in row.items() if k}
        ad_id = clean.get("ad_id") or clean.get("id") or clean.get("ad_archive_id") or f"AD-{idx:04d}"
        brand = clean.get("brand") or clean.get("page_name") or "Unknown"
        records.append(
            AdRawRecord(
                ad_id=ad_id.strip(),
                brand=brand.strip(),
                days_active=_safe_int(clean.get("days_active") or clean.get("active_days"), 21),
                variant_count=_safe_int(clean.get("variant_count") or clean.get("collation_count"), 1),
                media_type=clean.get("media_type") or ("video" if clean.get("video_url") else "video"),
                media_url=clean.get("media_url") or clean.get("video_url") or clean.get("image_url") or "",
                headline=clean.get("headline") or clean.get("link_title") or "",
                body_copy=clean.get("body_copy") or clean.get("body") or clean.get("ad_creative_body") or "",
                cta_text=clean.get("cta_text") or clean.get("cta") or "Shop Now",
                visual_notes=clean.get("visual_notes") or clean.get("image_summary") or "",
                landing_page_url=clean.get("landing_page_url") or clean.get("link_url") or "",
                lp_hero_text=clean.get("lp_hero_text") or "",
            )
        )
    return records


def load_seed_csv(path: str | Path | None = None) -> list[AdRawRecord]:
    target = Path(path) if path else (REPO_ROOT / "data" / "maternal_5brands_seed.csv")
    return parse_csv_content(target.read_text(encoding="utf-8"))


async def fetch_landing_page_hero(url: str, client: httpx.AsyncClient | None = None) -> str:
    """Entry-B helper: Extracts Title, H1, Hero Price & Insurance triggers from live URL.

    Zero-trust: every fetch goes through the SSRF guard with per-hop redirect
    re-validation and a strict 2MB cap. The legacy `client` param is accepted for
    backward compatibility but no longer used.
    """
    if not url or not url.startswith("http"):
        return ""
    try:
        raw_bytes, _ = await safe_fetch_bytes(
            url,
            timeout_sec=10.0,
            max_bytes=2 * 1024 * 1024,
            headers={"User-Agent": "Mozilla/5.0 (compatible; MomcozyAdGrowthBot/2.1)"},
        )
        soup = BeautifulSoup(raw_bytes.decode("utf-8", errors="replace"), "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else ""
        h1 = " | ".join(h.get_text(" ", strip=True) for h in soup.find_all("h1")[:2])
        body_sample = soup.get_text(" ", strip=True)[:2500]
        prices = list(dict.fromkeys(re.findall(r"\$\d+(?:\.\d{2})?|\d+%\s*OFF", body_sample, re.I)))[:4]
        ins_hits = [
            kw for kw in ("Insurance", "Aeroflow", "FSA", "HSA", "$0") if kw.lower() in body_sample.lower()
        ]
        parts = [
            p
            for p in [
                title,
                h1,
                f"Prices: {', '.join(prices)}" if prices else "",
                f"Badges: {', '.join(ins_hits)}" if ins_hits else "",
            ]
            if p
        ]
        return " | ".join(parts)[:360]
    except ValueError:
        return "Blocked (security gate)"
    except httpx.HTTPStatusError as exc:
        return f"HTTP {exc.response.status_code} Page Not Found / Dead Link"
    except Exception as exc:
        return f"Unreachable ({type(exc).__name__})"


async def enrich_missing_landing_pages(records: Iterable[AdRawRecord]) -> list[AdRawRecord]:
    items = list(records)
    for rec in items:
        if not rec.lp_hero_text and rec.landing_page_url:
            rec.lp_hero_text = await fetch_landing_page_hero(rec.landing_page_url)
    return items


async def fetch_apify_brand_ads(brands: list[str], apify_token: str, limit_per_brand: int = 25) -> list[AdRawRecord]:
    """Entry-B: Pulls live brand ads from Apify Meta Ad Library dataset API if token configured."""
    apify_token = resolve_secret(None, "APIFY_API_TOKEN") or (apify_token or "").strip()
    if not apify_token:
        seed = load_seed_csv()
        wanted = {b.lower() for b in brands}
        return [r for r in seed if r.brand.lower() in wanted] or seed

    url = "https://api.apify.com/v2/acts/apify~facebook-ads-scraper/run-sync-get-dataset-items"
    payload = {
        "searchTerms": brands,
        "maxItems": limit_per_brand * len(brands),
        "activeStatus": "ACTIVE",
        "country": "US",
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, json=payload, headers={"Authorization": f"Bearer {apify_token}"})
        resp.raise_for_status()
        items = resp.json()

    out: list[AdRawRecord] = []
    for idx, item in enumerate(items, start=1):
        videos = item.get("videos") or []
        images = item.get("images") or []
        first_media = ""
        if videos and isinstance(videos[0], dict):
            first_media = str(videos[0].get("video_hd_url") or videos[0].get("video_sd_url") or "")
        elif images and isinstance(images[0], dict):
            first_media = str(images[0].get("original_image_url") or images[0].get("resized_image_url") or "")
        out.append(
            AdRawRecord(
                ad_id=str(item.get("adArchiveID") or f"APIFY-{idx:04d}"),
                brand=str(item.get("pageName") or "Competitor"),
                days_active=_safe_int(item.get("activeDays"), 30),
                variant_count=_safe_int(item.get("collationCount"), 1),
                media_type="video" if videos else "image",
                media_url=first_media,
                headline=str(item.get("linkTitle") or ""),
                body_copy=str(item.get("bodyText") or ""),
                cta_text=str(item.get("ctaText") or "Shop Now"),
                visual_notes=str(item.get("caption") or ""),
                landing_page_url=str(item.get("linkUrl") or ""),
                lp_hero_text="",
            )
        )
    return await enrich_missing_landing_pages(out)
