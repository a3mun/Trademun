"""Read-only Nobitex snapshot adapters for Main/Live preflight and Dry-Run.

Pure, side-effect-free normalization helpers with zero network calls and zero
order submission logic. Missing, malformed, or unsafe fields stay missing or
fail-closed so ``build_main_account_preflight`` blocks rather than guessing.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


class SnapshotAdapterError(ValueError):
    """Raised when dry-run risk estimate inputs are invalid or non-finite."""


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        dec = Decimal(text)
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not dec.is_finite():
        return None
    return dec


def _format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _parse_nobitex_ms_timestamp(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        ms = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    if ms <= 0:
        return None
    try:
        dt = datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return dt.isoformat()


def _extract_top_level(levels: Any) -> tuple[Decimal | None, Decimal | None]:
    if not isinstance(levels, list) or not levels:
        return None, None
    top = levels[0]
    if not isinstance(top, (list, tuple)) or len(top) < 2:
        return None, None
    price = _parse_decimal(top[0])
    qty = _parse_decimal(top[1])
    if price is None or qty is None or price <= Decimal("0") or qty <= Decimal("0"):
        return None, None
    return price, qty


def adapt_nobitex_orderbook_snapshot(
    raw_book: dict[str, Any] | None,
    *,
    observed_at_iso: str | None = None,
) -> dict[str, Any]:
    """Normalize a Nobitex REST/WS orderbook payload for preflight checks."""
    if not isinstance(raw_book, dict):
        return {
            "observed_at": observed_at_iso,
            "best_bid": None,
            "best_ask": None,
            "best_bid_qty": None,
            "best_ask_qty": None,
            "top_liquidity_usdt": None,
        }

    observed_at = observed_at_iso if observed_at_iso is not None else _parse_nobitex_ms_timestamp(
        raw_book.get("lastUpdate")
    )
    best_bid, best_bid_qty = _extract_top_level(raw_book.get("bids"))
    best_ask, best_ask_qty = _extract_top_level(raw_book.get("asks"))

    top_liquidity_usdt: str | None = None
    if (
        best_bid is not None
        and best_bid_qty is not None
        and best_ask is not None
        and best_ask_qty is not None
        and best_bid < best_ask
    ):
        top_liquidity = min(best_bid * best_bid_qty, best_ask * best_ask_qty)
        top_liquidity_usdt = _format_decimal(top_liquidity)

    return {
        "observed_at": observed_at,
        "best_bid": _format_decimal(best_bid) if best_bid is not None else None,
        "best_ask": _format_decimal(best_ask) if best_ask is not None else None,
        "best_bid_qty": _format_decimal(best_bid_qty) if best_bid_qty is not None else None,
        "best_ask_qty": _format_decimal(best_ask_qty) if best_ask_qty is not None else None,
        "top_liquidity_usdt": top_liquidity_usdt,
    }


def _normalize_wallet_row(row: Any) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    currency = row.get("currency")
    raw_balance = row.get("activeBalance")
    if currency is None or raw_balance is None:
        return None
    balance = _parse_decimal(raw_balance)
    if balance is None:
        return None
    return {
        "currency": str(currency).strip().lower(),
        "activeBalance": _format_decimal(balance),
    }


def _normalize_position_row(row: Any) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    normalized = dict(row)
    if "collateral" in row and row.get("collateral") is not None:
        collateral = _parse_decimal(row.get("collateral"))
        normalized["collateral"] = _format_decimal(collateral) if collateral is not None else None
    return normalized


def adapt_nobitex_account_snapshot(
    *,
    wallets: list[dict[str, Any]] | None,
    positions: list[dict[str, Any]] | None,
    open_orders: list[dict[str, Any]] | int | None,
    settings: dict[str, Any],
    market_status: dict[str, Any] | None = None,
    daily_loss_limit_reached: bool = False,
    past_positions: list[dict[str, Any]] | None = None,
    delegation_limits: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize read-only Nobitex account lists into preflight payload dicts."""
    if isinstance(wallets, list):
        normalized_wallets = [
            w for w in (_normalize_wallet_row(item) for item in wallets) if w is not None
        ]
        margin_wallet_payload: dict[str, Any] = {
            "status": "ok" if normalized_wallets else "missing",
            "wallets": normalized_wallets,
        }
    else:
        margin_wallet_payload = {"status": "missing", "wallets": []}

    if isinstance(positions, list):
        normalized_positions = [
            p for p in (_normalize_position_row(item) for item in positions) if p is not None
        ]
        positions_payload: dict[str, Any] = {
            "status": "ok",
            "hasNext": False,
            "positions": normalized_positions,
        }
    else:
        positions_payload = {"status": "missing", "hasNext": False, "positions": []}

    if isinstance(past_positions, list):
        past_positions_payload: dict[str, Any] = {
            "status": "ok",
            "hasNext": False,
            "positions": list(past_positions),
        }
    else:
        past_positions_payload = {"status": "ok", "hasNext": False, "positions": []}

    if isinstance(delegation_limits, dict):
        delegation_payload: dict[str, Any] = {
            "status": "ok",
            "limits": delegation_limits,
        }
    else:
        delegation_payload = {"status": "missing", "limits": {}}

    open_margin_orders: int | None
    if isinstance(open_orders, bool):
        open_margin_orders = None
    elif isinstance(open_orders, int) and open_orders >= 0:
        open_margin_orders = open_orders
    elif isinstance(open_orders, list):
        open_margin_orders = len(open_orders)
    else:
        open_margin_orders = None

    return {
        "margin_wallet_payload": margin_wallet_payload,
        "positions_payload": positions_payload,
        "past_positions_payload": past_positions_payload,
        "delegation_payload": delegation_payload,
        "open_margin_orders": open_margin_orders,
        "settings": dict(settings) if isinstance(settings, dict) else {},
        "market_status": dict(market_status) if isinstance(market_status, dict) else None,
        "daily_loss_limit_reached": bool(daily_loss_limit_reached),
    }


