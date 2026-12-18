"""Workspace slot middleware and read-only workspace freshness status endpoint."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Any

import duckdb
from fastapi import APIRouter, Request

from ad_growth.workspace_slots import (
    SLOT_HEADERS, current_slot, reset_current_slot, resolve_request_slot, resolve_slot_from_headers, set_current_slot, slot_db_path,
)

# Timestamp column per persisted upload/scan snapshot table in the active slot database.
CORE_TABLE_TIMESTAMPS: dict[str, str] = {
    "meta_performance_batches": "created_at",
    "t6_channel_snapshots": "uploaded_at",
    "amazon_search_term_snapshots": "uploaded_at",
    "creator_affiliate_snapshots": "uploaded_at",
    "sku_health_snapshots": "uploaded_at",
    "causal_geo_snapshots": "uploaded_at",
    "audience_pack_snapshots": "uploaded_at",
    "traffic_defense_snapshots": "uploaded_at",
    "brand_bidding_incidents": "uploaded_at",
    "brand_guard_cases": "updated_at",
    "competitor_ad_snapshots": "uploaded_at",
    "competitor_launch_events": "detected_at",
    "category_keyword_pool_snapshots": "uploaded_at",
    "competitor_aff_snapshots": "uploaded_at",
    "entry_c_radar_runs": "created_at",
    "competitor_voc_snapshots": "uploaded_at",
}


def _parse_timestamp(raw: Any) -> dt.datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        value = dt.datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.astimezone()
    return value.astimezone(dt.timezone.utc)


def _table_freshness(now: dt.datetime, parsed: dt.datetime | None) -> dict[str, Any]:
    if parsed is None:
        return {"last_updated_at": None, "age_hours": None, "is_stale_72h": False}
    age_hours = round(max(0.0, (now - parsed).total_seconds() / 3600.0), 2)
    return {"last_updated_at": parsed.isoformat(), "age_hours": age_hours, "is_stale_72h": age_hours > 72.0}


_STATUS_STATE_CACHE: dict[str, tuple[tuple[int, int] | None, dict[str, Any]]] = {}


def _load_slot_state(db_file: Path) -> dict[str, Any]:
    try:
        stamp: tuple[int, int] | None = (db_file.stat().st_mtime_ns, db_file.stat().st_size)
    except OSError:
        stamp = None
    cache_key = str(db_file)
    cached = _STATUS_STATE_CACHE.get(cache_key)
    if cached is not None and cached[0] == stamp:
        return cached[1]
    parsed_by_table: dict[str, dt.datetime | None] = {}
    has_snapshot = False
    latest: dt.datetime | None = None
    con = None
    try:
        if db_file.is_file():
            con = duckdb.connect(str(db_file), read_only=True)
            existing = {str(r[0]) for r in con.execute("SELECT table_name FROM duckdb_tables() WHERE schema_name='main'").fetchall()}
            branches = [
                f"SELECT '{table}' AS tbl, COUNT(*) AS cnt, MAX(CAST({column} AS VARCHAR)) AS max_ts FROM {table}"
                for table, column in CORE_TABLE_TIMESTAMPS.items() if table in existing
            ]
            if branches:
                for table, count, max_ts in con.execute(" UNION ALL ".join(branches)).fetchall():
                    parsed = _parse_timestamp(max_ts)
                    parsed_by_table[str(table)] = parsed
                    has_snapshot = has_snapshot or bool(count)
                    if parsed and (latest is None or parsed > latest):
                        latest = parsed
            if "meta_performance_ads" in existing:
                if int(con.execute("SELECT COUNT(*) FROM meta_performance_ads").fetchone()[0]):
                    has_snapshot = True
                    if latest is None:
                        latest = dt.datetime.fromtimestamp(db_file.stat().st_mtime, tz=dt.timezone.utc)
    except Exception:
        pass
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass
    state = {"has_snapshot": has_snapshot, "latest": latest, "parsed": parsed_by_table}
    if len(_STATUS_STATE_CACHE) > 64:
        _STATUS_STATE_CACHE.clear()
    _STATUS_STATE_CACHE[cache_key] = (stamp, state)
    return state


def collect_workspace_status(store: Any, slot: str) -> dict[str, Any]:
    now = dt.datetime.now(dt.timezone.utc)
    root = getattr(store, "root_db_path", None)
    if root is not None and slot != "na_main":
        db_file = Path(slot_db_path(str(root), slot))
    else:
        db_file = Path(str(root or getattr(store, "db_path", "")))
    state = _load_slot_state(db_file)
    tables = {table: _table_freshness(now, state["parsed"].get(table)) for table in CORE_TABLE_TIMESTAMPS}
    top = _table_freshness(now, state["latest"])
    mode = "DEMO_SANDBOX" if slot == "sandbox" or not state["has_snapshot"] else "LIVE_PRODUCTION"
    return {
        "slot": slot, "mode": mode, "has_persisted_snapshot": state["has_snapshot"],
        "last_updated_at": top["last_updated_at"], "age_hours": top["age_hours"], "is_stale_72h": top["is_stale_72h"],
        "tables": tables, "generated_at": now.isoformat(), "decision_support_only": True,
    }

def build_workspace_router(store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @router.get("/api/v4/workspace-status")
    async def api_v4_workspace_status() -> dict[str, Any]:
        return collect_workspace_status(active_store(), current_slot())

    return router


def install_workspace_slot_middleware(app: Any) -> None:
    @app.middleware("http")
    async def workspace_slot_middleware(request: Request, call_next: Any) -> Any:
        slot = resolve_slot_from_headers(request.headers)
        if not any(name in request.headers for name in SLOT_HEADERS) and request.query_params.get("workspace"):
            slot = resolve_request_slot(request.query_params.get("workspace", ""))
        token = set_current_slot(slot)
        try:
            response = await call_next(request)
        finally:
            reset_current_slot(token)
        response.headers["X-ADG-Workspace"] = slot
        return response
