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


def test_catalog_filters_quote_and_normalizes_market_metadata():
    report = build_margin_market_catalog(market_payload())

    assert report["markets_count"] == 4
    by_symbol = {row["symbol"]: row for row in report["markets"]}
    assert "BTCIRT" not in by_symbol
    assert by_symbol["BTCUSDT"]["max_leverage"] == "5"
    # Exchange metadata above the supported product cap must never leak to UI.
    assert by_symbol["ETHUSDT"]["max_leverage"] == "10"
    assert by_symbol["BTCUSDT"]["daily_position_fee_rate"] == "0.001"
    assert by_symbol["BTCUSDT"]["buy_enabled"] is True
    assert by_symbol["BTCUSDT"]["sell_enabled"] is True
    assert by_symbol["BTCUSDT"]["public_market_gate_passed"] is True
    # Only the margin market-list endpoint determines public market status.
    assert by_symbol["ETHUSDT"]["public_market_gate_passed"] is True
    assert by_symbol["SOLUSDT"]["market_active"] is False
    assert by_symbol["SOLUSDT"]["public_market_gate_passed"] is False
    assert by_symbol["PAXGUSDT"]["market_active"] is None
    assert by_symbol["PAXGUSDT"]["public_market_gate_passed"] is False


def test_market_discovery_uses_margin_market_list_only():
    report = build_margin_market_catalog(
        {"status": "ok", "markets": {"XAUTUSDT": {"isActive": True}}},
    )
    row = report["markets"][0]
    assert row["market_active"] is True
    assert row["public_market_gate_passed"] is True


def test_bad_exchange_shapes_raise_instead_of_returning_empty_market_list():
    with pytest.raises(NobitexMarketDataError):
        build_margin_market_catalog({"status": "ok"})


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


def test_public_fetch_uses_only_margin_market_list_and_caches():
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
            if url.endswith("/liquidity-pools/list"):
                return Response({"status": "ok", "pools": []})
            raise AssertionError(f"unexpected endpoint: {url}")

    clear_market_catalog_cache()
    session = Session()
    first = fetch_public_margin_market_catalog(session=session)
    second = fetch_public_margin_market_catalog(session=session)

    assert first is second
    assert len(session.calls) == 2
    assert any(call[0].endswith("/margin/markets/list") for call in session.calls)
    assert any(call[0].endswith("/liquidity-pools/list") for call in session.calls)
    assert all(call[1]["timeout"] > 0 for call in session.calls)
    assert all(call[1]["headers"]["Accept"] == "application/json" for call in session.calls)
    clear_market_catalog_cache()


def test_authenticated_market_fetch_is_cached_per_user():
    class ReadClient:
        def __init__(self):
            self.calls = 0

        def get_margin_markets(self):
            self.calls += 1
            return market_payload()

    class PoolSession:
        def get(self, url, **kwargs):
            assert url.endswith("/liquidity-pools/list")
            return type("Response", (), {
                "raise_for_status": lambda self: None,
                "json": lambda self: {"status": "ok", "pools": []},
            })()

    clear_market_catalog_cache()
    first_user = ReadClient()
    second_user = ReadClient()
    pool_session = PoolSession()
    fetch_public_margin_market_catalog(api_client=first_user, session=pool_session, cache_key="user:1")
    fetch_public_margin_market_catalog(api_client=first_user, session=pool_session, cache_key="user:1")
    fetch_public_margin_market_catalog(api_client=second_user, session=pool_session, cache_key="user:2")

    assert first_user.calls == 1
    assert second_user.calls == 1
    clear_market_catalog_cache()


def test_market_fetch_requires_read_client_or_explicit_test_transport():
    clear_market_catalog_cache()
    with pytest.raises(NobitexMarketDataError, match="read_connection_required"):
        fetch_public_margin_market_catalog(force_refresh=True)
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

    market["max_leverage"] = "3"
    conservative = validate_margin_leverage(
        market, side="buy", leverage="2", risk_profile="conservative"
    )
    assert conservative["valid"] is True
    assert conservative["delegation_limit"] == "1000"
    assert conservative["limit_unit"] == "quote_currency"
    assert conservative["execution_authorized"] is False

    market["max_leverage"] = "5"
    aggressive = validate_margin_leverage(
        market, side="sell", leverage="5", risk_profile="aggressive"
    )
    assert aggressive["valid"] is True
    assert aggressive["limit_unit"] == "base_currency"

    outside_profile = validate_margin_leverage(
        market, side="buy", leverage="4", risk_profile="conservative"
    )
    assert outside_profile["reason"] == "outside_risk_profile_leverage_range"

    market["max_leverage"] = "3"
    market_cap_block = validate_margin_leverage(
        market, side="buy", leverage="4", risk_profile="aggressive"
    )
    assert market_cap_block["reason"] == "exceeds_nobitex_market_max_leverage"

    above_exchange_cap = validate_margin_leverage(
        market, side="buy", leverage="11", risk_profile="aggressive"
    )
    assert above_exchange_cap["reason"] == "exceeds_nobitex_max_leverage"

    market["max_leverage"] = "10"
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


