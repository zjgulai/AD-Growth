"""Budgeted, cached wrapper for v4.9 TikHub live signals exposed through EMG-MCP."""
from __future__ import annotations

import math
from typing import Any

from ad_growth import data_hub_store as hub
from ad_growth.credential_vault import resolve_secret
from ad_growth.data_hub_store import get_policy
from ad_growth.data_router_budget import release_paid_daily_budget, reserve_paid_daily_budget
from ad_growth.tikhub_client import harvest_youtube_review_affiliate_links, verify_tiktok_creator_live_metrics
from ad_growth.workspace_slots import current_slot

DEFAULT_HARVEST_COST = 0.0075
DEFAULT_CREATOR_COST = 0.003


async def execute_tikhub_live_signal(store: Any, query_or_handle: str, *, is_creator_handle: bool = False, max_cost_usd: float = 0.03) -> dict[str, Any]:
    target = str(query_or_handle or "").strip()
    if not target:
        return {"status": "FAILED", "error": "query_or_handle_empty", "cost_usd": 0.0}
    if not resolve_secret(store, "TIKHUB_API_KEY"):
        return {"status": "BLOCKED_KEY_MISSING", "cost_usd": 0.0, "errors": [{"status": "LIVE_PROVIDER_UNAVAILABLE_NO_KEYS"}]}
    try:
        cap = float(max_cost_usd)
    except (TypeError, ValueError):
        return {"status": "BLOCKED_MAX_COST_CAP", "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MAX_COST_CAP", "blocker": "max_cost_usd must be a finite number >= 0"}]}
    if isinstance(max_cost_usd, bool) or not math.isfinite(cap) or cap < 0.0:
        return {"status": "BLOCKED_MAX_COST_CAP", "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MAX_COST_CAP", "blocker": "max_cost_usd must be a finite number >= 0"}]}
    policy = get_policy(store)
    if policy.get("max_cost_zero_lock"):
        return {"status": "BLOCKED_MAX_COST_ZERO_LOCK", "cost_usd": 0.0, "errors": [{"status": "PAID_SERP_SKIPPED_MAX_COST_ZERO"}]}
    if not policy.get("allow_monid_paid_wallet"):
        return {"status": "BLOCKED_MONID_PAID_WALLET_DISABLED", "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MONID_PAID_WALLET_DISABLED"}]}
    est = DEFAULT_CREATOR_COST if is_creator_handle else DEFAULT_HARVEST_COST
    if cap <= 0.0 or est > cap:
        return {"status": "BLOCKED_MAX_COST_CAP", "cost_usd": 0.0, "errors": [{"status": "BLOCKED_MAX_COST_CAP", "estimated_cost_usd": est, "max_cost_usd": cap}]}
    if est > float(policy.get("per_run_cap_usd") or 0.0):
        return {"status": "BLOCKED_BUDGET_CAP", "cost_usd": 0.0, "errors": [{"status": "BLOCKED_BUDGET_CAP"}]}
    connector_id = "tikhub_youtube_desc_harvester"
    cache_key = hub.scoped_cache_key("tikhub_live", target, "GLOBAL", slot=current_slot(), connector_id=connector_id, params={"is_creator_handle": is_creator_handle})
    cached = hub.cache_get(store, cache_key)
    if cached and not cached.get("expired"):
        meta = cached.get("metadata") if isinstance(cached.get("metadata"), dict) else {}
        saved = meta.get("result") if isinstance(meta.get("result"), dict) else None
        if saved:
            return {**saved, "cost_usd": 0.0, "cache_hit": True}
    token = reserve_paid_daily_budget(store, est, float(policy.get("daily_workspace_cap_usd") or 5.0), enforce_positive=True)
    if token is None:
        return {"status": "BLOCKED_BUDGET_CAP", "cost_usd": 0.0, "errors": [{"status": "BLOCKED_BUDGET_CAP", "blocker": "daily_workspace_cap_usd would be exceeded"}]}
    try:
        try:
            if is_creator_handle:
                res = await verify_tiktok_creator_live_metrics(target, store=store)
            else:
                res = await harvest_youtube_review_affiliate_links(target, max_videos=4, store=store)
        except BaseException as exc:
            cancelled = not isinstance(exc, Exception)
            hub.save_ledger_entry(store, {"run_id": f"tikhub-{target}"[:80], "connector_id": connector_id, "status": "CANCELLED" if cancelled else "FAILED", "billing_type": "PER_CALL", "cost_usd": float(getattr(exc, "cost_usd", 0.0) or 0.0)})
            if cancelled:
                raise
            return {"status": "FAILED", "error": str(exc), "cost_usd": 0.0, "errors": [{"status": getattr(exc, "status", "UPSTREAM_ERROR"), "error": str(exc)}]}
        cost = float(res.get("cost_usd") or est)
        hub.save_ledger_entry(store, {"run_id": f"tikhub-{target}"[:80], "connector_id": connector_id, "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": cost, "results_count": int(res.get("videos_count") or res.get("sample_size") or 0)})
        res = {**res, "provider_mode": "live_tikhub_youtube", "cache_hit": False}
        hub.cache_put(store, cache_key, str(res.get("videos") or res.get("samples") or "")[:4000], connector_id, metadata={"result": res, "provider_mode": "live_tikhub_youtube", "source_evidence": {"provider": "tikhub", "query": target}})
        return res
    finally:
        release_paid_daily_budget(token)