def build_dry_run_risk_estimate(
    *,
    entry_price: Any,
    stop_loss: Any,
    side: str,
    notional_usdt: Any,
    leverage: Any,
    fee_rate_per_side_pct: Any = "0.13",
) -> dict[str, str]:
    """Compute fee-aware risk_estimate compatible with _evaluate_final_risk."""
    entry = _parse_decimal(entry_price)
    stop = _parse_decimal(stop_loss)
    notional = _parse_decimal(notional_usdt)
    lev = _parse_decimal(leverage)
    fee_pct = _parse_decimal(fee_rate_per_side_pct)

    if entry is None or entry <= Decimal("0"):
        raise SnapshotAdapterError("invalid_entry_price")
    if stop is None or stop <= Decimal("0"):
        raise SnapshotAdapterError("invalid_stop_loss")
    if notional is None or notional <= Decimal("0"):
        raise SnapshotAdapterError("invalid_notional_usdt")
    if lev is None or lev <= Decimal("0"):
        raise SnapshotAdapterError("invalid_leverage")
    if fee_pct is None or fee_pct < Decimal("0"):
        raise SnapshotAdapterError("invalid_fee_rate_per_side_pct")

    normalized_side = str(side or "").strip().lower()
    if normalized_side == "long":
        if stop >= entry:
            raise SnapshotAdapterError("invalid_stop_loss_direction")
    elif normalized_side == "short":
        if stop <= entry:
            raise SnapshotAdapterError("invalid_stop_loss_direction")
    else:
        raise SnapshotAdapterError("invalid_side")

    required_margin = notional / lev
    fee_rate_per_side = fee_pct / Decimal("100")
    round_trip_fee_rate = fee_rate_per_side * Decimal("2")
    estimated_round_trip_fee = notional * round_trip_fee_rate
    gross_sl_loss = (abs(entry - stop) / entry) * notional
    estimated_sl_loss = gross_sl_loss + estimated_round_trip_fee

    return {
        "entry_price": _format_decimal(entry),
        "stop_loss_price": _format_decimal(stop),
        "notional_usdt": _format_decimal(notional),
        "required_margin_usdt": _format_decimal(required_margin),
        "fee_rate_per_side": _format_decimal(fee_rate_per_side),
        "round_trip_fee_rate": _format_decimal(round_trip_fee_rate),
        "estimated_round_trip_fee_usdt": _format_decimal(estimated_round_trip_fee),
        "estimated_sl_loss_usdt": _format_decimal(estimated_sl_loss),
    }

def fetch_live_read_only_dry_run_snapshots(
    client: Any,
    *,
    symbol: str,
    settings: dict[str, Any],
    raw_orderbook: dict[str, Any] | None = None,
    observed_at_iso: str | None = None,
) -> dict[str, Any]:
    """Fetch read-only Nobitex account snapshots via injected client and adapt them.

    Uses strictly read-only methods (wallets, active/past positions, open margin
    order count, delegation limit). Never calls any write or order endpoint.
    """
    margin_wallet_resp = client.list_wallets("margin")
    active_positions_resp = client.list_positions(status="active")
    past_positions_resp = client.list_positions(status="past", dst_currency="usdt")
    delegation_resp = client.get_delegation_limit(symbol)
    open_orders_count = client.get_open_order_count("margin")

    wallets = margin_wallet_resp.get("wallets") if isinstance(margin_wallet_resp, dict) else None
    positions = active_positions_resp.get("positions") if isinstance(active_positions_resp, dict) else None
    past_positions = past_positions_resp.get("positions") if isinstance(past_positions_resp, dict) else None
    delegation_limits = delegation_resp.get("limits") if isinstance(delegation_resp, dict) else None

    adapted_account = adapt_nobitex_account_snapshot(
        wallets=wallets,
        positions=positions,
        open_orders=open_orders_count,
        settings=settings,
        past_positions=past_positions,
        delegation_limits=delegation_limits,
    )
    adapted_book = adapt_nobitex_orderbook_snapshot(
        raw_orderbook,
        observed_at_iso=observed_at_iso,
    )
    return {
        **adapted_account,
        "order_book_snapshot": adapted_book,
    }
