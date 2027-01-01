from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from services.nobitex_api_key_client import NobitexApiKeyError
from services.trading_bot_main_orchestrator import (
    MainManualGatePolicy,
    evaluate_manual_gate,
    recover_position_after_restart,
    run_manual_entry_cycle,
)


def _base_preflight_kwargs(now: datetime) -> dict:
    return {
        "market": {
            "symbol": "BTCUSDT",
            "market_active": True,
            "pool_status": "active",
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "5",
        },
        "direction": "long",
        "leverage": "2",
        "settings": {
            "symbols": ["BTCUSDT"],
            "direction": "both",
            "max_leverage": "3",
            "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "300",
            "max_concurrent_positions": 2,
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "fee_rate": "0.0013",
        },
        "margin_wallet_payload": {
            "status": "ok",
            "wallets": [{"currency": "usdt", "activeBalance": "500"}],
        },
        "positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "past_positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "delegation_payload": {
            "status": "ok",
            "limits": {"buy": [{"leverage": "2", "limit": "1000"}]},
        },
        "open_margin_orders": 0,
        "now": now,
    }


def _valid_order_book(now: datetime, **overrides) -> dict:
    data = {
        "observed_at": (now - timedelta(seconds=2)).isoformat(),
        "best_bid": "100",
        "best_ask": "100.1",
        "top_liquidity_usdt": "500",
    }
    data.update(overrides)
    return data


def _valid_risk_estimate(**overrides) -> dict:
    data = {
        "entry_price": "100",
        "stop_loss_price": "98",
        "notional_usdt": "200",
        "required_margin_usdt": "100",
        "fee_rate_per_side": "0.0013",
    }
    data.update(overrides)
    return data


def _valid_preflight_kwargs(now: datetime, **order_book_overrides) -> dict:
    kwargs = _base_preflight_kwargs(now)
    kwargs["order_book_snapshot"] = _valid_order_book(now, **order_book_overrides)
    kwargs["risk_estimate"] = _valid_risk_estimate()
    return kwargs


def _valid_oco_plan_kwargs(**overrides) -> dict:
    data = {
        "side": "long",
        "position_liability": "1.00000000",
        "current_price": "100",
        "stop_price": "95",
        "take_profit_prices": ["105", "110", "115"],
        "amount_step": "0.00000001",
        "price_step": "0.01",
        "min_notional": "0.5",
        "stop_limit_slippage_rate": "0.001",
    }
    data.update(overrides)
    return data


def _entry_order(now: datetime, **overrides) -> dict:
    return {
        "id": 7001,
        "tradeType": "Margin",
        "type": "buy",
        "side": "open",
        "status": "Done",
        "srcCurrency": "Bitcoin",
        "dstCurrency": "Tether",
        "amount": "0.01000000",
        "matchedAmount": "0.01000000",
        "leverage": "2.5",
        "created_at": (now + timedelta(milliseconds=100)).isoformat(),
        **overrides,
    }


def _entry_position(now: datetime, **overrides) -> dict:
    return {
        "id": 9901,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "status": "Open",
        "leverage": "2.5",
        "createdAt": (now + timedelta(milliseconds=200)).isoformat(),
        "openedAt": (now + timedelta(seconds=2)).isoformat(),
        "delegatedAmount": "0.01",
        "liability": "1.00000000",
        "liabilityInOrder": "0",
        "assetInOrder": "0",
        "totalAsset": "150",
        **overrides,
    }


def _oco_pair_response(leg: dict[str, str], index: int) -> dict:
    take_profit_id = 8100 + index * 2
    stop_loss_id = take_profit_id + 1
    return {
        "status": "ok",
        "orders": [
            {
                "id": take_profit_id,
                "pairId": stop_loss_id,
                "type": "sell",
                "execution": "Limit",
                "status": "Active",
                "amount": leg["amount"],
                "price": leg["price"],
            },
            {
                "id": stop_loss_id,
                "pairId": take_profit_id,
                "type": "sell",
                "execution": "StopLimit",
                "status": "Active",
                "amount": leg["amount"],
                "price": leg["stopLimitPrice"],
                "param1": leg["stopPrice"],
            },
        ],
    }


def _persisted_oco_pairs() -> list[dict]:
    return [
        {"target": "TP1", "amount": "0.5", "take_profit_price": "102", "stop_limit_price": "97"},
        {"target": "TP2", "amount": "0.3", "take_profit_price": "104", "stop_limit_price": "97"},
        {"target": "TP3", "amount": "0.2", "take_profit_price": "106", "stop_limit_price": "97"},
    ]


