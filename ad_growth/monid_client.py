"""Monid.ai gateway client: inspect, run, poll and double-status zero-mischarge guard."""
from __future__ import annotations

import json
import math
import time
import urllib.parse
from typing import Any, Awaitable, Callable

from ad_growth.credential_vault import pinned_https_base_url, resolve_secret
from ad_growth.security import safe_fetch_bytes, validate_public_http_url

FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]


class UpstreamProviderError(Exception):
    """Deterministic Monid / upstream provider failure carrying structured diagnosis."""

    def __init__(self, status: str, message: str, *, http_status: int = 0, detail: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.http_status = http_status
        self.detail = detail


def monid_key_configured(store: Any = None) -> bool:
    return bool(resolve_secret(store, "MONID_API_KEY"))


def _monid_base() -> str:
    base = pinned_https_base_url("MONID_API_KEY", "MONID_API_BASE", "https://api.monid.ai")
    validate_public_http_url(base)
    return base


def _monid_headers(key: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Monid-Client": "ad-growth-monid-client",
    }


async def inspect_endpoint(
    provider: str,
    endpoint: str,
    *,
    fetcher: FetchFn | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Execute Monid POST /v1/inspect ($0.00 zero-cost dry-run inspect)."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "MONID_API_KEY")
    if not key:
        raise ValueError("MONID_API_KEY is not configured")
    base = _monid_base()
    url = f"{base}/v1/inspect"
    payload = {"provider": str(provider).strip(), "endpoint": str(endpoint).strip()}
    raw_bytes, _ = await fetcher(url, headers=_monid_headers(key), method="POST", json_payload=payload, timeout_sec=10.0, max_bytes=2 * 1024 * 1024, max_redirects=0)
    data = json.loads(raw_bytes.decode("utf-8")) if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes
    return data if isinstance(data, dict) else {}


async def run_monid_endpoint_and_wait(
    provider: str,
    endpoint: str,
    input_body: dict[str, Any] | None = None,
    *,
    timeout_sec: float = 25.0,
    poll_sec: float = 1.0,
    fetcher: FetchFn | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Execute Monid POST /v1/run and poll until COMPLETED. Enforces strict double-status guard."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "MONID_API_KEY")
    if not key:
        raise ValueError("MONID_API_KEY is not configured")
    base = _monid_base()
    run_url = f"{base}/v1/run"
    req_body = {
        "provider": str(provider).strip(),
        "endpoint": str(endpoint).strip(),
        "input": input_body or {},
    }

    try:
        raw_bytes, _ = await fetcher(run_url, headers=_monid_headers(key), method="POST", json_payload=req_body, timeout_sec=timeout_sec, max_bytes=10 * 1024 * 1024, max_redirects=0)
    except ValueError as exc:
        if "404" in str(exc):
            return {"status": "NO_DATA_TARGET_UNAVAILABLE", "output": None, "cost_usd": 0.0, "run_id": "", "no_data": True}
        raise

    data_raw = json.loads(raw_bytes.decode("utf-8")) if isinstance(raw_bytes, (bytes, bytearray)) else raw_bytes
    data: dict[str, Any] = data_raw if isinstance(data_raw, dict) else {}

    run_id = str(data.get("runId") or data.get("run_id") or "")
    status = str(data.get("status") or "RUNNING")
    deadline = time.monotonic() + timeout_sec

    terminal = {"COMPLETED", "FAILED", "BLOCKED", "STOPPED", "TIME_OUT", "CANCELLED"}
    while status not in terminal and run_id and time.monotonic() < deadline:
        await time_sleep_async(poll_sec)
        poll_url = f"{base}/v1/runs/{urllib.parse.quote(run_id, safe='')}"
        poll_bytes, _ = await fetcher(poll_url, headers=_monid_headers(key), timeout_sec=min(10.0, timeout_sec), max_bytes=10 * 1024 * 1024, max_redirects=0)
        data_raw = json.loads(poll_bytes.decode("utf-8")) if isinstance(poll_bytes, (bytes, bytearray)) else poll_bytes
        data = data_raw if isinstance(data_raw, dict) else {}
        status = str(data.get("status") or "FAILED")

    # Double status verification
    provider_resp: dict[str, Any] = data.get("providerResponse") if isinstance(data.get("providerResponse"), dict) else {}
    http_status_raw = provider_resp.get("httpStatus")
    output = data.get("output") or data.get("result")

    # Extract billed cost
    cost_obj: dict[str, Any] = data.get("cost") if isinstance(data.get("cost"), dict) else {}
    billing_obj: dict[str, Any] = data.get("billing") if isinstance(data.get("billing"), dict) else {}
    raw_cost = cost_obj.get("value")
    if raw_cost in (None, ""):
        try: raw_cost = float(billing_obj.get("actualCost", 0.0) or 0.0) / 1_000_000.0
        except (TypeError, ValueError): raw_cost = 0.0
    try: actual_cost = float(raw_cost or 0.0)
    except (TypeError, ValueError): actual_cost = 0.0
    if not math.isfinite(actual_cost) or actual_cost < 0.0:
        actual_cost = 0.0

    if status == "COMPLETED":
        # Guard: check provider httpStatus if present
        if http_status_raw is not None:
            try:
                http_status = int(http_status_raw)
            except (ValueError, TypeError):
                http_status = 500
            if not (200 <= http_status < 300):
                raise UpstreamProviderError("UPSTREAM_PROVIDER_HTTP_ERROR", f"Monid 上游数据商返回非 2xx 状态码 ({http_status})，已阻断零扣费", http_status=http_status, detail=str(data.get("error") or ""))

        if output is None or (isinstance(output, (dict, list, str)) and not output):
            raise UpstreamProviderError("UPSTREAM_PROVIDER_EMPTY_OUTPUT", "Monid 上游数据商返回成功状态但结果为空 (output is null)，已阻断零扣费", http_status=200)

        return {
            "status": "COMPLETED",
            "output": output,
            "cost_usd": round(actual_cost, 6),
            "run_id": run_id,
            "provider_response": provider_resp,
        }

    if status in {"FAILED", "BLOCKED", "STOPPED", "TIME_OUT", "CANCELLED"}:
        raise UpstreamProviderError(status, f"Monid 任务失败 ({status}): {data.get('error') or run_id}", http_status=0, detail=str(data.get("error") or ""))

    raise UpstreamProviderError("TIME_OUT", f"Monid 任务未在 {timeout_sec} 秒内完成", http_status=0)


async def time_sleep_async(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)


async def verify_monid_health(fetcher: FetchFn | None = None, store: Any = None) -> bool:
    """Read-only verify probe with 0 cost."""
    fetcher = fetcher or safe_fetch_bytes
    key = resolve_secret(store, "MONID_API_KEY")
    if not key:
        return False
    base = _monid_base()
    url = f"{base}/v1/runs?limit=1"
    try:
        await fetcher(url, headers=_monid_headers(key), timeout_sec=6.0, max_bytes=256 * 1024, max_redirects=0)
        return True
    except Exception:
        return False
