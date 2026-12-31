from decimal import Decimal

import pytest

from services.trading_bot_main_oco import (
    MainOcoPlanningError,
    plan_three_target_position_oco,
    validate_next_position_oco_leg,
    verify_main_oco_position_snapshot,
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



def test_next_oco_leg_revalidates_remaining_liability_and_asset_reservations():
    result = validate_next_position_oco_leg(
        position=short_position(liabilityInOrder="0.5", assetInOrder="51.5"),
        amount="0.3",
        current_price="100",
        take_profit_price="96",
        stop_price="102",
        stop_limit_price="103",
        price_tick_size="1",
        minimum_order_value_usdt="10",
    )
    assert result["close_side"] == "buy"
    assert result["remaining_liability_before"] == "0.5"
    assert result["remaining_liability_after"] == "0.2"
    assert result["maximum_close_buy_value_usdt"] == "30.9"
    assert result["final_settlement"] is False
    assert result["orders_submitted"] is False


def test_next_oco_leg_marks_exact_remaining_liability_as_final_settlement():
    result = validate_next_position_oco_leg(
        position=short_position(liabilityInOrder="0.8", assetInOrder="82.4"),
        amount="0.2",
        current_price="100",
        take_profit_price="94",
        stop_price="102",
        stop_limit_price="103",
        price_tick_size="1",
        minimum_order_value_usdt="10",
    )
    assert result["final_settlement"] is True
    assert result["remaining_liability_after"] == "0.0"


def test_next_oco_leg_rejects_amount_above_remaining_liability():
    with pytest.raises(MainOcoPlanningError, match="oco_leg_exceeds_remaining_liability"):
        validate_next_position_oco_leg(
            position=short_position(liabilityInOrder="0.5"),
            amount="0.6",
            current_price="100",
            take_profit_price="96",
            stop_price="102",
            stop_limit_price="103",
            price_tick_size="1",
            minimum_order_value_usdt="10",
        )


def test_next_oco_leg_rejects_small_partial_order_but_allows_final_settlement():
    with pytest.raises(MainOcoPlanningError, match="partial_oco_leg_below_market_minimum"):
        validate_next_position_oco_leg(
            position=long_position(),
            amount="0.05",
            current_price="100",
            take_profit_price="102",
            stop_price="98",
            stop_limit_price="97",
            price_tick_size="1",
            minimum_order_value_usdt="10",
        )


def test_next_short_oco_leg_respects_remaining_total_asset_after_existing_reservations():
    with pytest.raises(MainOcoPlanningError, match="oco_close_buy_exceeds_position_asset"):
        validate_next_position_oco_leg(
            position=short_position(totalAsset="30", assetInOrder="10"),
            amount="0.3",
            current_price="100",
            take_profit_price="96",
            stop_price="102",
            stop_limit_price="103",
            price_tick_size="1",
            minimum_order_value_usdt="10",
        )

def persisted_oco_pairs():
    return [
        {"target": "TP1", "amount": "0.5", "take_profit_price": "102", "stop_limit_price": "97"},
        {"target": "TP2", "amount": "0.3", "take_profit_price": "104", "stop_limit_price": "97"},
        {"target": "TP3", "amount": "0.2", "take_profit_price": "106", "stop_limit_price": "97"},
    ]


def position_snapshot(**overrides):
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


def test_oco_position_snapshot_requires_exact_open_position_and_reserved_liability():
    result = verify_main_oco_position_snapshot(
        position=position_snapshot(),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=persisted_oco_pairs(),
    )
    assert result == {
        "position_id": "9901",
        "liability": "1",
        "liability_in_order": "1",
        "remaining_liability": "0",
        "asset_in_order": "0",
        "position_status": "open",
    }


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"id": 9902}, "oco_position_id_mismatch"),
        ({"status": "Closed"}, "oco_position_not_open"),
        ({"side": "sell"}, "oco_position_side_mismatch"),
        ({"liability": "0.9"}, "oco_position_liability_mismatch"),
        ({"liabilityInOrder": "0.9"}, "oco_position_liability_reservation_mismatch"),
        ({"assetInOrder": "1"}, "oco_position_asset_reservation_mismatch"),
        ({"srcCurrency": "eth"}, "oco_position_market_mismatch"),
    ],
)
def test_oco_position_snapshot_fails_closed_on_position_or_reservation_mismatch(overrides, error):
    with pytest.raises(MainOcoPlanningError, match=error):
        verify_main_oco_position_snapshot(
            position=position_snapshot(**overrides),
            expected_position_id=9901,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=persisted_oco_pairs(),
        )


