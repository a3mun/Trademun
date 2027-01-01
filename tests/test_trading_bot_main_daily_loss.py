from datetime import datetime, timezone

import pytest

from services.trading_bot_main_daily_loss import (
    MainDailyLossError,
    calculate_daily_realized_loss,
)


NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def payload(rows=None, **overrides):
    return {
        "status": "ok",
        "hasNext": False,
        "positions": rows or [],
        **overrides,
    }


def closed_position(pnl, *, closed_at="2026-12-27T09:00:00+00:00", status="Closed", **overrides):
    return {
        "id": 1,
        "status": status,
        "dstCurrency": "usdt",
        "closedAt": closed_at,
        "PNL": pnl,
        **overrides,
    }


def calculate(rows, **kwargs):
    return calculate_daily_realized_loss(
        past_positions_payload=payload(rows),
        allocation_usdt="100",
        max_daily_loss_pct="3",
        now=NOW,
        **kwargs,
    )


def test_daily_loss_sums_only_gross_losses_from_current_utc_day():
    result = calculate([
        closed_position("-1.5"),
        closed_position("−0.5", status="Liquidated"),
        closed_position("4.0"),
        closed_position("-99", closed_at="2026-12-26T23:59:59+00:00"),
    ])
    assert result["daily_realized_loss_usdt"] == "2.0"
    assert result["daily_loss_limit_usdt"] == "3"
    assert result["daily_loss_remaining_usdt"] == "1.0"
    assert result["closed_positions_today"] == 3
    assert result["losing_positions_today"] == 2
    assert result["daily_loss_limit_reached"] is False


def test_daily_loss_limit_is_reached_at_exact_threshold():
    result = calculate([closed_position("-3")])
    assert result["daily_realized_loss_usdt"] == "3"
    assert result["daily_loss_remaining_usdt"] == "0"
    assert result["daily_loss_limit_reached"] is True


def test_daily_loss_accepts_empty_history():
    result = calculate([])
    assert result["daily_realized_loss_usdt"] == "0"
    assert result["closed_positions_today"] == 0
    assert result["daily_loss_limit_reached"] is False


@pytest.mark.parametrize(
    ("exchange_payload", "error"),
    [
        ({"positions": []}, "daily_positions_status_unknown"),
        ({"status": "ok", "hasNext": True, "positions": []}, "daily_positions_snapshot_incomplete"),
        ({"status": "ok", "hasNext": False, "positions": [None]}, "daily_position_data_invalid"),
        ({"status": "ok", "hasNext": False, "positions": [closed_position("-1", dstCurrency="btc")]}, "daily_position_quote_currency_invalid"),
        ({"status": "ok", "hasNext": False, "positions": [closed_position("-1", closedAt=None)]}, "daily_position_close_time_unavailable"),
        ({"status": "ok", "hasNext": False, "positions": [closed_position(None)]}, "daily_position_pnl_unavailable"),
        ({"status": "ok", "hasNext": False, "positions": [closed_position("-1", status="Open")]}, "daily_position_status_invalid"),
    ],
)
def test_daily_loss_fails_closed_on_incomplete_or_invalid_exchange_data(exchange_payload, error):
    with pytest.raises(MainDailyLossError, match=error):
        calculate_daily_realized_loss(
            past_positions_payload=exchange_payload,
            allocation_usdt="100",
            max_daily_loss_pct="3",
            now=NOW,
        )


def test_daily_loss_rejects_naive_or_future_close_timestamps():
    with pytest.raises(MainDailyLossError, match="daily_position_close_time_invalid"):
        calculate([closed_position("-1", closed_at="2026-12-27T09:00:00")])
    with pytest.raises(MainDailyLossError, match="daily_position_close_time_in_future"):
        calculate([closed_position("-1", closed_at="2026-12-27T13:00:00+00:00")])


def test_daily_loss_rejects_invalid_limit_configuration():
    with pytest.raises(MainDailyLossError, match="daily_loss_limit_invalid"):
        calculate_daily_realized_loss(
            past_positions_payload=payload(),
            allocation_usdt="100",
            max_daily_loss_pct="0",
            now=NOW,
        )
