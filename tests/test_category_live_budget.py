"""Public budget gate tests; no provider, vault or cache access."""
import asyncio
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from ad_growth import data_hub_store as hub
from ad_growth.category_live_budget import BudgetBlocked, LiveBudget
from ad_growth.storage import AdGrowthStore


@pytest.fixture
def store(tmp_path: Path) -> AdGrowthStore:
    result = AdGrowthStore(str(tmp_path / "live-budget.duckdb"))
    hub.update_policy(result, {
        "allow_monid_paid_wallet": True, "max_cost_zero_lock": False,
        "per_run_cap_usd": 1.0, "daily_workspace_cap_usd": 2.0,
    })
    return result


async def unknown_cost() -> dict[str, Any]:
    return {"rows": []}


@pytest.mark.parametrize("cap", [0, -1, True, False, None, "bad", float("nan"), float("inf"), -float("inf")])
def test_invalid_request_cap_never_dispatches(store: AdGrowthStore, cap: Any) -> None:
    called = False

    async def operation() -> None:
        nonlocal called
        called = True

    with pytest.raises(BudgetBlocked):
        budget = LiveBudget(store, cap)
        asyncio.run(budget.call("exa", 0.1, operation))
    assert not called
    assert hub.cost_summary(store)["total_calls"] == 0


def test_unknown_success_settles_upper_estimate_across_providers(store: AdGrowthStore) -> None:
    budget = LiveBudget(store, 0.3)
    assert asyncio.run(budget.call("exa", 0.1, unknown_cost)) == {"rows": []}
    first = budget.receipt()
    asyncio.run(budget.call("gemini", 0.2, unknown_cost, kind="llm"))
    receipt = budget.receipt()
    assert receipt["data_api_cost_usd"] == pytest.approx(0.1)
    assert receipt["llm_cost_usd"] == pytest.approx(0.2)
    assert receipt["total_cost_usd"] == pytest.approx(0.3)
    assert receipt["total_cost_usd"] >= first["total_cost_usd"]
    assert receipt["has_estimates"] is True
    assert receipt["unconfirmed_cost_usd"] == pytest.approx(0.3)
    assert receipt["reported_cost_usd"] == 0
    assert receipt["requests"] == 2
    assert all(row["cost_basis"] == "estimated" for row in receipt["breakdown"])
    assert {row["run_id"] for row in hub.cost_summary(store)["recent_calls"]} == {receipt["run_id"]}
    assert hub.spend_today_usd(store) == pytest.approx(0.3)
    json.dumps(receipt, allow_nan=False)
    with pytest.raises(BudgetBlocked, match="max_cost_usd"):
        asyncio.run(budget.call("tikhub", 0.01, unknown_cost))


@pytest.mark.parametrize(("patch", "reason"), [
    ({"allow_monid_paid_wallet": False}, "paid_wallet_disabled"),
    ({"max_cost_zero_lock": True}, "max_cost_zero_lock"),
    ({"per_run_cap_usd": 0.15}, "per_run_cap_usd"),
    ({"daily_workspace_cap_usd": 0.15}, "daily_workspace_cap_usd"),
])
def test_policy_is_rechecked_before_every_dispatch(store: AdGrowthStore, patch: dict, reason: str) -> None:
    budget = LiveBudget(store, 1)
    asyncio.run(budget.call("first", 0.1, unknown_cost))
    hub.update_policy(store, patch)
    with pytest.raises(BudgetBlocked) as error:
        asyncio.run(budget.call("blocked", 0.1, unknown_cost))
    assert error.value.reason == reason
    assert budget.receipt()["requests"] == 1
    assert hub.cost_summary(store)["total_calls"] == 1


@pytest.mark.parametrize("ceiling", [0, -1, True, None, float("nan"), float("inf")])
def test_invalid_ceiling_never_dispatches(store: AdGrowthStore, ceiling: Any) -> None:
    with pytest.raises(BudgetBlocked, match="invalid_ceiling_usd"):
        asyncio.run(LiveBudget(store, 1).call("bad", ceiling, unknown_cost))
    assert hub.cost_summary(store)["total_calls"] == 0


@pytest.mark.parametrize("daily", [False, True])
def test_concurrent_reservations_gate_request_and_shared_daily_cap(store: AdGrowthStore, daily: bool) -> None:
    hub.update_policy(store, {"daily_workspace_cap_usd": 0.1 if daily else 2})
    first = LiveBudget(store, 1 if daily else 0.1)
    second = LiveBudget(AdGrowthStore(store.root_db_path), 1) if daily else first

    async def run() -> None:
        entered, finish = asyncio.Event(), asyncio.Event()

        async def held() -> dict:
            entered.set()
            await finish.wait()
            return {}

        task = asyncio.create_task(first.call("held", 0.1, held))
        await entered.wait()
        try:
            assert first.receipt()["reserved_cost_usd"] == pytest.approx(0.1)
            with pytest.raises(BudgetBlocked, match="daily_workspace_cap_usd" if daily else "max_cost_usd"):
                await second.call("blocked", 0.1, unknown_cost)
        finally:
            finish.set()
            await task

    asyncio.run(run())
    assert hub.spend_today_usd(store) == pytest.approx(0.1)
    assert first.receipt()["reserved_cost_usd"] == 0


