from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from services.trading_bot_main_orchestrator import (
    MainManualGatePolicy,
    run_manual_entry_cycle,
)
from services.trading_bot_main_preflight import (
    MainAccountPreflightError,
    build_main_account_preflight,
)
from services.trading_bot_main_snapshot_adapter import (
    SnapshotAdapterError,
    adapt_nobitex_account_snapshot,
    adapt_nobitex_orderbook_snapshot,
    build_dry_run_risk_estimate,
)


def _now_utc() -> datetime:
    return datetime(2026, 4, 15, 12, 0, 0, tzinfo=timezone.utc)


def _fresh_last_update_ms(now: datetime, *, seconds_ago: int = 2) -> int:
    return int((now - timedelta(seconds=seconds_ago)).timestamp() * 1000)


def _default_market() -> dict:
    return {
        "symbol": "BTCUSDT",
        "market_active": True,
        "pool_status": "active",
        "buy_enabled": True,
        "sell_enabled": True,
        "max_leverage": "5",
    }


def _default_settings() -> dict:
    return {
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "300",
        "risk_per_trade_pct": "2",
        "max_daily_loss_pct": "5",
        "max_concurrent_positions": 2,
        "max_leverage": 3,
        "symbols": ["BTCUSDT"],
        "direction": "both",
        "fee_rate": "0.0013",
    }


def _default_oco_plan_kwargs() -> dict:
    return {
        "side": "long",
        "position_liability": "2",
        "current_price": "100",
        "stop_price": "98",
        "take_profit_prices": ["104", "108", "112"],
        "amount_step": "0.0001",
        "price_step": "0.01",
        "min_notional": "5",
        "stop_limit_slippage_rate": "0.001",
    }


def _build_valid_preflight_kwargs(now: datetime) -> dict:
    raw_book = {
        "lastUpdate": _fresh_last_update_ms(now, seconds_ago=2),
        "bids": [["100", "5"]],
        "asks": [["100.1", "5"]],
    }
    order_book = adapt_nobitex_orderbook_snapshot(raw_book)
    account = adapt_nobitex_account_snapshot(
        wallets=[{"currency": "USDT", "activeBalance": "500"}],
        positions=[],
        open_orders=[],
        settings=_default_settings(),
        market_status=_default_market(),
        daily_loss_limit_reached=False,
        delegation_limits={"buy": [{"leverage": "2", "limit": "1000"}]},
    )
    risk_estimate = build_dry_run_risk_estimate(
        entry_price="100",
        stop_loss="98",
        side="long",
        notional_usdt="200",
        leverage="2",
    )
    return {
        "market": account["market_status"],
        "direction": "long",
        "leverage": "2",
        "settings": account["settings"],
        "margin_wallet_payload": account["margin_wallet_payload"],
        "positions_payload": account["positions_payload"],
        "past_positions_payload": account["past_positions_payload"],
        "delegation_payload": account["delegation_payload"],
        "open_margin_orders": account["open_margin_orders"],
        "now": now,
        "order_book_snapshot": order_book,
        "risk_estimate": risk_estimate,
    }


def test_end_to_end_adapter_to_preflight_and_dry_run_cycle() -> None:
    now = _now_utc()
    preflight_kwargs = _build_valid_preflight_kwargs(now)

    preflight = build_main_account_preflight(**preflight_kwargs)
    assert preflight["ready_for_manual_review"] is True
    assert preflight["execution_authorized"] is False
    assert preflight["live_orders_enabled"] is False
    assert preflight["order_book_checked"] is True
    assert preflight["final_risk_checked"] is True

    result = run_manual_entry_cycle(
        policy=MainManualGatePolicy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=True,
        order_margin_usdt="100",
        preflight_kwargs=preflight_kwargs,
        oco_plan_kwargs=_default_oco_plan_kwargs(),
    )
    assert result["status"] == "dry_run_ready"
    assert result["order_submitted"] is False
    assert result["place_protective_oco"] is False
    assert result["preflight"]["execution_authorized"] is False
    assert result["preflight"]["live_orders_enabled"] is False
    assert result["preflight"]["ready_for_manual_review"] is True


def test_build_dry_run_risk_estimate_fee_aware_math_long_and_short() -> None:
    long_est = build_dry_run_risk_estimate(
        entry_price="100",
        stop_loss="98",
        side="long",
        notional_usdt="200",
        leverage="2",
    )
    assert long_est["fee_rate_per_side"] == "0.0013"
    assert long_est["round_trip_fee_rate"] == "0.0026"
    assert long_est["required_margin_usdt"] == "100"
    assert long_est["estimated_round_trip_fee_usdt"] == "0.52"
    assert long_est["estimated_sl_loss_usdt"] == "4.52"

    short_est = build_dry_run_risk_estimate(
        entry_price="100",
        stop_loss="102",
        side="short",
        notional_usdt="200",
        leverage="2",
        fee_rate_per_side_pct="0.13",
    )
    assert short_est["fee_rate_per_side"] == "0.0013"
    assert short_est["round_trip_fee_rate"] == "0.0026"
    assert short_est["required_margin_usdt"] == "100"
    assert short_est["estimated_round_trip_fee_usdt"] == "0.52"
    assert short_est["estimated_sl_loss_usdt"] == "4.52"


