"""Exa credential verification: local-only by default, optional budget-gated paid probe on the pinned host."""
from __future__ import annotations

import json
from typing import Any, Awaitable, Callable

import httpx

from ad_growth.credential_vault import _now, _record_verification, _verify_request, credential_source
from ad_growth.security import safe_fetch_bytes

FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]


async def verify_exa_key(store_or_db_path: Any, secret: str, *, fetcher: FetchFn | None = None, allow_paid_probe: bool = False) -> dict[str, Any]:
    """Exa exposes no documented free verify endpoint; paid probe requires wallet opt-in and daily budget."""
    fetcher = fetcher or safe_fetch_bytes
    source = credential_source(store_or_db_path, "EXA_API_KEY")
    if not allow_paid_probe:
        _record_verification(store_or_db_path, "EXA_API_KEY", "FORMAT_VALID_UNVERIFIED", "local format check passed; no external HTTP probe executed")
        return {"key_name": "EXA_API_KEY", "status": "FORMAT_VALID_UNVERIFIED", "ok": False, "http_status": 0, "source": source, "checked_at": _now(), "paid_probe": False}
    from ad_growth import data_hub_store as hub
    from ad_growth.data_router_budget import release_paid_daily_budget, reserve_paid_daily_budget
    policy = hub.get_policy(store_or_db_path)
    if policy.get("max_cost_zero_lock") or not policy.get("allow_monid_paid_wallet"):
        _record_verification(store_or_db_path, "EXA_API_KEY", "BLOCKED_MONID_PAID_WALLET_DISABLED", "paid verify probe blocked by zero lock or disabled wallet")
        return {"key_name": "EXA_API_KEY", "status": "BLOCKED_MONID_PAID_WALLET_DISABLED", "ok": False, "http_status": 0, "source": source, "checked_at": _now()}
    token = reserve_paid_daily_budget(store_or_db_path, 0.004, float(policy.get("daily_workspace_cap_usd") or 5.0), enforce_positive=True)
    if token is None:
        _record_verification(store_or_db_path, "EXA_API_KEY", "BLOCKED_BUDGET_CAP", "paid verify probe blocked by daily budget cap")
        return {"key_name": "EXA_API_KEY", "status": "BLOCKED_BUDGET_CAP", "ok": False, "http_status": 0, "source": source, "checked_at": _now()}
    try:
        url, headers = _verify_request("EXA_API_KEY", secret)
        headers["Content-Type"] = "application/json"
        body, _ = await fetcher(url, headers=headers, method="POST", json_payload={"query": "momcozy", "type": "lite", "numResults": 1}, timeout_sec=6.0, max_bytes=256 * 1024, max_redirects=0)
        status, ok, http_status, detail = "VERIFIED_OK", True, 200, "official pinned Exa paid probe accepted credentials"
        cost = 0.004
        try:
            parsed = json.loads(body.decode("utf-8")) if isinstance(body, (bytes, bytearray)) else body
            if isinstance(parsed, dict) and isinstance(parsed.get("costDollars"), dict):
                cost = float(parsed["costDollars"].get("total", cost))
        except (ValueError, TypeError, UnicodeDecodeError, AttributeError):
            pass
        hub.save_ledger_entry(store_or_db_path, {"run_id": "exa-verify-probe", "connector_id": "exa_verify_probe", "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": cost})
    except httpx.HTTPStatusError as exc:
        http_status = int(exc.response.status_code)
        status, ok = ("AUTH_REJECTED_401_403", False) if http_status in {401, 403} else ("FORMAT_VALID_NETWORK_OFFLINE", False)
        detail = f"official Exa probe returned HTTP {http_status}"
    except Exception as exc:
        status, ok, http_status, detail = "FORMAT_VALID_NETWORK_OFFLINE", False, 0, f"network unreachable ({type(exc).__name__})"
    finally:
        release_paid_daily_budget(token)
    _record_verification(store_or_db_path, "EXA_API_KEY", status, detail)
    return {"key_name": "EXA_API_KEY", "status": status, "ok": ok, "http_status": http_status, "source": source, "checked_at": _now(), "paid_probe": True}
