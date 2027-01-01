from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from core import tsetmc_fetcher


_TZ = ZoneInfo("Asia/Tehran")


def _trade_fields(moment: datetime) -> dict:
    local = moment.astimezone(_TZ)
    return {
        "finalLastDate": int(local.strftime("%Y%m%d")),
        "lastHEven": int(local.strftime("%H%M%S")),
    }


def _quote_payload(moment: datetime | None, **overrides) -> dict:
    info = {
        "pDrCotVal": 12500,
        "priceYesterday": 12300,
        "priceFirst": 12400,
        "priceMin": 12200,
        "priceMax": 12600,
        "pClosing": 12480,
        "instrumentState": {"cEtavalTitle": "مجاز"},
    }
    if moment is not None:
        info.update(_trade_fields(moment))
    info.update(overrides)
    return {"closingPriceInfo": info}


def _mock_tsetmc(monkeypatch, payload):
    monkeypatch.setattr(
        tsetmc_fetcher,
        "search_tsetmc_symbol",
        lambda symbol: {"insCode": "123", "symbol": symbol},
    )
    monkeypatch.setattr(tsetmc_fetcher, "_get", lambda url: payload)


def test_tsetmc_quote_uses_exchange_trade_time_and_is_fresh(monkeypatch):
    trade_at = datetime.now(_TZ) - timedelta(seconds=5)
    _mock_tsetmc(monkeypatch, _quote_payload(trade_at))

    quote = tsetmc_fetcher.fetch_tsetmc_live_quote("فولاد")

    assert quote is not None
    assert quote["price"] == 12500.0
    assert quote["price_type"] == "last_trade"
    assert quote["is_stale"] is False
    assert quote["market_status"] == "مجاز"
    assert quote["observed_at"] is not None
    assert quote["age_seconds"] is not None
    assert 0 <= quote["age_seconds"] <= 10


def test_tsetmc_previous_session_quote_is_not_marked_live(monkeypatch):
    previous_session = datetime.now(_TZ) - timedelta(days=1)
    _mock_tsetmc(monkeypatch, _quote_payload(previous_session))

    quote = tsetmc_fetcher.fetch_tsetmc_live_quote("فولاد")

    assert quote is not None
    assert quote["price"] == 12500.0
    assert quote["is_stale"] is True
    assert quote["age_seconds"] > 120


def test_tsetmc_closing_price_fallback_is_always_stale(monkeypatch):
    trade_at = datetime.now(_TZ) - timedelta(seconds=2)
    _mock_tsetmc(
        monkeypatch,
        _quote_payload(trade_at, pDrCotVal=0, pClosing=12480),
    )

    quote = tsetmc_fetcher.fetch_tsetmc_live_quote("فولاد")

    assert quote is not None
    assert quote["price"] == 12480.0
    assert quote["price_type"] == "closing"
    assert quote["is_stale"] is True


def test_tsetmc_quote_without_exchange_timestamp_is_stale(monkeypatch):
    _mock_tsetmc(monkeypatch, _quote_payload(None))

    quote = tsetmc_fetcher.fetch_tsetmc_live_quote("فولاد")

    assert quote is not None
    assert quote["is_stale"] is True
    assert quote["observed_at"] is None



def test_stale_tsetmc_quote_is_not_injected_into_analysis_price(monkeypatch):
    from services import analyzer_service

    monkeypatch.setattr(
        "core.tsetmc_fetcher.fetch_tsetmc_live_quote",
        lambda ticker: {
            "price": 99999,
            "is_stale": True,
            "price_type": "last_trade",
        },
    )

    assert analyzer_service._resolve_live_price("فولاد", "tsetmc", 12500) == 12500


def test_tsetmc_closing_price_fallback_is_not_treated_as_live_analysis_price():
    from services.analyzer_service import _has_fresh_tsetmc_trade

    assert _has_fresh_tsetmc_trade({
        "price": 12500,
        "is_stale": True,
        "price_type": "last_trade",
    }) is False
    assert _has_fresh_tsetmc_trade({
        "price": 12500,
        "is_stale": False,
        "price_type": "closing",
    }) is False
    assert _has_fresh_tsetmc_trade({
        "price": 12500,
        "is_stale": False,
        "price_type": "last_trade",
    }) is True



def test_quote_router_preserves_tsetmc_trade_freshness_metadata(monkeypatch):
    from core import data_fetcher

    expected = {
        "ticker": "فولاد",
        "price": 12500.0,
        "change_pct": 1.2,
        "source": "tsetmc",
        "observed_at": datetime.now(_TZ).isoformat(),
        "age_seconds": 3.0,
        "is_stale": True,
        "price_type": "last_trade",
        "market_status": "مجاز",
    }
    monkeypatch.setattr(tsetmc_fetcher, "fetch_tsetmc_live_quote", lambda symbol: expected)
    result = data_fetcher.fetch_quote_by_source("فولاد", "tsetmc")

    assert result["is_stale"] is True
    assert result["observed_at"] == expected["observed_at"]
    assert result["price_type"] == "last_trade"
    assert result["market_status"] == "مجاز"


def test_tsetmc_daily_candle_fallback_is_explicitly_stale(monkeypatch):
    from core import data_fetcher

    monkeypatch.setattr(tsetmc_fetcher, "fetch_tsetmc_live_quote", lambda symbol: None)
    frame = pd.DataFrame(
        {"close": [12000.0, 12400.0]},
        index=pd.date_range("2026-12-20", periods=2, freq="D"),
    )
    monkeypatch.setattr(tsetmc_fetcher, "fetch_tsetmc_for_symbol", lambda symbol: frame)

    result = data_fetcher.fetch_quote_by_source("فولاد", "tsetmc")

    assert result["price"] == 12400.0
    assert result["is_stale"] is True
    assert result["price_type"] == "closing"
    assert result["observed_at"] is None
