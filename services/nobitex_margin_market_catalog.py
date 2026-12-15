"""Read-only Nobitex margin-market discovery.

This module only calls public GET endpoints. It never reads user credentials and
never submits, edits, or cancels orders. Unknown exchange fields fail closed.
"""
from __future__ import annotations

import logging
import threading
import time
from decimal import Decimal, InvalidOperation
from typing import Any

import requests

logger = logging.getLogger(__name__)

NOBITEX_BASE_URL = "https://apiv2.nobitex.ir"
MARKETS_PATH = "/margin/markets/list"
POOLS_PATH = "/liquidity-pools/list"
HTTP_TIMEOUT_SECONDS = 5
CACHE_TTL_SECONDS = 60
# Nobitex margin leverage must never be displayed or accepted above this cap.
MAX_NOBITEX_MARGIN_LEVERAGE = Decimal("10")

_cache_lock = threading.Lock()
_cache: dict[str, Any] = {"expires_at": 0.0, "payload": None}


class NobitexMarketDataError(RuntimeError):
    """Raised when exchange market metadata is unavailable or malformed."""


def _decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def _explicit_bool(data: dict[str, Any], *keys: str) -> bool | None:
    for key in keys:
        value = data.get(key)
        if isinstance(value, bool):
            return value
    return None


