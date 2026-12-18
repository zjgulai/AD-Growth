"""Executable data router: Discover/Inspect/Run with hard budget circuit breakers, shared-pool
quota tracking, SHA-256 cache-first execution, a three-level waterfall (free primary -> micro-cent
fallback -> deterministic replay) and the zero-cost YouTube/Reddit -> VoC counter-pack adapter.

Architecture red line: all external HTTP lives in provider_clients / live_radar hoisted clients;
no fetch logic is reimplemented here, and no voc_miner clustering/SKU/compliance logic is copied.
"""
from __future__ import annotations

import math
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from ad_growth import data_catalog as catalog
from ad_growth import data_hub_store as hub
from ad_growth.credential_vault import resolve_secret
from ad_growth.live_radar import _REPLAY_ADS, _target_is_forbidden
from ad_growth.data_router_budget import monthly_budget_exceeded, paid_wallet_allowed, release_paid_daily_budget, reserve_paid_daily_budget, validated_execution_inputs
from ad_growth.data_router_voc import _REPLAY_SOCIAL_VOC, ingest_free_youtube_reddit_to_voc_pack, normalize_social_voc_rows
from ad_growth.provider_clients import (
    MonidRunError, fetch_dataforseo_amazon_reviews, fetch_dataforseo_serp, fetch_firecrawl_markdown,
    fetch_litescrape_google_paid_ads, fetch_litescrape_google_search, fetch_litescrape_shopify_products,
    monid_key_configured, monid_run_and_wait,
)
from ad_growth.workspace_slots import current_slot

SCOPED_PAID_CONNECTORS = {"monid_paid_google_serp", "exa_semantic_search", "exa_contents_extract", "tikhub_youtube_desc_harvester"}

SFT_POOL_HOURLY_CAP = 50
SFT_POOL_DAILY_CAP = 200
SFT_GLOBAL_DAILY_CAP = 300
def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def discover_connectors(store: Any, scenario: str = "all", tier: str = "all") -> dict[str, Any]:
    """Stage-1 catalog listing. Always $0: pure metadata plus live quota/config state."""
    connectors = catalog.list_connectors(scenario=scenario, tier=tier, store=store)
    policy = hub.get_policy(store)
    usage = hub.pool_usage(store, "sft_social")
    return {
        "scenario_filter": scenario, "tier_filter": tier,
        "scenario_categories": catalog.SCENARIO_CATEGORIES,
        "connectors": connectors, "connector_count": len(connectors),
        "policy": policy,
        "sft_social_pool": {**usage, "hourly_cap": SFT_POOL_HOURLY_CAP, "daily_cap": SFT_POOL_DAILY_CAP, "sft_global_daily_cap": SFT_GLOBAL_DAILY_CAP, "note": "六平台共享池:instagram/youtube/tiktok/x/reddit/linkedin"},
        "spend_today_usd": hub.spend_today_usd(store),
        "spend_month_usd": hub.spend_month_usd(store),
        "monid_key_configured": monid_key_configured(),
        "generated_at": _now_iso(), "cost_usd": 0.0,
    }


def _normalize_eu_countries(value: Any) -> list[str]:
    raw = ["DE"] if value in (None, "") else (value if isinstance(value, list) else str(value).split(","))
    countries = list(dict.fromkeys(str(x).strip().upper() for x in raw if str(x).strip()))
    if not countries or any(c not in {"DE", "GB", "FR"} for c in countries):
        raise ValueError("eu_countries must be a non-empty subset of DE, GB, FR")
    return countries


