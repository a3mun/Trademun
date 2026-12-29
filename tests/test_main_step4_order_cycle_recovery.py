from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from services.nobitex_api_key_client import (
    NobitexApiKeyClient,
    NobitexApiKeyError,
)
from services.trading_bot_main_execution import (
    MainExecutionPlanError,
    build_main_tp_oco_plan,
)
from services.trading_bot_main_oco import (
    MainOcoPlanningError,
    plan_three_target_position_oco,
    verify_main_oco_position_snapshot,
)
from services.trading_bot_main_preflight import build_main_account_preflight
from services.trading_bot_main_reconciliation import reconcile_margin_entry_position


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self) -> dict:
        return self._payload


class _FakeSession:
    def __init__(self, response: _FakeResponse | None = None, error: BaseException | None = None) -> None:
        self.response = response or _FakeResponse({"status": "ok"})
        self.error = error
        self.calls: list[tuple[tuple, dict]] = []

    def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        return self.response


def _make_client(session: _FakeSession, permissions: tuple[str, ...] = ("READ",)) -> NobitexApiKeyClient:
    raw = bytes(range(32))
    private_key = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return NobitexApiKeyClient(
        "public-test-key",
        private_key,
        session=session,
        clock=lambda: 1_800_000_000,
        granted_permissions=permissions,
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
        **overrides,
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


# --- 1. Ambiguous HTTP / timeout / zero-retry safety ---


@pytest.mark.parametrize("status_code", [408, 429, 302])
def test_ambiguous_http_and_redirect_fail_closed_without_retry(status_code: int) -> None:
    session = _FakeSession(response=_FakeResponse({"status": "failed"}, status_code=status_code))
    client = _make_client(session)
    with pytest.raises(NobitexApiKeyError, match="nobitex_ambiguous_http_response"):
        client.get_profile()
    assert len(session.calls) == 1
    assert session.calls[0][1]["allow_redirects"] is False


def test_request_timeout_fails_closed_without_retry() -> None:
    session = _FakeSession(error=requests.Timeout("timed out"))
    client = _make_client(session)
    with pytest.raises(NobitexApiKeyError, match="nobitex_request_timeout"):
        client.get_profile()
    assert len(session.calls) == 1


def test_live_write_methods_blocked_before_network_even_with_trade_permission() -> None:
    session = _FakeSession()
    client = _make_client(session, permissions=("READ", "TRADE"))

    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.add_margin_order(
            src_currency="btc",
            dst_currency="usdt",
            side="buy",
            amount="0.01",
            price="50000",
            leverage="2",
        )
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.cancel_order(123)
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.close_position(
            123,
            amount="0.01",
            price="52000",
            mode="oco",
            stop_price="48000",
            stop_limit_price="47950",
        )
    assert len(session.calls) == 0


# --- 2. Preflight -> Manual Dry-Run Readiness ---


def test_preflight_ready_with_fresh_order_book_and_fee_aware_risk_keeps_locks_false() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(now),
        risk_estimate=_valid_risk_estimate(fee_rate_per_side="0.0013"),
    )
    assert result["account_preflight_passed"] is True
    assert result["ready_for_manual_review"] is True
    assert result["order_book_checked"] is True
    assert result["final_risk_checked"] is True
    assert result["execution_authorized"] is False
    assert result["live_orders_enabled"] is False
    assert result["live_order_submitted"] is False
    assert result["funds_reserved"] is False


def test_preflight_blocks_stale_order_book_snapshot() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(
            now, observed_at=(now - timedelta(seconds=60)).isoformat()
        ),
        risk_estimate=_valid_risk_estimate(),
    )
    assert result["ready_for_manual_review"] is False
    assert bool(result["order_book_blocker"]) is True


# --- 3. Entry reconciliation state transitions ---


@pytest.mark.parametrize("status", ["new", "active"])
def test_reconcile_unfilled_new_and_active_stay_awaiting_fill(status: str) -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = reconcile_margin_entry_position(
        exchange_order_id=7001,
        order=_entry_order(now, status=status, matchedAmount="0"),
        positions=[],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=now,
    )
    assert result["state"] == "awaiting_fill"


def test_reconcile_canceled_unfilled_is_terminal_without_oco() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = reconcile_margin_entry_position(
        exchange_order_id=7001,
        order=_entry_order(now, status="canceled", matchedAmount="0"),
        positions=[],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=now,
    )
    assert result["state"] == "entry_canceled_unfilled"
    assert result["terminal"] is True
    assert result["place_protective_oco"] is False


def test_reconcile_partial_fill_still_open_reports_remainder_open() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = reconcile_margin_entry_position(
        exchange_order_id=7001,
        order=_entry_order(now, status="active", matchedAmount="0.004"),
        positions=[_entry_position(now, delegatedAmount="0.004")],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=now,
    )
    assert result["state"] == "entry_order_remainder_open"


