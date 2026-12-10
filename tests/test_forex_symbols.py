from core import forex_symbols, sources


def test_btc_usdt_is_first_global_default(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT", "ETHUSDT"))
    items = forex_symbols.get_global_market_symbols()
    assert items[0]["ticker"] == "BTC-USD"
    assert items[0]["name"] == "بیت‌کوین / تتر (جهانی)"
    assert items[1]["ticker"] == "BTCUSD-USD"
    assert items[2]["ticker"] == "XAU-USD"
    assert forex_symbols.get_global_symbol_map()["BTC-USD"] == "BTCUSDT"
    assert forex_symbols.get_global_symbol_map()["BTCUSD-USD"] == "BTCUSD"


def test_global_pairs_are_limited_to_nobitex_overlap(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT", "ETHUSDT"))
    mapping = forex_symbols.get_global_symbol_map()
    assert mapping["BTC-USD"] == "BTCUSDT"
    assert mapping["BTCUSD-USD"] == "BTCUSD"
    assert mapping["ETH-USD"] == "ETHUSDT"
    assert all(pair in {str(value).upper() for value in forex_symbols.NOBITEX_SYMBOLS.values()} for pair in ("BTCUSDT", "ETHUSDT"))


def test_wti_is_removed_from_supported_global_catalog(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT",))
    items = forex_symbols.get_global_market_symbols()
    assert all(item["ticker"] != "USOIL-USD" for item in items)


def test_btc_global_pairs_are_kept_on_forex_without_breaking_crypto_default(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT",))
    assert sources.detect_source_for_ticker("BTC-USD") == "nobitex"
    assert sources.detect_source_for_ticker("BTCUSD-USD") == "forex"
    assert sources.is_symbol_available_in_source("BTC-USD", "nobitex")
    assert sources.is_symbol_available_in_source("BTC-USD", "forex")
    for ticker in ("BTC-USD", "BTCUSD-USD"):
        resolved_ticker, resolved_source, _ = sources.resolve_symbol_and_source(ticker, "forex")
        assert resolved_ticker == ticker
        assert resolved_source == "forex"


def test_dynamic_shared_crypto_pair_stays_on_forex(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_get_shared_biquote_symbols", lambda: ("BTCUSDT", "ETHUSDT"))
    resolved_ticker, resolved_source, _ = sources.resolve_symbol_and_source("ETH-USD", "forex")
    assert (resolved_ticker, resolved_source) == ("ETH-USD", "forex")
    assert sources.is_symbol_available_in_source("ETH-USD", "forex")