def test_cancelled_dispatch_is_synchronously_charged_and_releases_reservation(store: AdGrowthStore) -> None:
    budget = LiveBudget(store, 0.2)
    hub.update_policy(store, {"daily_workspace_cap_usd": 0.2})

    async def run() -> None:
        entered = asyncio.Event()

        async def held() -> None:
            entered.set()
            await asyncio.Event().wait()

        task = asyncio.create_task(budget.call("cancelled", 0.1, held))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await LiveBudget(store, 0.1).call("after", 0.1, unknown_cost)

    asyncio.run(run())
    receipt = budget.receipt()
    assert receipt["unconfirmed_cost_usd"] == pytest.approx(0.1)
    assert receipt["breakdown"][0]["status"] == "CANCELLED"
    assert receipt["reserved_cost_usd"] == 0
    assert hub.spend_today_usd(store) == pytest.approx(0.2)


@pytest.mark.parametrize("reported", [None, 0.04, 0.0])
def test_failed_operation_keeps_original_error_and_safe_status(store: AdGrowthStore, reported: float | None) -> None:
    class ProviderError(Exception):
        status = "RATE_LIMITED"
        cost_usd = reported

    error = ProviderError("private-provider-message-never-log")

    async def fail() -> None:
        raise error

    budget = LiveBudget(store, 0.2)
    with pytest.raises(ProviderError) as caught:
        asyncio.run(budget.call("failed", 0.1, fail))
    assert caught.value is error
    receipt = budget.receipt()
    expected = 0.1 if reported is None else reported
    assert receipt["total_cost_usd"] == pytest.approx(expected)
    assert receipt["has_estimates"] is (reported is None)
    assert receipt["breakdown"][0]["provider_status"] == "RATE_LIMITED"
    assert "private-provider-message" not in json.dumps(receipt)
    assert hub.spend_today_usd(store) == pytest.approx(expected)


@pytest.mark.parametrize("reported", [0.02, 0.0])
def test_reported_cost_refunds_reservations_not_previous_settled_cost(store: AdGrowthStore, reported: float) -> None:
    hub.update_policy(store, {"daily_workspace_cap_usd": 0.1})
    budget = LiveBudget(store, 0.1)

    async def operation() -> dict:
        return {"usage": reported}

    asyncio.run(budget.call("gemini", 0.1, operation, kind="llm", cost_reader=lambda result: result["usage"]))
    first = budget.receipt()
    assert first["reported_cost_usd"] == reported
    assert first["has_estimates"] is False
    asyncio.run(budget.call("exa", 0.08, unknown_cost))
    receipt = budget.receipt()
    assert receipt["total_cost_usd"] == pytest.approx(reported + 0.08)
    assert receipt["total_cost_usd"] >= first["total_cost_usd"]
    assert hub.spend_today_usd(store) == pytest.approx(reported + 0.08)


@pytest.mark.parametrize("reported", [None, True, -1, "bad", float("nan"), float("inf"), {"cost_usd": 0.02, "is_estimate": True}])
def test_invalid_reported_cost_remains_estimated(store: AdGrowthStore, reported: Any) -> None:
    async def operation() -> dict:
        return {"cost_usd": reported}

    budget = LiveBudget(store, 0.1)
    asyncio.run(budget.call("invalid", 0.1, operation))
    receipt = budget.receipt()
    assert receipt["has_estimates"] is True
    assert receipt["breakdown"][0]["reported_cost_usd"] is None
    assert receipt["unconfirmed_cost_usd"] == pytest.approx(0.1)
    json.dumps(receipt, allow_nan=False)


def test_overrun_is_not_clipped_and_blocks_future_calls(store: AdGrowthStore) -> None:
    async def overrun() -> dict:
        return {"cost_usd": 0.4}

    budget = LiveBudget(store, 1)
    asyncio.run(budget.call("overrun", 0.1, overrun))
    assert budget.receipt()["over_budget"] is True
    assert budget.receipt()["reported_cost_usd"] == pytest.approx(0.4)
    assert hub.spend_today_usd(store) == pytest.approx(0.4)
    with pytest.raises(BudgetBlocked, match="over_budget"):
        asyncio.run(budget.call("next", 0.01, unknown_cost))
    assert hub.cost_summary(store)["total_calls"] == 1


def test_pre_cancelled_call_creates_neither_dispatch_nor_ledger(store: AdGrowthStore) -> None:
    budget = LiveBudget(store, 1)

    async def run() -> None:
        task = asyncio.current_task()
        assert task is not None
        task.cancel()
        await budget.call("never", 0.1, unknown_cost)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())
    assert budget.receipt()["requests"] == 0
    assert hub.cost_summary(store)["total_calls"] == 0