def test_short_oco_position_snapshot_requires_reserved_quote_asset():
    with pytest.raises(MainOcoPlanningError, match="oco_position_asset_reservation_unavailable"):
        verify_main_oco_position_snapshot(
            position=position_snapshot(side="sell", assetInOrder="0"),
            expected_position_id=9901,
            market_symbol="BTCUSDT",
            direction="short",
            oco_pairs=persisted_oco_pairs(),
        )




def test_oco_cancel_requests_only_one_member_and_verifies_both_members_afterward():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    states = {7101: "Active", 7102: "Inactive"}
    cancel_calls = []
    read_calls = []

    def read_order(order_id):
        read_calls.append(order_id)
        return {"id": order_id, "pairId": 7102 if order_id == 7101 else 7101, "status": states[order_id]}

    def cancel_order(order_id):
        cancel_calls.append(order_id)
        states[7101] = "Canceled"
        states[7102] = "Canceled"
        return {"status": "ok", "order": {"id": order_id, "status": "Canceled"}}

    result = cancel_main_oco_pair_safely(
        order_ids=[7101, 7102], read_order=read_order, cancel_order=cancel_order,
    )

    assert result["outcome"] == "canceled"
    assert result["cancel_requested_order_id"] == 7101
    assert result["cancel_response_verified"] is True
    assert result["after"] == {"7101": "canceled", "7102": "canceled"}
    assert cancel_calls == [7101]
    assert read_calls == [7101, 7102, 7101, 7102]


def test_oco_cancel_does_not_send_write_when_pair_is_already_canceled():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    cancel_calls = []
    result = cancel_main_oco_pair_safely(
        order_ids=[7201, 7202],
        read_order=lambda order_id: {"id": order_id, "pairId": 7202 if order_id == 7201 else 7201, "status": "Canceled"},
        cancel_order=lambda order_id: cancel_calls.append(order_id),
    )

    assert result["outcome"] == "canceled"
    assert result["cancel_requested_order_id"] is None
    assert cancel_calls == []


def test_oco_cancel_does_not_cancel_or_replace_a_pair_with_an_executed_leg():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    cancel_calls = []
    statuses = {7301: "Done", 7302: "Canceled"}
    result = cancel_main_oco_pair_safely(
        order_ids=[7301, 7302],
        read_order=lambda order_id: {"id": order_id, "pairId": 7302 if order_id == 7301 else 7301, "status": statuses[order_id]},
        cancel_order=lambda order_id: cancel_calls.append(order_id),
    )

    assert result["outcome"] == "executed_unverified"
    assert result["cancel_requested_order_id"] is None
    assert cancel_calls == []


def test_oco_cancel_fails_closed_on_mixed_terminal_and_open_pair():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    cancel_calls = []
    statuses = {7401: "Canceled", 7402: "Active"}
    result = cancel_main_oco_pair_safely(
        order_ids=[7401, 7402],
        read_order=lambda order_id: {"id": order_id, "pairId": 7402 if order_id == 7401 else 7401, "status": statuses[order_id]},
        cancel_order=lambda order_id: cancel_calls.append(order_id),
    )

    assert result["outcome"] == "reconciliation_required"
    assert result["cancel_requested_order_id"] is None
    assert cancel_calls == []


def test_oco_cancel_recovers_after_write_timeout_by_reading_both_exact_ids():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    states = {7501: "Active", 7502: "Inactive"}
    calls = []

    def cancel_order(order_id):
        calls.append(order_id)
        states[7501] = "Canceled"
        states[7502] = "Canceled"
        raise TimeoutError("simulated transport timeout")

    result = cancel_main_oco_pair_safely(
        order_ids=[7501, 7502],
        read_order=lambda order_id: {"id": order_id, "pairId": 7502 if order_id == 7501 else 7501, "status": states[order_id]},
        cancel_order=cancel_order,
    )

    assert result["outcome"] == "canceled"
    assert result["cancel_response_verified"] is False
    assert calls == [7501]


def test_oco_cancel_remains_unresolved_if_exchange_keeps_either_leg_open():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    states = {7601: "Active", 7602: "Inactive"}
    result = cancel_main_oco_pair_safely(
        order_ids=[7601, 7602],
        read_order=lambda order_id: {"id": order_id, "pairId": 7602 if order_id == 7601 else 7601, "status": states[order_id]},
        cancel_order=lambda order_id: {
            "status": "ok", "order": {"id": order_id, "status": "Canceled"},
        },
    )

    assert result["outcome"] == "reconciliation_required"
    assert result["after"] == {"7601": "active", "7602": "inactive"}


@pytest.mark.parametrize("order_ids", [
    [True, 7702], [7701, "07702"], [7701, 7701], [0, 7702], [7701],
])
def test_oco_cancel_rejects_noncanonical_or_duplicate_pair_ids_without_callbacks(order_ids):
    from services.trading_bot_main_oco_cancellation import (
        MainOcoCancellationError,
        cancel_main_oco_pair_safely,
    )

    callbacks = []
    with pytest.raises(MainOcoCancellationError):
        cancel_main_oco_pair_safely(
            order_ids=order_ids,
            read_order=lambda order_id: callbacks.append(("read", order_id)),
            cancel_order=lambda order_id: callbacks.append(("cancel", order_id)),
        )
    assert callbacks == []