def _extract_markets(payload: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise NobitexMarketDataError("invalid_margin_markets_response")
    markets = payload.get("markets")
    if not isinstance(markets, dict):
        raise NobitexMarketDataError("margin_markets_missing")
    return {
        str(symbol).upper(): metadata
        for symbol, metadata in markets.items()
        if isinstance(symbol, str) and isinstance(metadata, dict)
    }


def _extract_pools(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise NobitexMarketDataError("invalid_liquidity_pools_response")
    pools = payload.get("pools")
    if isinstance(pools, dict):
        return [
            {"pool_key": str(key), **value}
            for key, value in pools.items()
            if isinstance(value, dict)
        ]
    if isinstance(pools, list):
        return [item for item in pools if isinstance(item, dict)]
    raise NobitexMarketDataError("liquidity_pools_missing")


def _pool_asset(pool: dict[str, Any]) -> str | None:
    for key in ("currency", "currencySymbol", "symbol", "asset", "pool_key"):
        value = pool.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().upper()
    return None


def _pool_capacity_state(pool: dict[str, Any]) -> tuple[str, str | None]:
    # The documented endpoint returns only active pools, with capacity and
    # filledCapacity. A fully allocated pool cannot support a new delegation.
    explicit = _explicit_bool(pool, "isActive", "active", "enabled")
    capacity = _decimal(pool.get("capacity"))
    filled = _decimal(pool.get("filledCapacity"))
    if explicit is False:
        return "inactive", None
    if capacity is not None and filled is not None:
        available = capacity - filled
        if available <= 0:
            return "exhausted", str(available)
        return "active", str(available)
    if explicit is True:
        return "active_capacity_unknown", None
    return "unknown", None


def _pool_index(pools: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for pool in pools:
        asset = _pool_asset(pool)
        if asset:
            index.setdefault(asset, []).append(pool)
    return index


def _market_asset_candidates(symbol: str, metadata: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for key in ("baseCurrency", "base_currency", "srcCurrency", "currency"):
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            values.append(value.strip().upper())
    if symbol.endswith("USDT") and len(symbol) > 4:
        values.append(symbol[:-4])
    return list(dict.fromkeys(values))


def build_margin_market_catalog(
    markets_payload: Any,
    pools_payload: Any,
    *,
    quote_currency: str = "USDT",
) -> dict[str, Any]:
    """Normalize supported USDT margin markets without guessing missing states."""
    quote = str(quote_currency or "").strip().upper()
    if not quote:
        raise ValueError("quote_currency is required")

    markets = _extract_markets(markets_payload)
    pools = _extract_pools(pools_payload)
    pools_by_asset = _pool_index(pools)

    result: list[dict[str, Any]] = []
    for symbol, metadata in sorted(markets.items()):
        if not symbol.endswith(quote) or len(symbol) <= len(quote):
            continue

        base = symbol[: -len(quote)]
        buy_enabled = _explicit_bool(metadata, "buyEnabled")
        sell_enabled = _explicit_bool(metadata, "sellEnabled")
        if buy_enabled is None and sell_enabled is None:
            active = _explicit_bool(metadata, "isActive", "active", "enabled")
        else:
            if buy_enabled is True or sell_enabled is True:
                active = True
            elif buy_enabled is False and sell_enabled is False:
                active = False
            else:
                active = None
        exchange_max_leverage = _decimal(metadata.get("maxLeverage"))
        max_leverage = (
            min(exchange_max_leverage, MAX_NOBITEX_MARGIN_LEVERAGE)
            if exchange_max_leverage is not None and exchange_max_leverage > 0
            else None
        )
        renewal_fee = _decimal(metadata.get("positionFeeRate"))
        buy_fee = _decimal(metadata.get("buyPositionFeeRate"))
        sell_fee = _decimal(metadata.get("sellPositionFeeRate"))

        matching_pools = []
        for asset in _market_asset_candidates(symbol, metadata):
            matching_pools.extend(pools_by_asset.get(asset, []))
        pool_states = [_pool_capacity_state(pool) for pool in matching_pools]
        available_capacities = [
            _decimal(available)
            for state, available in pool_states
            if state == "active" and available is not None
        ]
        if any(state == "active" for state, _ in pool_states):
            pool_status = "active"
        elif any(state == "active_capacity_unknown" for state, _ in pool_states):
            pool_status = "active_capacity_unknown"
        elif matching_pools and all(state == "exhausted" for state, _ in pool_states):
            pool_status = "exhausted"
        elif matching_pools and all(state == "inactive" for state, _ in pool_states):
            pool_status = "inactive"
        else:
            pool_status = "unknown"

        # The margin market list is the market-level availability source.
        # Liquidity pools are a separate, informational view of shared delegation
        # liquidity. A positive, fresh account delegation limit is the final
        # account-level capacity check; do not reject a market solely because a
        # pool row is missing, full, or cannot be matched by asset symbol.
        can_open_from_public_data = active is True
        result.append({
            "symbol": symbol,
            "base_currency": base,
            "quote_currency": quote,
            "market_supported": True,
            "market_active": active,
            "buy_enabled": buy_enabled,
            "sell_enabled": sell_enabled,
            "pool_status": pool_status,
            "pool_available_capacity": (
                str(sum(available_capacities, Decimal("0")))
                if available_capacities else None
            ),
            "matching_pool_count": len(matching_pools),
            "max_leverage": str(max_leverage) if max_leverage is not None else None,
            "daily_position_fee_rate": (
                str(renewal_fee) if renewal_fee is not None else None
            ),
            "buy_position_fee_rate": str(buy_fee) if buy_fee is not None else None,
            "sell_position_fee_rate": str(sell_fee) if sell_fee is not None else None,
            "public_market_gate_passed": can_open_from_public_data,
            "user_delegation_verified": False,
            "user_tradeable": False,
            "execution_authorized": False,
        })

    pool_rows = []
    for pool in pools:
        state, available = _pool_capacity_state(pool)
        capacity = _decimal(pool.get("capacity"))
        filled = _decimal(pool.get("filledCapacity"))
        pool_rows.append({
            "currency": _pool_asset(pool),
            "capacity": str(capacity) if capacity is not None else None,
            "filled_capacity": str(filled) if filled is not None else None,
            "available_capacity": available,
            "status": state,
            "active": state != "inactive",
        })

    return {
        "source": "nobitex_margin_public_api",
        "quote_currency": quote,
        "markets_count": len(result),
        "active_market_count": sum(row["market_active"] is True for row in result),
        "public_gate_count": sum(row["public_market_gate_passed"] for row in result),
        "pools_count": len(pool_rows),
        "active_pools_count": sum(row["active"] for row in pool_rows),
        "pools": pool_rows,
        "markets": result,
        "execution_authorized": False,
        "note": (
            "Market listing and pool capacity are separate public datasets. "
            "Pool rows do not restrict market analysis. A full pool is distinct from "
            "an explicitly inactive pool: a positive, fresh account delegation limit may "
            "still represent capacity already allocated to that account. An explicitly "
            "inactive matched pool blocks new entries as documented by Nobitex; a missing "
            "or unmatched pool row alone does not. Active market side, account delegation, "
            "and paper risk checks are also required."
        ),
    }


def evaluate_user_delegation(
    market: dict[str, Any],
    delegation_payload: Any,
) -> dict[str, Any]:
    """Attach the user's current buy/sell leverage limits; fail closed on gaps."""
    result = dict(market)
    result["user_delegation_verified"] = False
    result["user_tradeable"] = False
    result["execution_authorized"] = False
    result["delegation_limits"] = {"buy": [], "sell": []}
    result["user_tradeable_sides"] = []
    result["user_max_leverage_by_side"] = {"buy": None, "sell": None}

    if not isinstance(delegation_payload, dict):
        result["delegation_status"] = "missing_or_invalid"
        return result
    if delegation_payload.get("status") != "ok":
        result["delegation_status"] = "exchange_rejected_or_business_error"
        return result

    data = delegation_payload.get("limits")
    if not isinstance(data, dict):
        result["delegation_status"] = "missing_limits"
        return result

    normalized: dict[str, list[dict[str, str]]] = {"buy": [], "sell": []}
    for side in ("buy", "sell"):
        entries = data.get(side)
        if not isinstance(entries, list):
            result["delegation_status"] = "incomplete_side_limits"
            return result
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            leverage = _decimal(entry.get("leverage"))
            limit = _decimal(entry.get("limit"))
            if (
                leverage is None
                or limit is None
                or leverage <= 0
                or leverage > MAX_NOBITEX_MARGIN_LEVERAGE
                or limit < 0
            ):
                continue
            normalized[side].append({
                "leverage": str(leverage),
                "limit": str(limit),
            })

    result["delegation_limits"] = normalized
    result["user_delegation_verified"] = True
    result["delegation_status"] = "verified"
    tradeable_sides = []
    for side in ("buy", "sell"):
        side_enabled = result.get(f"{side}_enabled") is True
        side_has_capacity = any(
            _decimal(item["limit"]) is not None and _decimal(item["limit"]) > 0
            for item in normalized[side]
        )
        available_leverages = [
            _decimal(item["leverage"])
            for item in normalized[side]
            if _decimal(item["limit"]) is not None and _decimal(item["limit"]) > 0
        ]
        if available_leverages:
            result["user_max_leverage_by_side"][side] = str(max(available_leverages))
        if result.get("market_active") is True and side_enabled and side_has_capacity:
            tradeable_sides.append(side)

    pool_explicitly_inactive = result.get("pool_status") == "inactive"
    if pool_explicitly_inactive:
        tradeable_sides = []
    result["user_tradeable_sides"] = tradeable_sides
    result["user_tradeable"] = bool(
        result.get("market_active") is True
        and result.get("public_market_gate_passed") is True
        and not pool_explicitly_inactive
        and tradeable_sides
    )
    result["user_tradeability_reason"] = (
        None if result["user_tradeable"]
        else "market_inactive_or_unknown" if result.get("market_active") is not True
        else "matched_pool_inactive" if pool_explicitly_inactive
        else "account_delegation_unavailable"
    )
    result["execution_authorized"] = False
    return result




RISK_PROFILE_LEVERAGE_RANGES = {
    "conservative": (Decimal("1"), Decimal("3")),
    "aggressive": (Decimal("3"), Decimal("5")),
}


def validate_margin_leverage(
    market: dict[str, Any],
    *,
    side: str,
    leverage: Any,
    risk_profile: str,
) -> dict[str, Any]:
    """Validate requested leverage against profile and live user delegation limits."""
    normalized_side = str(side or "").strip().lower()
    requested = _decimal(leverage)
    limits = market.get("delegation_limits", {})
    side_limits = limits.get(normalized_side) if isinstance(limits, dict) else None

    result = {
        "valid": False,
        "side": normalized_side,
        "requested_leverage": str(requested) if requested is not None else None,
        "risk_profile": risk_profile,
        "delegation_limit": None,
        "limit_unit": "quote_currency" if normalized_side == "buy" else "base_currency",
        "reason": None,
        "execution_authorized": False,
    }
    if normalized_side not in {"buy", "sell"}:
        result["reason"] = "invalid_side"
        return result
    if risk_profile not in RISK_PROFILE_LEVERAGE_RANGES:
        result["reason"] = "unsupported_risk_profile"
        return result
    if requested is None or requested <= 0:
        result["reason"] = "invalid_leverage"
        return result
    if requested > MAX_NOBITEX_MARGIN_LEVERAGE:
        result["reason"] = "exceeds_nobitex_max_leverage"
        return result
    if market.get("market_active") is not True or market.get("public_market_gate_passed") is not True:
        result["reason"] = "margin_market_inactive_or_unknown"
        return result
    if market.get("pool_status") == "inactive":
        result["reason"] = "margin_pool_inactive"
        return result
    if market.get("user_delegation_verified") is not True:
        result["reason"] = "user_delegation_not_verified"
        return result
    if market.get(f"{normalized_side}_enabled") is not True:
        result["reason"] = "market_side_disabled"
        return result
    if not isinstance(side_limits, list):
        result["reason"] = "side_delegation_limits_missing"
        return result

    profile_min, profile_max = RISK_PROFILE_LEVERAGE_RANGES[risk_profile]
    if requested < profile_min or requested > profile_max:
        result["reason"] = "outside_risk_profile_leverage_range"
        return result

    matching = next(
        (
            entry for entry in side_limits
            if isinstance(entry, dict)
            and _decimal(entry.get("leverage")) == requested
            and _decimal(entry.get("limit")) is not None
            and _decimal(entry.get("limit")) > 0
        ),
        None,
    )
    if matching is None:
        result["reason"] = "leverage_or_delegation_capacity_unavailable"
        return result

    result.update({
        "valid": True,
        "delegation_limit": matching["limit"],
        "reason": None,
    })
    return result


def fetch_public_margin_market_catalog(
    *,
    session: requests.Session | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch and cache public markets and active liquidity pools for 60 seconds."""
    # Keep the lock through the network fetch: a cache check followed by an
    # unlocked fetch lets simultaneous workers all hit Nobitex on a cold cache.
    # This process-wide single-flight is intentionally separate from the
    # PostgreSQL analysis cache, which coordinates work across processes.
    with _cache_lock:
        now = time.monotonic()
        if not force_refresh and _cache["payload"] is not None and _cache["expires_at"] > now:
            return _cache["payload"]

        client = session or requests
        headers = {
            "Accept": "application/json",
            "User-Agent": "Trademun-TradingBot/1.0",
        }
        try:
            markets_response = client.get(
                f"{NOBITEX_BASE_URL}{MARKETS_PATH}",
                headers=headers,
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            markets_response.raise_for_status()
            markets_payload = markets_response.json()

            pools_response = client.get(
                f"{NOBITEX_BASE_URL}{POOLS_PATH}",
                headers=headers,
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            pools_response.raise_for_status()
            pools_payload = pools_response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Nobitex public margin metadata unavailable: %s", type(exc).__name__)
            raise NobitexMarketDataError("nobitex_market_metadata_unavailable") from exc

        catalog = build_margin_market_catalog(markets_payload, pools_payload)
        _cache["payload"] = catalog
        _cache["expires_at"] = time.monotonic() + CACHE_TTL_SECONDS
        return catalog



def clear_market_catalog_cache() -> None:
    with _cache_lock:
        _cache["payload"] = None
        _cache["expires_at"] = 0.0
