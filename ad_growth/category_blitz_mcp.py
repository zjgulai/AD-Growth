"""Two real async tools sharing the same validated service as HTTP, without router imports."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

from pydantic import ValidationError

from ad_growth.category_blitz import BlitzRequest, CounterRequest, generate_counter_play, run_blitz
from ad_growth.category_live import LiveRequest, run_live
from ad_growth.category_live_budget import BudgetBlocked
import sys

logger = logging.getLogger(__name__)


def _error(exc: Exception) -> str:
    if isinstance(exc, BudgetBlocked):
        return json.dumps({'status':'error', 'error':exc.reason, 'mode':'live_tri_key', 'auto_write_allowed':False})
    if isinstance(exc, ValidationError):
        detail = exc.errors(include_url=False, include_context=False, include_input=False)
    else:
        logger.error("category tool failed: %s", type(exc).__name__)
        detail = "处理未完成；请核对供应商状态与费用台账"
    return json.dumps({"status": "error", "error": detail, "auto_write_allowed": False}, ensure_ascii=False)


def register_category_blitz_mcp_tools(mcp: Any, store: Any) -> dict[str, Callable[..., Any]]:
    @mcp.tool()
    async def run_category_blitz_teardown(
        brand_count: int = 32, ads_per_brand: int = 20, max_ads: int = 640,
        mode: str = "turbo_corpus", locale: str | None = None, market: str | None = None,
        zone: str = "all", category_id: str = "ALL", max_cost_usd: float = 0.05, classifier: str = "auto",
    ) -> str:
        """Run synthetic examples or explicitly requested budgeted live evidence collection."""
        try:
            if mode == "live_tri_key":
                active = getattr(sys.modules.get('mcp_server'), 'store', store)
                payload = dict(mode=mode, locale=locale or ('UK' if market == 'EU' else 'US'), zone=zone,
                               brand_count=brand_count, max_ads=max_ads, max_cost_usd=max_cost_usd, classifier=classifier)
                return json.dumps(await run_live(LiveRequest.model_validate(payload), active), ensure_ascii=False, allow_nan=False)
            options = BlitzRequest.model_validate(dict(brand_count=brand_count, ads_per_brand=ads_per_brand, max_ads=max_ads,
                                                       mode=mode, locale=locale, market=market, zone=zone, category_id=category_id))
            return json.dumps(await run_blitz(options), ensure_ascii=False, allow_nan=False)
        except Exception as exc:
            return _error(exc)

    @mcp.tool()
    async def generate_category_whitespace_counter_play(
        brand: str = "Elvie", market: str = "NA", awareness_stage: str = "PROBLEM_AWARE",
    ) -> str:
        """Build stock-gated, compliance-audited example scripts requiring human review; no writes."""
        try:
            options = CounterRequest(brand=brand, market=market, awareness_stage=awareness_stage)
            result = await asyncio.to_thread(generate_counter_play, options)
            return json.dumps(result, ensure_ascii=False, allow_nan=False)
        except Exception as exc:
            return _error(exc)

    return {"run_category_blitz_teardown": run_category_blitz_teardown,
            "generate_category_whitespace_counter_play": generate_category_whitespace_counter_play}