def test_empty_order_book_fails_closed() -> None:
    now = _now_utc()
    order_book = adapt_nobitex_orderbook_snapshot(
        {"bids": [], "asks": [], "lastUpdate": _fresh_last_update_ms(now)}
    )
    assert order_book["best_bid"] is None
    assert order_book["best_ask"] is None
    assert order_book["top_liquidity_usdt"] is None

    preflight_kwargs = _build_valid_preflight_kwargs(now)
    preflight_kwargs["order_book_snapshot"] = order_book
    preflight = build_main_account_preflight(**preflight_kwargs)
    assert preflight["order_book_checked"] is False
    assert preflight["ready_for_manual_review"] is False


@pytest.mark.parametrize("bad_ts", ["not-a-timestamp", -1, None])
def test_malformed_last_update_returns_none_observed_at(bad_ts: object) -> None:
    order_book = adapt_nobitex_orderbook_snapshot(
        {"bids": [["100", "5"]], "asks": [["101", "5"]], "lastUpdate": bad_ts}
    )
    assert order_book["observed_at"] is None


@pytest.mark.parametrize(
    ("bid", "ask"),
    [("101", "100"), ("100", "100")],
)
def test_crossed_bid_ask_fails_closed(bid: str, ask: str) -> None:
    now = _now_utc()
    order_book = adapt_nobitex_orderbook_snapshot(
        {
            "bids": [[bid, "5"]],
            "asks": [[ask, "5"]],
            "lastUpdate": _fresh_last_update_ms(now),
        }
    )
    assert order_book["top_liquidity_usdt"] is None

    preflight_kwargs = _build_valid_preflight_kwargs(now)
    preflight_kwargs["order_book_snapshot"] = order_book
    preflight = build_main_account_preflight(**preflight_kwargs)
    assert preflight["order_book_checked"] is False
    assert preflight["ready_for_manual_review"] is False


@pytest.mark.parametrize("open_orders", [1, [{}]])
def test_open_orders_present_blocks_preflight(open_orders: object) -> None:
    now = _now_utc()
    account = adapt_nobitex_account_snapshot(
        wallets=[{"currency": "usdt", "activeBalance": "500"}],
        positions=[],
        open_orders=open_orders,  # type: ignore[arg-type]
        settings=_default_settings(),
        market_status=_default_market(),
        delegation_limits={"buy": [{"leverage": "2", "limit": "1000"}]},
    )
    assert account["open_margin_orders"] == 1

    preflight_kwargs = _build_valid_preflight_kwargs(now)
    preflight_kwargs["open_margin_orders"] = account["open_margin_orders"]
    preflight = build_main_account_preflight(**preflight_kwargs)
    assert preflight["checks"]["no_open_margin_orders"] is False
    assert preflight["ready_for_manual_review"] is False


@pytest.mark.parametrize(
    "wallets",
    [
        [],
        None,
        [{"currency": "usdt", "activeBalance": "NaN"}],
    ],
)
def test_missing_or_invalid_wallet_fails_closed(wallets: object) -> None:
    now = _now_utc()
    account = adapt_nobitex_account_snapshot(
        wallets=wallets,  # type: ignore[arg-type]
        positions=[],
        open_orders=[],
        settings=_default_settings(),
        market_status=_default_market(),
        delegation_limits={"buy": [{"leverage": "2", "limit": "1000"}]},
    )
    assert account["margin_wallet_payload"]["status"] == "missing"

    preflight_kwargs = _build_valid_preflight_kwargs(now)
    preflight_kwargs["margin_wallet_payload"] = account["margin_wallet_payload"]
    with pytest.raises(MainAccountPreflightError, match="main_margin_wallet_status_unknown"):
        build_main_account_preflight(**preflight_kwargs)


@pytest.mark.parametrize("bad_value", ["NaN", "Infinity", "abc"])
@pytest.mark.parametrize(
    "field",
    ["entry_price", "stop_loss", "notional_usdt", "leverage", "fee_rate_per_side_pct"],
)
def test_build_dry_run_risk_estimate_rejects_non_finite_and_invalid_decimals(
    field: str, bad_value: str
) -> None:
    kwargs = {
        "entry_price": "100",
        "stop_loss": "98",
        "side": "long",
        "notional_usdt": "200",
        "leverage": "2",
        "fee_rate_per_side_pct": "0.13",
    }
    kwargs[field] = bad_value
    with pytest.raises(SnapshotAdapterError):
        build_dry_run_risk_estimate(**kwargs)


@pytest.mark.parametrize(
    ("side", "stop_loss"),
    [("long", "100"), ("long", "105"), ("short", "100"), ("short", "95")],
)
def test_build_dry_run_risk_estimate_rejects_invalid_stop_loss_direction(
    side: str, stop_loss: str
) -> None:
    with pytest.raises(SnapshotAdapterError, match="invalid_stop_loss_direction"):
        build_dry_run_risk_estimate(
            entry_price="100",
            stop_loss=stop_loss,
            side=side,
            notional_usdt="200",
            leverage="2",
        )
