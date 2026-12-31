"""Read-only Nobitex order-book snapshot and conservative depth-walk simulator.

This adapter has no credential or order-submission path. It provides an observed
snapshot for paper execution research; it does not model queue priority or fills
that depend on order-book changes after observation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable


ZERO = Decimal("0")


class PaperOrderBookError(ValueError):
    """Missing, malformed, or insufficient order-book data."""


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperOrderBookError(f"invalid_{field}") from exc
    if not number.is_finite() or (positive and number <= ZERO):
        raise PaperOrderBookError(f"invalid_{field}")
    return number


@dataclass(frozen=True)
class PaperOrderBookSnapshot:
    ticker: str
    source: str
    observed_at: datetime
    best_bid: Decimal
    best_ask: Decimal
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    spread_pct: Decimal
    last_trade_price: Decimal | None = None

    @property
    def mid(self) -> Decimal:
        return (self.best_bid + self.best_ask) / Decimal("2")


@dataclass(frozen=True)
class PaperDepthFill:
    side: str
    requested_quantity: Decimal
    filled_quantity: Decimal
    unfilled_quantity: Decimal
    quote_notional: Decimal
    average_price: Decimal | None
    slippage_pct_vs_mid: Decimal | None
    levels_consumed: int
    complete: bool


@dataclass(frozen=True)
class PaperQuoteExit:
    reason: str | None
    target_index: int | None
    depth_fill: PaperDepthFill | None
    ambiguous: bool = False
    blocked: bool = False
    blocked_reason: str | None = None


def _levels(raw: Any, field: str) -> tuple[tuple[Decimal, Decimal], ...]:
    if not isinstance(raw, list) or not raw or len(raw) > 100:
        raise PaperOrderBookError(f"invalid_{field}")
    parsed: list[tuple[Decimal, Decimal]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise PaperOrderBookError(f"invalid_{field}")
        price = _decimal(item.get("price"), f"{field}_price", positive=True)
        quantity = _decimal(item.get("quantity"), f"{field}_quantity", positive=True)
        parsed.append((price, quantity))
    return tuple(parsed)


def build_paper_orderbook_snapshot(
    ticker: str,
    payload: Any,
    *,
    observed_at: datetime | None = None,
) -> PaperOrderBookSnapshot:
    symbol = str(ticker or "").strip().upper()
    if not symbol or len(symbol) > 32:
        raise PaperOrderBookError("invalid_ticker")
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        raise PaperOrderBookError("orderbook_unavailable")
    if str(payload.get("source") or "").lower() != "nobitex":
        raise PaperOrderBookError("orderbook_wrong_source")

    bids = _levels(payload.get("bids"), "bids")
    asks = _levels(payload.get("asks"), "asks")
    if any(bids[i][0] < bids[i + 1][0] for i in range(len(bids) - 1)):
        raise PaperOrderBookError("bids_not_sorted")
    if any(asks[i][0] > asks[i + 1][0] for i in range(len(asks) - 1)):
        raise PaperOrderBookError("asks_not_sorted")

    best_bid = _decimal(payload.get("best_bid"), "best_bid", positive=True)
    best_ask = _decimal(payload.get("best_ask"), "best_ask", positive=True)
    if best_bid >= best_ask or bids[0][0] != best_bid or asks[0][0] != best_ask:
        raise PaperOrderBookError("crossed_or_inconsistent_orderbook")

    observed = observed_at or datetime.now(timezone.utc)
    if observed.tzinfo is None or observed.utcoffset() is None:
        raise PaperOrderBookError("timezone_aware_observation_required")
    observed = observed.astimezone(timezone.utc)
    mid = (best_bid + best_ask) / Decimal("2")
    spread_pct = (best_ask - best_bid) / mid * Decimal("100")
    raw_last_trade = payload.get("last_trade_price")
    last_trade_price = None
    if raw_last_trade is not None:
        try:
            last_trade_price = _decimal(
                raw_last_trade,
                "last_trade_price",
                positive=True,
            )
        except PaperOrderBookError:
            # Last trade is optional for generic depth simulation; live OCO
            # installation separately fails closed when it is unavailable.
            last_trade_price = None
    return PaperOrderBookSnapshot(
        ticker=symbol,
        source="nobitex",
        observed_at=observed,
        best_bid=best_bid,
        best_ask=best_ask,
        bids=bids,
        asks=asks,
        spread_pct=spread_pct,
        last_trade_price=last_trade_price,
    )


def fetch_nobitex_paper_orderbook(
    ticker: str,
    *,
    depth: int = 10,
) -> PaperOrderBookSnapshot:
    """Fetch a fresh normalized Nobitex book through Trademun's shared fetcher."""
    if not 5 <= depth <= 100:
        raise PaperOrderBookError("invalid_orderbook_depth")
    from core.orderbook import get_orderbook

    # Use Nobitex's exchange-side lastUpdate (Unix milliseconds). The
    # normalized general-purpose order-book adapter must preserve this field;
    # request-start/receipt time is not proof that the exchange snapshot is fresh.
    payload = get_orderbook(ticker, "nobitex", depth=depth)
    if not isinstance(payload, dict):
        raise PaperOrderBookError("orderbook_unavailable")
    raw_update = payload.get("last_update")
    try:
        update_ms = Decimal(str(raw_update))
        if not update_ms.is_finite() or update_ms <= 0:
            raise InvalidOperation
        observed_at = datetime.fromtimestamp(
            float(update_ms / Decimal("1000")), tz=timezone.utc
        )
    except (InvalidOperation, TypeError, ValueError, OverflowError, OSError):
        raise PaperOrderBookError("exchange_orderbook_timestamp_missing_or_invalid") from None
    current = datetime.now(timezone.utc)
    if observed_at > current:
        raise PaperOrderBookError("exchange_orderbook_timestamp_in_future")
    return build_paper_orderbook_snapshot(
        ticker, payload, observed_at=observed_at
    )


