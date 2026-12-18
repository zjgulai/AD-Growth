"""Input validation and in-flight paid budget reservations for the executable data router."""
from __future__ import annotations

import math
import threading
import uuid
from typing import Any

from ad_growth import data_hub_store as hub

_RESERVATION_LOCK = threading.Lock()
_PAID_RESERVATIONS: dict[str, tuple[str, float]] = {}


def validated_execution_inputs(max_cost_usd: Any, planned_calls: Any) -> tuple[float, int]:
    if isinstance(max_cost_usd, bool):
        raise ValueError("max_cost_usd must be a finite number >= 0")
    try:
        requested_max_cost = float(max_cost_usd or 0.0)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_cost_usd must be a finite number >= 0") from exc
    if not math.isfinite(requested_max_cost) or requested_max_cost < 0.0:
        raise ValueError("max_cost_usd must be a finite number >= 0")
    if isinstance(planned_calls, bool):
        raise ValueError("planned_calls must be an integer between 1 and 500")
    try:
        planned_calls_number = float(planned_calls)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("planned_calls must be an integer between 1 and 500") from exc
    if not math.isfinite(planned_calls_number) or planned_calls_number < 1 or planned_calls_number > 500 or not planned_calls_number.is_integer():
        raise ValueError("planned_calls must be an integer between 1 and 500")
    return requested_max_cost, int(planned_calls_number)


def _workspace_key(store: Any) -> str:
    return str(getattr(store, "root_db_path", None) or getattr(store, "db_path", "") or id(store))


def reserve_paid_daily_budget(store: Any, amount_usd: float, daily_cap_usd: float, *, enforce_positive: bool = False) -> str | None:
    """Atomically reserve estimated spend inside this single-writer process; empty token means no reservation needed."""
    amount = round(float(amount_usd or 0.0), 6)
    if amount <= 0.0:
        return None if enforce_positive else ""
    workspace = _workspace_key(store)
    with _RESERVATION_LOCK:
        in_flight = sum(cost for key, cost in _PAID_RESERVATIONS.values() if key == workspace)
        projected = round(hub.spend_today_usd(store) + in_flight + amount, 6)
        if projected > round(float(daily_cap_usd or 0.0), 6):
            return None
        token = uuid.uuid4().hex
        _PAID_RESERVATIONS[token] = (workspace, amount)
        return token


def release_paid_daily_budget(token: str | None) -> None:
    if token:
        with _RESERVATION_LOCK:
            _PAID_RESERVATIONS.pop(token, None)


def monthly_budget_exceeded(store: Any, amount_usd: float, monthly_cap_usd: float | None = None) -> bool:
    """Return True if projected 30-day cumulative spend + in-flight reservations exceed monthly_workspace_cap_usd."""
    amount = round(float(amount_usd or 0.0), 6)
    if amount <= 0.0:
        return False
    cap = float(hub.get_policy(store).get("monthly_workspace_cap_usd", 220.0) if monthly_cap_usd is None else monthly_cap_usd)
    workspace = _workspace_key(store)
    with _RESERVATION_LOCK:
        in_flight = sum(cost for key, cost in _PAID_RESERVATIONS.values() if key == workspace)
        projected = round(hub.spend_month_usd(store) + in_flight + amount, 6)
        return projected > round(cap, 6)


def paid_wallet_allowed(store: Any) -> bool:
    policy = hub.get_policy(store)
    return (not bool(policy.get("max_cost_zero_lock"))) and bool(policy.get("allow_monid_paid_wallet"))
