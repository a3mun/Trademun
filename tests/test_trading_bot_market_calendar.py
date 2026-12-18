from datetime import datetime, timezone

import pytest

from services.trading_bot_market_calendar import is_traditional_market_closed


@pytest.mark.parametrize(
    ("symbol", "now", "expected"),
    [
        ("XAUTUSDT", datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc), True),
        ("XAUTUSDT", datetime(2026, 12, 20, 8, 30, tzinfo=timezone.utc), True),
        ("XAUTUSDT", datetime(2026, 12, 18, 8, 30, tzinfo=timezone.utc), False),
        ("XAUTUSDT", datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc), False),
        ("PAXGUSDT", datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc), True),
        ("BTCUSDT", datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc), False),
    ],
)
def test_traditional_market_weekend_calendar(symbol, now, expected):
    assert is_traditional_market_closed(symbol, now=now) is expected


def test_calendar_requires_timezone_aware_datetime():
    with pytest.raises(ValueError, match="timezone_aware_clock_required"):
        is_traditional_market_closed("XAUTUSDT", now=datetime(2026, 12, 19, 12))


def test_paper_entry_rejects_xaut_on_tehran_weekend_before_database_access(monkeypatch):
    import services.trading_bot_paper_entry as paper_entry

    monkeypatch.setattr(paper_entry, "_SYMBOLS", {"XAUTUSDT": "XAUT-USD"})

    with pytest.raises(paper_entry.PaperEntryError, match="paper_market_closed_weekend"):
        paper_entry.create_confirmed_paper_entry(
            None,
            user_id=1,
            market_symbol="XAUTUSDT",
            timeframe="۱۵ دقیقه",
            leverage=1,
            idempotency_key="weekend-xaut-entry-001",
            now=datetime(2026, 12, 19, 8, 30, tzinfo=timezone.utc),
        )


def test_main_account_preflight_blocks_xaut_on_weekend(monkeypatch):
    import services.trading_bot_main_preflight as main_preflight

    monkeypatch.setattr(main_preflight, "is_traditional_market_closed", lambda symbol: symbol == "XAUTUSDT")

    with pytest.raises(main_preflight.MainAccountPreflightError, match="main_market_closed_weekend"):
        main_preflight.build_main_account_preflight(
            market={"symbol": "XAUTUSDT"},
            direction="long",
            leverage=1,
            settings={"symbols": ["XAUTUSDT"], "direction": "both"},
            margin_wallet_payload={},
            positions_payload={},
            delegation_payload={},
            open_margin_orders=0,
        )