def _position_snapshot(**overrides) -> dict:
    return {
        "id": 9901,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "status": "Open",
        "liability": "1",
        "liabilityInOrder": "1",
        "assetInOrder": "0",
        "totalAsset": "150",
        **overrides,
    }


def _allowed_test_policy(**overrides) -> MainManualGatePolicy:
    data = {
        "execution_authorized": True,
        "live_orders_enabled": True,
        "manual_approval_required": True,
        "withdrawals_enabled": False,
        "mode": "semi_auto",
        "allowed_user_ids": frozenset({"owner-1"}),
        "allowed_symbols": frozenset({"BTCUSDT"}),
        "max_margin_per_order": Decimal("250"),
    }
    data.update(overrides)
    return MainManualGatePolicy(**data)


# --- 1. Default fail-closed policy ---


def test_default_policy_is_strictly_fail_closed() -> None:
    policy = MainManualGatePolicy()
    assert policy.execution_authorized is False
    assert policy.live_orders_enabled is False
    assert policy.withdrawals_enabled is False
    assert policy.mode == "semi_auto"
    assert policy.manual_approval_required is True

    decision = evaluate_manual_gate(
        policy,
        user_id="owner-1",
        symbol="BTCUSDT",
        order_margin_usdt="100",
        manual_approval_confirmed=True,
    )
    assert decision == {"allowed": False, "blocker": "execution_not_authorized"}


# --- 2. evaluate_manual_gate checks ---


@pytest.mark.parametrize(
    ("policy_overrides", "user_id", "symbol", "margin", "confirmed", "expected_blocker"),
    [
        ({"withdrawals_enabled": True}, "owner-1", "BTCUSDT", "100", True, "withdrawals_must_remain_disabled"),
        ({"mode": "full_auto"}, "owner-1", "BTCUSDT", "100", True, "mode_must_be_semi_auto"),
        ({"manual_approval_required": False}, "owner-1", "BTCUSDT", "100", True, "manual_order_approval_must_remain_enabled"),
        ({}, "owner-1", "BTCUSDT", "100", False, "manual_approval_not_confirmed"),
        ({"execution_authorized": False}, "owner-1", "BTCUSDT", "100", True, "execution_not_authorized"),
        ({"live_orders_enabled": False}, "owner-1", "BTCUSDT", "100", True, "live_orders_disabled"),
        ({}, "other-user", "BTCUSDT", "100", True, "user_not_in_allowlist"),
        ({}, "owner-1", "ETHUSDT", "100", True, "symbol_not_in_allowlist"),
        ({}, "owner-1", "BTCUSDT", "300", True, "order_margin_exceeds_policy_cap"),
    ],
)
def test_evaluate_manual_gate_blocks_unsafe_or_unapproved_requests(
    policy_overrides: dict,
    user_id: str,
    symbol: str,
    margin: str,
    confirmed: bool,
    expected_blocker: str,
) -> None:
    policy = _allowed_test_policy(**policy_overrides)
    decision = evaluate_manual_gate(
        policy,
        user_id=user_id,
        symbol=symbol,
        order_margin_usdt=margin,
        manual_approval_confirmed=confirmed,
    )
    assert decision == {"allowed": False, "blocker": expected_blocker}


def test_evaluate_manual_gate_allows_only_when_all_checks_pass() -> None:
    policy = _allowed_test_policy()
    decision = evaluate_manual_gate(
        policy,
        user_id="owner-1",
        symbol="btcusdt",
        order_margin_usdt="100",
        manual_approval_confirmed=True,
    )
    assert decision == {"allowed": True, "blocker": None}


# --- 3. Dry-run and locked-gate execution ---


@pytest.mark.parametrize("dry_run", [True, False])
def test_run_manual_entry_cycle_dry_run_or_default_locked_gate_never_submits(dry_run: bool) -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    entry_calls: list[int] = []

    def submit_entry() -> dict:
        entry_calls.append(1)
        return {"order_id": 7001}

    result = run_manual_entry_cycle(
        policy=MainManualGatePolicy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=dry_run,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=submit_entry,
    )
    assert result["status"] == "dry_run_ready"
    assert result["order_submitted"] is False
    assert result["place_protective_oco"] is False
    assert len(result["oco_plan"]) == 3
    assert result["submitted_oco_legs"] == []
    assert entry_calls == []