def _round_quantity_to_step(quantity: Decimal, quantity_step: Any | None) -> Decimal:
    if quantity_step is None:
        return quantity
    step = _decimal(quantity_step, "quantity_step", positive=True)
    rounded = (quantity / step).to_integral_value(rounding="ROUND_DOWN") * step
    return rounded


def simulate_depth_fill(
    snapshot: PaperOrderBookSnapshot,
    *,
    side: str,
    quantity: Any,
    limit_price: Any | None = None,
    quantity_step: Any | None = None,
) -> PaperDepthFill:
    """Walk visible asks for a buy or bids for a sell; partial depth stays explicit."""
    direction = str(side or "").strip().lower()
    if direction not in {"buy", "sell"}:
        raise PaperOrderBookError("invalid_order_side")
    requested_raw = _decimal(quantity, "requested_quantity", positive=True)
    requested = _round_quantity_to_step(requested_raw, quantity_step)
    if requested <= ZERO:
        raise PaperOrderBookError("quantity_below_market_precision")
    levels: Iterable[tuple[Decimal, Decimal]] = (
        snapshot.asks if direction == "buy" else snapshot.bids
    )
    price_limit = _decimal(limit_price, "limit_price", positive=True) if limit_price is not None else None
    if price_limit is not None:
        levels = tuple(
            (price, available) for price, available in levels
            if (price >= price_limit if direction == "sell" else price <= price_limit)
        )
    remaining = requested
    filled = ZERO
    quote = ZERO
    consumed = 0
    for price, available in levels:
        if remaining <= ZERO:
            break
        take = min(remaining, available)
        filled += take
        quote += take * price
        remaining -= take
        consumed += 1

    # A depth level can expose a fractional amount that is not exchange-valid.
    # Round the aggregate fill down, then re-walk to that exact valid quantity
    # so both VWAP and booked quantity describe the same executable amount.
    if quantity_step is not None and filled > ZERO:
        rounded_filled = _round_quantity_to_step(filled, quantity_step)
        if rounded_filled != filled:
            remaining = rounded_filled
            filled = ZERO
            quote = ZERO
            consumed = 0
            for price, available in levels:
                if remaining <= ZERO:
                    break
                take = min(remaining, available)
                filled += take
                quote += take * price
                remaining -= take
                consumed += 1
            remaining = requested - filled
    average = quote / filled if filled > ZERO else None
    slippage = (
        abs(average - snapshot.mid) / snapshot.mid * Decimal("100")
        if average is not None else None
    )
    return PaperDepthFill(
        side=direction,
        requested_quantity=requested,
        filled_quantity=filled,
        unfilled_quantity=remaining,
        quote_notional=quote,
        average_price=average,
        slippage_pct_vs_mid=slippage,
        levels_consumed=consumed,
        complete=remaining == ZERO,
    )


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
    """Do not let the last TP bypass precision or executable intermediate legs."""
    if sum((fraction for _, fraction in targets), ZERO) != Decimal("1"):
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