def test_pool_capacity_is_separate_and_does_not_suppress_market_analysis():
    pools = {
        "status": "ok",
        "pools": [
            {"currency": "BTC", "capacity": "100", "filledCapacity": "100"},
            {"currency": "ETH", "capacity": "100", "filledCapacity": "20"},
            {"currency": "SOL", "capacity": "100", "filledCapacity": "20", "isActive": False},
        ],
    }
    report = build_margin_market_catalog(market_payload(), pools)
    rows = {row["symbol"]: row for row in report["markets"]}
    assert rows["BTCUSDT"]["pool_status"] == "exhausted"
    assert rows["BTCUSDT"]["public_market_gate_passed"] is True
    assert rows["ETHUSDT"]["pool_status"] == "active"
    assert rows["SOLUSDT"]["pool_status"] == "inactive"
    assert rows["SOLUSDT"]["market_active"] is False
    assert report["pools_count"] == 3
    assert report["execution_authorized"] is False


def test_missing_or_malformed_pool_snapshot_does_not_hide_markets():
    report = build_margin_market_catalog(market_payload(), {"status": "failed"})
    assert report["markets_count"] == 4
    assert report["pools"] == []
    assert all(row["pool_status"] == "unknown" for row in report["markets"])


def test_delegation_respects_pool_status_but_full_active_pool_remains_tradeable():
    market = {
        "public_market_gate_passed": True,
        "buy_enabled": True,
        "sell_enabled": True,
    }
    delegation = {
        "status": "ok",
        "limits": {
            "buy": [{"leverage": "2", "limit": "100"}],
            "sell": [{"leverage": "2", "limit": "100"}],
        },
    }
    full_pool = evaluate_user_delegation({**market, "pool_status": "exhausted"}, delegation)
    assert full_pool["user_tradeable"] is True
    inactive_pool = evaluate_user_delegation({**market, "pool_status": "inactive"}, delegation)
    assert inactive_pool["user_delegation_verified"] is True
    assert inactive_pool["user_tradeable"] is False


def test_explicitly_inactive_pool_blocks_new_leverage_validation_only():
    market = {
        "user_delegation_verified": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "pool_status": "inactive",
        "max_leverage": "3",
        "delegation_limits": {"buy": [{"leverage": "2", "limit": "100"}], "sell": []},
    }
    result = validate_margin_leverage(
        market, side="buy", leverage="2", risk_profile="conservative"
    )
    assert result["valid"] is False
    assert result["reason"] == "liquidity_pool_inactive"
    assert result["execution_authorized"] is False


def test_leverage_is_rejected_when_exchange_market_cap_is_unknown():
    market = {
        "user_delegation_verified": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "delegation_limits": {
            "buy": [{"leverage": "2", "limit": "1000"}],
            "sell": [{"leverage": "2", "limit": "0.1"}],
        },
    }
    result = validate_margin_leverage(
        market, side="buy", leverage="2", risk_profile="conservative"
    )
    assert result["valid"] is False
    assert result["reason"] == "market_leverage_unknown"
    assert result["execution_authorized"] is False


def test_concurrent_cold_catalog_fetches_are_singleflight_per_cache_key():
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
            if url.endswith("/liquidity-pools/list"):
                return Response({"status": "ok", "pools": []})
            raise AssertionError(f"unexpected endpoint: {url}")

    clear_market_catalog_cache()
    session = Session()
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(
                lambda _index: fetch_public_margin_market_catalog(
                    session=session,
                    cache_key="shared-public",
                ),
                range(6),
            ))

        assert all(result is results[0] for result in results)
        assert len(session.calls) == 2
        assert session.calls.count("https://apiv2.nobitex.ir/margin/markets/list") == 1
        assert session.calls.count("https://apiv2.nobitex.ir/liquidity-pools/list") == 1
    finally:
        clear_market_catalog_cache()



def test_exact_half_step_leverage_requires_matching_delegation_row():
    market = {
        "user_delegation_verified": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "pool_status": "active",
        "max_leverage": "2.5",
        "delegation_limits": {
            "buy": [{"leverage": "2.5", "limit": "250"}],
            "sell": [{"leverage": "2.5", "limit": "0.5"}],
        },
    }
    result = validate_margin_leverage(
        market, side="buy", leverage="2.5", risk_profile="conservative"
    )
    assert result["valid"] is True
    assert result["requested_leverage"] == "2.5"
    assert result["delegation_limit"] == "250"

    invalid = validate_margin_leverage(
        market, side="buy", leverage="2.25", risk_profile="conservative"
    )
    assert invalid["valid"] is False
    assert invalid["reason"] == "leverage_half_step_required"