def inspect_connector_run(store: Any, connector_id: str, planned_calls: int = 20, expected_results_per_call: int = 20, eu_countries: Any = None) -> dict[str, Any]:
    """Stage-2 dry-run estimate. Always $0: verdict + cost math across all six pricing models."""
    conn = catalog.get_connector(connector_id)
    if not conn:
        raise ValueError(f"unknown connector_id: {connector_id}")
    countries = _normalize_eu_countries(eu_countries)
    fanout = len(countries)
    per_country_calls = max(1, int(planned_calls or 1))
    planned_calls = per_country_calls * fanout
    policy = hub.get_policy(store)
    est = catalog.estimate_data_api_cost(conn, planned_calls, expected_results_per_call)
    ratio = catalog.price_trap_ratio(conn)
    usage = hub.pool_usage(store, conn["quota_pool_key"]) if conn["quota_pool_key"] else {"pool_hourly_used": 0, "pool_daily_used": 0, "sft_global_daily_used": 0}
    pool_exhausted = bool(conn["quota_pool_key"]) and (
        usage["pool_hourly_used"] >= (conn["free_quota_hourly"] or 10**9)
        or usage["pool_daily_used"] >= (conn["free_quota_daily"] or 10**9)
        or usage["sft_global_daily_used"] >= SFT_GLOBAL_DAILY_CAP
    )
    spend_today = hub.spend_today_usd(store)
    spend_month = hub.spend_month_usd(store)
    if conn["tier"] == "free_zero":
        verdict = "QUOTA_EXHAUSTED_WILL_WATERFALL" if pool_exhausted else "ALLOW_FREE"
    elif ratio >= catalog.PRICE_TRAP_RATIO_THRESHOLD or conn["price_trap_warning"]:
        verdict = "WARN_PRICE_TRAP"
    elif policy["max_cost_zero_lock"]:
        verdict = "BLOCKED_MAX_COST_ZERO_LOCK"
    elif est > policy["per_run_cap_usd"]:
        verdict = "BLOCKED_PER_RUN_CAP"
    elif spend_today + est > policy["daily_workspace_cap_usd"]:
        verdict = "BLOCKED_DAILY_WORKSPACE_CAP"
    elif spend_month + est > policy["monthly_workspace_cap_usd"]:
        verdict = "BLOCKED_MONTHLY_BUDGET_CAP"
    else:
        verdict = "ALLOW_WITHIN_CAP"
    return {
        "connector_id": connector_id, "connector": {**conn, "is_configured": catalog.connector_is_configured(conn, store), "config_source": catalog.connector_config_source(conn, store)},
        "planned_calls": planned_calls, "planned_calls_per_country": per_country_calls,
        "expected_results_per_call": expected_results_per_call,
        "eu_countries": countries, "eu_country_fanout_multiplier": fanout,
        "estimated_data_api_cost_usd": est, "pricing_model": conn["pricing_model"],
        "price_trap_ratio_vs_cheapest": ratio, "verdict": verdict,
        "pool_state": usage, "spend_today_usd": spend_today, "spend_month_usd": spend_month, "policy": policy,
        "verdict_notes": {
            "ALLOW_FREE": "$0 配额内,可直接执行", "QUOTA_EXHAUSTED_WILL_WATERFALL": "共享池耗尽,执行时将瀑布降级",
            "WARN_PRICE_TRAP": f"单价为同场景最低价的 {ratio}x,超过 8x 工程阈值",
            "BLOCKED_MAX_COST_ZERO_LOCK": "纯白嫖锁开启,任何估价>0 的连接器硬拦截",
            "BLOCKED_PER_RUN_CAP": "预估超单次熔断上限", "BLOCKED_DAILY_WORKSPACE_CAP": "预估超单日工作区熔断上限",
            "BLOCKED_MONTHLY_BUDGET_CAP": f"预估超月度硬预算熔断上限 (${policy['monthly_workspace_cap_usd']})",
            "ALLOW_WITHIN_CAP": "熔断上限内,可执行",
        }.get(verdict, ""),
        "generated_at": _now_iso(), "cost_usd": 0.0,
    }


def _pool_exhausted(store: Any, conn: dict[str, Any]) -> bool:
    if not conn["quota_pool_key"]:
        return False
    usage = hub.pool_usage(store, conn["quota_pool_key"])
    return bool(
        usage["pool_hourly_used"] >= (conn["free_quota_hourly"] or 10**9)
        or usage["pool_daily_used"] >= (conn["free_quota_daily"] or 10**9)
        or usage["sft_global_daily_used"] >= SFT_GLOBAL_DAILY_CAP
    )


def _waterfall_candidates(scenario: str, explicit_connector_id: str = "") -> list[dict[str, Any]]:
    conns = [dict(c) for c in catalog.CONNECTORS if c["scenario"] == scenario and not c["price_trap_warning"]]
    if explicit_connector_id:
        conns = [c for c in conns if c["connector_id"] == explicit_connector_id]
    else:
        conns = [c for c in conns if c["recommended_waterfall_rank"] in (1, 2, 3)]
    return sorted(conns, key=lambda c: (c["recommended_waterfall_rank"], c["base_cost_usd"] or c["per_result_cost_usd"] or 0.0))


