"""Pure planner for three independent Nobitex position-close OCO pairs.

This module computes and validates parameters only. It never calls the exchange.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any


class MainOcoPlanningError(ValueError):
    """Stable validation code for main-account OCO planning."""


_AMOUNT_QUANTUM = Decimal("0.0000000001")


def _decimal(value: Any, code: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise MainOcoPlanningError(code)
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainOcoPlanningError(code) from exc
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0):
        raise MainOcoPlanningError(code)
    return result


def _tick_aligned(value: Decimal, tick: Decimal) -> bool:
    return value % tick == 0


def plan_three_target_position_oco(
    *,
    position: dict[str, Any],
    current_price: Any,
    take_profit_prices: list[Any],
    stop_price: Any,
    stop_limit_price: Any,
    price_tick_size: Any,
    minimum_order_value_usdt: Any,
    take_profit_allocations: list[Any],
) -> dict[str, Any]:
    """Build three OCO legs from explicit allocations; TP3 receives the exact remainder."""
    if not isinstance(position, dict):
        raise MainOcoPlanningError("invalid_position")
    position_id = position.get("id")
    if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
        raise MainOcoPlanningError("invalid_position_id")
    if str(position.get("status") or "").strip().lower() != "open":
        raise MainOcoPlanningError("position_not_open")

    side = str(position.get("side") or "").strip().lower()
    if side not in {"buy", "sell"}:
        raise MainOcoPlanningError("invalid_position_side")
    close_side = "sell" if side == "buy" else "buy"

    liability = _decimal(position.get("liability"), "invalid_position_liability")
    liability_in_order = _decimal(
        position.get("liabilityInOrder", "0"), "invalid_position_liability_in_order", allow_zero=True
    )
    asset_in_order = _decimal(
        position.get("assetInOrder", "0"), "invalid_position_asset_in_order", allow_zero=True
    )
    if liability.quantize(_AMOUNT_QUANTUM, rounding=ROUND_DOWN) != liability:
        raise MainOcoPlanningError("position_liability_precision_exceeded")
    if liability_in_order != 0 or asset_in_order != 0:
        raise MainOcoPlanningError("position_has_existing_close_orders")

    market = _decimal(current_price, "invalid_current_price")
    stop = _decimal(stop_price, "invalid_stop_price")
    stop_limit = _decimal(stop_limit_price, "invalid_stop_limit_price")
    tick = _decimal(price_tick_size, "invalid_price_tick")
    min_value = _decimal(minimum_order_value_usdt, "invalid_minimum_order_value")
    if not isinstance(take_profit_prices, list) or len(take_profit_prices) != 3:
        raise MainOcoPlanningError("three_take_profit_prices_required")
    if not isinstance(take_profit_allocations, list) or len(take_profit_allocations) != 3:
        raise MainOcoPlanningError("three_take_profit_allocations_required")
    allocations = [_decimal(value, "invalid_take_profit_allocation") for value in take_profit_allocations]
    if sum(allocations, Decimal("0")) != Decimal("1"):
        raise MainOcoPlanningError("take_profit_allocations_must_sum_to_one")
    targets = [_decimal(value, "invalid_take_profit_price") for value in take_profit_prices]
    if any(not _tick_aligned(value, tick) for value in [*targets, stop, stop_limit]):
        raise MainOcoPlanningError("price_not_tick_aligned")

    if side == "buy":
        # Closing a long is a sell: target above market, stop prices below market.
        if not all(price > market for price in targets):
            raise MainOcoPlanningError("long_take_profit_must_be_above_market")
        if not (targets[0] < targets[1] < targets[2]):
            raise MainOcoPlanningError("long_take_profit_order_invalid")
        if not (stop < market and stop_limit < market and stop_limit <= stop):
            raise MainOcoPlanningError("long_stop_price_condition_invalid")
    else:
        # Closing a short is a buy: target below market, stop prices above market.
        if not all(price < market for price in targets):
            raise MainOcoPlanningError("short_take_profit_must_be_below_market")
        if not (targets[0] > targets[1] > targets[2]):
            raise MainOcoPlanningError("short_take_profit_order_invalid")
        if not (stop > market and stop_limit > market and stop_limit >= stop):
            raise MainOcoPlanningError("short_stop_price_condition_invalid")

    first_amount = (liability * allocations[0]).quantize(_AMOUNT_QUANTUM, rounding=ROUND_DOWN)
    second_amount = (liability * allocations[1]).quantize(_AMOUNT_QUANTUM, rounding=ROUND_DOWN)
    third_amount = liability - first_amount - second_amount
    amounts = [first_amount, second_amount, third_amount]
    if any(amount <= 0 for amount in amounts) or sum(amounts, Decimal("0")) != liability:
        raise MainOcoPlanningError("oco_amount_allocation_invalid")
    if third_amount.quantize(_AMOUNT_QUANTUM, rounding=ROUND_DOWN) != third_amount:
        raise MainOcoPlanningError("position_liability_precision_exceeded")

    legs = []
    for index, (target_name, amount, price) in enumerate(zip(("TP1", "TP2", "TP3"), amounts, targets)):
        notional = amount * price
        final_settlement = index == 2 and amount == liability - first_amount - second_amount
        if not final_settlement and notional < min_value:
            raise MainOcoPlanningError("partial_oco_leg_below_market_minimum")
        legs.append({
            "target": target_name,
            "allocation": format(allocations[index], "f"),
            "amount": format(amount, "f"),
            "price": format(price, "f"),
            "stopPrice": format(stop, "f"),
            "stopLimitPrice": format(stop_limit, "f"),
            "close_side": close_side,
            "estimated_notional_usdt": format(notional, "f"),
            "final_settlement": final_settlement,
        })

    max_buy_value = Decimal("0")
    if side == "sell":
        total_asset = _decimal(position.get("totalAsset"), "position_total_asset_unavailable")
        available_asset = total_asset - asset_in_order
        max_buy_value = sum(
            (leg_amount * max(target_price, stop_limit) for leg_amount, target_price in zip(amounts, targets)),
            Decimal("0"),
        )
        if max_buy_value > available_asset:
            raise MainOcoPlanningError("oco_close_buy_exceeds_position_asset")

    return {
        "position_id": position_id,
        "position_side": side,
        "close_side": close_side,
        "total_liability": format(liability, "f"),
        "liability_in_order_before_plan": format(liability_in_order, "f"),
        "asset_in_order_before_plan": format(asset_in_order, "f"),
        "maximum_close_buy_value_usdt": format(max_buy_value, "f"),
        "legs": legs,
        "sum_of_leg_amounts": format(sum(amounts, Decimal("0")), "f"),
        "execution_authorized": False,
        "orders_submitted": False,
    }



def validate_next_position_oco_leg(
    *,
    position: dict[str, Any],
    amount: Any,
    current_price: Any,
    take_profit_price: Any,
    stop_price: Any,
    stop_limit_price: Any,
    price_tick_size: Any,
    minimum_order_value_usdt: Any,
) -> dict[str, Any]:
    """Revalidate one OCO pair against fresh liability/asset reservations before placement."""
    if not isinstance(position, dict):
        raise MainOcoPlanningError("invalid_position")
    position_id = position.get("id")
    if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
        raise MainOcoPlanningError("invalid_position_id")
    if str(position.get("status") or "").strip().lower() != "open":
        raise MainOcoPlanningError("position_not_open")
    side = str(position.get("side") or "").strip().lower()
    if side not in {"buy", "sell"}:
        raise MainOcoPlanningError("invalid_position_side")

    liability = _decimal(position.get("liability"), "invalid_position_liability")
    liability_in_order = _decimal(
        position.get("liabilityInOrder", "0"), "invalid_position_liability_in_order", allow_zero=True
    )
    asset_in_order = _decimal(
        position.get("assetInOrder", "0"), "invalid_position_asset_in_order", allow_zero=True
    )
    if liability.quantize(_AMOUNT_QUANTUM, rounding=ROUND_DOWN) != liability:
        raise MainOcoPlanningError("position_liability_precision_exceeded")
    remaining_liability = liability - liability_in_order
    if remaining_liability <= 0:
        raise MainOcoPlanningError("no_unreserved_position_liability")

    leg_amount = _decimal(amount, "invalid_oco_leg_amount")
    if leg_amount.quantize(_AMOUNT_QUANTUM, rounding=ROUND_DOWN) != leg_amount:
        raise MainOcoPlanningError("oco_leg_amount_precision_exceeded")
    if leg_amount > remaining_liability:
        raise MainOcoPlanningError("oco_leg_exceeds_remaining_liability")
    final_settlement = leg_amount == remaining_liability

    market = _decimal(current_price, "invalid_current_price")
    target = _decimal(take_profit_price, "invalid_take_profit_price")
    stop = _decimal(stop_price, "invalid_stop_price")
    stop_limit = _decimal(stop_limit_price, "invalid_stop_limit_price")
    tick = _decimal(price_tick_size, "invalid_price_tick")
    min_value = _decimal(minimum_order_value_usdt, "invalid_minimum_order_value")
    if any(not _tick_aligned(value, tick) for value in (target, stop, stop_limit)):
        raise MainOcoPlanningError("price_not_tick_aligned")

    if side == "buy":
        if not (target > market and stop < market and stop_limit < market and stop_limit <= stop):
            raise MainOcoPlanningError("long_oco_price_condition_invalid")
        close_side = "sell"
    else:
        if not (target < market and stop > market and stop_limit > market and stop_limit >= stop):
            raise MainOcoPlanningError("short_oco_price_condition_invalid")
        close_side = "buy"

    notional = leg_amount * target
    if not final_settlement and notional < min_value:
        raise MainOcoPlanningError("partial_oco_leg_below_market_minimum")

    max_buy_value = Decimal("0")
    if side == "sell":
        total_asset = _decimal(position.get("totalAsset"), "position_total_asset_unavailable")
        available_asset = total_asset - asset_in_order
        if available_asset < 0:
            raise MainOcoPlanningError("invalid_position_asset_reservation")
        max_buy_value = leg_amount * max(target, stop_limit)
        if max_buy_value > available_asset:
            raise MainOcoPlanningError("oco_close_buy_exceeds_position_asset")

    return {
        "position_id": position_id,
        "close_side": close_side,
        "amount": format(leg_amount, "f"),
        "remaining_liability_before": format(remaining_liability, "f"),
        "remaining_liability_after": format(remaining_liability - leg_amount, "f"),
        "estimated_notional_usdt": format(notional, "f"),
        "maximum_close_buy_value_usdt": format(max_buy_value, "f"),
        "final_settlement": final_settlement,
        "ready_for_exchange_revalidation": True,
        "orders_submitted": False,
    }


def verify_main_oco_position_snapshot(
    *,
    position: dict[str, Any],
    expected_position_id: int,
    market_symbol: str,
    direction: str,
    oco_pairs: list[dict[str, Any]],
) -> dict[str, str]:
    """Verify that Nobitex still reports the full planned liability as reserved by OCO exits."""
    if not isinstance(position, dict):
        raise MainOcoPlanningError("oco_position_snapshot_unavailable")
    if isinstance(expected_position_id, bool) or not isinstance(expected_position_id, int) or expected_position_id <= 0:
        raise MainOcoPlanningError("invalid_position_id")
    raw_position_id = position.get("id")
    if (
        isinstance(raw_position_id, bool)
        or not isinstance(raw_position_id, int)
        or raw_position_id != expected_position_id
    ):
        raise MainOcoPlanningError("oco_position_id_mismatch")
    if not isinstance(market_symbol, str) or not market_symbol.endswith("USDT") or len(market_symbol) <= 4:
        raise MainOcoPlanningError("unsupported_oco_market")
    normalized_direction = str(direction or "").strip().lower()
    expected_side = {"long": "buy", "short": "sell"}.get(normalized_direction)
    if expected_side is None:
        raise MainOcoPlanningError("invalid_position_side")
    if str(position.get("status") or "").strip().lower() != "open":
        raise MainOcoPlanningError("oco_position_not_open")
    if str(position.get("side") or "").strip().lower() != expected_side:
        raise MainOcoPlanningError("oco_position_side_mismatch")
    if str(position.get("srcCurrency") or "").strip().lower() != market_symbol[:-4].lower():
        raise MainOcoPlanningError("oco_position_market_mismatch")
    if str(position.get("dstCurrency") or "").strip().lower() != "usdt":
        raise MainOcoPlanningError("oco_position_market_mismatch")
    if not isinstance(oco_pairs, list) or len(oco_pairs) != 3:
        raise MainOcoPlanningError("invalid_persisted_oco_plan")

    expected_targets = ("TP1", "TP2", "TP3")
    expected_amount = Decimal("0")
    for target, pair in zip(expected_targets, oco_pairs):
        if not isinstance(pair, dict) or pair.get("target") != target:
            raise MainOcoPlanningError("invalid_persisted_oco_plan")
        expected_amount += _decimal(pair.get("amount"), "invalid_persisted_oco_plan")

    liability = _decimal(position.get("liability"), "oco_position_liability_unavailable")
    liability_in_order = _decimal(
        position.get("liabilityInOrder"),
        "oco_position_liability_reservation_unavailable",
        allow_zero=True,
    )
    asset_in_order = _decimal(
        position.get("assetInOrder", "0"),
        "oco_position_asset_reservation_unavailable",
        allow_zero=True,
    )
    total_asset = _decimal(
        position.get("totalAsset"),
        "oco_position_total_asset_unavailable",
    )
    if liability != expected_amount:
        raise MainOcoPlanningError("oco_position_liability_mismatch")
    if liability_in_order != expected_amount:
        raise MainOcoPlanningError("oco_position_liability_reservation_mismatch")
    if asset_in_order > total_asset:
        raise MainOcoPlanningError("oco_position_asset_reservation_mismatch")
    if normalized_direction == "long" and asset_in_order != 0:
        raise MainOcoPlanningError("oco_position_asset_reservation_mismatch")
    if normalized_direction == "short" and asset_in_order <= 0:
        raise MainOcoPlanningError("oco_position_asset_reservation_unavailable")

    return {
        "position_id": str(expected_position_id),
        "liability": format(liability, "f"),
        "liability_in_order": format(liability_in_order, "f"),
        "remaining_liability": format(liability - liability_in_order, "f"),
        "asset_in_order": format(asset_in_order, "f"),
        "position_status": "open",
    }


def verify_main_oco_aggregate_snapshot(
    *,
    position: dict[str, Any],
    expected_position_id: int,
    market_symbol: str,
    direction: str,
    oco_pairs: list[dict[str, Any]],
    exchange_snapshots: dict[str, list[dict[str, Any]]],
) -> dict[str, str]:
    """Verify remaining OCO reservations from fresh exact-ID pair snapshots.

    Partial cancellation is deliberately supported only for long positions:
    Nobitex exposes the quote-asset reservation for shorts differently, and
    this validator will not infer a release amount without a documented proof.
    """
    if not isinstance(oco_pairs, list) or len(oco_pairs) != 3:
        raise MainOcoPlanningError("invalid_persisted_oco_plan")
    if not isinstance(exchange_snapshots, dict) or set(exchange_snapshots) != {"TP1", "TP2", "TP3"}:
        raise MainOcoPlanningError("invalid_oco_order_snapshot")
    active_amount = Decimal("0")
    planned_amount = Decimal("0")
    seen_ids: set[int] = set()
    states: dict[str, str] = {}
    for target, pair in zip(("TP1", "TP2", "TP3"), sorted(oco_pairs, key=lambda item: str(item.get("target")) if isinstance(item, dict) else "")):
        if not isinstance(pair, dict) or pair.get("target") != target:
            raise MainOcoPlanningError("invalid_persisted_oco_plan")
        amount = _decimal(pair.get("amount"), "invalid_persisted_oco_plan")
        planned_amount += amount
        ids = pair.get("exchange_order_ids")
        rows = exchange_snapshots.get(target)
        if not isinstance(ids, list) or len(ids) != 2 or not isinstance(rows, list) or len(rows) != 2:
            raise MainOcoPlanningError("oco_pair_ids_unavailable")
        normalized_ids = []
        for value in ids:
            if isinstance(value, bool):
                raise MainOcoPlanningError("oco_pair_ids_unavailable")
            try:
                parsed = int(value)
            except (TypeError, ValueError):
                raise MainOcoPlanningError("oco_pair_ids_unavailable") from None
            if parsed <= 0 or str(parsed) != str(value) or parsed in seen_ids:
                raise MainOcoPlanningError("oco_pair_ids_unavailable")
            normalized_ids.append(parsed)
            seen_ids.add(parsed)
        indexed: dict[int, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise MainOcoPlanningError("invalid_oco_order_snapshot")
            raw_id = row.get("id")
            raw_pair_id = row.get("pairId")
            if isinstance(raw_id, bool) or isinstance(raw_pair_id, bool):
                raise MainOcoPlanningError("invalid_oco_order_snapshot")
            try:
                row_id = int(row.get("id"))
                pair_id = int(row.get("pairId"))
                row_amount = Decimal(str(row.get("amount")))
            except (TypeError, ValueError, InvalidOperation):
                raise MainOcoPlanningError("invalid_oco_order_snapshot") from None
            if row_id not in normalized_ids or row_id in indexed or not row_amount.is_finite() or row_amount != amount:
                raise MainOcoPlanningError("invalid_oco_order_snapshot")
            expected_pair_id = normalized_ids[1] if row_id == normalized_ids[0] else normalized_ids[0]
            if pair_id != expected_pair_id:
                raise MainOcoPlanningError("invalid_oco_order_snapshot")
            indexed[row_id] = row
        if set(indexed) != set(normalized_ids):
            raise MainOcoPlanningError("invalid_oco_order_snapshot")
        statuses = {str(row.get("status") or "").strip().lower() for row in indexed.values()}
        if statuses.issubset({"active", "inactive"}) and "active" in statuses:
            states[target] = "active"
            active_amount += amount
        elif statuses == {"canceled"}:
            states[target] = "canceled"
        else:
            raise MainOcoPlanningError("oco_pair_status_unresolved")
    if len(seen_ids) != 6:
        raise MainOcoPlanningError("oco_pair_ids_unavailable")
    if all(state == "active" for state in states.values()):
        result = verify_main_oco_position_snapshot(
            position=position, expected_position_id=expected_position_id,
            market_symbol=market_symbol, direction=direction, oco_pairs=oco_pairs,
        )
        result["active_oco_amount"] = format(active_amount, "f")
        return result
    if str(direction or "").strip().lower() != "long":
        raise MainOcoPlanningError("oco_partial_short_reservation_unverified")
    if (
        not isinstance(position, dict)
        or isinstance(position.get("id"), bool)
        or not isinstance(position.get("id"), int)
        or position.get("id") != expected_position_id
    ):
        raise MainOcoPlanningError("oco_position_id_mismatch")
    if (
        str(position.get("status") or "").strip().lower() != "open"
        or str(position.get("side") or "").strip().lower() != "buy"
    ):
        raise MainOcoPlanningError("oco_position_not_open")
    if not isinstance(market_symbol, str) or not market_symbol.endswith("USDT") or len(market_symbol) <= 4:
        raise MainOcoPlanningError("unsupported_oco_market") 
    if (
        str(position.get("srcCurrency") or "").strip().lower() != market_symbol[:-4].lower()
        or str(position.get("dstCurrency") or "").strip().lower() != "usdt"
    ):
        raise MainOcoPlanningError("oco_position_market_mismatch")
    liability = _decimal(position.get("liability"), "oco_position_liability_unavailable")
    reserved = _decimal(position.get("liabilityInOrder"), "oco_position_liability_reservation_unavailable", allow_zero=True)
    asset_reserved = _decimal(position.get("assetInOrder", "0"), "oco_position_asset_reservation_unavailable", allow_zero=True)
    total_asset = _decimal(position.get("totalAsset"), "oco_position_total_asset_unavailable")
    if liability != planned_amount or reserved != active_amount or asset_reserved != 0 or asset_reserved > total_asset:
        raise MainOcoPlanningError("oco_position_liability_reservation_mismatch")
    return {"position_id": str(expected_position_id), "liability": format(liability, "f"),
            "liability_in_order": format(reserved, "f"), "remaining_liability": format(liability-reserved, "f"),
            "asset_in_order": format(asset_reserved, "f"), "position_status": "open",
            "active_oco_amount": format(active_amount, "f")}
