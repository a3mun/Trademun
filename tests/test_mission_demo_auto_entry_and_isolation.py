from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from services import trading_bot_paper_auto_worker as paper_auto_worker
from services import trading_bot_shared_analysis_cache as shared_analysis_cache
from services.trading_bot_main_oco_cancellation import (
    MainOcoCancellationError,
    cancel_main_oco_pair_safely,
)
from services.trading_bot_opportunity_preferences import (
    ALLOWED_TIMEFRAMES,
    DEFAULT_SYMBOLS,
)


def _snapshot(order_id: int, pair_id: int, status: str) -> dict[str, Any]:
    return {"id": order_id, "pairId": pair_id, "status": status}


def test_cancel_main_oco_pair_rejects_bool_duplicate_and_wrong_length() -> None:
    def _unexpected_read(_order_id: int) -> dict[str, Any]:
        raise AssertionError("read_order must not be called for invalid order_ids")

    def _unexpected_cancel(_order_id: int) -> dict[str, Any]:
        raise AssertionError("cancel_order must not be called for invalid order_ids")

    for bad_ids in ([True, 2], [1, 1], [1]):
        with pytest.raises(MainOcoCancellationError):
            cancel_main_oco_pair_safely(
                order_ids=bad_ids,
                read_order=_unexpected_read,
                cancel_order=_unexpected_cancel,
            )


def test_cancel_main_oco_pair_timeout_rereads_both_legs_and_fails_closed() -> None:
    read_calls: list[int] = []
    cancel_calls: list[int] = []
    phase = {"after_cancel": False}

    def _read_order(order_id: int) -> dict[str, Any]:
        read_calls.append(order_id)
        if not phase["after_cancel"]:
            if order_id == 101:
                return _snapshot(101, 102, "active")
            return _snapshot(102, 101, "inactive")
        if order_id == 101:
            return _snapshot(101, 102, "done")
        return _snapshot(102, 101, "canceled")

    def _cancel_order(order_id: int) -> dict[str, Any]:
        cancel_calls.append(order_id)
        phase["after_cancel"] = True
        raise TimeoutError("simulated transport timeout")

    result = cancel_main_oco_pair_safely(
        order_ids=[101, 102],
        read_order=_read_order,
        cancel_order=_cancel_order,
    )

    assert result["outcome"] == "executed_unverified"
    assert result["cancel_response_verified"] is False
    assert cancel_calls == [101]
    assert read_calls == [101, 102, 101, 102]


def test_cancel_main_oco_pair_unknown_status_requires_reconciliation() -> None:
    read_calls: list[int] = []
    cancel_called = False

    def _read_order(order_id: int) -> dict[str, Any]:
        read_calls.append(order_id)
        pair_id = 102 if order_id == 101 else 101
        status = "partially_pending" if order_id == 101 else "active"
        return _snapshot(order_id, pair_id, status)

    def _cancel_order(_order_id: int) -> dict[str, Any]:
        nonlocal cancel_called
        cancel_called = True
        return {"status": "ok", "updatedStatus": "canceled"}

    result = cancel_main_oco_pair_safely(
        order_ids=[101, 102],
        read_order=_read_order,
        cancel_order=_cancel_order,
    )

    assert cancel_called is False
    assert result["outcome"] == "reconciliation_required"
    assert result["cancel_requested_order_id"] is None
    assert read_calls == [101, 102]


def test_cancel_main_oco_pair_cancels_active_leg_first_and_verifies() -> None:
    read_calls: list[int] = []
    cancel_calls: list[int] = []
    phase = {"after_cancel": False}

    def _read_order(order_id: int) -> dict[str, Any]:
        read_calls.append(order_id)
        pair_id = 102 if order_id == 101 else 101
        if not phase["after_cancel"]:
            status = "inactive" if order_id == 101 else "active"
            return _snapshot(order_id, pair_id, status)
        return _snapshot(order_id, pair_id, "canceled")

    def _cancel_order(order_id: int) -> dict[str, Any]:
        cancel_calls.append(order_id)
        phase["after_cancel"] = True
        return {"status": "ok", "updatedStatus": "canceled"}

    result = cancel_main_oco_pair_safely(
        order_ids=[101, 102],
        read_order=_read_order,
        cancel_order=_cancel_order,
    )

    assert cancel_calls == [102]
    assert result["cancel_requested_order_id"] == 102
    assert result["cancel_response_verified"] is True
    assert result["outcome"] == "canceled"
    assert read_calls == [101, 102, 101, 102]


