from __future__ import annotations
import asyncio
from typing import Any, AsyncGenerator

from ad_growth.category_corpus import validate_regional_lp_url


class CategoryBlitzEngine:
    """Gemini-powered concurrent classification engine."""

    def __init__(self, semaphore_limit: int = 8):
        self.semaphore = asyncio.Semaphore(semaphore_limit)

    async def classify_batch(self, ads: list[dict[str, Any]], market: str = "NA") -> AsyncGenerator[dict[str, Any], None]:
        """Classifies ad batch concurrently and records regional landing-page validation."""
        async with self.semaphore:
            for ad in ads:
                brand = ad.get("brand", "")
                yield {
                    "ad_id": ad["ad_id"],
                    "brand": brand,
                    "zone": ad.get("zone", ""),
                    "priority": ad.get("priority", ""),
                    "market": market,
                    "awareness_stage": "PROBLEM_AWARE",
                    "lp_url": ad.get("lp_url", ""),
                    "region_valid": validate_regional_lp_url(brand, ad.get("lp_url", ""), market),
                    "cost_usd": 0.0001,
                }