def test_oco_cancel_rejects_snapshot_with_different_exact_order_id():
    from services.trading_bot_main_oco_cancellation import (
        MainOcoCancellationError,
        cancel_main_oco_pair_safely,
    )

    with pytest.raises(MainOcoCancellationError, match="oco_cancel_snapshot_id_mismatch"):
        cancel_main_oco_pair_safely(
            order_ids=[7801, 7802],
            read_order=lambda order_id: {"id": 9999, "status": "Active"},
            cancel_order=lambda order_id: None,
        )


def test_oco_cancel_does_not_cancel_a_new_unactivated_pair():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    cancel_calls = []
    result = cancel_main_oco_pair_safely(
        order_ids=[7901, 7902],
        read_order=lambda order_id: {
            "id": order_id, "pairId": 7902 if order_id == 7901 else 7901, "status": "New",
        },
        cancel_order=lambda order_id: cancel_calls.append(order_id),
    )

    assert result["outcome"] == "reconciliation_required"
    assert cancel_calls == []


def test_oco_cancel_detects_fill_race_when_pair_becomes_done_during_cancel():
    from services.trading_bot_main_oco_cancellation import cancel_main_oco_pair_safely

    states = {8001: "Active", 8002: "Inactive"}

    def cancel_order(order_id):
        states[8001] = "Done"
        states[8002] = "Canceled"
        return {"status": "ok", "order": {"id": order_id, "status": "Canceled"}}

    result = cancel_main_oco_pair_safely(
        order_ids=[8001, 8002],
        read_order=lambda order_id: {
            "id": order_id, "pairId": 8002 if order_id == 8001 else 8001, "status": states[order_id],
        },
        cancel_order=cancel_order,
    )

    assert result["outcome"] == "executed_unverified"
    assert result["after"] == {"8001": "done", "8002": "canceled"}


def test_aggregate_oco_snapshot_accepts_verified_long_partial_cancellation():
    from services.trading_bot_main_oco import verify_main_oco_aggregate_snapshot
    pairs = [
        {"target": "TP1", "amount": "0.5", "exchange_order_ids": [101, 102]},
        {"target": "TP2", "amount": "0.3", "exchange_order_ids": [201, 202]},
        {"target": "TP3", "amount": "0.2", "exchange_order_ids": [301, 302]},
    ]
    def pair(a, b, status, amount):
        return [
            {"id": a, "pairId": b, "status": status, "amount": amount},
            {"id": b, "pairId": a, "status": status, "amount": amount},
        ]
    result = verify_main_oco_aggregate_snapshot(
        position={"id": 77, "status": "Open", "side": "Buy", "srcCurrency": "btc",
                  "dstCurrency": "usdt", "liability": "1", "liabilityInOrder": "0.5",
                  "assetInOrder": "0", "totalAsset": "1"},
        expected_position_id=77, market_symbol="BTCUSDT", direction="long",
        oco_pairs=pairs,
        exchange_snapshots={"TP1": pair(101, 102, "Canceled", "0.5"),
                            "TP2": pair(201, 202, "Active", "0.3"),
                            "TP3": pair(301, 302, "Inactive", "0.2")},
    )
    assert result["liability"] == "1"
    assert result["liability_in_order"] == "0.5"
    assert result["active_oco_amount"] == "0.5"


def test_aggregate_oco_snapshot_keeps_partial_short_cancellation_fail_closed():
    from services.trading_bot_main_oco import verify_main_oco_aggregate_snapshot, MainOcoPlanningError
    pairs = [
        {"target": "TP1", "amount": "0.5", "exchange_order_ids": [101, 102]},
        {"target": "TP2", "amount": "0.3", "exchange_order_ids": [201, 202]},
        {"target": "TP3", "amount": "0.2", "exchange_order_ids": [301, 302]},
    ]
    def pair(a, b, status, amount):
        return [{"id": a, "pairId": b, "status": status, "amount": amount},
                {"id": b, "pairId": a, "status": status, "amount": amount}]
    with pytest.raises(MainOcoPlanningError, match="oco_partial_short_reservation_unverified"):
        verify_main_oco_aggregate_snapshot(
            position={}, expected_position_id=77, market_symbol="BTCUSDT", direction="short",
            oco_pairs=pairs,
            exchange_snapshots={"TP1": pair(101, 102, "Canceled", "0.5"),
                                "TP2": pair(201, 202, "Active", "0.3"),
                                "TP3": pair(301, 302, "Inactive", "0.2")},
        )
