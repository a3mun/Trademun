from decimal import Decimal

from services import nobitex_wallet_valuation as valuation


def test_rls_wallet_amount_is_converted_from_rial_to_toman_and_threshold_applied(monkeypatch):
    valuation.clear_wallet_price_cache()
    monkeypatch.setattr("core.nobitex_fetcher._get", lambda *_args, **_kwargs: {"status": "ok", "stats": {}})
    rows = [
        {"currency": "rls", "type": "spot", "active_balance": "10000", "blocked_balance": "0", "total_balance": "10000"},
        {"currency": "rls", "type": "margin", "active_balance": "9990", "blocked_balance": "0", "total_balance": "9990"},
        {"currency": "btc", "type": "spot", "active_balance": "0", "blocked_balance": "0", "total_balance": "0"},
    ]
    visible, totals = valuation.value_wallet_snapshot(rows)
    assert len(visible) == 1
    assert visible[0]["value_toman"] == "1000.0"
    assert visible[0]["unit_label"] == "تومان"
    assert visible[0]["display_total_balance"] == "1000"
    assert totals["spot"] == "1000.0"
    assert totals["margin"] == "999.0"
    assert totals["total"] == "1999.0"


def test_usdt_and_crypto_values_use_market_rates_and_small_rows_stay_in_total(monkeypatch):
    valuation.clear_wallet_price_cache()
    payloads = {
        "rls": {"status": "ok", "stats": {"usdt-rls": {"latest": "1000000"}}},
        "usdt": {"status": "ok", "stats": {"btc-usdt": {"latest": "2"}}},
    }
    monkeypatch.setattr(
        "core.nobitex_fetcher._get",
        lambda url, params=None: payloads.get(params["dstCurrency"], {"status": "ok", "stats": {}}),
    )
    rows = [
        {"currency": "usdt", "type": "margin", "active_balance": "2.5", "blocked_balance": "0", "total_balance": "2.5"},
        {"currency": "btc", "type": "spot", "active_balance": "0.0001", "blocked_balance": "0", "total_balance": "0.0001"},
    ]
    visible, totals = valuation.value_wallet_snapshot(rows)
    assert len(visible) == 1
    assert visible[0]["currency"] == "USDT"
    assert visible[0]["value_toman"] == "250000.0"
    assert totals["spot"] == "20.0000"
    assert totals["margin"] == "250000.0"
    assert totals["valuation_complete"] == "true"


def test_unknown_market_price_is_not_guessed_or_added_to_totals(monkeypatch):
    valuation.clear_wallet_price_cache()
    monkeypatch.setattr("core.nobitex_fetcher._get", lambda *_args, **_kwargs: {"status": "ok", "stats": {}})
    rows = [{
        "currency": "unlistedcoin", "type": "spot",
        "active_balance": "10", "blocked_balance": "0", "total_balance": "10",
    }]
    visible, totals = valuation.value_wallet_snapshot(rows)
    assert visible == []
    assert totals["total"] == "0"
    assert totals["valuation_complete"] == "false"



def test_wallet_valuation_exposes_active_usdt_total_without_guessing(monkeypatch):
    valuation.clear_wallet_price_cache()
    payloads = {
        "rls": {"status": "ok", "stats": {"usdt-rls": {"latest": "1000000"}}},
        "usdt": {"status": "ok", "stats": {"btc-usdt": {"latest": "60000"}}},
    }
    monkeypatch.setattr(
        "core.nobitex_fetcher._get",
        lambda url, params=None: payloads.get(params["dstCurrency"], {"status": "ok", "stats": {}}),
    )
    rows = [
        {"currency": "usdt", "type": "spot", "active_balance": "100", "blocked_balance": "20", "total_balance": "120"},
        {"currency": "btc", "type": "margin", "active_balance": "0.01", "blocked_balance": "0.005", "total_balance": "0.015"},
    ]
    visible, totals = valuation.value_wallet_snapshot(rows)
    assert totals["spot_active_usdt"] == "100"
    assert Decimal(totals["margin_active_usdt"]) == Decimal("600")
    assert Decimal(totals["total_active_usdt"]) == Decimal("700")
    assert Decimal(totals["spot_blocked_usdt"]) == Decimal("20")
    assert Decimal(totals["margin_blocked_usdt"]) == Decimal("300")
    assert Decimal(totals["total_blocked_usdt"]) == Decimal("320")
    assert totals["margin_usdt_valuation_complete"] == "true"
    assert Decimal(totals["total_usdt"]) == Decimal("1020")
    assert visible[0]["active_value_usdt"] == "100"
