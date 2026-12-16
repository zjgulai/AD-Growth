"""Four v4.8 Brand Guard / Competitor Aff MCP tools."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import sys
import threading
from typing import Any

from ad_growth.brand_aff_service import MAX_INLINE_CSV_BYTES, competitor_aff_summary, scan_brand_guard, scan_competitor_aff
from ad_growth.brand_bidding_guard import uncloak_redirect_chain
from ad_growth.competitor_affiliate_intel import parse_optional_bool, plan_momcozy_affiliate_poaching_counter_offer as _plan_offer

MAX_POACH_BATCH_CSV_BYTES = 256 * 1024
MAX_POACH_BATCH_OUTPUT_BYTES = 1024 * 1024


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def _run_async(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    box: dict[str, Any] = {}
    def runner() -> None:
        try:
            box["result"] = asyncio.run(coro)
        except Exception as exc:
            box["error"] = exc
    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("result")


def _check_csv_text(csv_text: str) -> None:
    if len(str(csv_text or "").encode("utf-8")) > MAX_INLINE_CSV_BYTES:
        raise ValueError("csv_text exceeds the 10MB inline MCP bridge cap")


def _csv_rows(csv_text: str) -> list[dict[str, str]]:
    return [{str(k or "").strip(): str(v or "").strip() for k, v in row.items() if k is not None} for row in csv.DictReader(io.StringIO((csv_text or "").removeprefix("\ufeff")))]


async def _uncloak_batch(rows: list[dict[str, str]], allow_network: bool, max_hops: int) -> dict[str, Any]:
    cap = 20 if allow_network else 100
    if len(rows) > cap:
        raise ValueError(f"uncloak csv_text batch cap is {cap} rows")
    results = []
    for index, row in enumerate(rows, start=1):
        url = row.get("url") or row.get("ad_url") or ""
        try:
            results.append(await uncloak_redirect_chain(url, max_hops=max_hops, allow_network=allow_network))
        except ValueError as exc:
            results.append({"input_url": url, "status": "INPUT_ERROR", "error": str(exc), "row_index": index})
        except Exception as exc:
            results.append({"input_url": url, "status": "UNCLOAK_RUNTIME_ERROR", "error": type(exc).__name__, "row_index": index})
    return {"status": "OK", "batch_mode": "mcp_csv_text", "row_count": len(results), "results": results, "allow_network": allow_network}


def _poach_batch_market(value: Any) -> str:
    market = str(value or "NA").strip().upper()
    if market in {"NA", "EU"}:
        return market
    if market in {"US", "CA"}:
        return "NA"
    if market in {"GB", "DE", "FR"}:
        return "EU"
    return market


def register_brand_aff_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register v4.8 tools and return direct Python callables for composition tests."""

    def active_store() -> Any:
        module = sys.modules.get("mcp_server")
        return getattr(module, "store", store) if module is not None else store

    @mcp.tool()
    def scan_offsite_brand_bidding_violations(
        market: str = "US",
        keywords: str = "",
        max_cost_usd: float = 0.0,
        provider: str = "auto",
        allow_network: bool = False,
        csv_text: str = "",
    ) -> str:
        """Scan or ingest paid-SERP evidence for Momcozy brand-bidding hijack, copycat, infringement and legal-conquest verdicts."""
        try:
            _check_csv_text(csv_text)
            result = _run_async(scan_brand_guard(active_store(), market=market, keywords=keywords, max_cost_usd=max_cost_usd, provider=provider, allow_network=allow_network, csv_text=csv_text))
            return _json(result)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def uncloak_and_attribute_suspicious_ad_url(
        url: str = "",
        allow_network: bool = False,
        max_hops: int = 8,
        csv_text: str = "",
    ) -> str:
        """Statically unwrap or zero-trust network-uncloak suspicious ad URLs and attribute affiliate-network fingerprints."""
        try:
            _check_csv_text(csv_text)
            if csv_text.strip():
                result = _run_async(_uncloak_batch(_csv_rows(csv_text), allow_network, max_hops))
                return _json(result)
            result = _run_async(uncloak_redirect_chain(url, max_hops=max_hops, allow_network=allow_network))
            return _json(result)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def analyze_competitor_affiliate_landscape(
        market: str = "NA",
        max_cost_usd: float = 0.0,
        csv_text: str = "",
        refresh: bool = False,
        include_monid_zero_cost: bool = True,
        include_serp: bool = True,
    ) -> str:
        """Analyze competitor affiliate touchpoints, channel tiers, strategic movement signals and poaching watchlist."""
        try:
            _check_csv_text(csv_text)
            requested_cost = float(max_cost_usd or 0.0)
            if not csv_text.strip() and not refresh and requested_cost == 0.0:
                return _json(competitor_aff_summary(active_store()))
            result = _run_async(scan_competitor_aff(active_store(), market=market, max_cost_usd=max_cost_usd, csv_text=csv_text, refresh=refresh or requested_cost != 0.0, include_monid_zero_cost=include_monid_zero_cost, include_serp=include_serp))
            return _json(result)
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def plan_momcozy_affiliate_poaching_counter_offer(
        competitor: str = "Eufy",
        publisher_name: str = "",
        publisher_domain_or_channel: str = "",
        channel_type: str = "EDITORIAL_AUTHORITY",
        market: str = "NA",
        monthly_traffic_or_views: float = 0,
        comp_comm_pct: float = 0.0,
        discount_pct: float = 0.0,
        promo_code: str = "",
        rank_position_in_article: int = 0,
        momcozy_present: bool = False,
        momcozy_rank: int = 0,
        planned_fan_discount_pct: float = 10.0,
        csv_text: str = "",
    ) -> str:
        """Closed-world margin-floored Momcozy affiliate poaching counter-offer planner with compliant bilingual BD briefs."""
        try:
            _check_csv_text(csv_text)
            if csv_text.strip():
                if len(csv_text.encode("utf-8")) > MAX_POACH_BATCH_CSV_BYTES:
                    raise ValueError("poaching csv_text exceeds the 256KB batch input cap")
                rows = _csv_rows(csv_text)
                if len(rows) > 100:
                    raise ValueError("poaching csv_text batch cap is 100 rows")
                plans = []
                output_bytes = 0
                for row in rows:
                    plan = _plan_offer(
                        competitor=row.get("competitor") or competitor,
                        publisher_name=row.get("publisher_name") or publisher_name,
                        publisher_domain_or_channel=row.get("publisher_domain_or_channel") or publisher_domain_or_channel,
                        channel_type=row.get("channel_type") or channel_type,
                        market=_poach_batch_market(row.get("market") or market),
                        monthly_traffic_or_views=row.get("monthly_traffic_or_views") or 0.0,
                        comp_comm_pct=row.get("comp_comm_pct") or 0.0,
                        discount_pct=row.get("discount_pct") or 0.0,
                        promo_code=row.get("promo_code") or promo_code,
                        rank_position_in_article=row.get("rank_position_in_article") or 0,
                        momcozy_present=parse_optional_bool(row.get("momcozy_present")),
                        momcozy_rank=row.get("momcozy_rank") or 0,
                        planned_fan_discount_pct=row.get("planned_fan_discount_pct") or planned_fan_discount_pct,
                    )
                    output_bytes += len(json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8"))
                    if output_bytes > MAX_POACH_BATCH_OUTPUT_BYTES:
                        raise ValueError("poaching csv_text batch output budget exceeded; reduce rows or field sizes")
                    plans.append(plan)
                payload = {"status": "OK", "batch_mode": "mcp_csv_text", "row_count": len(plans), "plans": plans}
                serialized = _json(payload)
                if len(serialized.encode("utf-8")) > MAX_POACH_BATCH_OUTPUT_BYTES:
                    raise ValueError("poaching csv_text batch output budget exceeded; reduce rows or field sizes")
                return serialized
            return _json(_plan_offer(
                competitor=competitor, publisher_name=publisher_name, publisher_domain_or_channel=publisher_domain_or_channel,
                channel_type=channel_type, market=market, monthly_traffic_or_views=monthly_traffic_or_views,
                comp_comm_pct=comp_comm_pct, discount_pct=discount_pct, promo_code=promo_code,
                rank_position_in_article=rank_position_in_article, momcozy_present=momcozy_present,
                momcozy_rank=momcozy_rank, planned_fan_discount_pct=planned_fan_discount_pct,
            ))
        except (ValueError, TypeError) as exc:
            return _json({"status": "error", "error": str(exc)})

    return {
        "scan_offsite_brand_bidding_violations": scan_offsite_brand_bidding_violations,
        "uncloak_and_attribute_suspicious_ad_url": uncloak_and_attribute_suspicious_ad_url,
        "analyze_competitor_affiliate_landscape": analyze_competitor_affiliate_landscape,
        "plan_momcozy_affiliate_poaching_counter_offer": plan_momcozy_affiliate_poaching_counter_offer,
    }
