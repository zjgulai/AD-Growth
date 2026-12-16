"""Three-role MCP token vault and request authentication.

MCP role tokens are operational credentials, not provider credentials. They are stored
in a dedicated encrypted DuckDB table and deliberately never enter PROVIDER_KEY_SPECS.
"""
from __future__ import annotations

import datetime as dt
import hmac
import os
from pathlib import Path
from typing import Any

import duckdb
from fastapi import Request

from ad_growth.config import settings
from ad_growth.credential_vault import decrypt_secret, encrypt_secret, mask_secret
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.security import SESSION_COOKIE_NAME, get_current_user, is_auth_enabled, verify_session_token

MCP_TOKEN_TABLE = "mcp_role_tokens"
MCP_ROLE_ENV = {"admin": "MCP_ADMIN_TOKEN", "operator": "MCP_OPERATOR_TOKEN", "guest": "MCP_GUEST_TOKEN"}
MCP_AUTH_PATHS = ("/mcp", "/api/v4/mcp-manifest", "/api/v4/mcp-tokens", "/.well-known/mcp.json")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _connect(store_or_db_path: Any) -> duckdb.DuckDBPyConnection:
    root_path = getattr(store_or_db_path, "root_db_path", None)
    if root_path:
        path = Path(str(root_path))
        path.parent.mkdir(parents=True, exist_ok=True)
        return duckdb.connect(str(path))
    if hasattr(store_or_db_path, "_conn"):
        return store_or_db_path._conn()
    raw_path = getattr(store_or_db_path, "db_path", store_or_db_path) or os.getenv("DUCKDB_PATH", settings.duckdb_path)
    path = Path(str(raw_path))
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def ensure_mcp_token_table(store_or_db_path: Any) -> None:
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        con.execute(f"""
            CREATE TABLE IF NOT EXISTS {MCP_TOKEN_TABLE} (
                role VARCHAR PRIMARY KEY, token_ciphertext VARCHAR, masked_preview VARCHAR,
                updated_at VARCHAR, updated_by VARCHAR
            )
        """)


def _token_row(store_or_db_path: Any, role: str) -> tuple | None:
    try:
        with _connect(store_or_db_path) as con:
            return con.execute(f"SELECT role,token_ciphertext,masked_preview,updated_at,updated_by FROM {MCP_TOKEN_TABLE} WHERE role=?", [role]).fetchone()
    except (duckdb.CatalogException, duckdb.IOException):
        return None


def resolve_mcp_token(store_or_db_path: Any, role: str) -> str:
    """Resolve operational MCP token with runtime priority web_vault > env > empty."""
    if role not in MCP_ROLE_ENV:
        return ""
    row = _token_row(store_or_db_path, role)
    if row and str(row[1] or "").strip():
        try:
            return decrypt_secret(str(row[1])).strip()
        except ValueError:
            return ""
    return os.getenv(MCP_ROLE_ENV[role], "").strip()


def save_mcp_role_token(store_or_db_path: Any, role: str, token: str, *, updated_by: str = "") -> dict[str, Any]:
    if role not in MCP_ROLE_ENV:
        raise ValueError(f"unknown MCP token role: {role}")
    clean = str(token or "").strip()
    if not clean:
        raise ValueError("MCP token must not be empty")
    if len(clean) > 4096:
        raise ValueError("MCP token exceeds 4096-byte safety limit")
    ensure_mcp_token_table(store_or_db_path)
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        con.execute(f"INSERT OR REPLACE INTO {MCP_TOKEN_TABLE} VALUES (?,?,?,?,?)", [role, encrypt_secret(clean), mask_secret(clean), _now(), updated_by])
    return {"role": role, "saved": True, "source": "web_vault", "masked_preview": mask_secret(clean), "zero_plaintext_echo": True}


def delete_mcp_role_token(store_or_db_path: Any, role: str) -> bool:
    if role not in MCP_ROLE_ENV:
        raise ValueError(f"unknown MCP token role: {role}")
    ensure_mcp_token_table(store_or_db_path)
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        con.execute(f"DELETE FROM {MCP_TOKEN_TABLE} WHERE role=?", [role])
    return True


def list_mcp_role_tokens(store_or_db_path: Any) -> dict[str, Any]:
    ensure_mcp_token_table(store_or_db_path)
    rows = []
    for role in ("admin", "operator", "guest"):
        row = _token_row(store_or_db_path, role)
        in_vault = bool(row and str(row[1] or "").strip())
        in_env = bool(os.getenv(MCP_ROLE_ENV[role], "").strip())
        rows.append({
            "role": role,
            "env_var": MCP_ROLE_ENV[role],
            "is_configured": in_vault or in_env,
            "source": "web_vault" if in_vault else ("env" if in_env else "unconfigured"),
            "masked_preview": mask_secret(resolve_mcp_token(store_or_db_path, role)) if in_vault or in_env else "",
            "updated_at": str(row[3] or "") if row else "",
            "updated_by": str(row[4] or "") if row else "",
        })
    return {"tokens": rows, "zero_plaintext_echo": True}


def is_mcp_auth_path(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix + "/") for prefix in MCP_AUTH_PATHS)


def has_query_token(request: Request) -> bool:
    return "token" in request.query_params or "access_token" in request.query_params


def _extract_presented_token(request: Request) -> str:
    auth = request.headers.get("authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.headers.get("x-mcp-token", "").strip()


def authenticate_mcp_request(request: Request, store_or_db_path: Any) -> dict[str, Any] | None:
    """Authenticate Bearer/X-MCP-Token first, then the signed browser session cookie."""
    if not is_auth_enabled():
        return {"username": "local-admin", "role": "admin", "label": "Local Dev", "auth_method": "local_dev"}
    presented = _extract_presented_token(request)
    if presented:
        # Highest privilege wins if an operator accidentally reuses one secret across roles.
        for role in ("admin", "operator", "guest"):
            expected = resolve_mcp_token(store_or_db_path, role)
            if expected and hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8")):
                return {"username": f"mcp-{role}", "role": role, "label": f"MCP {role}", "auth_method": "mcp_token"}
        return None
    cookie_user = verify_session_token(request.cookies.get(SESSION_COOKIE_NAME, ""))
    if cookie_user:
        return {**cookie_user, "auth_method": "browser_session"}
    return get_current_user(request)
