"""Request-wide paid-call budget shared by data providers and the model."""
from __future__ import annotations

import asyncio
import logging
import math
import threading
import uuid
from collections.abc import Awaitable, Callable
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any

from ad_growth import data_hub_store as hub
from ad_growth.data_router_budget import (
    paid_wallet_allowed, release_paid_daily_budget, reserve_paid_daily_budget,
)

_MICRO_USD = Decimal("0.000001")
_SAFE_STATUSES = frozenset({
    "FAILED", "ERROR", "CANCELLED", "TIME_OUT", "TIMEOUT", "RATE_LIMITED",
    "UPSTREAM_PROVIDER_HTTP_ERROR", "UPSTREAM_PROVIDER_EMPTY_OUTPUT",
    "INSUFFICIENT_BALANCE", "UNAUTHORIZED", "FORBIDDEN",
})


class BudgetBlocked(ValueError):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def _cost(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        amount = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return amount if math.isfinite(amount) and amount >= 0 else None


def _reported_cost(result: Any) -> float | None:
    return _cost(result.get("cost_usd") if isinstance(result, dict) else getattr(result, "cost_usd", None))


class LiveBudget:
    def __init__(self, store: Any, max_cost_usd: float) -> None:
        cap = _cost(max_cost_usd)
        if cap is None or cap <= 0:
            raise BudgetBlocked("invalid_max_cost_usd")
        self.store = store
        self.max_cost_usd = cap
        self.run_id = f"category-live-{uuid.uuid4().hex}"
        # No loop-bound lock: MCP and background loops share the same controller.
        self._lock = threading.RLock()
        self._cap = Decimal(str(cap))
        self._reserved = Decimal(0)
        self._totals = {"data": Decimal(0), "llm": Decimal(0)}
        self._unconfirmed = Decimal(0)
        self._reported = Decimal(0)
        self._requests: list[dict[str, Any]] = []
        self._over_budget = False
        self._ledger_failed = False

    def _reserve(self, ceiling: Decimal) -> str:
        with self._lock:
            if self._over_budget or self._ledger_failed:
                raise BudgetBlocked("over_budget" if self._over_budget else "ledger_unavailable")
            policy = hub.get_policy(self.store)
            if policy.get("max_cost_zero_lock"):
                raise BudgetBlocked("max_cost_zero_lock")
            if not paid_wallet_allowed(self.store):
                raise BudgetBlocked("paid_wallet_disabled")
            run_cap = _cost(policy.get("per_run_cap_usd"))
            daily_cap = _cost(policy.get("daily_workspace_cap_usd"))
            if run_cap is None or daily_cap is None:
                raise BudgetBlocked("invalid_budget_policy")
            projected = sum(self._totals.values()) + self._reserved + ceiling
            if projected > self._cap:
                raise BudgetBlocked("max_cost_usd")
            if projected > Decimal(str(run_cap)):
                raise BudgetBlocked("per_run_cap_usd")
            # The shared helper rounds to micro-dollars; never round a cap upward.
            daily = Decimal(str(daily_cap))
            exponent = daily.as_tuple().exponent
            if isinstance(exponent, int) and exponent < -6:
                daily = daily.quantize(_MICRO_USD, rounding=ROUND_FLOOR)
            token = reserve_paid_daily_budget(self.store, float(ceiling), float(daily), enforce_positive=True)
            if not token:
                raise BudgetBlocked("daily_workspace_cap_usd")
            self._reserved += ceiling
            return token

    def _settle(
        self, label: str, ceiling: Decimal, kind: str, status: str,
        reported: float | None, provider_status: str | None, quoted: float, is_estimate: bool = False,
    ) -> None:
        amount = ceiling if reported is None else Decimal(str(reported))
        estimated = reported is None or is_estimate
        with self._lock:
            self._totals[kind] += amount
            if estimated:
                self._unconfirmed += amount
            else:
                self._reported += amount
            self._over_budget |= (reported is not None and reported > quoted) or sum(self._totals.values()) > self._cap
            row = {
                "label": label, "kind": kind, "status": status,
                "provider_status": provider_status, "ceiling_usd": quoted,
                "cost_usd": float(amount), "cost_basis": "estimated" if estimated else "reported",
                "reported_cost_usd": None if estimated else reported, "estimated_cost_usd": float(amount) if estimated else 0.0,
                "ledgered": False,
            }
            self._requests.append(row)
            try:
                # Synchronous settlement cannot be interrupted at a cancellation await.
                hub.save_ledger_entry(self.store, {
                    "run_id": self.run_id, "connector_id": label, "status": status,
                    "billing_type": f"{kind.upper()}_{row['cost_basis'].upper()}",
                    "cost_usd": float(amount), "waterfall_step": len(self._requests),
                })
            except Exception:
                self._ledger_failed = True
                raise
            row["ledgered"] = True

    async def call(
        self, label: str, ceiling_usd: float, operation: Callable[[], Awaitable[Any]], *,
        kind: str = "data", cost_reader: Callable[[Any], float | dict[str, Any] | None] | None = None,
    ) -> Any:
        task = asyncio.current_task()
        if task is not None and task.cancelling():
            raise asyncio.CancelledError
        raw_ceiling = _cost(ceiling_usd)
        if raw_ceiling is None or raw_ceiling <= 0:
            raise BudgetBlocked("invalid_ceiling_usd")
        if kind not in self._totals:
            raise ValueError("kind must be data or llm")
        if not isinstance(label, str) or not label or len(label) > 160:
            raise ValueError("label must contain 1 to 160 characters")
        # Positive sub-micro prices still consume an enforceable shared reservation.
        ceiling = Decimal(str(raw_ceiling))
        exponent = ceiling.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -6:
            ceiling = ceiling.quantize(_MICRO_USD, rounding=ROUND_CEILING)
        token = self._reserve(ceiling)
        try:
            try:
                result = await operation()
            except BaseException as exc:
                status = "CANCELLED" if isinstance(exc, asyncio.CancelledError) else "FAILED"
                provider_status = getattr(exc, "status", None)
                if not isinstance(provider_status, str) or provider_status not in _SAFE_STATUSES:
                    provider_status = status
                try:
                    self._settle(label, ceiling, kind, status, _reported_cost(exc), provider_status, raw_ceiling)
                except Exception:
                    logging.getLogger(__name__).error("category_live_ledger_failed", extra={"run_id": self.run_id})
                raise
            try:
                value = cost_reader(result) if cost_reader else _reported_cost(result)
                estimated = isinstance(value, dict) and value.get('is_estimate') is True
                reported = _cost(value.get('cost_usd')) if isinstance(value, dict) and estimated else _cost(value)
            except BaseException:
                self._settle(label, ceiling, kind, "COMPLETED", None, None, raw_ceiling)
                raise
            self._settle(label, ceiling, kind, "COMPLETED", reported, None, raw_ceiling, estimated)
            return result
        finally:
            with self._lock:
                self._reserved -= ceiling
                # Persist first, release second: other runs must see spend or reservation.
                if not self._ledger_failed:
                    release_paid_daily_budget(token)

    def receipt(self) -> dict[str, Any]:
        with self._lock:
            return {
                "run_id": self.run_id,
                "data_api_cost_usd": float(self._totals["data"]),
                "llm_cost_usd": float(self._totals["llm"]),
                "total_cost_usd": float(sum(self._totals.values())),
                "reported_cost_usd": float(self._reported),
                "has_estimates": any(row['cost_basis'] == 'estimated' for row in self._requests),
                "unconfirmed_cost_usd": float(self._unconfirmed),
                "reserved_cost_usd": float(self._reserved),
                "requests": len(self._requests),
                "breakdown": [dict(row) for row in self._requests],
                "over_budget": self._over_budget,
                "ledger_failed": self._ledger_failed,
            }
