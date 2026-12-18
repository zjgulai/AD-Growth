#!/usr/bin/env python3
"""Host-side controlled tiered scheduled patrol CLI for AD-Growth v6.0.0 GA (Cron / systemd ready).

Keeps the FastAPI Web process free of background auto-collection loops (0 startup external HTTP).
Enforces root-DB $220 monthly hard budget cap, daily workspace cap, and $0 Zero-Lock before any
live provider call, purges expired raw markdown cache, and follows strict exit-code semantics:
  0 -> Patrol completed (or cleanly skipped by budget/zero-lock without unhandled runtime error).
  1 -> CLI argument validation, configuration, or fatal execution error.
  2 -> Patrol detected active P0 direct brand hijacking or >50% rival true-creative surge with --fail-on-p0.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
import time
from pathlib import Path
from typing import Any

from ad_growth import __version__, data_hub_store as hub
from ad_growth.brand_guard_cases import execute_9markets_brand_sweep, list_brand_cases
from ad_growth.category_projects import list_category_projects
from ad_growth.creative_velocity import analyze_creative_velocity, resolve_velocity_category
from ad_growth.data_router_budget import monthly_budget_exceeded
from ad_growth.product_launch_radar import list_product_launches, scan_competitor_launches
from ad_growth.storage import AdGrowthStore
from ad_growth.v6_cockpit_bridge import summarize_v6_three_axes
from ad_growth.workspace_slots import VALID_SLOTS, reset_current_slot, set_current_slot

TIER_MARKETS: dict[str, tuple[str, ...]] = {
    "T0_US_NIGHT": ("US",),
    "T1_CORE": ("UK", "DE", "FR", "CA"),
    "T2_EXT": ("AU", "PL", "IT", "ES"),
    "ALL": ("US", "UK", "DE", "FR", "CA", "AU", "PL", "IT", "ES"),
}
VALID_JOBS = ("brand-guard-9m", "velocity-launch", "full-v6")


class PatrolV6ArgumentParser(argparse.ArgumentParser):
    """Reserve exit code 2 exclusively for --fail-on-p0 business alert triggers."""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(1, f"[FAIL] 参数错误: {message}\n")


def _resolve_categories(store: AdGrowthStore, raw_cat: str) -> list[str]:
    val = str(raw_cat or "baby_monitor_bm04").strip()
    if val.upper() == "ALL":
        projs = list_category_projects(store)
        return [str(p["category_id"]) for p in projs] or ["baby_monitor_bm04"]
    return [resolve_velocity_category(val)]


def _check_budget_gate(store: AdGrowthStore, requested_usd: float, dry_run: bool) -> dict[str, Any]:
    policy = hub.get_policy(store)
    spend_day = hub.spend_today_usd(store)
    spend_month = hub.spend_month_usd(store)
    daily_cap = float(policy.get("daily_workspace_cap_usd", 5.0))
    monthly_cap = float(policy.get("monthly_workspace_cap_usd", 220.0))
    zero_lock = bool(policy.get("max_cost_zero_lock"))

    probe = max(0.0, float(requested_usd))
    check_delta = probe if probe > 0.0 else 0.0001
    if monthly_budget_exceeded(store, check_delta if not dry_run else 0.0, monthly_cap) or spend_month >= monthly_cap:
        gate = "BLOCKED_MONTHLY_BUDGET_CAP"
        allow_live = False
    elif not dry_run and probe > 0.0 and zero_lock:
        gate = "BLOCKED_MAX_COST_ZERO_LOCK"
        allow_live = False
    elif not dry_run and probe > 0.0 and (spend_day + probe > daily_cap or daily_cap <= 0.0):
        gate = "BLOCKED_DAILY_BUDGET_CAP"
        allow_live = False
    else:
        gate = "DRY_RUN_ZERO_COST" if (dry_run or probe <= 0.0) else "BUDGET_APPROVED"
        allow_live = bool(not dry_run and probe > 0.0)

    return {
        "gate_status": gate,
        "allow_live_spend": allow_live,
        "spend_today_usd": spend_day,
        "daily_workspace_cap_usd": daily_cap,
        "spend_month_usd": spend_month,
        "monthly_workspace_cap_usd": monthly_cap,
        "max_cost_zero_lock": zero_lock,
    }


async def run_patrol_v6(
    *,
    job: str = "full-v6",
    tier: str = "T0_US_NIGHT",
    category: str = "baby_monitor_bm04",
    workspace: str = "na_main",
    max_run_usd: float = 0.0,
    dry_run: bool = False,
    fail_on_p0: bool = False,
    json_out: str = "",
    store: AdGrowthStore | None = None,
) -> tuple[int, dict[str, Any]]:
    if job not in VALID_JOBS:
        raise ValueError(f"不支持的 --job: {job}")
    if tier not in TIER_MARKETS:
        raise ValueError(f"不支持的 --tier: {tier}")
    if workspace not in VALID_SLOTS:
        raise ValueError(f"不支持的 --workspace: {workspace}")
    if max_run_usd < 0.0 or max_run_usd > 15.0:
        raise ValueError("--max-run-usd 必须位于 [0.0, 15.0] 区间")

    t0 = time.perf_counter()
    active_store = store or AdGrowthStore()
    tok = set_current_slot(workspace)
    try:
        policy = hub.get_policy(active_store)
        purged_count = hub.purge_expired_raw_cache(active_store, ttl_days=int(policy.get("cache_ttl_days", 7)))
        budget = _check_budget_gate(active_store, max_run_usd, dry_run)
        markets = list(TIER_MARKETS[tier])
        categories = _resolve_categories(active_store, category)

        p0_reasons: list[str] = []
        brand_report: dict[str, Any] | None = None
        velocity_reports: list[dict[str, Any]] = []

        if job in {"brand-guard-9m", "full-v6"}:
            if budget["allow_live_spend"]:
                sweep = await execute_9markets_brand_sweep(
                    active_store, markets=markets, max_cost_usd=max_run_usd, allow_network=False,
                )
                cases_view = sweep.get("summary") or list_brand_cases(active_store)
                run_mode = sweep.get("status", "OK")
            else:
                cases_view = list_brand_cases(active_store)
                run_mode = budget["gate_status"]
            tier_cases = [
                c for c in (cases_view.get("cases") or [])
                if c.get("market") in markets and c.get("status") not in {"CLAWBACK_RESOLVED", "WHITELIST_DISMISSED"}
            ]
            p0_cases = [c for c in tier_cases if c.get("severity") == "P0"]
            if p0_cases and budget["gate_status"] != "BLOCKED_MONTHLY_BUDGET_CAP":
                p0_reasons.append(f"brand_guard_p0:{len(p0_cases)}_cases_in_{','.join(markets)}")
            brand_report = {
                "mode": run_mode,
                "markets": markets,
                "active_tier_cases": len(tier_cases),
                "active_tier_p0_cases": len(p0_cases),
                "est_monthly_bleed_usd": (cases_view.get("kpis") or {}).get("est_monthly_bleed_usd", 0.0),
            }

        if job in {"velocity-launch", "full-v6"}:
            for cid in categories:
                vel = analyze_creative_velocity(active_store, category_id=cid)
                if budget["allow_live_spend"]:
                    lr = await scan_competitor_launches(active_store, category_id=cid, use_exa=False, max_cost_usd=max_run_usd)
                else:
                    lr = list_product_launches(active_store, category_id=cid)
                surge_alerts = [
                    a for a in (vel.get("alerts") or [])
                    if a.get("alert_code") == "SURGE_OVER_50PCT" or a.get("severity") == "P0"
                ]
                if surge_alerts and budget["gate_status"] != "BLOCKED_MONTHLY_BUDGET_CAP":
                    p0_reasons.append(f"creative_velocity_surge:{cid}:{len(surge_alerts)}")
                velocity_reports.append({
                    "category_id": cid,
                    "lead_rival": (vel.get("kpis") or {}).get("lead_rival_brand", ""),
                    "lead_added_unique": (vel.get("kpis") or {}).get("lead_added_unique", 0),
                    "top_lp_variants_7d": (vel.get("kpis") or {}).get("top_lp_variants_7d", 0),
                    "alert_count": len(vel.get("alerts") or []),
                    "launches_count": len(lr.get("launches") or []),
                    "dual_confirmed_launches": int(lr.get("dual_confirmed_count") or 0),
                })

        cockpit = summarize_v6_three_axes(active_store, category_id=categories[0])
        p0_detected = len(p0_reasons) > 0
        exit_code = 2 if (p0_detected and fail_on_p0) else 0
        payload = {
            "status": budget["gate_status"] if budget["gate_status"].startswith("BLOCKED_") else ("P0_ALERT" if p0_detected else "OK"),
            "version": __version__,
            "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "elapsed_sec": round(time.perf_counter() - t0, 3),
            "job": job,
            "tier": tier,
            "markets": markets,
            "workspace_slot": workspace,
            "categories": categories,
            "dry_run": bool(dry_run),
            "purged_expired_cache_entries": purged_count,
            "budget_guard": budget,
            "p0_detected": p0_detected,
            "p0_reasons": p0_reasons,
            "exit_code": exit_code,
            "brand_guard_9m": brand_report,
            "velocity_launch": velocity_reports,
            "cockpit_overview": {
                "official_payers_verified_count": cockpit["official_payers_verified_count"],
                "wordlist_total_rows": cockpit["wordlist_total_rows"],
            },
        }
        if json_out.strip():
            out_path = Path(json_out).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return exit_code, payload
    finally:
        reset_current_slot(tok)


def build_parser() -> PatrolV6ArgumentParser:
    p = PatrolV6ArgumentParser(description="AD-Growth v6.0.0 Host-Side Tiered Scheduled Patrol CLI")
    p.add_argument("--job", choices=VALID_JOBS, default="full-v6")
    p.add_argument("--tier", choices=tuple(TIER_MARKETS.keys()), default="T0_US_NIGHT")
    p.add_argument("--category", default="baby_monitor_bm04")
    p.add_argument("--workspace", choices=tuple(VALID_SLOTS), default="na_main")
    p.add_argument("--max-run-usd", type=float, default=0.0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--fail-on-p0", action="store_true")
    p.add_argument("--json-out", default="")
    return p


def main(argv: list[str] | None = None, *, store: AdGrowthStore | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code, payload = asyncio.run(
            run_patrol_v6(
                job=args.job,
                tier=args.tier,
                category=args.category,
                workspace=args.workspace,
                max_run_usd=args.max_run_usd,
                dry_run=args.dry_run,
                fail_on_p0=args.fail_on_p0,
                json_out=args.json_out,
                store=store,
            )
        )
        print(json.dumps(payload, ensure_ascii=False))
        return code
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "error_type": type(exc).__name__, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
