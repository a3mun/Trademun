"""Fail-closed reconciliation of one Nobitex margin entry order to its position."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


class MainOrderReconciliationError(ValueError):
    """Stable reconciliation error code."""


_CURRENCY_ALIASES = {
    "BTC": {"btc", "bitcoin"},
    "ETH": {"eth", "ethereum"},
    "SOL": {"sol", "solana"},
    "XRP": {"xrp", "ripple"},
    "BNB": {"bnb", "binancecoin"},
    "DOGE": {"doge", "dogecoin"},
    "XAUT": {"xaut", "tether gold"},
    "USDT": {"usdt", "tether"},
}


def _positive_decimal(value: Any, code: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise MainOrderReconciliationError(code)
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainOrderReconciliationError(code) from exc
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0):
        raise MainOrderReconciliationError(code)
    return result


def _timestamp(value: Any, code: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise MainOrderReconciliationError(code)
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise MainOrderReconciliationError(code) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise MainOrderReconciliationError(code)
    return parsed.astimezone(timezone.utc)


def _currency_matches(actual: Any, expected: str) -> bool:
    if not isinstance(actual, str) or not actual.strip():
        return False
    token = actual.strip().lower()
    aliases = _CURRENCY_ALIASES.get(expected.upper(), {expected.lower()})
    return token in aliases


def reconcile_margin_entry_position(
    *,
    exchange_order_id: int,
    order: dict[str, Any],
    positions: list[dict[str, Any]],
    market_symbol: str,
    direction: str,
    submitted_at: datetime,
    max_created_at_delta_seconds: int = 2,
) -> dict[str, Any]:
    """Associate only one uniquely matching position; never guess from amount alone."""
    if isinstance(exchange_order_id, bool) or not isinstance(exchange_order_id, int) or exchange_order_id <= 0:
        raise MainOrderReconciliationError("invalid_exchange_order_id")
    if not isinstance(order, dict):
        raise MainOrderReconciliationError("invalid_exchange_order")
    if not isinstance(positions, list) or any(not isinstance(row, dict) for row in positions):
        raise MainOrderReconciliationError("invalid_position_snapshot")
    if not isinstance(market_symbol, str) or not market_symbol.endswith("USDT") or len(market_symbol) <= 4:
        raise MainOrderReconciliationError("unsupported_market_symbol")
    side = {"long": "buy", "short": "sell"}.get(str(direction or "").lower())
    if side is None:
        raise MainOrderReconciliationError("invalid_direction")
    if isinstance(max_created_at_delta_seconds, bool) or not isinstance(max_created_at_delta_seconds, int) or not 0 <= max_created_at_delta_seconds <= 30:
        raise MainOrderReconciliationError("invalid_reconciliation_window")

    raw_order_id = order.get("id")
    if isinstance(raw_order_id, bool):
        raise MainOrderReconciliationError("invalid_exchange_order_id")
    try:
        order_id = int(raw_order_id)
    except (TypeError, ValueError, OverflowError):
        raise MainOrderReconciliationError("invalid_exchange_order_id") from None
    if str(order_id) != str(raw_order_id).strip() or order_id <= 0:
        raise MainOrderReconciliationError("invalid_exchange_order_id")
    if order_id != exchange_order_id:
        raise MainOrderReconciliationError("exchange_order_id_mismatch")
    if str(order.get("tradeType") or "").strip().lower() != "margin":
        raise MainOrderReconciliationError("order_is_not_margin")
    if str(order.get("type") or "").strip().lower() != side:
        raise MainOrderReconciliationError("exchange_order_side_mismatch")
    order_side = str(order.get("side") or "").strip().lower()
    if order_side != "open":
        raise MainOrderReconciliationError("exchange_order_is_not_entry")

    order_status = str(order.get("status") or "").strip().lower()
    if order_status not in {"new", "active", "done", "canceled"}:
        return {"state": "order_status_unresolved", "position_id": None, "matched_amount": None}
    matched_amount = _positive_decimal(
        order.get("matchedAmount"), "invalid_matched_amount", allow_zero=True
    )
    order_amount = _positive_decimal(order.get("amount"), "invalid_order_amount")
    if matched_amount > order_amount:
        raise MainOrderReconciliationError("matched_amount_exceeds_order_amount")
    if matched_amount == 0:
        if order_status == "canceled":
            return {
                "state": "entry_canceled_unfilled",
                "position_id": None,
                "matched_amount": "0",
                "order_status": order_status,
                "terminal": True,
                "place_protective_oco": False,
            }
        return {
            "state": "awaiting_fill",
            "position_id": None,
            "matched_amount": "0",
            "order_status": order_status,
        }
    remaining_amount = order_amount - matched_amount
    if order_status in {"new", "active"} and remaining_amount > 0:
        # Do not associate/protect a partial position while the entry order can
        # still add exposure. Reconcile again after the exchange order is terminal.
        return {
            "state": "entry_order_remainder_open",
            "position_id": None,
            "matched_amount": format(matched_amount, "f"),
            "remaining_amount": format(remaining_amount, "f"),
            "order_status": order_status,
        }

    order_created_at = _timestamp(order.get("created_at"), "order_created_at_unavailable")
    if (
        not isinstance(submitted_at, datetime)
        or submitted_at.tzinfo is None
        or submitted_at.utcoffset() is None
    ):
        raise MainOrderReconciliationError("submitted_at_unavailable")
    expected_created_at = submitted_at.astimezone(timezone.utc)
    if abs((order_created_at - expected_created_at).total_seconds()) > 60:
        return {"state": "order_timestamp_mismatch", "position_id": None, "matched_amount": format(matched_amount, "f")}

    base_currency = market_symbol[:-4]
    quote_currency = "USDT"
    order_leverage = _positive_decimal(order.get("leverage"), "order_leverage_unavailable")
    candidates: list[dict[str, Any]] = []
    market_side_candidates: list[dict[str, Any]] = []

    for position in positions:
        if (
            not _currency_matches(position.get("srcCurrency"), base_currency)
            or not _currency_matches(position.get("dstCurrency"), quote_currency)
            or str(position.get("side") or "").strip().lower() != side
        ):
            continue
        market_side_candidates.append(position)
        try:
            position_created_at = _timestamp(position.get("createdAt"), "position_created_at_unavailable")
            position_leverage = _positive_decimal(position.get("leverage"), "position_leverage_unavailable")
        except MainOrderReconciliationError:
            continue
        if (
            abs((position_created_at - order_created_at).total_seconds()) <= max_created_at_delta_seconds
            and position_leverage == order_leverage
        ):
            candidates.append(position)

    if len(candidates) > 1:
        return {
            "state": "position_match_ambiguous",
            "position_id": None,
            "matched_amount": format(matched_amount, "f"),
            "candidate_count": len(candidates),
        }
    if not candidates:
        return {
            "state": "position_not_yet_visible" if market_side_candidates else "position_not_found",
            "position_id": None,
            "matched_amount": format(matched_amount, "f"),
            "candidate_count": 0,
        }

    position = candidates[0]
    raw_position_id = position.get("id")
    if isinstance(raw_position_id, bool):
        raise MainOrderReconciliationError("invalid_exchange_position_id")
    try:
        position_id = int(raw_position_id)
    except (TypeError, ValueError, OverflowError):
        raise MainOrderReconciliationError("invalid_exchange_position_id") from None
    if str(position_id) != str(raw_position_id).strip() or position_id <= 0:
        raise MainOrderReconciliationError("invalid_exchange_position_id")
    position_status = str(position.get("status") or "").strip().lower()
    if position_status == "open":
        state = "position_open_unprotected"
    elif position_status in {"closed", "liquidated", "expired"}:
        state = "position_closed_pre_protection"
    else:
        state = "position_status_unresolved"
    return {
        "state": state,
        "position_id": position_id,
        "matched_amount": format(matched_amount, "f"),
        "order_status": order_status,
        "position_status": position_status,
        "position_created_at": position["createdAt"],
        "position_opened_at": position.get("openedAt"),
    }
