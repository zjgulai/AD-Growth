"""DuckDB persistence for the data hub: policy, shared-pool quota/cost ledger, markdown cache index.

Raw payloads never bloat DuckDB — full markdown lands in data/md_cache/<sha256>.md and only the
hash + byte size are indexed here. TTL defaults to 7 days; purge runs lazily inside executions.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import duckdb

from ad_growth.db_lock import DB_WRITE_LOCK

POLICY_TABLE = "data_hub_policy"
LEDGER_TABLE = "data_hub_quota_ledger"
CACHE_TABLE = "data_hub_md_cache"
DEFAULT_POLICY = {
    "max_cost_zero_lock": False, "allow_monid_paid_wallet": False,
    "per_run_cap_usd": 0.50, "daily_workspace_cap_usd": 5.00,
    "monthly_workspace_cap_usd": 220.0, "cache_ttl_days": 7,
}


def _env_paid_wallet_default() -> bool:
    return os.getenv("ALLOW_MONID_PAID_WALLET", "false").strip().lower() == "true"


def _cache_dir() -> Path:
    return Path(os.getenv("DATA_HUB_CACHE_DIR", "data/md_cache"))


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _hub_conn(store: Any) -> duckdb.DuckDBPyConnection:
    # Policy/quota/cache ledgers are global across workspace slots; credentials and budget caps must not fork.
    root_path = getattr(store, "root_db_path", None)
    if root_path:
        return duckdb.connect(str(root_path))
    return store._conn()


def _since_iso(hours: float) -> str:
    return (_now() - dt.timedelta(hours=hours)).isoformat()


def ensure_data_hub_tables(store: Any) -> None:
    with DB_WRITE_LOCK, _hub_conn(store) as con:
        con.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {POLICY_TABLE} (
                policy_id INTEGER PRIMARY KEY, max_cost_zero_lock BOOLEAN,
                allow_monid_paid_wallet BOOLEAN DEFAULT FALSE,
                per_run_cap_usd DOUBLE, daily_workspace_cap_usd DOUBLE,
                monthly_workspace_cap_usd DOUBLE DEFAULT 220.0,
                cache_ttl_days INTEGER, updated_at VARCHAR
            );
            CREATE TABLE IF NOT EXISTS {LEDGER_TABLE} (
                run_id VARCHAR, connector_id VARCHAR, ts VARCHAR, status VARCHAR,
                billing_type VARCHAR, cost_usd DOUBLE, latency_ms INTEGER,
                pool_key VARCHAR, results_count INTEGER, waterfall_step INTEGER
            );
            CREATE TABLE IF NOT EXISTS {CACHE_TABLE} (
                cache_key VARCHAR PRIMARY KEY, connector_id VARCHAR, created_at VARCHAR,
                expires_at VARCHAR, md_path VARCHAR, byte_size INTEGER
            );
            """
        )
        columns = {str(r[1]) for r in con.execute(f"PRAGMA table_info('{POLICY_TABLE}')").fetchall()}
        if "allow_monid_paid_wallet" not in columns:
            con.execute(f"ALTER TABLE {POLICY_TABLE} ADD COLUMN allow_monid_paid_wallet BOOLEAN DEFAULT FALSE")
        if "monthly_workspace_cap_usd" not in columns:
            con.execute(f"ALTER TABLE {POLICY_TABLE} ADD COLUMN monthly_workspace_cap_usd DOUBLE DEFAULT 220.0")


def get_policy(store: Any) -> dict[str, Any]:
    ensure_data_hub_tables(store)
    with _hub_conn(store) as con:
        row = con.execute(
            f"SELECT max_cost_zero_lock,allow_monid_paid_wallet,per_run_cap_usd,daily_workspace_cap_usd,monthly_workspace_cap_usd,cache_ttl_days,updated_at FROM {POLICY_TABLE} WHERE policy_id=1"
        ).fetchone()
    if not row:
        return {**DEFAULT_POLICY, "allow_monid_paid_wallet": _env_paid_wallet_default(), "updated_at": "", "source": "env_default"}
    monthly_val = 220.0 if row[4] is None else float(row[4])
    return {"max_cost_zero_lock": bool(row[0]), "allow_monid_paid_wallet": bool(row[1]), "per_run_cap_usd": float(row[2]), "daily_workspace_cap_usd": float(row[3]), "monthly_workspace_cap_usd": monthly_val, "cache_ttl_days": int(row[5]), "updated_at": str(row[6] or ""), "source": "duckdb_policy"}


