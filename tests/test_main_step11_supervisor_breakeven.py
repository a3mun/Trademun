"""Unit tests for Step 11: Main TP1-to-breakeven position supervisor."""

from __future__ import annotations

from decimal import Decimal

import pytest

from services.trading_bot_main_supervisor import (
    compute_fee_aware_breakeven_stop,
    supervise_main_position_tp1_breakeven,
)


def _open_snapshot(
    *,
    position_id: int = 101,
    side: str = "long",
    status: str = "open",
    remaining_liability: str = "0.5",
) -> dict[str, object]:
    return {
        "id": position_id,
        "side": side,
        "status": status,
        "remaining_liability": remaining_liability,
    }


def test_compute_breakeven_stop_long_rounds_up_with_fees() -> None:
    exact = compute_fee_aware_breakeven_stop(
        side="long",
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        fee_rate_per_side="0.0013",
    )
    assert exact == Decimal("50130")

    fractional = compute_fee_aware_breakeven_stop(
        side="long",
        entry_price="50001",
        current_stop_price="49000",
        price_step="10",
        fee_rate_per_side="0.0013",
    )
    assert fractional == Decimal("50140")


def test_compute_breakeven_stop_short_rounds_down_with_fees() -> None:
    exact = compute_fee_aware_breakeven_stop(
        side="short",
        entry_price="50000",
        current_stop_price="51000",
        price_step="10",
        fee_rate_per_side="0.0013",
    )
    assert exact == Decimal("49870")

    fractional = compute_fee_aware_breakeven_stop(
        side="short",
        entry_price="50001",
        current_stop_price="51000",
        price_step="10",
        fee_rate_per_side="0.0013",
    )
    assert fractional == Decimal("49870")


def test_never_loosens_existing_stop_long_and_short() -> None:
    long_stop = compute_fee_aware_breakeven_stop(
        side="long",
        entry_price="50000",
        current_stop_price="50200",
        price_step="10",
        fee_rate_per_side="0.0013",
    )
    assert long_stop == Decimal("50200")

    short_stop = compute_fee_aware_breakeven_stop(
        side="short",
        entry_price="50000",
        current_stop_price="49800",
        price_step="10",
        fee_rate_per_side="0.0013",
    )
    assert short_stop == Decimal("49800")


def test_supervisor_moves_sl_to_breakeven_once_after_tp1_fill() -> None:
    calls: list[dict[str, object]] = []

    def _replace_stop(*, position_id: int, new_stop_price: str) -> dict[str, object]:
        calls.append({"position_id": position_id, "new_stop_price": new_stop_price})
        return {"status": "ok"}

    result = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="btcusdt",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=True,
        tp1_filled=True,
        position_snapshot=_open_snapshot(position_id=101, side="long"),
        fee_rate_per_side="0.0013",
        replace_stop_fn=_replace_stop,
    )

    assert calls == [{"position_id": 101, "new_stop_price": "50130"}]
    assert result["status"] == "breakeven_stop_moved"
    assert result["stop_moved"] is True
    assert result["new_stop_price"] == "50130"
    assert result["blocker"] is None
    assert result["requires_manual_reconciliation"] is False
    assert result["mode"] == "semi_auto"
    assert result["manual_approval_required"] is True
    assert result["withdrawals_enabled"] is False
    assert len(result["audit_events"]) == 1
    assert isinstance(result["audit_events"][0], dict)
    assert result["audit_events"][0].get("event_type") == "position_protected"
    assert result["audit_events"][0].get("status") == "breakeven_stop_moved"


def test_supervisor_idempotent_when_already_moved_or_setting_disabled() -> None:
    calls: list[dict[str, object]] = []

    def _replace_stop(*, position_id: int, new_stop_price: str) -> dict[str, object]:
        calls.append({"position_id": position_id, "new_stop_price": new_stop_price})
        return {"status": "ok"}

    already = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="BTCUSDT",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=True,
        tp1_filled=True,
        already_moved_to_breakeven=True,
        position_snapshot=_open_snapshot(position_id=101, side="long"),
        replace_stop_fn=_replace_stop,
    )
    assert already["status"] == "already_at_breakeven"
    assert already["stop_moved"] is False

    disabled = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="BTCUSDT",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=False,
        tp1_filled=True,
        position_snapshot=_open_snapshot(position_id=101, side="long"),
        replace_stop_fn=_replace_stop,
    )
    assert disabled["status"] == "disabled_by_settings"
    assert disabled["stop_moved"] is False

    awaiting = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="BTCUSDT",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=True,
        tp1_filled=False,
        position_snapshot=_open_snapshot(position_id=101, side="long"),
        replace_stop_fn=_replace_stop,
    )
    assert awaiting["status"] == "awaiting_tp1"
    assert awaiting["stop_moved"] is False
    assert calls == []


@pytest.mark.parametrize(
    "snapshot",
    [
        None,
        _open_snapshot(position_id=101, side="long", status="closed"),
        _open_snapshot(position_id=999, side="long"),
        _open_snapshot(position_id=101, side="short"),
        _open_snapshot(position_id=101, side="long", remaining_liability="0"),
    ],
)
def test_supervisor_halts_safely_on_missing_or_mismatched_snapshot(
    snapshot: dict[str, object] | None,
) -> None:
    calls: list[dict[str, object]] = []

    def _replace_stop(*, position_id: int, new_stop_price: str) -> dict[str, object]:
        calls.append({"position_id": position_id, "new_stop_price": new_stop_price})
        return {"status": "ok"}

    result = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="BTCUSDT",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=True,
        tp1_filled=True,
        position_snapshot=snapshot,
        replace_stop_fn=_replace_stop,
    )

    assert calls == []
    assert result["status"] == "snapshot_mismatch_halted"
    assert result["stop_moved"] is False
    assert result["requires_manual_reconciliation"] is True
    assert len(result["audit_events"]) == 1
    assert result["audit_events"][0].get("event_type") == "restart_mismatch_halted"


def test_supervisor_ambiguous_timeout_halts_without_retry() -> None:
    attempts = 0

    def _replace_stop(*, position_id: int, new_stop_price: str) -> dict[str, object]:
        nonlocal attempts
        attempts += 1
        raise TimeoutError("nobitex_request_timeout")

    result = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="BTCUSDT",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=True,
        tp1_filled=True,
        position_snapshot=_open_snapshot(position_id=101, side="long"),
        replace_stop_fn=_replace_stop,
    )

    assert attempts == 1
    assert result["status"] == "ambiguous_stop_move_halted"
    assert result["stop_moved"] is False
    assert result["requires_manual_reconciliation"] is True
    assert result["blocker"] == "nobitex_request_timeout"
    assert len(result["audit_events"]) == 1
    assert result["audit_events"][0].get("event_type") == "ambiguous_entry_halted"


def test_supervisor_plan_only_when_no_callback() -> None:
    result = supervise_main_position_tp1_breakeven(
        user_id="user-42",
        symbol="BTCUSDT",
        side="long",
        position_id=101,
        entry_price="50000",
        current_stop_price="49000",
        price_step="10",
        move_stop_to_breakeven_after_tp1=True,
        tp1_filled=True,
        position_snapshot=_open_snapshot(position_id=101, side="long"),
        fee_rate_per_side="0.0013",
        replace_stop_fn=None,
    )

    assert result["status"] == "breakeven_move_planned"
    assert result["stop_moved"] is False
    assert result["new_stop_price"] == "50130"
    assert result["mode"] == "semi_auto"
    assert result["manual_approval_required"] is True
    assert result["withdrawals_enabled"] is False
