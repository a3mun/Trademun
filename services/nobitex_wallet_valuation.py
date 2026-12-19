"""Conservative Toman valuation for Nobitex wallet snapshots.

The authenticated wallet API reports RLS balances in Rial. Public market
statistics can return all RLS-quoted pairs in one request; those market prices
are converted from Rial to Toman here. Unknown prices are never guessed.
"""
from __future__ import annotations

import threading
import time
from decimal import Decimal, InvalidOperation
from typing import Any

_CACHE_TTL_SECONDS = 45.0
_RATE_CACHE: dict[str, tuple[float, dict[str, Decimal]]] = {}
_CACHE_LOCK = threading.Lock()
MIN_VISIBLE_VALUE_TOMAN = Decimal("1000")


def _decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def _market_rates_toman(quote_currency: str) -> dict[str, Decimal]:
    quote = quote_currency.lower()
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _RATE_CACHE.get(quote)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]

    rates: dict[str, Decimal] = {}
    try:
        # Nobitex supports dstCurrency-only stats queries for all pairs with
        # that quote currency. One request avoids N requests for dusty wallets.
        from core.nobitex_fetcher import NOBITEX_BASE, _get

        payload = _get(f"{NOBITEX_BASE}/market/stats", params={"dstCurrency": quote})
        stats = payload.get("stats") if isinstance(payload, dict) and payload.get("status") == "ok" else None
        if isinstance(stats, dict):
            for pair, values in stats.items():
                if not isinstance(values, dict):
                    continue
                parts = str(pair).lower().split("-", 1)
                if len(parts) != 2 or parts[1] != quote:
                    continue
                latest = _decimal(values.get("latest"))
                if latest is None or latest <= 0:
                    continue
                # Market prices quoted in RLS are Rials; display in Toman.
                rates[parts[0]] = latest / 10 if quote == "rls" else latest
    except Exception:
        rates = {}

    with _CACHE_LOCK:
        if len(_RATE_CACHE) > 8:
            _RATE_CACHE.clear()
        _RATE_CACHE[quote] = (now, rates)
    return rates


def _market_price_toman(currency: str) -> Decimal | None:
    key = currency.lower()
    rial_rates = _market_rates_toman("rls")
    direct = rial_rates.get(key)
    if direct is not None and direct > 0:
        return direct
    if key == "usdt":
        return None
    usdt_rates = _market_rates_toman("usdt")
    asset_usdt = usdt_rates.get(key)
    usdt_toman = rial_rates.get("usdt")
    if asset_usdt is None or usdt_toman is None or asset_usdt <= 0 or usdt_toman <= 0:
        return None
    return asset_usdt * usdt_toman