def update_policy(store: Any, patch: dict[str, Any]) -> dict[str, Any]:
    current = get_policy(store)
    merged = {**current, **{k: v for k, v in patch.items() if k in DEFAULT_POLICY}}
    merged["per_run_cap_usd"] = max(0.0, float(merged["per_run_cap_usd"]))
    merged["daily_workspace_cap_usd"] = max(0.0, float(merged["daily_workspace_cap_usd"]))
    merged["monthly_workspace_cap_usd"] = max(0.0, float(merged["monthly_workspace_cap_usd"]))
    merged["cache_ttl_days"] = max(1, int(merged["cache_ttl_days"]))
    merged["max_cost_zero_lock"] = bool(merged["max_cost_zero_lock"])
    merged["allow_monid_paid_wallet"] = bool(merged["allow_monid_paid_wallet"])
    ensure_data_hub_tables(store)
    with DB_WRITE_LOCK, _hub_conn(store) as con:
        con.execute(
            f"INSERT OR REPLACE INTO {POLICY_TABLE} (policy_id,max_cost_zero_lock,allow_monid_paid_wallet,per_run_cap_usd,daily_workspace_cap_usd,monthly_workspace_cap_usd,cache_ttl_days,updated_at) VALUES (1,?,?,?,?,?,?,?)",
            [merged["max_cost_zero_lock"], merged["allow_monid_paid_wallet"], merged["per_run_cap_usd"], merged["daily_workspace_cap_usd"], merged["monthly_workspace_cap_usd"], merged["cache_ttl_days"], _now().isoformat()],
        )
    return get_policy(store)


def save_ledger_entry(store: Any, entry: dict[str, Any]) -> None:
    ensure_data_hub_tables(store)
    with DB_WRITE_LOCK, _hub_conn(store) as con:
        con.execute(
            f"INSERT INTO {LEDGER_TABLE} VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                str(entry.get("run_id") or ""), str(entry.get("connector_id") or ""),
                str(entry.get("ts") or _now().isoformat()), str(entry.get("status") or ""),
                str(entry.get("billing_type") or ""), float(entry.get("cost_usd") or 0.0),
                int(entry.get("latency_ms") or 0), str(entry.get("pool_key") or ""),
                int(entry.get("results_count") or 0), int(entry.get("waterfall_step") or 0),
            ],
        )


def pool_usage(store: Any, pool_key: str) -> dict[str, int]:
    """Shared-pool counters (B1 semantics): rolling 1h + UTC-day for the pool, plus the sft_global 300/d pool."""
    ensure_data_hub_tables(store)
    statuses = ("COMPLETED",)
    with _hub_conn(store) as con:
        hourly = con.execute(
            f"SELECT COUNT(*) FROM {LEDGER_TABLE} WHERE pool_key=? AND status IN ('COMPLETED') AND ts>=?",
            [pool_key, _since_iso(1)],
        ).fetchone()[0]
        daily = con.execute(
            f"SELECT COUNT(*) FROM {LEDGER_TABLE} WHERE pool_key=? AND status IN ('COMPLETED') AND ts>=?",
            [pool_key, _since_iso(24)],
        ).fetchone()[0]
        sft_daily = con.execute(
            f"SELECT COUNT(*) FROM {LEDGER_TABLE} WHERE pool_key LIKE 'sft%' AND status IN ('COMPLETED') AND ts>=?",
            [_since_iso(24)],
        ).fetchone()[0]
    assert statuses  # documented filter set
    return {"pool_hourly_used": int(hourly), "pool_daily_used": int(daily), "sft_global_daily_used": int(sft_daily)}


def spend_today_usd(store: Any) -> float:
    ensure_data_hub_tables(store)
    with _hub_conn(store) as con:
        val = con.execute(
            f"SELECT COALESCE(SUM(cost_usd),0) FROM {LEDGER_TABLE} WHERE ts>=? AND cost_usd>0", [_since_iso(24)]
        ).fetchone()[0]
    return round(float(val or 0.0), 6)


def spend_month_usd(store: Any) -> float:
    ensure_data_hub_tables(store)
    with _hub_conn(store) as con:
        val = con.execute(
            f"SELECT COALESCE(SUM(cost_usd),0) FROM {LEDGER_TABLE} WHERE ts>=? AND cost_usd>0", [_since_iso(24 * 30)]
        ).fetchone()[0]
    return round(float(val or 0.0), 6)