def test_threaded_event_loops_share_request_reservation(store: AdGrowthStore) -> None:
    budget = LiveBudget(store, 0.1)
    entered, finish = threading.Event(), threading.Event()

    async def held() -> dict:
        entered.set()
        assert await asyncio.to_thread(finish.wait, 10)
        return {}

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(asyncio.run, budget.call("held", 0.1, held))
        assert entered.wait(10)
        try:
            second = pool.submit(asyncio.run, budget.call("blocked", 0.1, unknown_cost))
            with pytest.raises(BudgetBlocked, match="max_cost_usd"):
                second.result(timeout=10)
        finally:
            finish.set()
            first.result(timeout=10)
    assert budget.receipt()["requests"] == 1


def test_workspace_slots_use_root_policy_and_daily_ledger(store: AdGrowthStore) -> None:
    from ad_growth.workspace_slots import reset_current_slot, set_current_slot

    hub.update_policy(store, {"daily_workspace_cap_usd": 0.1})
    token = set_current_slot("sandbox")
    try:
        assert store.db_path != store.root_db_path
        asyncio.run(LiveBudget(store, 1).call("sandbox", 0.1, unknown_cost))
    finally:
        reset_current_slot(token)
    assert hub.spend_today_usd(store) == pytest.approx(0.1)
    with pytest.raises(BudgetBlocked, match="daily_workspace_cap_usd"):
        asyncio.run(LiveBudget(store, 1).call("main", 0.1, unknown_cost))


def test_positive_sub_micro_quote_cannot_round_down_to_free(store: AdGrowthStore) -> None:
    budget = LiveBudget(store, 0.000001)
    asyncio.run(budget.call("tiny", 0.00000001, unknown_cost))
    assert budget.receipt()["total_cost_usd"] == 0.000001
    with pytest.raises(BudgetBlocked):
        asyncio.run(budget.call("next", 0.00000001, unknown_cost))


def test_untrusted_provider_status_is_not_copied_to_receipt(store: AdGrowthStore) -> None:
    class ProviderError(Exception):
        status = "TOKEN_PRIVATE_NEVER_EXPOSE"

    async def fail() -> None:
        raise ProviderError("private-message")

    budget = LiveBudget(store, 0.1)
    with pytest.raises(ProviderError):
        asyncio.run(budget.call("failed", 0.1, fail))
    assert budget.receipt()["breakdown"][0]["provider_status"] == "FAILED"
    assert "PRIVATE" not in json.dumps(budget.receipt())


def test_cost_reader_failure_still_ledgers_dispatched_success(store: AdGrowthStore) -> None:
    def broken(result: Any) -> float:
        raise ValueError("invalid-provider-cost-envelope")

    budget = LiveBudget(store, 0.1)
    with pytest.raises(ValueError, match="invalid-provider-cost-envelope"):
        asyncio.run(budget.call("charged", 0.1, unknown_cost, cost_reader=broken))
    assert budget.receipt()["unconfirmed_cost_usd"] == pytest.approx(0.1)
    assert hub.spend_today_usd(store) == pytest.approx(0.1)
    assert budget.receipt()["reserved_cost_usd"] == 0


@pytest.mark.parametrize("cancelled", [False, True])
def test_ledger_failure_never_hides_original_error_or_cancellation(store: AdGrowthStore, monkeypatch: pytest.MonkeyPatch, cancelled: bool) -> None:
    error = asyncio.CancelledError() if cancelled else RuntimeError("original-operation-failure")

    async def fail() -> None:
        raise error

    def failed_write(*args: Any) -> None:
        raise OSError("ledger-write-unavailable")

    monkeypatch.setattr(hub, "save_ledger_entry", failed_write)
    budget = LiveBudget(store, 1)
    with pytest.raises(type(error)) as caught:
        asyncio.run(budget.call("failed", 0.1, fail))
    assert caught.value is error
    receipt = budget.receipt()
    assert receipt["ledger_failed"] is True
    assert receipt["unconfirmed_cost_usd"] == pytest.approx(0.1)
    assert receipt["reserved_cost_usd"] == 0
    with pytest.raises(BudgetBlocked, match="ledger_unavailable"):
        asyncio.run(budget.call("blocked", 0.1, unknown_cost))


def test_reported_cost_above_raw_quote_stops_even_within_rounded_reservation(store: AdGrowthStore) -> None:
    async def slightly_over() -> dict:
        return {"cost_usd": 0.00000002}

    budget = LiveBudget(store, 1)
    asyncio.run(budget.call("tiny", 0.00000001, slightly_over))
    assert budget.receipt()["over_budget"] is True


def test_large_finite_caps_and_quotes_do_not_break_decimal_quantization(store: AdGrowthStore) -> None:
    hub.update_policy(store, {"daily_workspace_cap_usd": 1e100})
    budget = LiveBudget(store, 1e100)
    asyncio.run(budget.call("normal", 0.1, unknown_cost))
    with pytest.raises(BudgetBlocked, match="per_run_cap_usd"):
        asyncio.run(budget.call("excessive", 1e100, unknown_cost))
    assert budget.receipt()["requests"] == 1
