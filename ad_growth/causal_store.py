"""DuckDB snapshot persistence for v4.4 causal, audience-defense and fraud-defense engines."""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

import duckdb

from ad_growth.db_lock import DB_WRITE_LOCK

_TABLES = {"causal_geo_snapshots", "audience_pack_snapshots", "traffic_defense_snapshots"}


class CausalStore:
    """Small persistence companion that reuses the main store path without editing storage.py."""

    def __init__(self, store_or_db_path: Any) -> None:
        self._source = store_or_db_path
        self._static_db_path = str(store_or_db_path)
        self._init_db()

    @property
    def db_path(self) -> str:
        if hasattr(self._source, "db_path"):
            return str(self._source.db_path)
        return self._static_db_path

    def _conn(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(self.db_path)

    def _init_db(self) -> None:
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS causal_geo_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, result_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS audience_pack_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, result_json VARCHAR
                );
                CREATE TABLE IF NOT EXISTS traffic_defense_snapshots (
                    snap_id INTEGER PRIMARY KEY, source_filename VARCHAR, uploaded_at VARCHAR, result_json VARCHAR
                );
                """
            )

    def _save(self, table: str, result: dict[str, Any], filename: str = "") -> None:
        if table not in _TABLES:
            raise ValueError("unsupported causal snapshot table")
        payload = json.dumps(result, ensure_ascii=False, allow_nan=False)
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute(f"DELETE FROM {table}")
            con.execute(
                f"INSERT INTO {table} VALUES (1,?,?,?)",
                [filename, dt.datetime.now().isoformat(timespec="seconds"), payload],
            )

    def _load(self, table: str) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
        if table not in _TABLES:
            raise ValueError("unsupported causal snapshot table")
        with self._conn() as con:
            row = con.execute(f"SELECT source_filename,uploaded_at,result_json FROM {table} WHERE snap_id=1").fetchone()
        if not row:
            return None, None
        return json.loads(row[2]), {"source_filename": row[0] or "", "uploaded_at": row[1] or ""}

    def _clear(self, table: str) -> None:
        if table not in _TABLES:
            raise ValueError("unsupported causal snapshot table")
        with DB_WRITE_LOCK, self._conn() as con:
            con.execute(f"DELETE FROM {table}")

    def save_causal_geo_analysis(self, result: dict[str, Any], filename: str = "") -> None:
        self._save("causal_geo_snapshots", result, filename)

    def load_causal_geo_analysis(self) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
        return self._load("causal_geo_snapshots")

    def clear_causal_geo_analysis(self) -> None:
        self._clear("causal_geo_snapshots")

    def save_audience_pack_analysis(self, result: dict[str, Any], filename: str = "") -> None:
        self._save("audience_pack_snapshots", result, filename)

    def load_audience_pack_analysis(self) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
        return self._load("audience_pack_snapshots")

    def clear_audience_pack_analysis(self) -> None:
        self._clear("audience_pack_snapshots")

    def save_traffic_defense_analysis(self, result: dict[str, Any], filename: str = "") -> None:
        self._save("traffic_defense_snapshots", result, filename)

    def load_traffic_defense_analysis(self) -> tuple[dict[str, Any] | None, dict[str, str] | None]:
        return self._load("traffic_defense_snapshots")

    def clear_traffic_defense_analysis(self) -> None:
        self._clear("traffic_defense_snapshots")

    def clear_defense(self) -> None:
        self.clear_audience_pack_analysis()
        self.clear_traffic_defense_analysis()