async def _execute_connector(conn: dict[str, Any], target_query: str, market: str, planned_calls: int, serp_result_type: str = "mixed", store: Any = None) -> dict[str, Any]:
    """Dispatch to the hoisted/shared clients only. Returns {rows, markdown, calls, cost_usd}."""
    started = time.monotonic()
    direct: dict[str, Any] | None = None
    if conn["connector_id"] == "firecrawl_scrape":
        direct = await fetch_firecrawl_markdown(target_query) if resolve_secret(None, "FIRECRAWL_API_KEY") else None
    elif conn["connector_id"] == "litescrape_serp":
        if resolve_secret(None, "LITESCRAPE_API_KEY"):
            direct = await (fetch_litescrape_google_paid_ads(target_query, market) if serp_result_type == "paid" else fetch_litescrape_google_search(target_query, market))
    elif conn["connector_id"] == "litescrape_shopify":
        direct = await fetch_litescrape_shopify_products(target_query) if resolve_secret(None, "LITESCRAPE_API_KEY") else None
    elif conn["connector_id"] == "dataforseo_serp":
        direct = await fetch_dataforseo_serp(target_query, market, serp_result_type=serp_result_type)
    elif conn["connector_id"] == "dataforseo_amazon":
        direct = await fetch_dataforseo_amazon_reviews(target_query, market)
    elif conn["connector_id"] in SCOPED_PAID_CONNECTORS:
        from ad_growth.live_autopilot_service import execute_extra_connector
        extra = await execute_extra_connector(conn["connector_id"], target_query, market, serp_result_type=serp_result_type, store=store)
        if extra is not None:
            return {**extra, "latency_ms": int((time.monotonic() - started) * 1000)}
    if direct is not None:
        return {**direct, "latency_ms": int((time.monotonic() - started) * 1000)}
    if conn["access_path"] == "monid_gateway" and conn["monid_provider"] and monid_key_configured() and not (conn["connector_id"] == "litescrape_serp" and serp_result_type == "paid"):
        input_body = {"query": target_query, "market": market, "limit": 20}
        if "transcript" in conn["monid_endpoint"]:
            input_body = {"video": target_query}
        result = await monid_run_and_wait(conn["monid_provider"], conn["monid_endpoint"], input_body, timeout_sec=25.0)
        output = result.get("output") or {}
        rows = output.get("results") or output.get("items") or ([output] if output else [])
        return {"rows": rows, "markdown": output.get("markdown") or str(output)[:4000], "calls": 1, "cost_usd": float(result.get("cost_usd") or 0.0), "latency_ms": int((time.monotonic() - started) * 1000), "mode": "monid_gateway"}
    if conn["connector_id"] == "scrapecreators_fb_ads":
        from ad_growth.provider_clients import _fetch_scrapecreators
        rows, calls = await _fetch_scrapecreators(target_query, min(50, planned_calls * 10), market)
        return {"rows": rows, "markdown": "\n\n".join(f"## {r.get('headline','')}\n{r.get('body_copy','')}" for r in rows), "calls": calls, "cost_usd": round(calls * conn["base_cost_usd"], 6), "latency_ms": int((time.monotonic() - started) * 1000), "mode": "direct_key"}
    if conn["connector_id"] == "tikhub_ads":
        from ad_growth.provider_clients import _fetch_tikhub
        rows, calls = await _fetch_tikhub(target_query, min(50, planned_calls * 10), market)
        return {"rows": rows, "markdown": "\n\n".join(f"## {r.get('headline','')}\n{r.get('body_copy','')}" for r in rows), "calls": calls, "cost_usd": round(calls * conn["base_cost_usd"], 6), "latency_ms": int((time.monotonic() - started) * 1000), "mode": "direct_key"}
    raise ValueError(f"connector {conn['connector_id']} is not executable in this environment (missing key or builtin probe)")


