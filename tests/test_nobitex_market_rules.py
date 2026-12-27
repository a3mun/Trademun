from decimal import Decimal

import pytest

from services.nobitex_market_rules import (
    NobitexMarketRulesError,
    parse_nobitex_market_rules,
    round_quantity_down,
    round_price_to_step,
)


def options_payload():
    return {
        "status": "ok",
        "nobitex": {
            "minOrders": {"usdt": "11", "rls": "3000000"},
            "amountPrecisions": {"BTCUSDT": "0.000001", "ETHUSDT": "0.00001"},
            "pricePrecisions": {"BTCUSDT": "0.01"},
        },
    }


def test_market_rules_keep_generic_minimum_as_reference_and_read_symbol_step():
    rules = parse_nobitex_market_rules(options_payload(), "BTCUSDT")
    assert rules.min_notional == Decimal("11")
    assert rules.amount_step == Decimal("0.000001")
    assert rules.price_step == Decimal("0.01")
    assert rules.quote_currency == "USDT"


def test_market_rules_keep_generic_usdt_reference_and_symbol_step():
    rules = parse_nobitex_market_rules(options_payload(), "ETHUSDT")
    assert rules.min_notional == Decimal("11")
    assert rules.amount_step == Decimal("0.00001")


@pytest.mark.parametrize(
    ("payload", "symbol", "reason"),
    [
        (None, "BTCUSDT", "market_rules_response_invalid"),
        ({"status": "failed"}, "BTCUSDT", "market_rules_response_invalid"),
        ({"status": "ok", "nobitex": {}}, "BTCUSDT", "market_rules_tables_missing"),
        (options_payload(), "UNKNOWNUSDT", "market_rule_amount_step_missing"),
        (options_payload(), "BTCIRT", "unsupported_market_rule_quote"),
    ],
)
def test_market_rules_fail_closed_on_missing_or_unsupported_data(payload, symbol, reason):
    with pytest.raises(NobitexMarketRulesError, match=reason):
        parse_nobitex_market_rules(payload, symbol)




def test_margin_market_rules_do_not_require_generic_options_minimum():
    payload = {
        "status": "ok",
        "nobitex": {
            "amountPrecisions": {"BTCUSDT": "0.000001"},
            "pricePrecisions": {"BTCUSDT": "0.01"},
        },
    }
    rules = parse_nobitex_market_rules(payload, "BTCUSDT")
    assert rules.min_notional is None
    assert rules.amount_step == Decimal("0.000001")

def test_quantity_rounds_down_to_exchange_step_without_rounding_up_risk():
    assert round_quantity_down("0.12345678", "0.00001") == Decimal("0.12345")
    assert round_quantity_down("1.234", "0.05") == Decimal("1.20")


@pytest.mark.parametrize(
    ("price", "direction", "expected"),
    [
        ("100.001", "up", Decimal("100.01")),
        ("100.019", "down", Decimal("100.01")),
        ("100.010", "up", Decimal("100.01")),
    ],
)
def test_price_rounding_uses_exchange_tick_without_rounding_favorably(price, direction, expected):
    assert round_price_to_step(price, "0.01", direction=direction) == expected


def test_price_rounding_rejects_unknown_direction():
    with pytest.raises(NobitexMarketRulesError, match="invalid_price_rounding_direction"):
        round_price_to_step("100", "0.01", direction="nearest")


def test_quantity_below_precision_is_rejected():
    with pytest.raises(NobitexMarketRulesError, match="quantity_below_market_precision"):
        round_quantity_down("0.0000004", "0.000001")



def test_public_options_fetch_uses_unauthenticated_endpoint_and_cache(monkeypatch):
    from services import nobitex_market_rules as adapter

    adapter.clear_market_rules_cache()

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return options_payload()

    class Session:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            return Response()

    session = Session()
    first = adapter.fetch_public_market_rules(session=session, symbol="BTCUSDT")
    second = adapter.fetch_public_market_rules(session=session, symbol="ETHUSDT")

    assert first.min_notional == Decimal("11")
    assert second.amount_step == Decimal("0.00001")
    assert len(session.calls) == 1
    assert session.calls[0][0] == adapter.NOBITEX_OPTIONS_URL
    assert session.calls[0][1]["timeout"] == adapter.HTTP_TIMEOUT_SECONDS
    assert "Authorization" not in session.calls[0][1]["headers"]
    adapter.clear_market_rules_cache()
