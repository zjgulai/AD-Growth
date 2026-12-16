"""Latest-snapshot DuckDB persistence for Brand Guard and Competitor Aff intelligence."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ad_growth.db_lock import DB_WRITE_LOCK

BRAND_TABLE = "brand_bidding_incidents"
AFF_TABLE = "competitor_aff_snapshots"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_brand_aff_tables(store: Any) -> None:
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {BRAND_TABLE} (
              snap_id INTEGER PRIMARY KEY,
              source_filename VARCHAR,
              uploaded_at VARCHAR,
              result_json VARCHAR
            );
            CREATE TABLE IF NOT EXISTS {AFF_TABLE} (
              snap_id INTEGER PRIMARY KEY,
              source_filename VARCHAR,
              uploaded_at VARCHAR,
              result_json VARCHAR
            );
            """
        )


def save_snapshot(store: Any, table: str, result: dict[str, Any], source_filename: str = "") -> dict[str, Any]:
    if table not in {BRAND_TABLE, AFF_TABLE}:
        raise ValueError("unsupported brand/aff snapshot table")
    ensure_brand_aff_tables(store)
    uploaded_at = str(result.get("generated_at") or _now())
    payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(f"INSERT OR REPLACE INTO {table} VALUES (1,?,?,?)", [source_filename, uploaded_at, payload])
    return {"snap_id": 1, "source_filename": source_filename, "uploaded_at": uploaded_at, "bytes": len(payload.encode("utf-8"))}


def load_snapshot(store: Any, table: str) -> dict[str, Any] | None:
    if table not in {BRAND_TABLE, AFF_TABLE}:
        raise ValueError("unsupported brand/aff snapshot table")
    ensure_brand_aff_tables(store)
    with store._conn() as con:
        row = con.execute(f"SELECT source_filename,uploaded_at,result_json FROM {table} WHERE snap_id=1").fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row[2] or "{}")
    except json.JSONDecodeError:
        payload = {"status": "CORRUPT_SNAPSHOT", "result_json_parse_error": True}
    if isinstance(payload, dict):
        payload.setdefault("source_filename", str(row[0] or ""))
        payload.setdefault("generated_at", str(row[1] or ""))
    return payload


def reset_snapshot(store: Any, table: str) -> dict[str, Any]:
    if table not in {BRAND_TABLE, AFF_TABLE}:
        raise ValueError("unsupported brand/aff snapshot table")
    ensure_brand_aff_tables(store)
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(f"DELETE FROM {table} WHERE snap_id=1")
    return {"status": "RESET", "table": table, "snap_id": 1}