def _replay_payload(scenario: str, target_query: str, market: str) -> dict[str, Any]:
    if scenario == "social_video_voc":
        rows = [dict(r, competitor=r.get("competitor") or target_query) for r in _REPLAY_SOCIAL_VOC]
    elif scenario == "competitor_ads":
        rows = [dict(a) for a in _REPLAY_ADS]
    else:
        rows = [{"title": f"deterministic replay row for {scenario}", "body": f"synthetic offline evidence for '{target_query}' in {market}; configure provider keys for live data", "competitor": target_query, "market": market}]
    markdown = "\n\n".join(f"## {r.get('title','row')}\n{r.get('body','')}" for r in rows)
    return {"rows": rows, "markdown": markdown, "calls": 0, "cost_usd": 0.0, "latency_ms": 0, "mode": "deterministic_replay"}


async def execute_routed_collection(store: Any, scenario: str, target_query: str, market: str = "NA", max_cost_usd: float = 0.0, connector_id: str = "", planned_calls: int = 1, force_refresh: bool = False, serp_result_type: str = "mixed") -> dict[str, Any]:
    """Stage-3 execution: cache-first, hard maxCost:0 lock, pool quotas, budget breakers, waterfall."""
    if scenario not in catalog.SCENARIO_CATEGORIES:
        raise ValueError(f"scenario must be one of {sorted(catalog.SCENARIO_CATEGORIES)}")
    if serp_result_type not in {"mixed", "organic", "paid"}:
        raise ValueError("serp_result_type must be mixed, organic or paid")
    requested_max_cost, planned_calls = validated_execution_inputs(max_cost_usd, planned_calls)
    if _target_is_forbidden(target_query):
        raise ValueError("SSRF 防护拦截:采集目标不得指向内网、本机或云 metadata 地址")
    run_id = f"dhub-{uuid.uuid4().hex[:12]}"
    market = (market or "NA").upper()
    policy = hub.get_policy(store)
    purged = hub.purge_expired_raw_cache(store, ttl_days=policy["cache_ttl_days"])
    base_cache_key = hub.cache_key_for(scenario, target_query, market)
    slot = current_slot()
    if connector_id and connector_id in SCOPED_PAID_CONNECTORS:
        cache_key = hub.scoped_cache_key(scenario, target_query, market, slot=slot, connector_id=connector_id, params={"serp_result_type": serp_result_type})
    else:
        cache_key = base_cache_key if serp_result_type == "mixed" else f"{base_cache_key}:{serp_result_type}"
    caller_cap = 0.0 if policy["max_cost_zero_lock"] else requested_max_cost
    hard_zero = caller_cap <= 0.0
    paid_allowed = paid_wallet_allowed(store)

    if connector_id in SCOPED_PAID_CONNECTORS and (policy["max_cost_zero_lock"] or not paid_allowed):
        return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_MAX_COST_ZERO_LOCK" if policy["max_cost_zero_lock"] else "BLOCKED_MONID_PAID_WALLET_DISABLED", "charged_data_api_cost_usd": 0.0, "blocker": "付费实时引擎被零锁或充值钱包开关拦截", "waterfall_trace": [], "generated_at": _now_iso()}
    cached = None if force_refresh else hub.cache_get(store, cache_key)
    if cached and not cached["expired"] and (cached.get("markdown") or (cached.get("metadata") or {}).get("rows")):
        raw_meta = cached.get("metadata")
        meta = raw_meta if isinstance(raw_meta, dict) else {}
        cached_rows = meta.get("rows") if isinstance(meta.get("rows"), list) else []
        hub.save_ledger_entry(store, {"run_id": run_id, "connector_id": str(cached.get("connector_id") or ""), "status": "CACHE_HIT", "billing_type": "CACHE", "cost_usd": 0.0, "pool_key": ""})
        return {
            "run_id": run_id, "scenario": scenario, "target_query": target_query, "market": market, "status": "COMPLETED",
            "cache_hit": True, "charged_data_api_cost_usd": 0.0, "provider_mode": str(meta.get("provider_mode") or "cache"),
            "connector_used": str(cached.get("connector_id") or ""), "markdown": str(cached.get("markdown") or ""), "rows": cached_rows[:50], "rows_count": len(cached_rows),
            "source_evidence": meta.get("source_evidence"), "waterfall_trace": [{"step": 0, "event": "cache_hit", "cache_key": str(cached.get("cache_key") or "")}],
            "cost_receipt": {"data_api_cost_usd": 0.0, "calls": 0, "cache_hit": True}, "generated_at": _now_iso(),
        }

    if connector_id:
        explicit = catalog.get_connector(connector_id)
        if not explicit:
            raise ValueError(f"unknown connector_id: {connector_id}")
        if explicit["scenario"] != scenario:
            raise ValueError(f"connector_id {connector_id} does not belong to scenario {scenario}")
    candidates = _waterfall_candidates(scenario, connector_id)
    if connector_id and not candidates:
        raise ValueError(f"connector_id {connector_id} is not executable for scenario {scenario}")
    trace: list[dict[str, Any]] = []
    step = 0
    free_exhausted = False
    for conn in candidates:
        step += 1
        est = catalog.estimate_data_api_cost(conn, planned_calls)
        configured = catalog.connector_is_configured(conn, store)
        reservation_token = ""
        if conn["tier"] == "free_zero":
            if conn["quota_pool_key"] and _pool_exhausted(store, conn):
                free_exhausted = True
                trace.append({"step": step, "connector_id": conn["connector_id"], "event": "pool_exhausted_skip"})
                continue
            if not configured and conn["access_path"] == "monid_gateway":
                trace.append({"step": step, "connector_id": conn["connector_id"], "event": "key_missing_skip"})
                continue
        else:
            if conn["connector_id"] in SCOPED_PAID_CONNECTORS and policy["max_cost_zero_lock"]:
                return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_MAX_COST_ZERO_LOCK", "charged_data_api_cost_usd": 0.0, "blocker": "maxCost=0 硬锁已开启;付费实时引擎被拦截", "waterfall_trace": trace, "generated_at": _now_iso()}
            if conn["connector_id"] in SCOPED_PAID_CONNECTORS and not paid_allowed:
                return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_MONID_PAID_WALLET_DISABLED", "charged_data_api_cost_usd": 0.0, "blocker": "充值余额付费池开关未开启;请在数据源策略中开启 allow_monid_paid_wallet 并关闭 maxCost 锁", "waterfall_trace": trace, "generated_at": _now_iso()}
            if hard_zero:
                trace.append({"step": step, "connector_id": conn["connector_id"], "event": "max_cost_zero_skip_paid"})
                continue
            if est > caller_cap:
                return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_MAX_COST_CAP", "charged_data_api_cost_usd": 0.0, "blocker": f"estimated ${est} exceeds maxCost ${caller_cap}", "waterfall_trace": trace, "generated_at": _now_iso()}
            if est > policy["per_run_cap_usd"]:
                return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_BUDGET_CAP", "charged_data_api_cost_usd": 0.0, "blocker": f"estimated ${est} exceeds per_run_cap ${policy['per_run_cap_usd']}", "waterfall_trace": trace, "generated_at": _now_iso()}
            if not configured:
                trace.append({"step": step, "connector_id": conn["connector_id"], "event": "key_missing_skip"})
                continue
            if monthly_budget_exceeded(store, est, policy["monthly_workspace_cap_usd"]):
                return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_MONTHLY_BUDGET_CAP", "charged_data_api_cost_usd": 0.0, "blocker": f"monthly_workspace_cap_usd (${policy['monthly_workspace_cap_usd']}) would be exceeded", "waterfall_trace": trace, "generated_at": _now_iso()}
            reservation_token = reserve_paid_daily_budget(store, est, policy["daily_workspace_cap_usd"])
            if reservation_token is None:
                return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_BUDGET_CAP", "charged_data_api_cost_usd": 0.0, "blocker": "daily_workspace_cap_usd would be exceeded", "waterfall_trace": trace, "generated_at": _now_iso()}
        try:
            try: outcome = await _execute_connector(conn, target_query, market, planned_calls, serp_result_type=serp_result_type, store=store)
            except TypeError as type_exc:
                if "store" not in str(type_exc): raise
                outcome = await _execute_connector(conn, target_query, market, planned_calls, serp_result_type=serp_result_type)
        except BaseException as exc:
            release_paid_daily_budget(reservation_token)
            cancelled = not isinstance(exc, Exception)
            hub.save_ledger_entry(store, {"run_id": run_id, "connector_id": conn["connector_id"], "status": "CANCELLED" if cancelled else "FAILED", "billing_type": conn["pricing_model"], "cost_usd": float(getattr(exc, "cost_usd", 0.0) or 0.0), "waterfall_step": step})
            if isinstance(exc, MonidRunError): event = f"upstream_{exc.status.lower()}_zero_charge"
            elif isinstance(exc, ValueError) and ("404" in str(exc) or "not configured" in str(exc) or "not executable" in str(exc)): event = f"skip_{type(exc).__name__}"
            else: event = f"error_{type(exc).__name__}"
            trace.append({"step": step, "connector_id": conn["connector_id"], "event": event})
            if cancelled: raise
            continue
        if outcome.get("no_data"):
            release_paid_daily_budget(reservation_token)
            return {"run_id": run_id, "scenario": scenario, "status": "NO_DATA_TARGET_UNAVAILABLE", "charged_data_api_cost_usd": 0.0, "waterfall_trace": trace, "note": "目标私有/删除/无字幕;按契约不触发瀑布降级", "generated_at": _now_iso()}
        raw_rows = outcome.get("rows")
        rows_contract_valid = isinstance(raw_rows, list) and all(isinstance(item, dict) for item in raw_rows)
        rows = raw_rows if rows_contract_valid else []
        empty_success = not rows and bool(outcome.get("empty_success"))
        raw_cost = outcome.get("cost_usd")
        try:
            cost = float(raw_cost)
        except (TypeError, ValueError, OverflowError):
            cost = float("nan")
        cost_receipt_valid = raw_cost not in (None, "") and not isinstance(raw_cost, bool) and math.isfinite(cost) and cost >= 0.0

        def valid_nonnegative_number(value: Any) -> bool:
            if value in (None, ""): return True
            if isinstance(value, bool): return False
            try: numeric = float(value); return math.isfinite(numeric) and numeric >= 0.0
            except (TypeError, ValueError, OverflowError): return False

        def nonnegative_int(value: Any) -> int:
            try: return max(0, int(float(value or 0.0)))
            except (TypeError, ValueError, OverflowError): return 0

        latency_valid = valid_nonnegative_number(outcome.get("latency_ms"))
        calls_valid = valid_nonnegative_number(outcome.get("calls"))
        latency_ms = nonnegative_int(outcome.get("latency_ms"))
        upstream_calls = nonnegative_int(outcome.get("calls"))
        if not rows_contract_valid or not cost_receipt_valid or not latency_valid or not calls_valid:
            invalid_parts = []
            if not rows_contract_valid:
                invalid_parts.append("rows_not_list")
            if not cost_receipt_valid:
                invalid_parts.append("cost_receipt_not_finite_nonnegative")
            if not latency_valid:
                invalid_parts.append("latency_not_finite_nonnegative")
            if not calls_valid:
                invalid_parts.append("calls_not_finite_nonnegative")
            ledgered = bool(cost_receipt_valid)
            if ledgered:
                hub.save_ledger_entry(store, {"run_id": run_id, "connector_id": conn["connector_id"], "status": "COMPLETED", "billing_type": conn["pricing_model"], "cost_usd": cost, "latency_ms": latency_ms, "pool_key": conn["quota_pool_key"], "results_count": 0, "waterfall_step": step})
            charged_cost = cost if cost_receipt_valid else 0.0
            release_paid_daily_budget(reservation_token)
            return {
                "run_id": run_id, "scenario": scenario, "target_query": target_query, "market": market,
                "status": "BLOCKED_UPSTREAM_CONTRACT_INVALID", "cache_hit": False, "charged_data_api_cost_usd": charged_cost,
                "provider_mode": outcome.get("mode"), "connector_used": conn["connector_id"], "rows_count": 0,
                "blocker": "upstream response failed closed contract validation (" + "+".join(invalid_parts) + "); rows/cache/cost credit rejected",
                "waterfall_trace": trace + [{"step": step, "connector_id": conn["connector_id"], "event": "blocked_upstream_contract_invalid"}],
                "cost_receipt": {"data_api_cost_usd": charged_cost, "calls": upstream_calls, "billing_type": conn["pricing_model"], "cache_hit": False, "upstream_contract_valid": False, "ledgered": ledgered},
                "decision_support_only": True, "generated_at": _now_iso(),
            }
        if not rows and not empty_success and cost <= 0.0:
            release_paid_daily_budget(reservation_token)
            trace.append({"step": step, "connector_id": conn["connector_id"], "event": "empty_result_zero_charge"})
            continue
        budget_violation = cost > caller_cap
        hub.save_ledger_entry(store, {"run_id": run_id, "connector_id": conn["connector_id"], "status": "COMPLETED", "billing_type": conn["pricing_model"], "cost_usd": cost, "latency_ms": latency_ms, "pool_key": conn["quota_pool_key"], "results_count": len(rows), "waterfall_step": step})
        release_paid_daily_budget(reservation_token)
        if budget_violation:
            violation_status = "BLOCKED_MAX_COST_ZERO_LOCK" if hard_zero else "BLOCKED_MAX_COST_CAP"
            violation_note = "上游免费路由返回非零费用;已按实际成本入账并停止瀑布,绝不改写为 $0" if hard_zero else f"上游实际成本 ${cost} 超过 maxCost ${caller_cap};已按实际成本入账并停止瀑布,绝不改写成本回执"
            return {
                "run_id": run_id, "scenario": scenario, "target_query": target_query, "market": market,
                "status": violation_status, "cache_hit": False, "charged_data_api_cost_usd": cost,
                "provider_mode": outcome.get("mode"), "connector_used": conn["connector_id"], "rows_count": len(rows),
                "blocker": violation_note, "empty_success": empty_success, "provider_paid_coverage": outcome.get("paid_coverage"),
                "waterfall_trace": trace + [{"step": step, "connector_id": conn["connector_id"], "event": "blocked_cost_over_max_cost"}],
                "cost_receipt": {"data_api_cost_usd": cost, "calls": upstream_calls, "billing_type": conn["pricing_model"], "cache_hit": False, "max_cost_violation": True},
                "decision_support_only": True, "generated_at": _now_iso(),
            }
        cache_meta = hub.cache_put(store, cache_key, outcome.get("markdown") or "", conn["connector_id"], ttl_days=policy["cache_ttl_days"], metadata={"rows": rows[:50], "provider_mode": outcome.get("mode"), "source_evidence": {"connector_id": conn["connector_id"], "provider": conn.get("provider"), "query": target_query}})
        return {
            "run_id": run_id, "scenario": scenario, "target_query": target_query, "market": market, "status": "COMPLETED",
            "cache_hit": False, "charged_data_api_cost_usd": cost, "provider_mode": outcome.get("mode"),
            "connector_used": conn["connector_id"], "rows": rows[:50], "rows_count": len(rows), "markdown": outcome.get("markdown") or "",
            "cache": cache_meta, "empty_success": empty_success, "provider_paid_coverage": outcome.get("paid_coverage"),
            "waterfall_trace": trace + [{"step": step, "connector_id": conn["connector_id"], "event": "completed"}],
            "cost_receipt": {"data_api_cost_usd": cost, "calls": upstream_calls, "billing_type": conn["pricing_model"], "cache_hit": False, "purged_expired_cache": purged},
            "decision_support_only": True, "generated_at": _now_iso(),
        }

    if hard_zero and free_exhausted:
        return {"run_id": run_id, "scenario": scenario, "status": "BLOCKED_MAX_COST_ZERO_QUOTA_REACHED", "charged_data_api_cost_usd": 0.0, "waterfall_trace": trace, "blocker": "maxCost=0 硬锁下共享免费池耗尽;绝不静默降级扣付费钱包", "generated_at": _now_iso()}
    replay = _replay_payload(scenario, target_query, market)
    hub.save_ledger_entry(store, {"run_id": run_id, "connector_id": "deterministic_replay", "status": "COMPLETED", "billing_type": "FREE_QUOTA", "cost_usd": 0.0, "pool_key": "", "results_count": len(replay["rows"]), "waterfall_step": step + 1})
    return {
        "run_id": run_id, "scenario": scenario, "target_query": target_query, "market": market, "status": "COMPLETED",
        "cache_hit": False, "charged_data_api_cost_usd": 0.0, "provider_mode": "deterministic_replay",
        "rows": replay["rows"][:50], "rows_count": len(replay["rows"]), "markdown": replay["markdown"],
        "waterfall_trace": trace + [{"step": step + 1, "connector_id": "deterministic_replay", "event": "completed_offline_fallback"}],
        "cost_receipt": {"data_api_cost_usd": 0.0, "calls": 0, "cache_hit": False, "purged_expired_cache": purged},
        "decision_support_only": True, "generated_at": _now_iso(),
    }
