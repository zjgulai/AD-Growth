"""v4.9 Live Autopilot dual-engine orchestrator for Brand Guard and Competitor Aff intelligence."""
from __future__ import annotations

import asyncio
import json
import os
import urllib.parse
from typing import Any

from ad_growth import data_hub_store as hub
from ad_growth.config import settings
from ad_growth.credential_vault import resolve_secret
from ad_growth.data_hub_store import get_policy
from ad_growth.data_router_budget import monthly_budget_exceeded, paid_wallet_allowed, release_paid_daily_budget, reserve_paid_daily_budget
from ad_growth.exa_client import search_editorial_and_affiliate_pages
from ad_growth.monid_client import run_monid_endpoint_and_wait
from ad_growth.paid_serp_normalize import normalize_paid_serp_item
from ad_growth.redirect_uncloaker import scan_affiliate_fingerprint_chain, static_unwrap_url
from ad_growth.tikhub_client import harvest_youtube_review_affiliate_links
from ad_growth.workspace_slots import current_slot

DEFAULT_MONID_SERP_COST = 0.00015
DEFAULT_EXA_SWEEP_COST = 0.007
DEFAULT_TIKHUB_SWEEP_COST = 0.0075


def _monid_serp_config() -> tuple[str, str]:
    provider = os.getenv("MONID_SERP_PROVIDER", "").strip() or str(getattr(settings, "monid_serp_provider", "") or "").strip()
    endpoint = os.getenv("MONID_SERP_ENDPOINT", "").strip() or str(getattr(settings, "monid_serp_endpoint", "") or "").strip()
    return provider, endpoint


def can_use_live_paid_sources(store: Any, max_cost_usd: float) -> bool:
    """Check if paid wallet is allowed and caller specified non-zero budget."""
    if max_cost_usd <= 0.0:
        return False
    return paid_wallet_allowed(store)


async def execute_extra_connector(connector_id: str, target_query: str, market: str, *, serp_result_type: str = "mixed", store: Any = None) -> dict[str, Any] | None:
    """Dispatch v4.9 live connectors without growing data_router.py beyond its line budget."""
    if connector_id == "exa_semantic_search":
        res = await search_editorial_and_affiliate_pages(target_query, mode="auto", num_results=6, store=store)
        rows = [
            {"title": r.get("title", ""), "url": r.get("url", ""), "text": r.get("text", ""), "highlights": r.get("highlights", []),
             "extras_links": r.get("extras_links", []), "published_date": r.get("published_date", ""), "provider_mode": "live_exa_semantic"}
            for r in res.get("results") or []
        ]
        return {"rows": rows, "markdown": "\n\n".join(f"## {r.get('title','')}\n{r.get('text','')}" for r in rows), "calls": 1, "cost_usd": float(res.get("cost_usd") or 0.0), "mode": "live_exa_semantic", "paid_coverage": True}
    if connector_id == "exa_contents_extract":
        from ad_growth.exa_client import extract_contents
        res = await extract_contents([target_query], store=store)
        rows = res.get("results") or []
        return {"rows": rows, "markdown": str(rows)[:4000], "calls": len(rows) or 1, "cost_usd": float(res.get("cost_usd") or 0.0), "mode": "live_exa_contents"}
    if connector_id == "monid_paid_google_serp":
        provider, endpoint = _monid_serp_config()
        if not provider or not endpoint:
            raise ValueError("Monid SERP provider/endpoint 未配置：请设置 MONID_SERP_PROVIDER 与 MONID_SERP_ENDPOINT 并用 /v1/inspect 核验")
        raw_input = os.getenv("MONID_SERP_INPUT_JSON", "").strip() or str(getattr(settings, "monid_serp_input_json", "") or "").strip()
        search_type = "paid" if serp_result_type == "paid" else "mixed"
        input_body: dict[str, Any] = {"query": target_query, "market": market, "search_type": search_type}
        if raw_input:
            parsed = json.loads(raw_input)
            if not isinstance(parsed, dict):
                raise ValueError("MONID_SERP_INPUT_JSON must be a JSON object")
            input_body = {**parsed, "query": target_query, "market": market, "search_type": search_type}
        res = await run_monid_endpoint_and_wait(provider, endpoint, input_body, store=store)
        out = res.get("output")
        items = out if isinstance(out, list) else ((out.get("ads") or out.get("results") or out.get("items")) if isinstance(out, dict) else [])
        rows = []
        for it in items or []:
            if isinstance(it, dict):
                row = normalize_paid_serp_item(it)
                row.setdefault("keyword", target_query)
                row.setdefault("market", market)
                row.setdefault("provider_mode", "live_monid_paid_serp")
                rows.append(row)
        return {"rows": rows, "markdown": "\n\n".join(f"## {r.get('title','')}\n{r.get('description','')}" for r in rows), "calls": 1, "cost_usd": float(res.get("cost_usd") or 0.0), "mode": "live_monid_paid_serp", "paid_coverage": True}
    if connector_id == "tikhub_youtube_desc_harvester":
        res = await harvest_youtube_review_affiliate_links(target_query, max_videos=4, store=store)
        rows = res.get("videos") or []
        return {"rows": rows, "markdown": "\n\n".join(f"## {r.get('title','')}\n{r.get('description','')}" for r in rows), "calls": int(res.get("calls_made") or 1), "cost_usd": float(res.get("cost_usd") or 0.0), "mode": "live_tikhub_youtube"}
    return None