def evaluate_nobitex_quote_exit(
    snapshot: PaperOrderBookSnapshot,
    *,
    side: str,
    remaining_quantity: Any,
    original_quantity: Any,
    stop_loss: Any,
    take_profits: Iterable[tuple[Any, Any]],
    executed_take_profits: Iterable[int] = (),
    take_profit_filled_quantities: Iterable[Any] = (),
    last_trade_price: Any | None = None,
    stop_already_triggered: bool = False,
    quantity_step: Any | None = None,
    min_notional: Any | None = None,
) -> PaperQuoteExit:
    """Evaluate one fresh quote against executable depth without inventing fills.

    Stop and take-profit triggers use the executable opposing best price.
    A fresh exchange last trade may also corroborate a stop trigger. All fills
    are still limited to observed opposing-side depth.
    """
    direction = str(side or "").strip().lower()
    if direction not in {"long", "short"}:
        raise PaperOrderBookError("invalid_position_side")
    if not isinstance(stop_already_triggered, bool):
        raise PaperOrderBookError("invalid_stop_trigger_state")
    remaining = _decimal(remaining_quantity, "remaining_quantity", positive=True)
    original = _decimal(original_quantity, "original_quantity", positive=True)
    if remaining > original:
        raise PaperOrderBookError("remaining_quantity_exceeds_original")
    stop = _decimal(stop_loss, "stop_loss", positive=True)
    trade = (
        _decimal(last_trade_price, "last_trade_price", positive=True)
        if last_trade_price is not None else None
    )
    minimum = _decimal(min_notional, "min_notional", positive=True) if min_notional is not None else None
    targets = tuple(
        (_decimal(price, "take_profit_price", positive=True),
         _decimal(fraction, "take_profit_fraction", positive=True))
        for price, fraction in take_profits
    )
    if any(fraction > 1 for _, fraction in targets) or sum((fraction for _, fraction in targets), ZERO) > 1:
        raise PaperOrderBookError("invalid_take_profit_fraction")
    completed = set(executed_take_profits)
    if any(isinstance(i, bool) or not isinstance(i, int) or i < 0 or i >= len(targets) for i in completed):
        raise PaperOrderBookError("invalid_executed_take_profit_index")
    raw_filled = tuple(take_profit_filled_quantities)
    if raw_filled and len(raw_filled) != len(targets):
        raise PaperOrderBookError("invalid_take_profit_fill_ledger")
    filled = tuple(_decimal(value, "take_profit_filled_quantity") for value in (raw_filled or tuple(ZERO for _ in targets)))
    if any(value < ZERO or value > original for value in filled):
        raise PaperOrderBookError("invalid_take_profit_fill_ledger")

    exit_side = "sell" if direction == "long" else "buy"
    executable_best = snapshot.best_bid if direction == "long" else snapshot.best_ask
    # The opposing best quote is the price at which this position can actually
    # exit. It remains valid stop evidence when the trade stream is quiet or
    # stale, provided the caller supplied a fresh exchange-timestamped book.
    book_stop_hit = (
        executable_best <= stop if direction == "long" else executable_best >= stop
    )
    trade_stop_hit = (
        trade is not None
        and (trade <= stop if direction == "long" else trade >= stop)
    )
    stop_hit = stop_already_triggered or book_stop_hit or trade_stop_hit
    target_hit = any(
        (executable_best >= price if direction == "long" else executable_best <= price)
        for index, (price, _) in enumerate(targets) if index not in completed
    )
    # Once a stop has triggered and been latched, a later rebound through a
    # target must not cancel the outstanding stop obligation.
    if stop_hit and target_hit and not stop_already_triggered:
        return PaperQuoteExit(None, None, None, ambiguous=True)

    if stop_hit:
        depth = simulate_depth_fill(
            snapshot, side=exit_side, quantity=remaining, quantity_step=quantity_step,
        )
        if (
            minimum is not None
            and ZERO < depth.filled_quantity < remaining
            and depth.quote_notional < minimum
        ):
            return PaperQuoteExit(
                "stop_loss", None, depth, blocked=True,
                blocked_reason="stop_partial_below_exchange_minimum",
            )
        return PaperQuoteExit("stop_loss", None, depth)

    blocked_decision: PaperQuoteExit | None = None
    for index, (target, fraction) in enumerate(targets):
        if index in completed:
            continue
        touched = executable_best >= target if direction == "long" else executable_best <= target
        if not touched:
            continue
        remaining_fraction = sum(
            (part for i, (_, part) in enumerate(targets) if i not in completed and i >= index),
            ZERO,
        )
        planned_total = _round_quantity_to_step(min(original * fraction, original), quantity_step)
        planned = max(ZERO, planned_total - filled[index])
        planned = min(planned, remaining)
        # The final TP leg absorbs any sub-step residual left by earlier
        # rounded partial targets, so a fully allocated ladder does not strand dust.
        final_settlement = (
            remaining_fraction == fraction
            and _can_final_tp_settle_remaining(
                targets,
                index=index,
                executed_targets=completed,
                original_quantity=original,
                remaining_quantity=remaining,
                quantity_step=quantity_step,
                min_notional=minimum,
            )
        )
        if final_settlement:
            planned = remaining
        planned = _round_quantity_to_step(planned, quantity_step)
        if planned <= ZERO:
            blocked_decision = PaperQuoteExit(
                None, index, None, blocked=True,
                blocked_reason="target_quantity_below_amount_precision",
            )
            continue
        # Nobitex permits a below-minimum amount only for final position
        # settlement; intermediate partial settlements must meet min notional.
        if minimum is not None and not final_settlement and planned * target < minimum:
            blocked_decision = PaperQuoteExit(
                None, index, None, blocked=True,
                blocked_reason="target_quantity_below_exchange_minimum",
            )
            continue
        depth = simulate_depth_fill(
            snapshot, side=exit_side, quantity=planned, limit_price=target,
            quantity_step=quantity_step,
        )
        # Partial visible liquidity is a real partial fill. Persist its exact
        # residual per target and retry it against later exchange snapshots.
        if depth.filled_quantity <= ZERO:
            blocked_decision = PaperQuoteExit(
                None, index, depth, blocked=True,
                blocked_reason="no_executable_target_depth",
            )
            continue
        return PaperQuoteExit("take_profit", index, depth)
    return blocked_decision or PaperQuoteExit(None, None, None)
