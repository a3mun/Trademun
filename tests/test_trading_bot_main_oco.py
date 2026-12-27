from decimal import Decimal

import pytest

from services.trading_bot_main_oco import (
    MainOcoPlanningError,
    plan_three_target_position_oco,
)


def long_position(**overrides):
    return {
        "id": 1201,
        "side": "buy",
        "status": "Open",
        "liability": "1.0000000001",
        "liabilityInOrder": "0",
        "assetInOrder": "0",
        "totalAsset": "150",
        **overrides,
    }


def short_position(**overrides):
    return {
        "id": 1202,
        "side": "sell",
        "status": "Open",
        "liability": "1",
        "liabilityInOrder": "0",
        "assetInOrder": "0",
        "totalAsset": "120",
        **overrides,
    }


def plan(position=None, **overrides):
    args = {
        "position": position or long_position(),
        "current_price": "100",
        "take_profit_prices": ["102", "104", "106"],
        "stop_price": "98",
        "stop_limit_price": "97",
        "price_tick_size": "1",
        "minimum_order_value_usdt": "10",
        "take_profit_allocations": ["0.50", "0.30", "0.20"],
    }
    args.update(overrides)
    return plan_three_target_position_oco(**args)


def test_long_position_uses_three_independent_sell_oco_pairs_and_exact_remainder():
    result = plan()
    legs = result["legs"]

    assert result["position_id"] == 1201
    assert result["position_side"] == "buy"
    assert result["close_side"] == "sell"
    assert [leg["target"] for leg in legs] == ["TP1", "TP2", "TP3"]
    assert [leg["amount"] for leg in legs] == [
        "0.5000000000", "0.3000000000", "0.2000000001",
    ]
    assert result["sum_of_leg_amounts"] == result["total_liability"]
    assert all(leg["close_side"] == "sell" for leg in legs)
    assert all(leg["stopPrice"] == "98" and leg["stopLimitPrice"] == "97" for leg in legs)
    assert legs[2]["final_settlement"] is True
    assert result["execution_authorized"] is False
    assert result["orders_submitted"] is False


def test_short_position_uses_buy_oco_and_checks_total_asset_reservation():
    result = plan(
        position=short_position(),
        current_price="100",
        take_profit_prices=["98", "96", "94"],
        stop_price="102",
        stop_limit_price="103",
    )
    assert result["close_side"] == "buy"
    assert result["maximum_close_buy_value_usdt"] == "103.0000000000"
    assert all(leg["close_side"] == "buy" for leg in result["legs"])


def test_final_tp3_can_be_below_market_minimum_when_it_is_exact_final_settlement():
    result = plan(
        position=long_position(liability="0.04"),
        current_price="900",
        take_profit_prices=["1000", "1001", "1002"],
        stop_price="899",
        stop_limit_price="898",
        minimum_order_value_usdt="10",
    )
    assert Decimal(result["legs"][2]["estimated_notional_usdt"]) < Decimal("10")
    assert result["legs"][2]["final_settlement"] is True


def test_non_final_partial_oco_leg_below_minimum_is_rejected():
    with pytest.raises(MainOcoPlanningError, match="partial_oco_leg_below_market_minimum"):
        plan(
            position=long_position(liability="0.02"),
            current_price="900",
            take_profit_prices=["1000", "1001", "1002"],
            stop_price="899",
            stop_limit_price="898",
            minimum_order_value_usdt="10",
        )


def test_long_oco_rejects_take_profit_or_stop_prices_on_wrong_side_of_market():
    with pytest.raises(MainOcoPlanningError, match="long_take_profit_must_be_above_market"):
        plan(take_profit_prices=["99", "104", "106"])
    with pytest.raises(MainOcoPlanningError, match="long_stop_price_condition_invalid"):
        plan(stop_price="101", stop_limit_price="100")


def test_short_oco_rejects_wrong_target_order_and_stop_direction():
    with pytest.raises(MainOcoPlanningError, match="short_take_profit_order_invalid"):
        plan(
            position=short_position(),
            current_price="100",
            take_profit_prices=["96", "98", "94"],
            stop_price="102",
            stop_limit_price="103",
        )
    with pytest.raises(MainOcoPlanningError, match="short_stop_price_condition_invalid"):
        plan(
            position=short_position(),
            current_price="100",
            take_profit_prices=["98", "96", "94"],
            stop_price="99",
            stop_limit_price="103",
        )


def test_oco_planner_rejects_existing_close_reservations():
    with pytest.raises(MainOcoPlanningError, match="position_has_existing_close_orders"):
        plan(position=long_position(liabilityInOrder="0.1"))


def test_short_oco_planner_respects_available_total_asset():
    with pytest.raises(MainOcoPlanningError, match="oco_close_buy_exceeds_position_asset"):
        plan(
            position=short_position(totalAsset="50"),
            current_price="100",
            take_profit_prices=["98", "96", "94"],
            stop_price="102",
            stop_limit_price="103",
        )


def test_oco_planner_rejects_prices_not_aligned_to_market_tick():
    with pytest.raises(MainOcoPlanningError, match="price_not_tick_aligned"):
        plan(take_profit_prices=["102.5", "104", "106"])


def test_oco_planner_rejects_liability_precision_above_exchange_limit():
    with pytest.raises(MainOcoPlanningError, match="position_liability_precision_exceeded"):
        plan(position=long_position(liability="1.00000000001"))


def test_oco_planner_requires_open_position_and_three_targets():
    with pytest.raises(MainOcoPlanningError, match="position_not_open"):
        plan(position=long_position(status="Closed"))
    with pytest.raises(MainOcoPlanningError, match="three_take_profit_prices_required"):
        plan(take_profit_prices=["102", "104"])



def test_oco_planner_requires_explicit_allocations_summing_to_one():
    with pytest.raises(MainOcoPlanningError, match="take_profit_allocations_must_sum_to_one"):
        plan(take_profit_allocations=["0.50", "0.30", "0.10"])
    with pytest.raises(MainOcoPlanningError, match="three_take_profit_allocations_required"):
        plan(take_profit_allocations=["0.5", "0.5"])