def _cached_rows(store: Any, cache_key: str) -> list[dict[str, Any]] | None:
    cached = hub.cache_get(store, cache_key)
    if cached and not cached.get("expired"):
        raw_meta = cached.get("metadata")
        meta = raw_meta if isinstance(raw_meta, dict) else {}
        rows = meta.get("rows")
        if isinstance(rows, list) and rows:
            return rows
    return None


async def execute_monid_brand_guard_serp(
    store: Any,
    terms: list[str],
    market: str,
    *,
    max_cost_usd: float = 0.50,
) -> dict[str, Any]:
    """Execute live Google Paid SERP sweep via Monid 0-Markup gateway."""
    if not resolve_secret(store, "MONID_API_KEY"):
        return {"status": "BLOCKED_KEY_MISSING", "rows": [], "cost_usd": 0.0, "errors": [{"status": "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY"}]}
    policy = get_policy(store)
    if policy.get("max_cost_zero_lock"):
        return {"status": "BLOCKED_MAX_COST_ZERO_LOCK", "rows": [], "cost_usd": 0.0, "errors": [{"status": "PAID_SERP_SKIPPED_MAX_COST_ZERO"}]}
    if not policy.get("allow_monid_paid_wallet"):
        return {"status": "BLOCKED_MONID_PAID_WALLET_DISABLED", "rows": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MONID_PAID_WALLET_DISABLED", "blocker": "Monid 充值钱包已关闭，请在数据源策略中开启"}]}
    provider, endpoint = _monid_serp_config()
    if not provider or not endpoint:
        return {"status": "BLOCKED_MONID_SERP_UNCONFIGURED", "rows": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MONID_SERP_UNCONFIGURED", "blocker": "请设置 MONID_SERP_PROVIDER 与 MONID_SERP_ENDPOINT 并通过 /v1/inspect 核验后重试"}]}

    est_total = round(len(terms) * DEFAULT_MONID_SERP_COST, 6)
    if max_cost_usd <= 0.0 or est_total > max_cost_usd:
        return {"status": "BLOCKED_MAX_COST_CAP", "rows": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MAX_COST_CAP", "estimated_cost_usd": est_total, "max_cost_usd": max_cost_usd}]}
    if est_total > float(policy.get("per_run_cap_usd") or 0.0):
        return {"status": "BLOCKED_BUDGET_CAP", "rows": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_BUDGET_CAP", "blocker": "per_run_cap_usd exceeded"}]}
    if monthly_budget_exceeded(store, est_total, float(policy.get("monthly_workspace_cap_usd") or 220.0)):
        return {"status": "BLOCKED_MONTHLY_BUDGET_CAP", "rows": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MONTHLY_BUDGET_CAP", "blocker": "monthly_workspace_cap_usd would be exceeded"}]}
    token = reserve_paid_daily_budget(store, est_total, float(policy.get("daily_workspace_cap_usd") or 5.0), enforce_positive=True)
    if token is None:
        return {"status": "BLOCKED_BUDGET_CAP", "rows": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_BUDGET_CAP", "blocker": "daily_workspace_cap_usd would be exceeded"}]}

    collected_rows: list[dict[str, Any]] = []
    scan_errors: list[dict[str, Any]] = []
    total_cost = 0.0
    calls_made = 0
    cache_hits = 0
    raw_input = os.getenv("MONID_SERP_INPUT_JSON", "").strip() or str(getattr(settings, "monid_serp_input_json", "") or "").strip()
    configured_input: dict[str, Any] = {}
    if raw_input:
        try:
            parsed = json.loads(raw_input)
            if isinstance(parsed, dict):
                configured_input = dict(parsed)
        except json.JSONDecodeError:
            pass
    try:
        for term in terms:
            cache_key = hub.scoped_cache_key("serp_seo_geo", term, market, slot=current_slot(), connector_id="monid_paid_google_serp", params={"provider": provider, "endpoint": endpoint, "input": configured_input})
            cached = _cached_rows(store, cache_key)
            if cached is not None:
                collected_rows.extend(cached)
                cache_hits += 1
                continue
            if round(total_cost + DEFAULT_MONID_SERP_COST, 6) > max_cost_usd:
                scan_errors.append({"keyword": term, "status": "BLOCKED_MAX_COST_CAP", "blocker": "cumulative scan budget exhausted"})
                break
            input_payload = {**configured_input, "query": term, "market": market, "search_type": "paid"}
            try:
                res = await run_monid_endpoint_and_wait(provider, endpoint, input_payload, timeout_sec=15.0, store=store)
                cost = float(res.get("cost_usd") or DEFAULT_MONID_SERP_COST)
                total_cost = round(total_cost + cost, 6)
                calls_made += 1
                hub.save_ledger_entry(store, {"run_id": f"monid-{term}"[:80], "connector_id": "monid_paid_google_serp", "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": cost, "results_count": len(res.get("output") or []) if isinstance(res.get("output"), list) else 0})
                raw_items = res.get("output")
                items = raw_items if isinstance(raw_items, list) else (raw_items.get("ads") or raw_items.get("results") or raw_items.get("items") if isinstance(raw_items, dict) else [])
                term_rows: list[dict[str, Any]] = []
                for it in items or []:
                    if not isinstance(it, dict):
                        continue
                    row = normalize_paid_serp_item(it)
                    row.setdefault("keyword", term)
                    row.setdefault("market", market)
                    row.setdefault("provider_mode", "live_monid_paid_serp")
                    row.setdefault("source_evidence", {"provider": "monid", "endpoint": endpoint, "query": term})
                    term_rows.append(row)
                if term_rows:
                    collected_rows.extend(term_rows)
                    hub.cache_put(store, cache_key, "\n\n".join(f"## {r.get('title','')}\n{r.get('description','')}" for r in term_rows), "monid_paid_google_serp", metadata={"rows": term_rows, "provider_mode": "live_monid_paid_serp", "source_evidence": {"provider": "monid", "endpoint": endpoint, "query": term}})
            except BaseException as exc:
                hub.save_ledger_entry(store, {"run_id": f"monid-{term}"[:80], "connector_id": "monid_paid_google_serp", "status": "CANCELLED" if not isinstance(exc, Exception) else "FAILED", "billing_type": "PER_CALL", "cost_usd": float(getattr(exc, "cost_usd", 0.0) or 0.0)})
                if not isinstance(exc, Exception):
                    raise
                scan_errors.append({"keyword": term, "status": getattr(exc, "status", "UPSTREAM_ERROR"), "blocker": str(exc)})
    finally:
        release_paid_daily_budget(token)

    return {
        "status": "COMPLETED" if collected_rows else ("FAILED" if scan_errors else "NO_DATA"),
        "rows": collected_rows, "cost_usd": round(total_cost, 6), "calls": calls_made,
        "cache_hit": cache_hits > 0 and calls_made == 0, "scan_errors": scan_errors,
        "provider_mode": "live_monid_paid_serp",
    }

async def execute_competitor_aff_live_sweep(
    store: Any,
    competitors: list[str],
    market: str,
    *,
    max_cost_usd: float = 0.50,
) -> dict[str, Any]:
    """Parallel dual-engine live sweep using Exa semantic search and TikHub YouTube desc harvester."""
    policy = get_policy(store)
    has_exa = bool(resolve_secret(store, "EXA_API_KEY"))
    has_tikhub = bool(resolve_secret(store, "TIKHUB_API_KEY"))
    if not has_exa and not has_tikhub:
        return {"status": "BLOCKED_NO_KEYS", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "LIVE_PROVIDER_UNAVAILABLE_NO_KEYS"}]}
    if max_cost_usd <= 0.0:
        return {"status": "BLOCKED_MAX_COST_CAP", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MAX_COST_CAP", "blocker": "max_cost_usd must be positive for live engines"}]}
    if policy.get("max_cost_zero_lock"):
        return {"status": "BLOCKED_MAX_COST_ZERO_LOCK", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "PAID_SERP_SKIPPED_MAX_COST_ZERO"}]}
    if not policy.get("allow_monid_paid_wallet"):
        return {"status": "BLOCKED_MONID_PAID_WALLET_DISABLED", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MONID_PAID_WALLET_DISABLED"}]}

    est_total = round(len(competitors) * ((DEFAULT_EXA_SWEEP_COST if has_exa else 0.0) + (DEFAULT_TIKHUB_SWEEP_COST if has_tikhub else 0.0)), 6)
    if est_total <= 0.0 or est_total > max_cost_usd:
        return {"status": "BLOCKED_MAX_COST_CAP", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MAX_COST_CAP", "estimated_cost_usd": est_total, "max_cost_usd": max_cost_usd}]}
    if est_total > float(policy.get("per_run_cap_usd") or 0.0):
        return {"status": "BLOCKED_BUDGET_CAP", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_BUDGET_CAP"}]}
    if monthly_budget_exceeded(store, est_total, float(policy.get("monthly_workspace_cap_usd") or 220.0)):
        return {"status": "BLOCKED_MONTHLY_BUDGET_CAP", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MONTHLY_BUDGET_CAP"}]}

    cache_key = hub.scoped_cache_key("competitor_aff", ",".join(competitors), market, slot=current_slot(), connector_id="exa_tikhub_live", params={"exa": has_exa, "tikhub": has_tikhub})
    cached = _cached_rows(store, cache_key)
    if cached is not None:
        cached_meta = (hub.cache_get(store, cache_key) or {}).get("metadata") or {}
        cached_sources = cached_meta.get("sources_used") if isinstance(cached_meta, dict) else []
        return {"status": "COMPLETED", "touchpoints": cached, "cost_usd": 0.0, "errors": [], "sources_used": cached_sources if isinstance(cached_sources, list) else [], "provider_mode": "live_provider", "data_source_mode": "live_provider", "cache_hit": True}

    token = reserve_paid_daily_budget(store, est_total, float(policy.get("daily_workspace_cap_usd") or 5.0), enforce_positive=True)
    if token is None:
        return {"status": "BLOCKED_BUDGET_CAP", "touchpoints": [], "cost_usd": 0.0, "errors": [{"status": "BLOCKED_BUDGET_CAP"}]}

    touchpoints: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    total_cost = 0.0
    calls_made = 0
    sources_used: list[str] = []

    async def _sweep_competitor(comp: str) -> None:
        nonlocal total_cost, calls_made
        sub_cost = 0.0
        if has_exa:
            try:
                exa_res = await search_editorial_and_affiliate_pages(f"{comp} breast pump reviews and best deals", mode="auto", num_results=6, store=store)
                exa_cost = float(exa_res.get("cost_usd") or 0.0)
                sub_cost += exa_cost; calls_made += 1
                hub.save_ledger_entry(store, {"run_id": f"exa-{comp}"[:80], "connector_id": "exa_semantic_search", "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": exa_cost, "results_count": int(exa_res.get("results_count") or 0)})
                sources_used.append("live_exa_semantic")
                for r in exa_res.get("results") or []:
                    url = r.get("url") or ""
                    article_domain = urllib.parse.urlparse(url).netloc.lower()
                    extras = r.get("extras_links") or []
                    for out_url in ([url] + extras)[:8]:
                        domain = urllib.parse.urlparse(out_url).netloc.lower()
                        fp = scan_affiliate_fingerprint_chain([out_url] + static_unwrap_url(out_url))
                        touchpoints.append({
                            "competitor": comp, "market": market,
                            "publisher_name": r.get("title") or article_domain or domain, "publisher_domain_or_channel": article_domain or domain,
                            "outbound_aff_url": out_url, "monthly_traffic_or_views": 15000.0,
                            "rank_position_in_article": 1, "momcozy_present": False,
                            "fingerprint": fp, "provider_mode": "live_exa_semantic",
                        })
            except Exception as exc:
                hub.save_ledger_entry(store, {"run_id": f"exa-{comp}"[:80], "connector_id": "exa_semantic_search", "status": "FAILED", "billing_type": "PER_CALL", "cost_usd": 0.0})
                errors.append({"competitor": comp, "provider": "exa", "status": getattr(exc, "status", "UPSTREAM_ERROR"), "error": str(exc)})
        if has_tikhub:
            try:
                yt_res = await harvest_youtube_review_affiliate_links(f"{comp} wearable breast pump review", max_videos=4, store=store)
                yt_cost = float(yt_res.get("cost_usd") or 0.0)
                sub_cost += yt_cost; calls_made += 1
                hub.save_ledger_entry(store, {"run_id": f"tikhub-{comp}"[:80], "connector_id": "tikhub_youtube_desc_harvester", "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": yt_cost, "results_count": int(yt_res.get("videos_count") or 0)})
                sources_used.append("live_tikhub_youtube")
                for v in yt_res.get("videos") or []:
                    links = v.get("extracted_links") or []
                    promos = v.get("promo_codes") or []
                    first_promo = promos[0] if promos else ""
                    for link in links[:5]:
                        domain = urllib.parse.urlparse(link).netloc.lower()
                        fp = scan_affiliate_fingerprint_chain([link] + static_unwrap_url(link))
                        touchpoints.append({
                            "competitor": comp, "market": market,
                            "publisher_name": v.get("channel_name") or v.get("title") or domain,
                            "publisher_domain_or_channel": "youtube.com",
                            "outbound_aff_url": link, "promo_code": first_promo,
                            "monthly_traffic_or_views": float(v.get("views") or 8000.0),
                            "rank_position_in_article": 1, "momcozy_present": False,
                            "fingerprint": fp, "provider_mode": "live_tikhub_youtube",
                        })
            except Exception as exc:
                hub.save_ledger_entry(store, {"run_id": f"tikhub-{comp}"[:80], "connector_id": "tikhub_youtube_desc_harvester", "status": "FAILED", "billing_type": "PER_CALL", "cost_usd": 0.0})
                errors.append({"competitor": comp, "provider": "tikhub", "status": getattr(exc, "status", "UPSTREAM_ERROR"), "error": str(exc)})
        total_cost += sub_cost

    try:
        await asyncio.gather(*[_sweep_competitor(c) for c in competitors], return_exceptions=True)
        if touchpoints:
            hub.cache_put(store, cache_key, "\n\n".join(f"## {t.get('publisher_name','')}\n{t.get('outbound_aff_url','')}" for t in touchpoints), "exa_tikhub_live", metadata={"rows": touchpoints, "provider_mode": "live_provider", "sources_used": list(dict.fromkeys(sources_used)), "source_evidence": {"sources": sorted(set(sources_used))}})
    except asyncio.CancelledError:
        hub.save_ledger_entry(store, {"run_id": "live-sweep-cancelled", "connector_id": "exa_tikhub_live", "status": "CANCELLED", "billing_type": "PER_CALL", "cost_usd": 0.0})
        raise
    finally:
        release_paid_daily_budget(token)

    return {
        "status": "COMPLETED" if touchpoints else "FAILED",
        "touchpoints": touchpoints,
        "cost_usd": round(total_cost, 6),
        "errors": errors,
        "sources_used": list(dict.fromkeys(sources_used)),
        "data_source_mode": "live_provider",
        "estimated_cost_usd": est_total,
        "calls": calls_made,
        "cache_hit": False,
    }
