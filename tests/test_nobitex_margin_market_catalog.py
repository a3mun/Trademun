from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading
import time

import pytest

from services.nobitex_margin_market_catalog import (
    NobitexMarketDataError,
    build_margin_market_catalog,
    clear_market_catalog_cache,
    evaluate_user_delegation,
    fetch_public_margin_market_catalog,
    validate_margin_leverage,
)


def market_payload():
    return {
        "status": "ok",
        "markets": {
            "BTCUSDT": {
                "srcCurrency": "btc",
                "dstCurrency": "usdt",
                "positionFeeRate": "0.001",
                "maxLeverage": "5",
                "buyEnabled": True,
                "sellEnabled": True,
            },
            "ETHUSDT": {"srcCurrency": "eth", "dstCurrency": "usdt", "buyEnabled": True, "sellEnabled": True, "maxLeverage": "20"},
            "BTCIRT": {"srcCurrency": "btc", "dstCurrency": "rls", "buyEnabled": True, "sellEnabled": True, "maxLeverage": "5"},
            "SOLUSDT": {"srcCurrency": "sol", "dstCurrency": "usdt", "buyEnabled": False, "sellEnabled": False, "maxLeverage": "3"},
            "PAXGUSDT": {"srcCurrency": "paxg", "dstCurrency": "usdt", "maxLeverage": "2"},
        },
    }


def pool_payload():
    return {
        "status": "ok",
        "pools": {
            "btc": {"capacity": "30", "filledCapacity": "28.5"},
            "eth": {"capacity": "160", "filledCapacity": "160"},
            "sol": {"capacity": "5000", "filledCapacity": "1000"},
        },
    }


def test_catalog_filters_quote_and_normalizes_market_metadata():
    report = build_margin_market_catalog(market_payload(), pool_payload())

    assert report["markets_count"] == 4
    by_symbol = {row["symbol"]: row for row in report["markets"]}
    assert "BTCIRT" not in by_symbol
    assert by_symbol["BTCUSDT"]["max_leverage"] == "5"
    # Exchange metadata above the supported product cap must never leak to UI.
    assert by_symbol["ETHUSDT"]["max_leverage"] == "10"
    assert by_symbol["BTCUSDT"]["daily_position_fee_rate"] == "0.001"
    assert by_symbol["BTCUSDT"]["buy_enabled"] is True
    assert by_symbol["BTCUSDT"]["sell_enabled"] is True
    assert by_symbol["BTCUSDT"]["pool_status"] == "active"
    assert by_symbol["BTCUSDT"]["pool_available_capacity"] == "1.5"
    assert by_symbol["BTCUSDT"]["public_market_gate_passed"] is True
    assert by_symbol["ETHUSDT"]["pool_status"] == "exhausted"
    # Pool capacity is displayed separately; market listing remains available
    # for analysis and the account delegation endpoint is the entry capacity gate.
    assert by_symbol["ETHUSDT"]["public_market_gate_passed"] is True
    assert report["pools_count"] == 3
    assert report["active_pools_count"] == 3
    assert {row["currency"] for row in report["pools"]} == {"BTC", "ETH", "SOL"}
    assert next(row for row in report["pools"] if row["currency"] == "ETH")["status"] == "exhausted"
    assert by_symbol["SOLUSDT"]["market_active"] is False
    assert by_symbol["SOLUSDT"]["public_market_gate_passed"] is False
    assert by_symbol["PAXGUSDT"]["market_active"] is None
    assert by_symbol["PAXGUSDT"]["public_market_gate_passed"] is False


def test_missing_pool_match_does_not_suppress_market_listing():
    report = build_margin_market_catalog(
        {"status": "ok", "markets": {"XAUTUSDT": {"isActive": True}}},
        {"status": "ok", "pools": {"btc": {"capacity": "10", "filledCapacity": "2"}}},
    )
    row = report["markets"][0]
    assert row["pool_status"] == "unknown"
    assert row["public_market_gate_passed"] is True


def test_bad_exchange_shapes_raise_instead_of_returning_empty_market_list():
    with pytest.raises(NobitexMarketDataError):
        build_margin_market_catalog({"status": "ok"}, pool_payload())
    with pytest.raises(NobitexMarketDataError):
        build_margin_market_catalog(market_payload(), {"status": "ok"})