def cost_summary(store: Any, hours: int = 24) -> dict[str, Any]:
    ensure_data_hub_tables(store)
    with _hub_conn(store) as con:
        total = con.execute(f"SELECT COALESCE(SUM(cost_usd),0), COUNT(*) FROM {LEDGER_TABLE} WHERE ts>=?", [_since_iso(hours)]).fetchone()
        hits = con.execute(f"SELECT COUNT(*) FROM {LEDGER_TABLE} WHERE status='CACHE_HIT' AND ts>=?", [_since_iso(hours)]).fetchone()[0]
        recent = con.execute(
            f"SELECT run_id,connector_id,ts,status,billing_type,cost_usd,latency_ms,results_count FROM {LEDGER_TABLE} ORDER BY ts DESC LIMIT 20"
        ).fetchall()
    return {
        "window_hours": hours, "total_cost_usd": round(float(total[0] or 0.0), 6), "total_calls": int(total[1] or 0),
        "cache_hit_count": int(hits),
        "recent_calls": [
            {"run_id": r[0], "connector_id": r[1], "ts": r[2], "status": r[3], "billing_type": r[4], "cost_usd": float(r[5] or 0.0), "latency_ms": int(r[6] or 0), "results_count": int(r[7] or 0)}
            for r in recent
        ],
    }


def cache_key_for(scenario: str, target_query: str, market: str) -> str:
    return f"{scenario}:{str(target_query or '').strip().lower()}:{(market or 'NA').upper()}"


def scoped_cache_key(scenario: str, target_query: str, market: str, *, slot: str, connector_id: str, params: dict[str, Any]) -> str:
    base = cache_key_for(scenario, target_query, market)
    normalized = json.dumps(params or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:20]
    return f"{base}|slot={slot}|connector={connector_id}|params={digest}"


def _meta_path(md_path: Path) -> Path:
    return md_path.with_suffix(".json")


def cache_put(store: Any, cache_key: str, markdown_text: str, connector_id: str, ttl_days: int = 7, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    ensure_data_hub_tables(store)
    digest = hashlib.sha256((cache_key or "").encode("utf-8")).hexdigest()
    target_dir = _cache_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{digest}.md"
    payload = markdown_text or ""
    path.write_text(payload, encoding="utf-8")
    if metadata is not None:
        meta_payload = json.loads(json.dumps(metadata, ensure_ascii=False, allow_nan=False, default=str))
        _meta_path(path).write_text(json.dumps(meta_payload, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    now = _now()
    expires = now + dt.timedelta(days=max(1, int(ttl_days)))
    with DB_WRITE_LOCK, _hub_conn(store) as con:
        con.execute(
            f"INSERT OR REPLACE INTO {CACHE_TABLE} VALUES (?,?,?,?,?,?)",
            [digest, connector_id, now.isoformat(), expires.isoformat(), str(path), len(payload.encode("utf-8"))],
        )
    return {"cache_key": digest, "md_path": str(path), "byte_size": len(payload.encode("utf-8")), "expires_at": expires.isoformat()}


def cache_get(store: Any, cache_key: str) -> dict[str, Any] | None:
    ensure_data_hub_tables(store)
    digest = hashlib.sha256((cache_key or "").encode("utf-8")).hexdigest()
    with _hub_conn(store) as con:
        row = con.execute(f"SELECT connector_id,created_at,expires_at,md_path,byte_size FROM {CACHE_TABLE} WHERE cache_key=?", [digest]).fetchone()
    if not row:
        return None
    try:
        expired = dt.datetime.fromisoformat(str(row[2]).replace("Z", "+00:00")) < _now()
    except ValueError:
        expired = True
    text = ""
    metadata: dict[str, Any] = {}
    path = Path(str(row[3]))
    if path.exists() and not expired:
        text = path.read_text(encoding="utf-8", errors="ignore")
        meta_file = _meta_path(path)
        if meta_file.exists():
            try:
                loaded = json.loads(meta_file.read_text(encoding="utf-8"))
                metadata = loaded if isinstance(loaded, dict) else {}
            except (json.JSONDecodeError, OSError):
                metadata = {}
    return {"cache_key": digest, "connector_id": row[0], "created_at": row[1], "expires_at": row[2], "md_path": row[3], "byte_size": int(row[4] or 0), "expired": expired, "markdown": text, "metadata": metadata}


def purge_expired_raw_cache(store: Any, ttl_days: int = 7) -> int:
    ensure_data_hub_tables(store)
    cutoff = (_now() - dt.timedelta(days=max(1, int(ttl_days)))).isoformat()
    with DB_WRITE_LOCK, _hub_conn(store) as con:
        rows = con.execute(f"SELECT cache_key,md_path FROM {CACHE_TABLE} WHERE created_at<?", [cutoff]).fetchall()
        for _key, md_path in rows:
            try:
                Path(str(md_path)).unlink(missing_ok=True)
                _meta_path(Path(str(md_path))).unlink(missing_ok=True)
            except OSError:
                pass
        con.execute(f"DELETE FROM {CACHE_TABLE} WHERE created_at<?", [cutoff])
    return len(rows)