class _FakeExecResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _FakeSession:
    def __init__(self, row: Any, user: Any) -> None:
        self._row = row
        self._user = user
        self.added: list[Any] = []
        self.commits = 0
        self.rollbacks = 0

    def exec(self, _stmt: Any) -> _FakeExecResult:
        return _FakeExecResult([self._row])

    def get(self, _model: Any, obj_id: Any) -> Any:
        return self._user if obj_id == self._user.id else None

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def _base_demo_config(**overrides: Any) -> dict[str, Any]:
    timeframe = next(iter(sorted(ALLOWED_TIMEFRAMES)))
    symbol = next(iter(DEFAULT_SYMBOLS))
    config: dict[str, Any] = {
        "mode": "paper",
        "selected_account_mode": "paper",
        "execution_authorized": False,
        "paper_kill_switch_active": False,
        "risk_settings": {"risk_profile": "conservative"},
        "paper_execution_costs": {
            "cost_source": "user_estimate",
            "user_confirmed": True,
        },
        "opportunity_preferences": {
            "analysis_risk_profile": "aggressive",
            "symbols": [symbol],
            "timeframes": [timeframe],
            "direction": "both",
        },
    }
    config.update(overrides)
    return config


def test_paper_auto_entry_auto_enables_for_active_demo_and_respects_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime(2027, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    user = SimpleNamespace(id=7, is_active=True, is_admin=False)

    monkeypatch.setattr(
        paper_auto_worker,
        "get_current_bot_subscription",
        lambda _db, _user_id, _now: SimpleNamespace(status="active"),
    )
    monkeypatch.setattr(
        shared_analysis_cache,
        "get_or_compute_shared_analysis",
        lambda *_args, **_kwargs: (
            {
                "candidates": [],
                "analysis_errors": [],
                "analysis_diagnostics": {},
            },
            True,
        ),
    )
    monkeypatch.setattr(
        paper_auto_worker,
        "load_opportunity_signal_report",
        lambda *_args, **_kwargs: (
            {"meta": {"sample_size": 0, "requested_sample_size": 500}},
            "mock",
        ),
    )

    def _run(status: str, config: dict[str, Any]) -> dict[str, Any]:
        row = SimpleNamespace(
            id=11,
            user_id=user.id,
            status=status,
            provider="nobitex",
            config_json=json.dumps(config, separators=(",", ":"), sort_keys=True),
            updated_at=now,
        )
        db = _FakeSession(row=row, user=user)
        return paper_auto_worker.process_paper_auto_entries(db, now=now)

    # Active Demo with paper_auto_entry_enabled omitted -> auto-enables.
    omitted_stats = _run("active", _base_demo_config())
    assert omitted_stats["sessions_seen"] == 1
    assert omitted_stats["enabled"] == 1
    assert omitted_stats["blocked"] == 0

    # Explicit opt-out turns auto-entry off.
    explicit_false_stats = _run(
        "active", _base_demo_config(paper_auto_entry_enabled=False)
    )
    assert explicit_false_stats["enabled"] == 0
    assert explicit_false_stats["blocked"] == 0

    # Main account mode turns auto-entry off.
    main_mode_stats = _run(
        "active", _base_demo_config(selected_account_mode="main")
    )
    assert main_mode_stats["enabled"] == 0
    assert main_mode_stats["blocked"] == 0

    # Non-active session status turns auto-entry off.
    paused_stats = _run("paused", _base_demo_config())
    assert paused_stats["enabled"] == 0
    assert paused_stats["blocked"] == 0

    # Live execution flags and kill switch are strictly blocked.
    for blocked_override in (
        {"execution_authorized": True},
        {"mode": "semi_auto"},
        {"paper_kill_switch_active": True},
    ):
        stats = _run("active", _base_demo_config(**blocked_override))
        assert stats["enabled"] == 0
        assert stats["blocked"] == 1
