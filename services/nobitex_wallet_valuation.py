"""Conservative Toman valuation for Nobitex wallet snapshots.

Wallet RLS balances are denominated in Rials (official API example); market
statistics quoted in RLS are converted by the existing Nobitex fetcher to
Toman. Unknown prices are never guessed or replaced with zero.
"""
from __future__ import annotations

import threading
import time
from decimal import Decimal, InvalidOperation
from typing import Any

_CACHE_TTL_SECONDS = 45.0
_PRICE_CACHE: dict[str, tuple[float, Decimal | None]] = {}
_CACHE_LOCK = threading.Lock()
MIN_VISIBLE_VALUE_TOMAN = Decimal("1000")


def _decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def _market_price_toman(currency: str) -> Decimal | None:
    key = currency.lower()
    now = time.monotonic()
    with _CACHE_LOCK:
        cached = _PRICE_CACHE.get(key)
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]

    price: Decimal | None = None
    try:
        # This existing fetcher normalizes RLS-quoted market prices to Toman.
        from core.nobitex_fetcher import fetch_nobitex_stats

        direct = fetch_nobitex_stats(key, "rls")
        direct_price = _decimal(direct.get("price")) if isinstance(direct, dict) else None
        if direct_price is not None and direct_price > 0:
            price = direct_price
        elif key != "usdt":
            asset_usdt = fetch_nobitex_stats(key, "usdt")
            usdt_toman = fetch_nobitex_stats("usdt", "rls")
            asset_price = _decimal(asset_usdt.get("price")) if isinstance(asset_usdt, dict) else None
            usdt_price = _decimal(usdt_toman.get("price")) if isinstance(usdt_toman, dict) else None
            if asset_price is not None and usdt_price is not None and asset_price > 0 and usdt_price > 0:
                price = asset_price * usdt_price
    except Exception:
        # Valuation is supplemental; a failed public ticker must not break
        # access to the underlying wallet snapshot.
        price = None

    with _CACHE_LOCK:
        if len(_PRICE_CACHE) > 512:
            _PRICE_CACHE.clear()
        _PRICE_CACHE[key] = (now, price)
    return price


def value_wallet_snapshot(
    wallets: list[dict[str, Any]],
    *,
    minimum_visible_value_toman: Decimal = MIN_VISIBLE_VALUE_TOMAN,
) -> tuple[list[dict[str, Any]], dict[str, str | None]]:
    """Return only meaningful rows plus complete spot/margin totals in Toman."""
    visible: list[dict[str, Any]] = []
    totals = {"spot": Decimal("0"), "margin": Decimal("0")}
    unknown_value_exists = False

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

        if currency == "rls":
            # Nobitex wallet API reports RLS in Rial; 10 Rials = 1 Toman.
            rate = Decimal("0.1")
        else:
            rate = _market_price_toman(currency)

        if rate is None or rate <= 0:
            unknown_value_exists = True
            continue

        total_value = total * rate
        active_value = (active or Decimal("0")) * rate
        blocked_value = (blocked or Decimal("0")) * rate
        totals[wallet_type] += total_value
        if total_value < minimum_visible_value_toman:
            continue

        row = dict(original)
        row.update({
            "currency": currency.upper(),
            "value_toman": format(total_value, "f"),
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
        "valuation_complete": "false" if unknown_value_exists else "true",
    }
    return visible, summary


def clear_wallet_price_cache() -> None:
    """Clear cached public prices; exposed for deterministic tests only."""
    with _CACHE_LOCK:
        _PRICE_CACHE.clear()