def test_reconcile_unknown_status_reports_unresolved() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = reconcile_margin_entry_position(
        exchange_order_id=7001,
        order=_entry_order(now, status="mystery_status", matchedAmount="0"),
        positions=[],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=now,
    )
    assert result["state"] == "order_status_unresolved"


def test_reconcile_complete_fill_matches_position_unprotected() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = reconcile_margin_entry_position(
        exchange_order_id=7001,
        order=_entry_order(now, status="Done", matchedAmount="0.01000000"),
        positions=[_entry_position(now)],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=now,
    )
    assert result["state"] == "position_open_unprotected"
    assert result["position_id"] == 9901


# --- 4. 3-leg OCO planning & liabilityInOrder guard ---


def test_build_main_tp_oco_plan_fractions_rounding_remainder_and_guard() -> None:
    plan = build_main_tp_oco_plan(
        side="long",
        position_liability="1.00000000",
        current_price="100",
        stop_price="95",
        take_profit_prices=["105", "110", "115"],
        amount_step="0.00000001",
        price_step="0.01",
        min_notional="0.5",
        stop_limit_slippage_rate="0.001",
    )
    assert [row["fraction"] for row in plan] == ["0.5", "0.3", "0.2"]
    assert [Decimal(row["amount"]) for row in plan] == [
        Decimal("0.50000000"),
        Decimal("0.30000000"),
        Decimal("0.20000000"),
    ]

    small_tp3 = build_main_tp_oco_plan(
        side="long",
        position_liability="0.02",
        current_price="100",
        stop_price="95",
        take_profit_prices=["105", "110", "115"],
        amount_step="0.00000001",
        price_step="0.01",
        min_notional="0.5",
    )
    assert small_tp3[2]["is_final_remainder"] == "true"

    with pytest.raises(MainExecutionPlanError, match="main_position_has_existing_close_orders"):
        build_main_tp_oco_plan(
            side="long",
            position_liability="1",
            liability_in_order="0.1",
            current_price="100",
            stop_price="95",
            take_profit_prices=["105", "110", "115"],
            amount_step="0.00000001",
            price_step="0.01",
            min_notional="0.5",
        )


def test_plan_three_target_position_oco_locks_and_existing_close_guard() -> None:
    position = {
        "id": 1201,
        "side": "buy",
        "status": "Open",
        "liability": "1.0000000001",
        "liabilityInOrder": "0",
        "assetInOrder": "0",
        "totalAsset": "150",
    }
    result = plan_three_target_position_oco(
        position=position,
        current_price="100",
        take_profit_prices=["102", "104", "106"],
        stop_price="98",
        stop_limit_price="97",
        price_tick_size="1",
        minimum_order_value_usdt="10",
        take_profit_allocations=["0.50", "0.30", "0.20"],
    )
    assert result["execution_authorized"] is False
    assert result["orders_submitted"] is False

    with pytest.raises(MainOcoPlanningError, match="position_has_existing_close_orders"):
        plan_three_target_position_oco(
            position={**position, "liabilityInOrder": "0.1"},
            current_price="100",
            take_profit_prices=["102", "104", "106"],
            stop_price="98",
            stop_limit_price="97",
            price_tick_size="1",
            minimum_order_value_usdt="10",
            take_profit_allocations=["0.50", "0.30", "0.20"],
        )


# --- 5. Crash / restart snapshot reconciliation ---


def test_verify_main_oco_position_snapshot_matches_exchange_state() -> None:
    result = verify_main_oco_position_snapshot(
        position=_position_snapshot(),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_persisted_oco_pairs(),
    )
    assert result == {
        "position_id": "9901",
        "liability": "1",
        "liability_in_order": "1",
        "remaining_liability": "0",
        "asset_in_order": "0",
        "position_status": "open",
    }


def test_verify_main_oco_position_snapshot_rejects_side_missing_leg_liability_and_id() -> None:
    with pytest.raises(MainOcoPlanningError):
        verify_main_oco_position_snapshot(
            position=_position_snapshot(side="sell"),
            expected_position_id=9901,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=_persisted_oco_pairs(),
        )

    with pytest.raises(MainOcoPlanningError):
        verify_main_oco_position_snapshot(
            position=_position_snapshot(),
            expected_position_id=9901,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=_persisted_oco_pairs()[:2],
        )

    with pytest.raises(MainOcoPlanningError):
        verify_main_oco_position_snapshot(
            position=_position_snapshot(liability="0.9"),
            expected_position_id=9901,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=_persisted_oco_pairs(),
        )

    with pytest.raises(MainOcoPlanningError):
        verify_main_oco_position_snapshot(
            position=_position_snapshot(id=9902),
            expected_position_id=9901,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=_persisted_oco_pairs(),
        )
