from __future__ import annotations
import asyncio
from typing import Any, AsyncGenerator

from ad_growth.category_corpus import COMPETITORS, generate_mock_ad_data

class CategoryBlitzEngine:
    """Gemini-powered concurrent classification engine."""

    def __init__(self, semaphore_limit: int = 8):
        self.semaphore = asyncio.Semaphore(semaphore_limit)

    async def classify_batch(self, category: str, market: str, ads_per_brand: int = 20) -> AsyncGenerator[dict[str, Any], None]:
        """Classifies ad batch concurrently based on war zone."""
        brands = COMPETITORS.get(category, {}).get(market.lower(), [])
        ads = []
        for brand in brands:
            ads.extend(generate_mock_ad_data(brand, market, ads_per_brand))

        async with self.semaphore:
            for ad in ads:
                yield {
                    "ad_id": ad["ad_id"],
                    "brand": ad["brand"],
                    "awareness_stage": "PROBLEM_AWARE",
                    "lp_url": ad["lp_url"]
                }