def value_wallet_snapshot(
    wallets: list[dict[str, Any]],
    *,
    minimum_visible_value_toman: Decimal = MIN_VISIBLE_VALUE_TOMAN,
) -> tuple[list[dict[str, Any]], dict[str, str | None]]:
    """Return meaningful detail rows plus complete spot/margin totals in Toman."""
    visible: list[dict[str, Any]] = []
    totals = {"spot": Decimal("0"), "margin": Decimal("0")}
    active_totals = {"spot": Decimal("0"), "margin": Decimal("0")}
    blocked_totals = {"spot": Decimal("0"), "margin": Decimal("0")}
    totals_usdt = {"spot": Decimal("0"), "margin": Decimal("0")}
    active_totals_usdt = {"spot": Decimal("0"), "margin": Decimal("0")}
    blocked_totals_usdt = {"spot": Decimal("0"), "margin": Decimal("0")}
    usdt_toman = _market_price_toman("usdt")
    unknown_value_exists = False
    unknown_value_by_wallet = {"spot": False, "margin": False}

    for original in wallets:
        currency = str(original.get("currency") or "").strip().lower()
        wallet_type = str(original.get("type") or "")
        if wallet_type not in totals or not currency:
            continue
        total = _decimal(original.get("total_balance"))
        active = _decimal(original.get("active_balance"))
        blocked = _decimal(original.get("blocked_balance"))
        if total is None or total <= 0:
            continue

        # Nobitex wallet API reports RLS wallet amounts in Rial.
        rate = Decimal("0.1") if currency == "rls" else _market_price_toman(currency)
        if rate is None or rate <= 0:
            unknown_value_exists = True
            unknown_value_by_wallet[wallet_type] = True
            continue

        total_value = total * rate
        active_value = (active or Decimal("0")) * rate
        blocked_value = (blocked or Decimal("0")) * rate
        totals[wallet_type] += total_value
        active_totals[wallet_type] += active_value
        blocked_totals[wallet_type] += blocked_value
        if usdt_toman is not None and usdt_toman > 0:
            totals_usdt[wallet_type] += total_value / usdt_toman
            active_totals_usdt[wallet_type] += active_value / usdt_toman
            blocked_totals_usdt[wallet_type] += blocked_value / usdt_toman
        if total_value < minimum_visible_value_toman:
            continue

        row = dict(original)
        row.update({
            "currency": currency.upper(),
            "value_toman": format(total_value, "f"),
            "value_usdt": format(total_value / usdt_toman, "f") if usdt_toman else None,
            "active_value_usdt": format(active_value / usdt_toman, "f") if usdt_toman else None,
            "active_value_toman": format(active_value, "f"),
            "blocked_value_toman": format(blocked_value, "f"),
            "unit_label": "تومان" if currency == "rls" else currency.upper(),
            "display_active_balance": format((active or Decimal("0")) / 10, "f") if currency == "rls" else original.get("active_balance"),
            "display_blocked_balance": format((blocked or Decimal("0")) / 10, "f") if currency == "rls" else original.get("blocked_balance"),
            "display_total_balance": format(total / 10, "f") if currency == "rls" else original.get("total_balance"),
        })
        visible.append(row)

    summary: dict[str, str | None] = {
        "spot": format(totals["spot"], "f"),
        "margin": format(totals["margin"], "f"),
        "total": format(totals["spot"] + totals["margin"], "f"),
        "spot_active": format(active_totals["spot"], "f"),
        "margin_active": format(active_totals["margin"], "f"),
        "total_active": format(active_totals["spot"] + active_totals["margin"], "f"),
        "spot_blocked": format(blocked_totals["spot"], "f"),
        "margin_blocked": format(blocked_totals["margin"], "f"),
        "total_blocked": format(blocked_totals["spot"] + blocked_totals["margin"], "f"),
        "spot_usdt": format(totals_usdt["spot"], "f") if usdt_toman else None,
        "margin_usdt": format(totals_usdt["margin"], "f") if usdt_toman else None,
        "total_usdt": format(totals_usdt["spot"] + totals_usdt["margin"], "f") if usdt_toman else None,
        "spot_active_usdt": format(active_totals_usdt["spot"], "f") if usdt_toman else None,
        "margin_active_usdt": format(active_totals_usdt["margin"], "f") if usdt_toman else None,
        "total_active_usdt": format(active_totals_usdt["spot"] + active_totals_usdt["margin"], "f") if usdt_toman else None,
        "spot_blocked_usdt": format(blocked_totals_usdt["spot"], "f") if usdt_toman else None,
        "margin_blocked_usdt": format(blocked_totals_usdt["margin"], "f") if usdt_toman else None,
        "total_blocked_usdt": format(blocked_totals_usdt["spot"] + blocked_totals_usdt["margin"], "f") if usdt_toman else None,
        "margin_usdt_valuation_complete": "false" if usdt_toman is None or unknown_value_by_wallet["margin"] else "true",
        "spot_usdt_valuation_complete": "false" if usdt_toman is None or unknown_value_by_wallet["spot"] else "true",
        "usdt_valuation_complete": "false" if usdt_toman is None or unknown_value_exists else "true",
        "valuation_complete": "false" if unknown_value_exists else "true",
    }
    return visible, summary


def clear_wallet_price_cache() -> None:
    """Clear cached public prices; exposed for deterministic tests only."""
    with _CACHE_LOCK:
        _RATE_CACHE.clear()
