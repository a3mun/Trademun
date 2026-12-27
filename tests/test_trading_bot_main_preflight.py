from datetime import datetime, timezone

import pytest

from services.trading_bot_main_preflight import (
    MainAccountPreflightError,
    build_main_account_preflight,
)


def inputs(**overrides):
    values = {
        "now": datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc),
        "market": {
            "symbol": "BTCUSDT",
            "market_active": True,
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "3",
        },
        "direction": "long",
        "leverage": 2,
        "settings": {
            "symbols": ["BTCUSDT"],
            "direction": "both",
            "max_leverage": 3,
            "allocation_usdt": "100",
            "max_margin_per_trade_usdt": "40",
            "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2,
        },
        "margin_wallet_payload": {
            "status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "80"}],
        },
        "positions_payload": {
            "status": "ok", "positions": [{"collateral": "25", "status": "Open"}],
        },
        "past_positions_payload": {"status": "ok", "positions": [], "hasNext": False},
        "delegation_payload": {
            "status": "ok", "limits": {"buy": [{"leverage": "2", "limit": "150"}], "sell": []},
        },
        "open_margin_orders": 0,
    }
    values.update(overrides)
    return values


def test_main_preflight_uses_fresh_free_margin_and_separate_allocation():
    result = build_main_account_preflight(**inputs())

    assert result["account_preflight_passed"] is True
    assert result["ready_for_manual_review"] is False
    assert result["order_book_checked"] is False
    assert result["free_margin_usdt"] == "80"
    assert result["committed_position_collateral_usdt"] == "25"
    assert result["remaining_configured_allocation_usdt"] == "75"
    assert result["max_margin_for_next_trade_usdt"] == "40"
    assert result["delegation_limit"] == "150"
    assert result["delegation_limit_unit"] == "USDT"
    assert result["execution_authorized"] is False
    assert result["live_order_submitted"] is False
    assert result["funds_reserved"] is False


def test_main_preflight_blocks_open_orders_without_claiming_ready():
    values = inputs(open_margin_orders=1)

    result = build_main_account_preflight(**values)

    assert result["ready_for_manual_review"] is False
    assert result["checks"]["no_open_margin_orders"] is False


def test_main_preflight_blocks_when_position_limit_is_reached():
    values = inputs(
        positions_payload={"status": "ok", "positions": [{"collateral": "20", "status": "Open"}, {"collateral": "10", "status": "Open"}], "hasNext": False},
    )

    result = build_main_account_preflight(**values)

    assert result["ready_for_manual_review"] is False
    assert result["checks"]["position_capacity_available"] is False


def test_main_preflight_fails_closed_when_position_collateral_is_unknown():
    values = inputs(positions_payload={"status": "ok", "positions": [{"id": 7, "status": "Open"}], "hasNext": False})

    with pytest.raises(MainAccountPreflightError, match="main_position_collateral_unknown"):
        build_main_account_preflight(**values)


def test_main_preflight_accepts_leverage_10_when_market_and_account_allow_it():
    values = inputs(
        leverage=10,
        market={"symbol": "BTCUSDT", "market_active": True, "buy_enabled": True, "sell_enabled": True, "max_leverage": "10"},
        settings={"symbols": ["BTCUSDT"], "direction": "both", "max_leverage": 10, "allocation_usdt": "100", "max_margin_per_trade_usdt": "40", "max_daily_loss_pct": "3", "max_concurrent_positions": 2},
        delegation_payload={"status": "ok", "limits": {"buy": [{"leverage": "10", "limit": "150"}], "sell": []}},
    )
    result = build_main_account_preflight(**values)
    assert result["requested_leverage"] == "10"
    assert result["market_max_leverage"] == "10"
    assert result["delegation_limit"] == "150"
    assert result["account_preflight_passed"] is True
    assert result["execution_authorized"] is False
    assert result["live_order_submitted"] is False


