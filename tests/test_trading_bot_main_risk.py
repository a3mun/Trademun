from decimal import Decimal

import pytest

from services.trading_bot_main_risk import (
    MainTradingRiskError,
    calculate_main_position_risk,
)


def inputs(**overrides):
    values = {
        "settings": {
            "max_leverage": 3,
            "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "100",
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2,
            "fee_rate": "0.0013",
            "slippage_rate": "0.0005",
        },
        "market": {
            "symbol": "BTCUSDT",
            "base_currency": "BTC",
            "market_active": True,
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "3",
            "pool_status": "active",
        },
        "direction": "long",
        "leverage": 2,
        "entry_price": "100",
        "stop_loss": "98",
        "take_profit_levels": [
            {"label": "TP1", "price": "103"},
            {"label": "TP2", "price": "106"},
            {"label": "TP3", "price": "110"},
        ],
        "fallback_take_profit": "103",
        "free_margin_usdt": "250",
        "committed_margin_usdt": "50",
        "delegation_limit": "500",
        "open_positions": 1,
        "open_orders": 0,
    }
    values.update(overrides)
    return values


def test_main_risk_caps_size_by_free_margin_allocation_and_risk():
    result = calculate_main_position_risk(**inputs())

    assert result["risk_equity_basis_usdt"] == "250"
    assert result["risk_budget_usdt"] == "2.5"
    assert Decimal(result["margin_required_usdt"]) <= Decimal("100")
    assert Decimal(result["estimated_stop_loss_usdt"]) <= Decimal(result["risk_budget_usdt"])
    assert result["quantity_currency"] == "BTC"
    assert [row["label"] for row in result["take_profit_estimates"]] == ["TP1", "TP2", "TP3"]
    assert all("estimated_net_pnl_usdt" in row for row in result["take_profit_estimates"])
    assert result["ready_for_manual_review"] is False
    assert result["daily_loss_guard_checked"] is False
    assert result["order_book_checked"] is False
    assert result["execution_authorized"] is False
    assert result["live_order_submitted"] is False


def test_main_risk_allows_leverage_10_when_all_caps_allow_it():
    result = calculate_main_position_risk(**inputs(
        settings={"max_leverage": 10, "allocation_usdt": "1000", "max_margin_per_trade_usdt": "100", "risk_per_trade_pct": "1", "max_daily_loss_pct": "3", "max_concurrent_positions": 2, "fee_rate": "0.0013", "slippage_rate": "0.0005"},
        market={"symbol": "BTCUSDT", "base_currency": "BTC", "market_active": True, "buy_enabled": True, "sell_enabled": True, "max_leverage": "10", "pool_status": "active"},
        leverage=10,
    ))
    assert result["leverage"] == 10
    assert result["execution_authorized"] is False
    assert result["live_order_submitted"] is False


def test_short_position_respects_base_currency_delegation_limit():
    result = calculate_main_position_risk(**inputs(
        direction="short",
        stop_loss="102",
        take_profit_levels=[{"price": "95"}],
        fallback_take_profit="95",
        delegation_limit="0.5",
    ))

    assert result["exchange_side"] == "sell"
    assert result["delegation_limit_unit"] == "BTC"
    assert Decimal(result["quantity"]) <= Decimal("0.5")
    assert Decimal(result["notional_usdt"]) <= Decimal("50")


def test_main_risk_rejects_stop_loss_on_wrong_side():
    with pytest.raises(MainTradingRiskError, match="stop_loss_geometry_invalid"):
        calculate_main_position_risk(**inputs(stop_loss="101"))


def test_main_risk_rejects_open_orders_and_position_cap():
    with pytest.raises(MainTradingRiskError, match="main_open_margin_orders_present"):
        calculate_main_position_risk(**inputs(open_orders=1))
    with pytest.raises(MainTradingRiskError, match="main_position_capacity_exhausted"):
        calculate_main_position_risk(**inputs(open_positions=2))


def test_main_risk_rejects_missing_or_invalid_target_prices():
    with pytest.raises(MainTradingRiskError, match="main_take_profit_levels_unavailable"):
        calculate_main_position_risk(**inputs(
            take_profit_levels=[{"price": "99"}],
            fallback_take_profit="99",
        ))


def test_main_risk_caps_long_size_by_quote_delegation_limit():
    result = calculate_main_position_risk(**inputs(delegation_limit="10"))
    assert Decimal(result["notional_usdt"]) <= Decimal("10")


def test_main_risk_uses_separate_entry_slippage_and_depth_quantity_cap():
    result = calculate_main_position_risk(**inputs(
        entry_slippage_rate="0.002",
        exit_slippage_rate="0.0005",
        max_quantity="0.25",
    ))

    assert Decimal(result["quantity"]) <= Decimal("0.25")
    assert result["entry_slippage_rate"] == "0.002"
    assert result["exit_slippage_rate"] == "0.0005"


def test_main_risk_rounds_quantity_down_to_exchange_step():
    result = calculate_main_position_risk(**inputs(quantity_step="0.001"))
    quantity = Decimal(result["quantity"])
    assert quantity % Decimal("0.001") == 0
    assert result["quantity_step"] == "0.001"
    assert result["exchange_quantity_precision_checked"] is True
    assert Decimal(result["estimated_stop_loss_usdt"]) <= Decimal(result["risk_budget_usdt"])


def test_main_risk_preserves_half_step_leverage():
    settings = {**inputs()["settings"], "max_leverage": "2.5"}
    result = calculate_main_position_risk(**inputs(settings=settings, leverage="2.5"))
    assert result["leverage"] == 2.5
    assert Decimal(result["margin_required_usdt"]) == Decimal(result["notional_usdt"]) / Decimal("2.5")


def test_main_risk_rejects_quarter_step_leverage():
    with pytest.raises(MainTradingRiskError, match="leverage_half_step_required"):
        calculate_main_position_risk(**inputs(leverage="2.25"))