# --- 4. Full mocked lifecycle and restart recovery ---


def test_full_mocked_manual_entry_lifecycle_and_restart_recovery() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    entry_calls = 0
    oco_target_order: list[str] = []
    oco_amounts: list[str] = []

    def submit_entry() -> dict:
        nonlocal entry_calls
        entry_calls += 1
        return {"order_id": 7001}

    def fetch_order(order_id: int) -> dict:
        assert order_id == 7001
        return _entry_order(now)

    reserved_liability = Decimal("0")

    def fetch_positions() -> list[dict]:
        return [_entry_position(
            now,
            liability="0.8",
            liabilityInOrder=format(reserved_liability, "f"),
        )]

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        nonlocal reserved_liability
        index = len(oco_target_order)
        oco_target_order.append(str(leg["target_index"]))
        oco_amounts.append(str(leg["amount"]))
        reserved_liability += Decimal(str(leg["amount"]))
        return _oco_pair_response(leg, index)

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=submit_entry,
        fetch_order_fn=fetch_order,
        fetch_positions_fn=fetch_positions,
        submit_oco_leg_fn=submit_oco_leg,
        fetch_current_price_fn=lambda: "100",
        submitted_at=now,
    )
    assert entry_calls == 1
    assert oco_target_order == ["1", "2", "3"]
    assert [Decimal(value) for value in oco_amounts] == [
        Decimal("0.4"), Decimal("0.24"), Decimal("0.16")
    ]
    assert result["status"] == "position_protected"
    assert result["order_submitted"] is True
    assert result["place_protective_oco"] is True
    assert result["exchange_order_id"] == 7001
    assert result["reconciliation"]["state"] == "position_open_unprotected"
    assert len(result["submitted_oco_legs"]) == 3

    recovered = recover_position_after_restart(
        position=_position_snapshot(),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_persisted_oco_pairs(),
    )
    assert recovered["status"] == "recovered_ok"
    assert recovered["blocker"] is None
    assert recovered["snapshot"]["position_id"] == "9901"


# --- 5. Halt paths ---


def test_preflight_blocked_on_stale_order_book() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(
            now, observed_at=(now - timedelta(seconds=60)).isoformat()
        ),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
    )
    assert result["status"] == "preflight_blocked"
    assert result["order_submitted"] is False
    assert result["place_protective_oco"] is False


def test_ambiguous_entry_timeout_halts_without_retry() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    entry_calls = 0

    def submit_entry() -> dict:
        nonlocal entry_calls
        entry_calls += 1
        raise NobitexApiKeyError("nobitex_request_timeout")

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=submit_entry,
        fetch_order_fn=lambda _: _entry_order(now),
        fetch_positions_fn=lambda: [_entry_position(now)],
    )
    assert entry_calls == 1
    assert result["status"] == "ambiguous_entry_halted"
    assert result["blocker"] == "nobitex_request_timeout"
    assert result["requires_manual_reconciliation"] is True
    assert result["order_submitted"] is True
    assert result["place_protective_oco"] is False


def test_entry_canceled_unfilled_is_terminal_without_oco() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    oco_calls = 0

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        nonlocal oco_calls
        oco_calls += 1
        return {"ok": True}

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now, status="canceled", matchedAmount="0"),
        fetch_positions_fn=lambda: [],
        submit_oco_leg_fn=submit_oco_leg,
        submitted_at=now,
    )
    assert result["status"] == "entry_canceled_unfilled"
    assert result["terminal"] is True
    assert result["place_protective_oco"] is False
    assert oco_calls == 0


def test_entry_order_remainder_open_does_not_place_oco() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    oco_calls = 0

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        nonlocal oco_calls
        oco_calls += 1
        return {"ok": True}

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now, status="active", matchedAmount="0.004"),
        fetch_positions_fn=lambda: [_entry_position(now, delegatedAmount="0.004")],
        submit_oco_leg_fn=submit_oco_leg,
        submitted_at=now,
    )
    assert result["status"] == "entry_order_remainder_open"
    assert result["place_protective_oco"] is False
    assert oco_calls == 0


def test_order_status_unresolved_does_not_place_oco() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    oco_calls = 0

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        nonlocal oco_calls
        oco_calls += 1
        return {"ok": True}

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now, status="mystery_status", matchedAmount="0"),
        fetch_positions_fn=lambda: [],
        submit_oco_leg_fn=submit_oco_leg,
        submitted_at=now,
    )
    assert result["status"] == "order_status_unresolved"
    assert result["place_protective_oco"] is False
    assert oco_calls == 0