def test_user_delegation_is_separate_and_requires_both_sides():
    market = {
        "symbol": "BTCUSDT",
        "market_active": True,
        "public_market_gate_passed": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "execution_authorized": False,
    }
    response = {
        "status": "ok",
        "limits": {
            "buy": [{"leverage": "2", "limit": "1000"}, {"leverage": "20", "limit": "5000"}],
            "sell": [{"leverage": "2", "limit": "0"}, {"leverage": "20", "limit": "1"}],
        },
    }
    checked = evaluate_user_delegation(market, response)

    assert checked["user_delegation_verified"] is True
    assert checked["user_tradeable"] is True
    assert checked["user_tradeable_sides"] == ["buy"]
    assert checked["delegation_limits"]["buy"][0]["leverage"] == "2"
    assert all(item["leverage"] != "20" for item in checked["delegation_limits"]["buy"])
    assert checked["user_max_leverage_by_side"]["buy"] == "2"
    assert checked["execution_authorized"] is False


def test_positive_account_delegation_survives_unknown_mapping_and_full_active_pool():
    market = {
        "symbol": "ETHUSDT",
        "market_active": True,
        "public_market_gate_passed": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "pool_status": "unknown",
    }
    response = {
        "status": "ok",
        "limits": {
            "buy": [{"leverage": "2", "limit": "250"}],
            "sell": [{"leverage": "2", "limit": "0.01"}],
        },
    }
    checked = evaluate_user_delegation(market, response)
    assert checked["user_tradeable"] is True
    assert checked["user_tradeable_sides"] == ["buy", "sell"]
    assert checked["execution_authorized"] is False

    # A full but still active pool is not a hard blocker when this account
    # already has a positive remaining delegation limit.
    market["pool_status"] = "exhausted"
    full_active = evaluate_user_delegation(market, response)
    assert full_active["user_tradeable"] is True
    assert full_active["user_tradeable_sides"] == ["buy", "sell"]
    assert validate_margin_leverage(
        full_active, side="buy", leverage="2", risk_profile="conservative"
    )["valid"] is True

    # Nobitex explicitly blocks new margin orders when the matched pool is inactive.
    market["pool_status"] = "inactive"
    inactive = evaluate_user_delegation(market, response)
    assert inactive["user_tradeable"] is False
    assert inactive["user_tradeable_sides"] == []
    assert validate_margin_leverage(
        inactive, side="buy", leverage="2", risk_profile="conservative"
    )["reason"] == "margin_pool_inactive"


def test_missing_or_failed_user_delegation_fails_closed():
    market = {"public_market_gate_passed": True}
    assert evaluate_user_delegation(market, None)["user_tradeable"] is False
    assert evaluate_user_delegation(
        market, {"status": "ok", "limits": {"buy": []}}
    )["user_delegation_verified"] is False
    assert evaluate_user_delegation(
        market, {"status": "failed"}
    )["user_tradeable"] is False


def test_public_fetch_uses_only_two_get_endpoints_and_caches():
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class Session:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            if url.endswith("/margin/markets/list"):
                return Response(market_payload())
            return Response(pool_payload())

    clear_market_catalog_cache()
    session = Session()
    first = fetch_public_margin_market_catalog(session=session)
    second = fetch_public_margin_market_catalog(session=session)

    assert first is second
    assert len(session.calls) == 2
    assert all(call[1]["timeout"] > 0 for call in session.calls)
    assert all(call[1]["headers"]["Accept"] == "application/json" for call in session.calls)
    clear_market_catalog_cache()


def test_exchange_network_error_is_not_silently_treated_as_no_markets():
    class Session:
        def get(self, url, **kwargs):
            raise __import__("requests").Timeout()

    clear_market_catalog_cache()
    with pytest.raises(NobitexMarketDataError):
        fetch_public_margin_market_catalog(session=Session(), force_refresh=True)
    clear_market_catalog_cache()



