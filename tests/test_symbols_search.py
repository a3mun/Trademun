from api.routers import symbols as symbols_router
from core import market_lists


def test_persian_symbol_query_uses_live_tsetmc_when_local_catalog_has_no_match(monkeypatch):
    monkeypatch.setattr(symbols_router, "get_global_market_symbols", lambda: [])
    monkeypatch.setattr(symbols_router, "SYMBOLS", {})
    monkeypatch.setattr(market_lists, "get_iran_stock_map", lambda: {})
    searched = []
    monkeypatch.setattr(
        symbols_router,
        "_search_tsetmc_live",
        lambda query: searched.append(query) or [("فملی", "ملی صنایع مس")],
    )

    result = symbols_router._search_sync("فملی", 10)

    assert searched == ["فملی"]
    assert any(item["ticker"] == "فملی" and item["source"] == "tsetmc" for item in result["items"])