def test_liability_in_order_nonzero_blocks_oco_plan_before_entry() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(liability_in_order="0.1"),
    )
    assert result["status"] == "oco_plan_blocked"
    assert result["blocker"] == "main_position_has_existing_close_orders"
    assert result["order_submitted"] is False


def test_oco_leg_two_error_halts_mid_sequence_without_calling_leg_three() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    called_targets: list[str] = []
    reserved_liability = Decimal("0")

    def fetch_positions() -> list[dict]:
        return [_entry_position(now, liabilityInOrder=format(reserved_liability, "f"))]

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        nonlocal reserved_liability
        idx = str(leg["target_index"])
        called_targets.append(idx)
        if idx == "2":
            raise NobitexApiKeyError("nobitex_server_error")
        reserved_liability += Decimal(str(leg["amount"]))
        return _oco_pair_response(leg, 0)

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now),
        fetch_positions_fn=fetch_positions,
        submit_oco_leg_fn=submit_oco_leg,
        fetch_current_price_fn=lambda: "100",
        submitted_at=now,
    )
    assert called_targets == ["1", "2"]
    assert result["status"] == "oco_leg_submit_halted"
    assert result["blocker"] == "nobitex_server_error"
    assert result["failed_target_index"] == "2"
    assert result["requires_manual_reconciliation"] is True
    assert len(result["submitted_oco_legs"]) == 1


def test_oco_sequence_halts_when_exchange_does_not_reflect_prior_reservation() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    submitted_targets: list[str] = []

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        submitted_targets.append(str(leg["target_index"]))
        return _oco_pair_response(leg, 0)

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now),
        fetch_positions_fn=lambda: [_entry_position(now, liabilityInOrder="0")],
        submit_oco_leg_fn=submit_oco_leg,
        fetch_current_price_fn=lambda: "100",
        submitted_at=now,
    )

    assert submitted_targets == ["1"]
    assert result["status"] == "oco_leg_submit_halted"
    assert result["blocker"] == "oco_position_reservation_not_refreshed"
    assert result["requires_manual_reconciliation"] is True
    assert len(result["submitted_oco_legs"]) == 1


def test_oco_sequence_halts_when_fresh_market_price_invalidates_protection_prices() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    submitted_targets: list[str] = []

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        submitted_targets.append(str(leg["target_index"]))
        return {"status": "ok", "target_index": leg["target_index"]}

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now),
        fetch_positions_fn=lambda: [_entry_position(now)],
        submit_oco_leg_fn=submit_oco_leg,
        fetch_current_price_fn=lambda: "106",
        submitted_at=now,
    )

    assert submitted_targets == []
    assert result["status"] == "oco_leg_submit_halted"
    assert result["blocker"] == "main_long_take_profit_order_invalid"
    assert result["requires_manual_reconciliation"] is True


def test_oco_sequence_halts_when_exchange_returns_incomplete_pair() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    submitted_targets: list[str] = []

    def submit_oco_leg(leg: dict[str, str]) -> dict:
        submitted_targets.append(str(leg["target_index"]))
        return {"status": "ok"}

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda _: _entry_order(now),
        fetch_positions_fn=lambda: [_entry_position(now)],
        submit_oco_leg_fn=submit_oco_leg,
        fetch_current_price_fn=lambda: "100",
        submitted_at=now,
    )

    assert submitted_targets == ["1"]
    assert result["status"] == "oco_leg_submit_halted"
    assert result["blocker"] == "oco_exchange_pair_incomplete"
    assert result["requires_manual_reconciliation"] is True
    assert result["submitted_oco_legs"] == []


def test_restart_recovery_halts_on_wrong_side_or_missing_tp3() -> None:
    wrong_side = recover_position_after_restart(
        position=_position_snapshot(side="sell"),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_persisted_oco_pairs(),
    )
    assert wrong_side["status"] == "mismatch_halted"
    assert wrong_side["snapshot"] is None
    assert bool(wrong_side["blocker"]) is True

    missing_tp3 = recover_position_after_restart(
        position=_position_snapshot(),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_persisted_oco_pairs()[:2],
    )
    assert missing_tp3["status"] == "mismatch_halted"
    assert missing_tp3["snapshot"] is None
    assert bool(missing_tp3["blocker"]) is True
