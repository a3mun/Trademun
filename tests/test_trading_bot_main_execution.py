from decimal import Decimal

import pytest

from services.trading_bot_main_execution import (
    MainExecutionPlanError,
    build_main_tp_oco_plan,
)


def test_main_long_oco_ladder_splits_liability_50_30_20_exactly():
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
    assert [Decimal(row["amount"]) for row in plan] == [
        Decimal("0.50000000"), Decimal("0.30000000"), Decimal("0.20000000")
    ]
    assert [row["fraction"] for row in plan] == ["0.5", "0.3", "0.2"]
    assert Decimal(plan[0]["stopLimitPrice"]) < Decimal(plan[0]["stopPrice"])


def test_main_short_oco_ladder_uses_stop_limit_above_stop_trigger():
    plan = build_main_tp_oco_plan(
        side="short",
        position_liability="1.00000000",
        current_price="100",
        stop_price="105",
        take_profit_prices=["95", "90", "85"],
        amount_step="0.00000001",
        price_step="0.01",
        min_notional="0.5",
        stop_limit_slippage_rate="0.001",
    )
    assert [Decimal(row["amount"]) for row in plan] == [
        Decimal("0.50000000"), Decimal("0.30000000"), Decimal("0.20000000")
    ]
    assert Decimal(plan[0]["stopLimitPrice"]) > Decimal(plan[0]["stopPrice"])


def test_main_oco_ladder_blocks_tp1_or_tp2_below_exchange_minimum():
    with pytest.raises(MainExecutionPlanError, match="main_tp2_below_exchange_minimum"):
        build_main_tp_oco_plan(
            side="long",
            position_liability="0.01",
            current_price="100",
            stop_price="95",
            take_profit_prices=["105", "110", "115"],
            amount_step="0.00000001",
            price_step="0.01",
            min_notional="0.5",
        )


def test_main_oco_ladder_allows_small_tp3_only_as_final_remaining_liability():
    plan = build_main_tp_oco_plan(
        side="long",
        position_liability="0.02",
        current_price="100",
        stop_price="95",
        take_profit_prices=["105", "110", "115"],
        amount_step="0.00000001",
        price_step="0.01",
        min_notional="0.5",
    )
    assert plan[2]["is_final_remainder"] == "true"
    assert Decimal(plan[2]["amount"]) * Decimal(plan[2]["price"]) < Decimal("0.5")


def test_main_oco_ladder_rejects_existing_reserved_close_orders():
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


def test_main_oco_ladder_requires_price_bracketing_and_three_targets():
    with pytest.raises(MainExecutionPlanError, match="main_long_take_profit_order_invalid"):
        build_main_tp_oco_plan(
            side="long",
            position_liability="1",
            current_price="100",
            stop_price="95",
            take_profit_prices=["99", "110", "115"],
            amount_step="0.00000001",
            price_step="0.01",
            min_notional="0.5",
        )
    with pytest.raises(MainExecutionPlanError, match="main_three_take_profit_targets_required"):
        build_main_tp_oco_plan(
            side="long",
            position_liability="1",
            current_price="100",
            stop_price="95",
            take_profit_prices=["105", "110"],
            amount_step="0.00000001",
            price_step="0.01",
            min_notional="0.5",
        )