def test_leverage_must_fit_user_delegation_and_risk_profile():
    market = {
        "market_active": True,
        "public_market_gate_passed": True,
        "user_delegation_verified": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "delegation_limits": {
            "buy": [
                {"leverage": "1", "limit": "500"},
                {"leverage": "2", "limit": "1000"},
                {"leverage": "3", "limit": "1500"},
                {"leverage": "4", "limit": "2000"},
                {"leverage": "5", "limit": "2500"},
            ],
            "sell": [
                {"leverage": "3", "limit": "0.5"},
                {"leverage": "4", "limit": "0"},
                {"leverage": "5", "limit": "1"},
            ],
        },
    }

    conservative = validate_margin_leverage(
        market, side="buy", leverage="2", risk_profile="conservative"
    )
    assert conservative["valid"] is True
    assert conservative["delegation_limit"] == "1000"
    assert conservative["limit_unit"] == "quote_currency"
    assert conservative["execution_authorized"] is False

    aggressive = validate_margin_leverage(
        market, side="sell", leverage="5", risk_profile="aggressive"
    )
    assert aggressive["valid"] is True
    assert aggressive["limit_unit"] == "base_currency"

    outside_profile = validate_margin_leverage(
        market, side="buy", leverage="4", risk_profile="conservative"
    )
    assert outside_profile["reason"] == "outside_risk_profile_leverage_range"

    above_exchange_cap = validate_margin_leverage(
        market, side="buy", leverage="11", risk_profile="aggressive"
    )
    assert above_exchange_cap["reason"] == "exceeds_nobitex_max_leverage"

    zero_capacity = validate_margin_leverage(
        market, side="sell", leverage="4", risk_profile="aggressive"
    )
    assert zero_capacity["reason"] == "leverage_or_delegation_capacity_unavailable"


def test_positive_delegation_does_not_enable_an_inactive_market():
    market = {
        "symbol": "SOLUSDT",
        "market_active": False,
        "public_market_gate_passed": False,
        "buy_enabled": True,
        "sell_enabled": True,
    }
    response = {
        "status": "ok",
        "limits": {
            "buy": [{"leverage": "2", "limit": "100"}],
            "sell": [{"leverage": "2", "limit": "0.01"}],
        },
    }
    checked = evaluate_user_delegation(market, response)
    assert checked["user_delegation_verified"] is True
    assert checked["user_tradeable"] is False
    assert checked["user_tradeable_sides"] == []
    assert validate_margin_leverage(
        checked, side="buy", leverage="2", risk_profile="conservative"
    )["reason"] == "margin_market_inactive_or_unknown"


def test_leverage_fails_closed_without_verified_delegation_or_enabled_side():
    market = {
        "market_active": True,
        "public_market_gate_passed": True,
        "user_delegation_verified": False,
        "buy_enabled": True,
        "sell_enabled": False,
        "delegation_limits": {"buy": [{"leverage": "2", "limit": "10"}], "sell": []},
    }
    assert validate_margin_leverage(
        market, side="buy", leverage="2", risk_profile="conservative"
    )["reason"] == "user_delegation_not_verified"

    market["user_delegation_verified"] = True
    assert validate_margin_leverage(
        market, side="sell", leverage="3", risk_profile="aggressive"
    )["reason"] == "market_side_disabled"


def test_simultaneous_cold_catalog_requests_share_one_exchange_fetch():
    class Response:
        def __init__(self, payload):
            self.payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self.payload

    class Session:
        def __init__(self):
            self.calls = []
            self.guard = threading.Lock()

        def get(self, url, **kwargs):
            with self.guard:
                self.calls.append(url)
            time.sleep(0.04)
            if url.endswith("/margin/markets/list"):
                return Response(market_payload())
            return Response(pool_payload())

    clear_market_catalog_cache()
    session = Session()
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(
                lambda _index: fetch_public_margin_market_catalog(session=session),
                range(6),
            ))

        assert all(result is results[0] for result in results)
        assert len(session.calls) == 2
        assert session.calls.count("https://apiv2.nobitex.ir/margin/markets/list") == 1
        assert session.calls.count("https://apiv2.nobitex.ir/liquidity-pools/list") == 1
    finally:
        clear_market_catalog_cache()

