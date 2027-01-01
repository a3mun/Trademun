import asyncio

from fastapi.concurrency import run_in_threadpool

from core.data_diagnostics import (
    begin_data_diagnostics,
    forex_data_error_message,
    get_data_diagnostics,
    record_data_diagnostic,
)


def test_request_diagnostics_mutable_state_is_visible_from_analysis_worker_thread():
    async def scenario():
        begin_data_diagnostics()
        await run_in_threadpool(
            record_data_diagnostic,
            "forex",
            "stale_candles",
            ticker="XAU-USD",
            timeframe="۱ دقیقه",
        )
        return get_data_diagnostics()

    result = asyncio.run(scenario())
    assert result["source"] == "forex"
    assert result["reason"] == "stale_candles"
    assert result["ticker"] == "XAU-USD"


def test_forex_error_messages_distinguish_provider_staleness_and_insufficient_data():
    stale = forex_data_error_message({"reason": "stale_candles"})
    insufficient = forex_data_error_message({"reason": "insufficient_candles"})
    provider = forex_data_error_message({"reason": "provider_request_failed"})

    assert stale != insufficient
    assert insufficient != provider
    assert "قدیمی" in stale
    assert "کافی نیست" in insufficient
    assert "ارتباط" in provider


def test_forex_error_message_has_safe_fallback_for_unknown_diagnostics():
    message = forex_data_error_message({})
    assert "داده تازه" in message
