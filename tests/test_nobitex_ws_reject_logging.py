import logging
from datetime import datetime, timezone

from services import data_service


def test_nobitex_ws_reject_log_rate_limited_per_ticker_and_reason(caplog):
    data_service._nobitex_ws_reject_log_at.clear()
    with caplog.at_level(logging.INFO, logger=data_service.logger.name):
        data_service._log_nobitex_ws_reject("BTC-USD", "missing_price", 0.096)
        data_service._log_nobitex_ws_reject("BTC-USD", "missing_price", 0.096)
        records = [r for r in caplog.records if r.levelno == logging.INFO]
        assert len(records) == 1

        data_service._log_nobitex_ws_reject("BTC-USD", "stale_trade", 0.096)
        records = [r for r in caplog.records if r.levelno == logging.INFO]
        assert len(records) == 2


def test_fetch_quote_nobitex_reports_missing_price_reason(monkeypatch, caplog):
    data_service._nobitex_ws_reject_log_at.clear()
    now_iso = datetime.now(timezone.utc).isoformat()

    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_price_snapshot",
        lambda _ticker: {
            "price": None,
            "price_observed_at": None,
            "observed_at": now_iso,
            "timestamp_source": "exchange_last_update",
            "price_timestamp_source": None,
        },
    )
    monkeypatch.setattr(data_service, "fetch_quote_by_source", lambda *args, **kwargs: None)

    with caplog.at_level(logging.INFO, logger=data_service.logger.name):
        data_service.fetch_quote("BTC-USD", source="nobitex")

    info_messages = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert any("reason=missing_price" in msg for msg in info_messages)
  
