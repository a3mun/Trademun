from decimal import Decimal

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
    assert by_symbol["ETHUSDT"]["public_market_gate_passed"] is False
    assert by_symbol["SOLUSDT"]["market_active"] is False
    assert by_symbol["SOLUSDT"]["public_market_gate_passed"] is False
    assert by_symbol["PAXGUSDT"]["market_active"] is None
    assert by_symbol["PAXGUSDT"]["public_market_gate_passed"] is False


def test_missing_pool_match_fails_closed():
    report = build_margin_market_catalog(
        {"status": "ok", "markets": {"XAUTUSDT": {"isActive": True}}},
        {"status": "ok", "pools": {"btc": {"capacity": "10", "filledCapacity": "2"}}},
    )
    row = report["markets"][0]
    assert row["pool_status"] == "unknown"
    assert row["public_market_gate_passed"] is False


def test_bad_exchange_shapes_raise_instead_of_returning_empty_market_list():
    with pytest.raises(NobitexMarketDataError):
        build_margin_market_catalog({"status": "ok"}, pool_payload())
    with pytest.raises(NobitexMarketDataError):
        build_margin_market_catalog(market_payload(), {"status": "ok"})


def test_user_delegation_is_separate_and_requires_both_sides():
    market = {
        "symbol": "BTCUSDT",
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


def test_leverage_fails_closed_without_verified_delegation_or_enabled_side():
    market = {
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



def test_authenticated_fetch_uses_read_scoped_client_for_both_margin_endpoints():
    class ReadClient:
        def __init__(self):
            self.calls = []

        def read(self, method, path):
            self.calls.append((method, path))
            if path == "/margin/markets/list":
                return market_payload()
            if path == "/liquidity-pools/list":
                return pool_payload()
            raise AssertionError(f"unexpected endpoint: {path}")

    client = ReadClient()
    catalog = fetch_margin_market_catalog(client, cache_key="user-7")

    assert client.calls == [
        ("GET", "/margin/markets/list"),
        ("GET", "/liquidity-pools/list"),
    ]
    assert catalog["source"] == "nobitex_margin_public_api"
    assert catalog["markets_count"] == 4



def test_authenticated_fetch_caches_market_metadata_per_account():
    class ReadClient:
        def __init__(self):
            self.calls = []

        def read(self, method, path):
            self.calls.append((method, path))
            return market_payload() if path == "/margin/markets/list" else pool_payload()

    clear_market_catalog_cache()
    first_client = ReadClient()
    second_client = ReadClient()

    first = fetch_margin_market_catalog(first_client, cache_key=707)
    cached = fetch_margin_market_catalog(second_client, cache_key=707)
    other_user = fetch_margin_market_catalog(second_client, cache_key=808)

    assert first is cached
    assert len(first_client.calls) == 2
    assert len(second_client.calls) == 2
    assert other_user is not first
    clear_market_catalog_cache()
