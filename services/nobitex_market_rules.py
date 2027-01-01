"""Read-only public Nobitex market rules used by paper execution.

Public options provide symbol precision and a generic spot minimum reference.
The margin minimum is a separately recorded user-observed UI rule, not inferred
from the spot options field.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_DOWN
from typing import Any

import requests

NOBITEX_OPTIONS_URL = "https://apiv2.nobitex.ir/v2/options"
HTTP_TIMEOUT_SECONDS = 5
CACHE_TTL_SECONDS = 60
# User-verified Nobitex margin UI behaviour (2026-12-18): orders below 0.5 USDT
# total position notional are rejected; 0.5 USDT is accepted. This is an
# observed UI rule, not a published numeric API contract. It is independent
# of leverage: collateral is approximately notional / leverage.
USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT = Decimal("0.5")

# Nobitex margin position-close documentation specifies up to 10 decimal places
# for final liability settlement; this is distinct from spot amountPrecisions.
MARGIN_POSITION_CLOSE_AMOUNT_STEP = Decimal("0.0000000001")

_cache_lock = threading.Lock()
_cached_payload: dict[str, Any] | None = None
_cache_expires_at = 0.0


class NobitexMarketRulesError(ValueError):
    """Missing, malformed, or unavailable public exchange market rules."""


@dataclass(frozen=True)
class NobitexMarketRules:
    symbol: str
    quote_currency: str
    min_notional: Decimal | None
    amount_step: Decimal
    price_step: Decimal | None


def _positive_decimal(value: Any, field: str) -> Decimal:
    if value is None or isinstance(value, bool):
        raise NobitexMarketRulesError(f"market_rule_{field}_missing")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise NobitexMarketRulesError(f"market_rule_{field}_invalid") from exc
    if not result.is_finite() or result <= 0:
        raise NobitexMarketRulesError(f"market_rule_{field}_invalid")
    return result


def parse_nobitex_market_rules(payload: Any, symbol: str) -> NobitexMarketRules:
    normalized = str(symbol or "").strip().upper()
    if not normalized or not normalized.endswith("USDT") or len(normalized) <= 4:
        raise NobitexMarketRulesError("unsupported_market_rule_quote")
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise NobitexMarketRulesError("market_rules_response_invalid")
    options = payload.get("nobitex")
    if not isinstance(options, dict):
        raise NobitexMarketRulesError("market_rules_options_missing")
    minimums = options.get("minOrders")
    amount_steps = options.get("amountPrecisions")
    price_steps = options.get("pricePrecisions")
    if not isinstance(amount_steps, dict):
        raise NobitexMarketRulesError("market_rules_tables_missing")

    # /v2/options publishes a generic quote-currency minimum, but the
    # margin endpoint does not expose a separate numeric margin threshold.
    # Preserve the generic value only as reference metadata; it is optional
    # and must not be used as a margin-specific admission rule.
    raw_minimum = minimums.get("usdt") if isinstance(minimums, dict) else None
    min_notional = (
        _positive_decimal(raw_minimum, "min_notional_usdt")
        if raw_minimum is not None else None
    )
    amount_step = _positive_decimal(amount_steps.get(normalized), "amount_step")
    raw_price_step = price_steps.get(normalized) if isinstance(price_steps, dict) else None
    price_step = (
        _positive_decimal(raw_price_step, "price_step")
        if raw_price_step is not None else None
    )
    return NobitexMarketRules(
        symbol=normalized,
        quote_currency="USDT",
        min_notional=min_notional,
        amount_step=amount_step,
        price_step=price_step,
    )


def round_quantity_down(quantity: Any, amount_step: Any) -> Decimal:
    value = _positive_decimal(quantity, "quantity")
    step = _positive_decimal(amount_step, "amount_step")
    units = (value / step).to_integral_value(rounding=ROUND_DOWN)
    rounded = units * step
    if rounded <= 0:
        raise NobitexMarketRulesError("quantity_below_market_precision")
    return rounded


def round_price_to_step(price: Any, price_step: Any, *, direction: str) -> Decimal:
    """Round a price to the exchange tick without improving execution economics."""
    value = _positive_decimal(price, "price")
    step = _positive_decimal(price_step, "price_step")
    normalized = str(direction or "").strip().lower()
    if normalized not in {"up", "down"}:
        raise NobitexMarketRulesError("invalid_price_rounding_direction")
    rounding = ROUND_CEILING if normalized == "up" else ROUND_DOWN
    rounded = (value / step).to_integral_value(rounding=rounding) * step
    if rounded <= 0:
        raise NobitexMarketRulesError("price_below_market_precision")
    return rounded


def fetch_public_market_rules(
    *, session: requests.Session, symbol: str, force_refresh: bool = False
) -> NobitexMarketRules:
    global _cached_payload, _cache_expires_at
    now = time.monotonic()
    with _cache_lock:
        payload = _cached_payload if not force_refresh and _cache_expires_at > now else None
    if payload is None:
        try:
            response = session.get(
                NOBITEX_OPTIONS_URL,
                headers={"Accept": "application/json", "User-Agent": "Trademun-TradingBot/1.0"},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError, TypeError) as exc:
            raise NobitexMarketRulesError("market_rules_unavailable") from exc
        # Validate the envelope before caching; individual symbol fields are
        # validated by parse_nobitex_market_rules at use time.
        if not isinstance(payload, dict) or payload.get("status") != "ok" or not isinstance(payload.get("nobitex"), dict):
            raise NobitexMarketRulesError("market_rules_response_invalid")
        with _cache_lock:
            _cached_payload = payload
            _cache_expires_at = time.monotonic() + CACHE_TTL_SECONDS
    return parse_nobitex_market_rules(payload, symbol)


def clear_market_rules_cache() -> None:
    global _cached_payload, _cache_expires_at
    with _cache_lock:
        _cached_payload = None
        _cache_expires_at = 0.0