def test_main_preflight_rejects_leverage_above_exchange_limit():
    values = inputs(leverage=3, market={
        "symbol": "BTCUSDT", "market_active": True,
        "buy_enabled": True, "sell_enabled": True, "max_leverage": "2",
    })

    with pytest.raises(MainAccountPreflightError, match="requested_leverage_exceeds_market_limit"):
        build_main_account_preflight(**values)


def test_main_preflight_requires_side_and_delegation_capacity():
    values = inputs(
        direction="short",
        delegation_payload={"status": "ok", "limits": {"buy": [], "sell": [{"leverage": "2", "limit": "0"}]}},
    )

    with pytest.raises(MainAccountPreflightError, match="main_delegation_limit_exhausted"):
        build_main_account_preflight(**values)


def test_main_preflight_rejects_unknown_market_active_state():
    values = inputs(market={
        "symbol": "BTCUSDT", "buy_enabled": True, "sell_enabled": True,
        "max_leverage": "3",
    })
    with pytest.raises(MainAccountPreflightError, match="main_market_status_unknown"):
        build_main_account_preflight(**values)


def test_main_preflight_rejects_incomplete_positions_snapshot():
    values = inputs(positions_payload={
        "status": "ok", "positions": [{"collateral": "25", "status": "Open"}], "hasNext": True,
    })
    with pytest.raises(MainAccountPreflightError, match="main_positions_incomplete"):
        build_main_account_preflight(**values)


def test_main_preflight_rejects_exchange_payload_without_ok_status():
    values = inputs(margin_wallet_payload={
        "wallets": [{"currency": "usdt", "activeBalance": "80"}],
    })
    with pytest.raises(MainAccountPreflightError, match="main_margin_wallet_status_unknown"):
        build_main_account_preflight(**values)


@pytest.mark.parametrize("leverage", ["2.5", "5.5"])
def test_main_preflight_accepts_half_step_and_matches_exact_delegation_row(leverage):
    values = inputs(
        leverage=leverage,
        market={**inputs()["market"], "max_leverage": leverage},
        settings={**inputs()["settings"], "max_leverage": float(leverage)},
        delegation_payload={
            "status": "ok",
            "limits": {"buy": [{"leverage": leverage, "limit": "150"}], "sell": []},
        },
    )
    result = build_main_account_preflight(**values)
    assert result["requested_leverage"] == leverage
    assert result["account_preflight_passed"] is True


def test_main_preflight_rejects_quarter_step_leverage():
    with pytest.raises(MainAccountPreflightError, match="leverage_half_step_required"):
        build_main_account_preflight(**inputs(leverage="2.25"))


def test_main_preflight_blocks_when_daily_realized_loss_limit_is_reached():
    values = inputs(
        past_positions_payload={
            "status": "ok",
            "hasNext": False,
            "positions": [{
                "id": 91,
                "status": "Closed",
                "dstCurrency": "usdt",
                "closedAt": "2026-12-27T10:00:00+00:00",
                "PNL": "-3",
            }],
        },
    )
    with pytest.raises(MainAccountPreflightError, match="main_daily_loss_limit_reached"):
        build_main_account_preflight(**values)


def test_main_preflight_exposes_remaining_daily_loss_budget():
    values = inputs(
        past_positions_payload={
            "status": "ok",
            "hasNext": False,
            "positions": [{
                "id": 92,
                "status": "Closed",
                "dstCurrency": "usdt",
                "closedAt": "2026-12-27T10:00:00+00:00",
                "PNL": "-1.25",
            }],
        },
    )
    result = build_main_account_preflight(**values)
    assert result["daily_realized_loss_usdt"] == "1.25"
    assert result["daily_loss_limit_usdt"] == "3"
    assert result["daily_loss_remaining_usdt"] == "1.75"
    assert result["checks"]["daily_loss_capacity_available"] is True


def test_main_preflight_blocks_while_an_active_position_is_settling():
    values = inputs(
        positions_payload={
            "status": "ok",
            "positions": [{"collateral": "25", "status": "Liquidated"}],
            "hasNext": False,
        },
    )
    with pytest.raises(MainAccountPreflightError, match="main_position_settlement_pending"):
        build_main_account_preflight(**values)
