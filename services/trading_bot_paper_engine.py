"""Deterministic, exchange-independent paper-trading accounting.

This module is deliberately unable to call an exchange or submit orders. It
models conservative candle-based fills for research and paper trading only.
All monetary arithmetic uses Decimal; callers must persist snapshots/events.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, Iterable
from services.trading_bot_paper_costs import MAX_PAPER_FEE_RATE, MAX_PAPER_SLIPPAGE_RATE

ZERO = Decimal("0")
ONE = Decimal("1")
VALID_SIDES = {"long", "short"}


class PaperTradeError(ValueError):
    """Invalid paper-trade input."""


def dec(value: Any, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperTradeError(f"invalid_{field}") from exc
    if not result.is_finite():
        raise PaperTradeError(f"invalid_{field}")
    return result


@dataclass(frozen=True)
class PaperFill:
    price: Decimal
    quantity: Decimal
    fee: Decimal
    slippage: Decimal
    reason: str


@dataclass(frozen=True)
class PaperPosition:
    side: str
    entry_price: Decimal
    quantity: Decimal
    remaining_quantity: Decimal
    stop_loss: Decimal
    take_profits: tuple[tuple[Decimal, Decimal], ...]
    entry_fee_remaining: Decimal
    realized_gross_pnl: Decimal = ZERO
    realized_fees: Decimal = ZERO
    renewal_fees: Decimal = ZERO
    closed: bool = False
    executed_take_profits: tuple[int, ...] = ()
    take_profit_filled_quantities: tuple[Decimal, ...] = ()
    margin_usdt: Decimal = ZERO
    initial_margin_usdt: Decimal = ZERO
    leverage: Decimal = Decimal("1")
    risk_profile: str = "conservative"
    move_stop_to_breakeven_after_tp1: bool = True
    breakeven_activated: bool = False
    stop_triggered: bool = False


@dataclass(frozen=True)
class PaperUpdate:
    position: PaperPosition
    fills: tuple[PaperFill, ...]
    unrealized_gross_pnl: Decimal
    unrealized_exit_fee: Decimal
    net_realized_pnl: Decimal
    net_equity_pnl: Decimal
    unrealized_exit_slippage: Decimal = ZERO
    ambiguous_intrabar: bool = False
    blocked_exit_reasons: tuple[str, ...] = ()


def _finite_decimal(value: Any, field: str, *, non_negative: bool = False) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise PaperTradeError(f"invalid_{field}")
    if non_negative and value < ZERO:
        raise PaperTradeError(f"invalid_{field}")
    return value


def _validate_position(position: PaperPosition) -> None:
    if not isinstance(position, PaperPosition):
        raise PaperTradeError("invalid_position")
    for field in (
        "entry_price", "quantity", "remaining_quantity", "stop_loss",
        "entry_fee_remaining", "realized_gross_pnl", "realized_fees",
        "renewal_fees", "margin_usdt", "initial_margin_usdt", "leverage",
    ):
        _finite_decimal(
            getattr(position, field),
            field,
            non_negative=field in {
                "entry_fee_remaining", "realized_fees", "renewal_fees", "margin_usdt", "initial_margin_usdt"
            },
        )
    if not isinstance(position.take_profits, tuple):
        raise PaperTradeError("invalid_take_profit_ladder")
    if not isinstance(position.executed_take_profits, tuple) or any(
        isinstance(index, bool) or not isinstance(index, int)
        for index in position.executed_take_profits
    ):
        raise PaperTradeError("invalid_executed_take_profit_index")
    if (
        not isinstance(position.take_profit_filled_quantities, tuple)
        or (
            position.take_profit_filled_quantities
            and len(position.take_profit_filled_quantities) != len(position.take_profits)
        )
        or any(
            not isinstance(value, Decimal) or not value.is_finite() or value < ZERO
            or value > position.quantity
            for value in position.take_profit_filled_quantities
        )
    ):
        raise PaperTradeError("invalid_take_profit_fill_ledger")
    if (
        not isinstance(position.move_stop_to_breakeven_after_tp1, bool)
        or not isinstance(position.breakeven_activated, bool)
        or not isinstance(position.closed, bool)
        or not isinstance(position.stop_triggered, bool)
    ):
        raise PaperTradeError("invalid_position_state")
    if position.side not in VALID_SIDES:
        raise PaperTradeError("invalid_side")
    if position.entry_price <= ZERO or position.quantity <= ZERO:
        raise PaperTradeError("invalid_position_size")
    if position.remaining_quantity < ZERO or position.remaining_quantity > position.quantity:
        raise PaperTradeError("invalid_remaining_quantity")
    if position.margin_usdt < ZERO or not Decimal("1") <= position.leverage <= Decimal("10"):
        raise PaperTradeError("invalid_position_risk_metadata")
    if position.leverage * Decimal("2") != (position.leverage * Decimal("2")).to_integral_value():
        raise PaperTradeError("invalid_leverage_step")
    if position.risk_profile not in {"conservative", "aggressive", "high_leverage"}:
        raise PaperTradeError("invalid_position_risk_profile")
    if position.breakeven_activated and (
        not position.move_stop_to_breakeven_after_tp1
        or 0 not in position.executed_take_profits
    ):
        raise PaperTradeError("invalid_breakeven_state")
    if position.side == "long":
        valid_stop = (
            ZERO < position.stop_loss < position.entry_price
            if not position.breakeven_activated
            else position.stop_loss >= position.entry_price
        )
        if not valid_stop:
            raise PaperTradeError("invalid_long_stop")
    else:
        valid_stop = (
            position.stop_loss > position.entry_price
            if not position.breakeven_activated
            else ZERO < position.stop_loss <= position.entry_price
        )
        if not valid_stop:
            raise PaperTradeError("invalid_short_stop")
    previous = position.entry_price
    if any(index < 0 or index >= len(position.take_profits) for index in position.executed_take_profits):
        raise PaperTradeError("invalid_executed_take_profit_index")
    if len(set(position.executed_take_profits)) != len(position.executed_take_profits):
        raise PaperTradeError("duplicate_executed_take_profit_index")
    for target, fraction in position.take_profits:
        _finite_decimal(target, "take_profit_price")
        _finite_decimal(fraction, "take_profit_fraction")
        if target <= ZERO or fraction <= ZERO or fraction > ONE:
            raise PaperTradeError("invalid_take_profit")
        if position.side == "long" and target <= previous:
            raise PaperTradeError("invalid_long_take_profit_order")
        if position.side == "short" and target >= previous:
            raise PaperTradeError("invalid_short_take_profit_order")
        previous = target
    if sum((fraction for _, fraction in position.take_profits), ZERO) > ONE:
        raise PaperTradeError("take_profit_fractions_exceed_one")


def open_paper_position(
    *, side: str, entry_price: Any, quantity: Any, stop_loss: Any,
    take_profits: Iterable[tuple[Any, Any]], fee_rate: Any = "0",
    entry_slippage_rate: Any = "0",
    margin_usdt: Any = "0",
    leverage: Any = "1",
    risk_profile: str = "conservative",
    move_stop_to_breakeven_after_tp1: bool = True,
) -> tuple[PaperPosition, PaperFill]:
    side = str(side).lower()
    entry = dec(entry_price, "entry_price")
    qty = dec(quantity, "quantity")
    stop = dec(stop_loss, "stop_loss")
    fee_rate_d = dec(fee_rate, "fee_rate")
    slip_rate = dec(entry_slippage_rate, "slippage_rate")
    margin = dec(margin_usdt, "margin_usdt")
    leverage_d = dec(leverage, "leverage")
    profile = str(risk_profile).strip().lower()
    if entry <= ZERO or qty <= ZERO or fee_rate_d < ZERO or fee_rate_d > MAX_PAPER_FEE_RATE or slip_rate < ZERO or slip_rate > MAX_PAPER_SLIPPAGE_RATE:
        raise PaperTradeError("invalid_open_parameters")
    # Adverse entry slippage: pay more for a long, receive less for a short.
    fill_price = entry * (ONE + slip_rate if side == "long" else ONE - slip_rate)
    if fill_price <= ZERO:
        raise PaperTradeError("invalid_entry_fill")
    if margin < ZERO or leverage_d * Decimal("2") != (leverage_d * Decimal("2")).to_integral_value() or not Decimal("1") <= leverage_d <= Decimal("10"):
        raise PaperTradeError("invalid_position_risk_metadata")
    if profile not in {"conservative", "aggressive", "high_leverage"}:
        raise PaperTradeError("invalid_position_risk_profile")
    if not isinstance(move_stop_to_breakeven_after_tp1, bool):
        raise PaperTradeError("invalid_breakeven_stop_setting")
    fee = fill_price * qty * fee_rate_d
    levels = tuple((dec(p, "take_profit_price"), dec(f, "take_profit_fraction")) for p, f in take_profits)
    position = PaperPosition(
        side=side, entry_price=fill_price, quantity=qty,
        remaining_quantity=qty, stop_loss=stop, take_profits=levels,
        take_profit_filled_quantities=tuple(ZERO for _ in levels),
        entry_fee_remaining=fee,
        margin_usdt=margin,
        initial_margin_usdt=margin,
        leverage=leverage_d,
        risk_profile=profile,
        move_stop_to_breakeven_after_tp1=move_stop_to_breakeven_after_tp1,
    )
    _validate_position(position)
    return position, PaperFill(fill_price, qty, fee, abs(fill_price-entry)*qty, "entry")


def _gross(position: PaperPosition, exit_price: Decimal, quantity: Decimal) -> Decimal:
    direction = ONE if position.side == "long" else Decimal("-1")
    return (exit_price - position.entry_price) * quantity * direction


def _round_quantity_to_step(quantity: Decimal, quantity_step: Any | None) -> Decimal:
    if quantity_step is None:
        return quantity
    step = dec(quantity_step, "quantity_step")
    if step <= ZERO:
        raise PaperTradeError("invalid_quantity_step")
    return (quantity / step).to_integral_value(rounding=ROUND_DOWN) * step


def _can_final_tp_settle_remaining(
    targets: tuple[tuple[Decimal, Decimal], ...],
    *,
    index: int,
    executed_targets: set[int],
    original_quantity: Decimal,
    remaining_quantity: Decimal,
    quantity_step: Any | None,
    min_notional: Decimal | None,
) -> bool:
    """Allow final settlement only after completed legs or multiple min-blocked legs.

    A final target must not bypass an earlier leg that is below amount precision
    or was otherwise executable. Two or more earlier legs may be skipped only
    when each valid rounded partial would independently violate the exchange
    minimum notional.
    """
    if sum((fraction for _, fraction in targets), ZERO) != ONE:
        return False
    pending = [i for i in range(index) if i not in executed_targets]
    if not pending:
        return True
    if min_notional is None or len(pending) < 2:
        return False
    for prior_index in pending:
        prior_target, prior_fraction = targets[prior_index]
        prior_quantity = _round_quantity_to_step(
            min(original_quantity * prior_fraction, remaining_quantity),
            quantity_step,
        )
        if prior_quantity <= ZERO or prior_quantity * prior_target >= min_notional:
            return False
    return True


def update_paper_position(
    position: PaperPosition, *, candle_high: Any, candle_low: Any,
    mark_price: Any, candle_open: Any | None = None,
    fee_rate: Any = "0", exit_slippage_rate: Any = "0",
    renewal_fee: Any = "0",
    force_close: bool = False,
    force_close_quantity: Any | None = None,
    force_close_reason: str = "manual_close",
    quantity_step: Any | None = None,
    min_notional: Any | None = None,
) -> PaperUpdate:
    """Apply one OHLC candle; expiry closes after normal stop/target precedence."""

    _validate_position(position)
    high, low, mark = (dec(candle_high, "candle_high"), dec(candle_low, "candle_low"), dec(mark_price, "mark_price"))
    opening = dec(candle_open, "candle_open") if candle_open is not None else None
    fee_rate_d, slip_rate, renewal = dec(fee_rate, "fee_rate"), dec(exit_slippage_rate, "slippage_rate"), dec(renewal_fee, "renewal_fee")
    if quantity_step is not None and dec(quantity_step, "quantity_step") <= ZERO:
        raise PaperTradeError("invalid_quantity_step")
    minimum_notional = dec(min_notional, "min_notional") if min_notional is not None else None
    if minimum_notional is not None and minimum_notional <= ZERO:
        raise PaperTradeError("invalid_min_notional")
    if (
        low <= ZERO or high < low or not low <= mark <= high
        or (opening is not None and (opening <= ZERO or not low <= opening <= high))
        or fee_rate_d < ZERO or fee_rate_d > MAX_PAPER_FEE_RATE
        or slip_rate < ZERO or slip_rate > MAX_PAPER_SLIPPAGE_RATE or renewal < ZERO
    ):
        raise PaperTradeError("invalid_market_update")
    if force_close_reason not in {"manual_close", "expired"}:
        raise PaperTradeError("invalid_force_close_reason")
    if not force_close and force_close_reason != "manual_close":
        raise PaperTradeError("force_close_reason_requires_force_close")
    if position.closed or position.remaining_quantity == ZERO:
        return PaperUpdate(position, (), ZERO, ZERO, position.realized_gross_pnl-position.realized_fees-position.renewal_fees, position.realized_gross_pnl-position.realized_fees-position.renewal_fees)

    stop_hit = low <= position.stop_loss if position.side == "long" else high >= position.stop_loss
    remaining = position.remaining_quantity
    entry_fee_remaining = position.entry_fee_remaining
    gross_realized = position.realized_gross_pnl
    fees = position.realized_fees
    fills: list[PaperFill] = []
    blocked_exit_reasons: list[str] = []
    executed_targets = set(position.executed_take_profits)
    filled_targets = list(position.take_profit_filled_quantities or tuple(ZERO for _ in position.take_profits))
    stop_loss = position.stop_loss
    breakeven_activated = position.breakeven_activated
    target_hit = any(
        (high >= target if position.side == "long" else low <= target)
        for index, (target, _) in enumerate(position.take_profits)
        if index not in executed_targets
    )
    stop_gap_at_open = opening is not None and (
        (position.side == "long" and opening <= position.stop_loss)
        or (position.side == "short" and opening >= position.stop_loss)
    )
    # OHLC cannot reveal whether the stop or a target was touched first.
    # Only an opening gap through the stop establishes stop-first ordering.
    ambiguous_intrabar = bool(
        not stop_gap_at_open and stop_hit and target_hit
    )

    def close(qty: Decimal, raw_price: Decimal, reason: str) -> None:
        nonlocal remaining, entry_fee_remaining, gross_realized, fees
        qty = _round_quantity_to_step(min(qty, remaining), quantity_step)
        if qty <= ZERO:
            return
        # Take-profit exits represent resting limit orders: they must never
        # receive a worse price than the limit. Keep the target price as a
        # conservative fill; market exits (stop/manual/expiry) retain adverse
        # slippage.
        fill_price = (
            raw_price
            if reason == "take_profit"
            else raw_price * (ONE - slip_rate if position.side == "long" else ONE + slip_rate)
        )
        exit_fee = fill_price * qty * fee_rate_d
        allocated_entry_fee = entry_fee_remaining * (qty / remaining)
        gross_realized += _gross(position, fill_price, qty)
        fees += exit_fee + allocated_entry_fee
        entry_fee_remaining -= allocated_entry_fee
        remaining -= qty
        fills.append(PaperFill(fill_price, qty, exit_fee, abs(fill_price-raw_price)*qty, reason))

    if force_close and force_close_reason == "manual_close":
        close_quantity = remaining if force_close_quantity is None else dec(force_close_quantity, "force_close_quantity")
        if close_quantity <= ZERO or close_quantity > remaining:
            raise PaperTradeError("invalid_force_close_quantity")
        close(close_quantity, mark, "manual_close")
    elif ambiguous_intrabar:
        # Do not fabricate an intrabar ordering from OHLC extremes. Keep the
        # position open and record the ambiguity. At the hard expiry boundary,
        # close only as an explicit expiry at candle close, never as a guessed SL.
        if force_close and force_close_reason == "expired":
            close(remaining, mark, "expired")
    elif position.stop_triggered:
        # A stop already triggered by a live quote remains a market-exit
        # obligation. Candle OHLC cannot safely replace its pending depth fill.
        if force_close and force_close_reason == "expired":
            close(remaining, mark, "expired")
    elif stop_hit:
        # A stop-market order cannot be filled at the stop price after a gap
        # through it. Use the candle open when it is already beyond the stop;
        # otherwise the stop level remains the conservative trigger price.
        stop_fill_price = opening if stop_gap_at_open else position.stop_loss
        close(remaining, stop_fill_price, "stop_loss")
    else:
        for index, (target, fraction) in enumerate(position.take_profits):
            if index in executed_targets:
                continue
            touched = high >= target if position.side == "long" else low <= target
            if touched and remaining > ZERO:
                remaining_fraction = sum(
                    (part for i, (_, part) in enumerate(position.take_profits) if i not in executed_targets and i >= index),
                    ZERO,
                )
                final_settlement = (
                    remaining_fraction == fraction
                    and _can_final_tp_settle_remaining(
                        position.take_profits,
                        index=index,
                        executed_targets=executed_targets,
                        original_quantity=position.quantity,
                        remaining_quantity=remaining,
                        quantity_step=quantity_step,
                        min_notional=minimum_notional,
                    )
                )
                planned_total_quantity = _round_quantity_to_step(
                    min(position.quantity * fraction, position.quantity), quantity_step
                )
                target_quantity = max(ZERO, planned_total_quantity - filled_targets[index])
                target_quantity = min(target_quantity, remaining)
                if final_settlement:
                    target_quantity = remaining
                target_quantity = _round_quantity_to_step(target_quantity, quantity_step)
                if target_quantity > ZERO:
                    if (
                        minimum_notional is not None and not final_settlement
                        and target * planned_total_quantity < minimum_notional
                    ):
                        if "target_quantity_below_exchange_minimum" not in blocked_exit_reasons:
                            blocked_exit_reasons.append("target_quantity_below_exchange_minimum")
                    else:
                        close(target_quantity, target, "take_profit")
                        filled_targets[index] += target_quantity
                        if final_settlement or filled_targets[index] >= planned_total_quantity:
                            executed_targets.add(index)
        # At the exchange's maximum position age, preserve normal stop/TP
        # precedence, then close any residual quantity at the latest mark.
        if force_close and force_close_reason == "expired" and remaining > ZERO:
            close(remaining, mark, "expired")
    if (
        not force_close
        and not stop_hit
        and not ambiguous_intrabar
        and position.move_stop_to_breakeven_after_tp1
        and not breakeven_activated
        and 0 in executed_targets
        and remaining > ZERO
    ):
        realized_net = gross_realized - fees - position.renewal_fees - renewal
        if position.side == "long":
            denominator = remaining * (ONE - slip_rate) * (ONE - fee_rate_d)
            numerator = position.entry_price * remaining + entry_fee_remaining - realized_net
            candidate_stop = numerator / denominator if denominator > ZERO else position.entry_price
            stop_loss = max(position.entry_price, candidate_stop)
            remaining_targets = [
                target for index, (target, _) in enumerate(position.take_profits)
                if index not in executed_targets
            ]
            if remaining_targets and stop_loss >= min(remaining_targets):
                stop_loss = position.entry_price
        else:
            denominator = remaining * (ONE + slip_rate) * (ONE + fee_rate_d)
            numerator = position.entry_price * remaining - entry_fee_remaining + realized_net
            candidate_stop = numerator / denominator if denominator > ZERO else position.entry_price
            stop_loss = (
                min(position.entry_price, candidate_stop)
                if candidate_stop > ZERO
                else position.entry_price
            )
            remaining_targets = [
                target for index, (target, _) in enumerate(position.take_profits)
                if index not in executed_targets
            ]
            if remaining_targets and stop_loss <= max(remaining_targets):
                stop_loss = position.entry_price
        breakeven_activated = True

    updated = PaperPosition(
        side=position.side, entry_price=position.entry_price, quantity=position.quantity,
        remaining_quantity=remaining, stop_loss=stop_loss,
        take_profits=position.take_profits, entry_fee_remaining=entry_fee_remaining,
        realized_gross_pnl=gross_realized, realized_fees=fees,
        renewal_fees=position.renewal_fees + renewal, closed=remaining == ZERO,
        executed_take_profits=tuple(sorted(executed_targets)),
        take_profit_filled_quantities=tuple(filled_targets),
        # Release margin in proportion to the quantity actually closed.
        # position.margin_usdt is the currently committed margin, so applying
        # the remaining-quantity ratio also composes correctly across updates.
        margin_usdt=(
            position.margin_usdt * (remaining / position.remaining_quantity)
            if position.remaining_quantity > ZERO else ZERO
        ),
        initial_margin_usdt=position.initial_margin_usdt or position.margin_usdt,
        leverage=position.leverage,
        risk_profile=position.risk_profile,
        move_stop_to_breakeven_after_tp1=position.move_stop_to_breakeven_after_tp1,
        breakeven_activated=breakeven_activated,
        # A candle that crossed the stop but also touched a target is
        # ambiguous; conservatively latch the stop obligation for the next
        # exchange quote rather than guessing which intrabar event came first.
        stop_triggered=(
            position.stop_triggered or (not force_close and stop_hit and remaining > ZERO)
        ),
    )
    unrealized = _gross(updated, mark, remaining)
    estimated_exit_price = mark * (ONE - slip_rate if position.side == "long" else ONE + slip_rate)
    exit_fee_estimate = estimated_exit_price * remaining * fee_rate_d
    exit_slippage_estimate = abs(estimated_exit_price - mark) * remaining
    net_realized = gross_realized - fees - updated.renewal_fees
    # The still-open position is marked net of its paid entry fee, estimated
    # exit fee and adverse exit slippage. The mark-price gross PnL stays separate.
    net_equity = (
        net_realized + unrealized - exit_fee_estimate
        - exit_slippage_estimate - updated.entry_fee_remaining
    )
    return PaperUpdate(
        updated, tuple(fills), unrealized, exit_fee_estimate,
        net_realized, net_equity, exit_slippage_estimate, ambiguous_intrabar,
        tuple(blocked_exit_reasons),
    )

def apply_quote_exit_fill(
    position: PaperPosition,
    *,
    fill_price: Any,
    fill_quantity: Any,
    reason: str,
    mark_price: Any,
    fee_rate: Any = "0",
    exit_slippage_rate: Any = "0",
    reference_mid: Any | None = None,
    target_index: int | None = None,
    quantity_step: Any | None = None,
    min_notional: Any | None = None,
) -> PaperUpdate:
    """Apply one observed order-book fill to a paper position.

    The supplied fill price is already the depth-walk VWAP. Do not apply a
    second market-impact adjustment to it. exit_slippage_rate estimates only
    the cost of closing the still-open remainder at the mark.
    """
    _validate_position(position)
    price = dec(fill_price, "quote_fill_price")
    quantity = dec(fill_quantity, "quote_fill_quantity")
    mark = dec(mark_price, "quote_mark_price")
    fee_rate_d = dec(fee_rate, "fee_rate")
    slip_rate = dec(exit_slippage_rate, "slippage_rate")
    mid = dec(reference_mid, "reference_mid") if reference_mid is not None else price
    if quantity_step is not None and dec(quantity_step, "quantity_step") <= ZERO:
        raise PaperTradeError("invalid_quantity_step")
    minimum_notional = dec(min_notional, "min_notional") if min_notional is not None else None
    if minimum_notional is not None and minimum_notional <= ZERO:
        raise PaperTradeError("invalid_min_notional")
    if (
        position.closed or position.remaining_quantity <= ZERO
        or price <= ZERO or mark <= ZERO or mid <= ZERO
        or quantity <= ZERO or quantity > position.remaining_quantity
        or fee_rate_d < ZERO or fee_rate_d > MAX_PAPER_FEE_RATE
        or slip_rate < ZERO or slip_rate > MAX_PAPER_SLIPPAGE_RATE
        or reason not in {"stop_loss", "take_profit"}
    ):
        raise PaperTradeError("invalid_quote_exit_fill")
    if quantity_step is not None and _round_quantity_to_step(quantity, quantity_step) != quantity:
        raise PaperTradeError("quote_fill_quantity_not_aligned_to_market_step")
    executed = set(position.executed_take_profits)
    filled_targets = list(position.take_profit_filled_quantities or tuple(ZERO for _ in position.take_profits))
    if reason == "take_profit":
        if (
            isinstance(target_index, bool) or not isinstance(target_index, int)
            or target_index < 0 or target_index >= len(position.take_profits)
            or target_index in executed
        ):
            raise PaperTradeError("invalid_quote_take_profit_index")
        target_price, fraction = position.take_profits[target_index]
        remaining_fraction = sum(
            (part for i, (_, part) in enumerate(position.take_profits) if i not in executed and i >= target_index),
            ZERO,
        )
        final_settlement = (
            remaining_fraction == fraction
            and _can_final_tp_settle_remaining(
                position.take_profits,
                index=target_index,
                executed_targets=executed,
                original_quantity=position.quantity,
                remaining_quantity=position.remaining_quantity,
                quantity_step=quantity_step,
                min_notional=minimum_notional,
            )
        )
        planned_total_quantity = _round_quantity_to_step(
            min(position.quantity * fraction, position.quantity), quantity_step
        )
        planned_quantity = max(ZERO, planned_total_quantity - filled_targets[target_index])
        planned_quantity = min(planned_quantity, position.remaining_quantity)
        if final_settlement:
            planned_quantity = position.remaining_quantity
        planned_quantity = _round_quantity_to_step(planned_quantity, quantity_step)
        if quantity > planned_quantity:
            raise PaperTradeError("quote_take_profit_fill_exceeds_remaining_target")
        if (
            minimum_notional is not None and not final_settlement
            and target_price * planned_total_quantity < minimum_notional
        ):
            raise PaperTradeError("quote_take_profit_below_exchange_minimum")
        if position.side == "long" and price < target_price:
            raise PaperTradeError("quote_take_profit_below_limit")
        if position.side == "short" and price > target_price:
            raise PaperTradeError("quote_take_profit_above_limit")
        filled_targets[target_index] += quantity
        if (final_settlement and quantity == position.remaining_quantity) or filled_targets[target_index] >= planned_total_quantity:
            executed.add(target_index)
    elif target_index is not None:
        raise PaperTradeError("stop_fill_cannot_have_target_index")
    elif (
        minimum_notional is not None
        and quantity < position.remaining_quantity
        and price * quantity < minimum_notional
    ):
        raise PaperTradeError("quote_stop_partial_below_exchange_minimum")

    remaining_before = position.remaining_quantity
    remaining = remaining_before - quantity
    allocated_entry_fee = position.entry_fee_remaining * (quantity / remaining_before)
    exit_fee = price * quantity * fee_rate_d
    direction = ONE if position.side == "long" else Decimal("-1")
    gross_delta = (price - position.entry_price) * quantity * direction
    gross_realized = position.realized_gross_pnl + gross_delta
    realized_fees = position.realized_fees + exit_fee + allocated_entry_fee
    entry_fee_remaining = position.entry_fee_remaining - allocated_entry_fee
    margin_remaining = position.margin_usdt * (remaining / remaining_before)
    stop_loss = position.stop_loss
    breakeven_activated = position.breakeven_activated
    if (
        reason == "take_profit" and target_index == 0
        and 0 in executed
        and position.move_stop_to_breakeven_after_tp1
        and not breakeven_activated and remaining > ZERO
    ):
        realized_net = gross_realized - realized_fees - position.renewal_fees
        if position.side == "long":
            denominator = remaining * (ONE - slip_rate) * (ONE - fee_rate_d)
            numerator = position.entry_price * remaining + entry_fee_remaining - realized_net
            candidate = numerator / denominator if denominator > ZERO else position.entry_price
            stop_loss = max(position.entry_price, candidate)
            later_targets = [p for i, (p, _) in enumerate(position.take_profits) if i not in executed]
            if later_targets and stop_loss >= min(later_targets):
                stop_loss = position.entry_price
        else:
            denominator = remaining * (ONE + slip_rate) * (ONE + fee_rate_d)
            numerator = position.entry_price * remaining - entry_fee_remaining + realized_net
            candidate = numerator / denominator if denominator > ZERO else position.entry_price
            stop_loss = min(position.entry_price, candidate) if candidate > ZERO else position.entry_price
            later_targets = [p for i, (p, _) in enumerate(position.take_profits) if i not in executed]
            if later_targets and stop_loss <= max(later_targets):
                stop_loss = position.entry_price
        breakeven_activated = True

    updated = PaperPosition(
        side=position.side, entry_price=position.entry_price,
        quantity=position.quantity, remaining_quantity=remaining,
        stop_loss=stop_loss, take_profits=position.take_profits,
        entry_fee_remaining=entry_fee_remaining,
        realized_gross_pnl=gross_realized, realized_fees=realized_fees,
        renewal_fees=position.renewal_fees, closed=remaining == ZERO,
        executed_take_profits=tuple(sorted(executed)),
        take_profit_filled_quantities=tuple(filled_targets),
        margin_usdt=margin_remaining,
        initial_margin_usdt=position.initial_margin_usdt or position.margin_usdt,
        leverage=position.leverage, risk_profile=position.risk_profile,
        move_stop_to_breakeven_after_tp1=position.move_stop_to_breakeven_after_tp1,
        breakeven_activated=breakeven_activated,
        stop_triggered=(
            (reason == "stop_loss" or position.stop_triggered) and remaining > ZERO
        ),
    )
    unrealized = _gross(updated, mark, remaining)
    estimated_exit_price = mark * (ONE - slip_rate if position.side == "long" else ONE + slip_rate)
    exit_fee_estimate = estimated_exit_price * remaining * fee_rate_d
    exit_slippage_estimate = abs(estimated_exit_price - mark) * remaining
    net_realized = gross_realized - realized_fees - updated.renewal_fees
    net_equity = (
        net_realized + unrealized - exit_fee_estimate
        - exit_slippage_estimate - updated.entry_fee_remaining
    )
    fill = PaperFill(
        price=price, quantity=quantity, fee=exit_fee,
        slippage=abs(price - mid) * quantity, reason=reason,
    )
    return PaperUpdate(
        updated, (fill,), unrealized, exit_fee_estimate,
        net_realized, net_equity, exit_slippage_estimate, False,
    )

