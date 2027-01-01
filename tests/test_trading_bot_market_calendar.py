from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from services.trading_bot_market_calendar import (
    get_market_calendar_status,
    is_traditional_market_closed,
)

_CHICAGO = ZoneInfo("America/Chicago")


@pytest.mark.parametrize(
    ("symbol", "now", "expected"),
    [
        ("XAUTUSDT", datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc), True),
        ("XAUTUSDT", datetime(2026, 12, 20, 8, 30, tzinfo=timezone.utc), True),
        ("XAUTUSDT", datetime(2026, 12, 18, 8, 30, tzinfo=timezone.utc), False),
        ("XAUTUSDT", datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc), False),
        ("PAXGUSDT", datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc), False),
        ("BTCUSDT", datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc), False),
    ],
)
def test_gold_reference_weekly_calendar(symbol, now, expected):
    assert is_traditional_market_closed(symbol, now=now) is expected


@pytest.mark.parametrize(
    ("now", "expected", "reason"),
    [
        (datetime(2026, 12, 20, 16, 59, tzinfo=_CHICAGO), True, "weekly_session_closed"),
        (datetime(2026, 12, 20, 17, 0, tzinfo=_CHICAGO), False, None),
        (datetime(2026, 12, 21, 16, 30, tzinfo=_CHICAGO), True, "daily_maintenance"),
        (datetime(2026, 12, 21, 17, 0, tzinfo=_CHICAGO), False, None),
        (datetime(2026, 12, 25, 10, 0, tzinfo=_CHICAGO), True, "global_market_holiday"),
        (datetime(2027, 1, 1, 10, 0, tzinfo=_CHICAGO), True, "global_market_holiday"),
        (datetime(2027, 3, 26, 10, 0, tzinfo=_CHICAGO), True, "global_market_holiday"),
        (datetime(2027, 1, 18, 10, 0, tzinfo=_CHICAGO), True, "global_market_holiday"),
    ],
)
def test_gold_reference_session_and_global_holidays(now, expected, reason):
    from services.trading_bot_market_calendar import _is_gold_reference_closed

    closed, actual_reason = _is_gold_reference_closed(now)
    assert closed is expected
    assert actual_reason == reason


def test_crypto_is_not_affected_by_gold_market_holidays():
    holiday = datetime(2026, 12, 25, 10, 0, tzinfo=_CHICAGO)
    assert is_traditional_market_closed("BTCUSDT", now=holiday) is False


def test_calendar_requires_timezone_aware_datetime():
    with pytest.raises(ValueError, match="timezone_aware_clock_required"):
        is_traditional_market_closed("XAUTUSDT", now=datetime(2026, 12, 19, 12))


def test_calendar_status_explains_gold_holiday_without_claiming_quote_freshness():
    status = get_market_calendar_status(
        ["XAUTUSDT", "BTCUSDT"],
        now=datetime(2026, 12, 25, 10, 0, tzinfo=_CHICAGO),
    )
    assert status["markets"][0]["is_closed"] is True
    assert status["markets"][0]["closure_reason"] == "global_market_holiday"
    assert status["markets"][1]["is_closed"] is False
    assert status["quote_freshness_checked"] is False


def test_paper_entry_rejects_xaut_on_closed_global_reference_session(monkeypatch):
    import services.trading_bot_paper_entry as paper_entry
    from services.trading_bot_paper_entry import PaperEntryError

    monkeypatch.setattr(paper_entry, "_SYMBOLS", {"XAUTUSDT": "XAUT-USD"})
    with pytest.raises(PaperEntryError, match="paper_market_closed_reference"):
        paper_entry.create_confirmed_paper_entry(
            None,
            user_id=1,
            market_symbol="XAUTUSDT",
            timeframe="۱۵ دقیقه",
            leverage=1,
            idempotency_key="closed-reference-xaut-001",
            now=datetime(2026, 12, 25, 16, 0, tzinfo=timezone.utc),
        )


def test_main_account_preflight_blocks_xaut_on_closed_reference_session(monkeypatch):
    import services.trading_bot_main_preflight as main_preflight
    from services.trading_bot_main_preflight import MainAccountPreflightError

    monkeypatch.setattr(main_preflight, "is_traditional_market_closed", lambda symbol: symbol == "XAUTUSDT")
    with pytest.raises(MainAccountPreflightError, match="main_market_closed_reference"):
        main_preflight.build_main_account_preflight(
            market={"symbol": "XAUTUSDT"},
            direction="long",
            leverage=1,
            settings={"symbols": ["XAUTUSDT"], "direction": "both"},
            margin_wallet_payload={},
            positions_payload={},
            past_positions_payload={},
            delegation_payload={},
            open_margin_orders=0,
        )
