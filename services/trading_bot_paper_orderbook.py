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
    return PaperOrderBookSnapshot(
        ticker=symbol,
        source="nobitex",
        observed_at=observed,
        best_bid=best_bid,
        best_ask=best_ask,
        bids=bids,
        asks=asks,
        spread_pct=spread_pct,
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

    payload = get_orderbook(ticker, "nobitex", depth=depth)
    observed_at = datetime.now(timezone.utc)
    return build_paper_orderbook_snapshot(ticker, payload, observed_at=observed_at)


def simulate_depth_fill(
    snapshot: PaperOrderBookSnapshot,
    *,
    side: str,
    quantity: Any,
) -> PaperDepthFill:
    """Walk visible asks for a buy or bids for a sell; partial depth stays explicit."""
    direction = str(side or "").strip().lower()
    if direction not in {"buy", "sell"}:
        raise PaperOrderBookError("invalid_order_side")
    requested = _decimal(quantity, "requested_quantity", positive=True)
    levels: Iterable[tuple[Decimal, Decimal]] = (
        snapshot.asks if direction == "buy" else snapshot.bids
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
