"""DuckDB persistence helpers for Entry-C radar runs and competitor VoC snapshots."""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

from ad_growth.db_lock import DB_WRITE_LOCK

RADAR_TABLE = "entry_c_radar_runs"
VOC_TABLE = "competitor_voc_snapshots"


def ensure_live_radar_tables(store: Any) -> None:
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {RADAR_TABLE} (
                run_id VARCHAR PRIMARY KEY,
                created_at VARCHAR,
                target_brand VARCHAR,
                provider VARCHAR,
                scanned_ads INTEGER,
                evergreen_candidates INTEGER,
                result_json VARCHAR
            );
            CREATE TABLE IF NOT EXISTS {VOC_TABLE} (
                snap_id INTEGER PRIMARY KEY,
                source_filename VARCHAR,
                uploaded_at VARCHAR,
                result_json VARCHAR
            );
            """
        )


def save_entry_c_radar_run(store: Any, result: dict[str, Any]) -> None:
    ensure_live_radar_tables(store)
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"INSERT OR REPLACE INTO {RADAR_TABLE} VALUES (?,?,?,?,?,?,?)",
            [
                str(result.get("run_id")),
                str(result.get("generated_at") or dt.datetime.now().isoformat(timespec="seconds")),
                str((result.get("target") or {}).get("brand_hint") or ""),
                str(result.get("provider") or ""),
                int(result.get("scanned_ads") or 0),
                int(result.get("evergreen_candidates") or 0),
                json.dumps(result, ensure_ascii=False, allow_nan=False),
            ],
        )


def load_latest_entry_c_radar_run(store: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    ensure_live_radar_tables(store)
    with store._conn() as con:
        row = con.execute(
            f"SELECT run_id,created_at,target_brand,provider,result_json FROM {RADAR_TABLE} ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    if not row:
        return None, None
    return json.loads(row[4]), {"run_id": row[0], "created_at": row[1], "target_brand": row[2], "provider": row[3]}


def save_competitor_voc_snapshot(store: Any, result: dict[str, Any], filename: str = "") -> None:
    ensure_live_radar_tables(store)
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(f"DELETE FROM {VOC_TABLE}")
        con.execute(
            f"INSERT INTO {VOC_TABLE} VALUES (1,?,?,?)",
            [filename, dt.datetime.now().isoformat(timespec="seconds"), json.dumps(result, ensure_ascii=False, allow_nan=False)],
        )


def load_competitor_voc_snapshot(store: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    ensure_live_radar_tables(store)
    with store._conn() as con:
        row = con.execute(f"SELECT source_filename,uploaded_at,result_json FROM {VOC_TABLE} WHERE snap_id=1").fetchone()
    if not row:
        return None, None
    return json.loads(row[2]), {"source_filename": row[0], "uploaded_at": row[1]}


def clear_competitor_voc_snapshot(store: Any) -> None:
    ensure_live_radar_tables(store)
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(f"DELETE FROM {VOC_TABLE}")
