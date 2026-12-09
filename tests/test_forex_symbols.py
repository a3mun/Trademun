from core import forex_symbols


def test_btc_usdt_is_first_global_default(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT", "ETHUSDT"))
    items = forex_symbols.get_global_market_symbols()
    assert items[0]["ticker"] == "BTC-USD"
    assert items[0]["name"] == "بیت‌کوین / تتر (جهانی)"
    assert items[1]["ticker"] == "XAU-USD"
    assert forex_symbols.get_global_symbol_map()["BTC-USD"] == "BTCUSDT"


def test_global_pairs_are_limited_to_nobitex_overlap(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT", "ETHUSDT"))
    mapping = forex_symbols.get_global_symbol_map()
    assert mapping["BTC-USD"] == "BTCUSDT"
    assert mapping["ETH-USD"] == "ETHUSDT"
    assert all(pair in {str(value).upper() for value in forex_symbols.NOBITEX_SYMBOLS.values()} for pair in ("BTCUSDT", "ETHUSDT"))
