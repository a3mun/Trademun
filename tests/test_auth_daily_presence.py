from datetime import datetime, timezone

from api.auth import should_refresh_daily_presence


def test_presence_is_recorded_when_no_previous_value_exists():
    assert should_refresh_daily_presence(None, datetime(2026, 12, 27, 10, tzinfo=timezone.utc))


def test_presence_is_not_refreshed_twice_on_same_tehran_day():
    previous = datetime(2026, 12, 27, 2, tzinfo=timezone.utc)
    current = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)

    assert not should_refresh_daily_presence(previous, current)


def test_presence_refreshes_after_tehran_midnight_even_when_utc_date_is_same():
    previous = datetime(2026, 12, 26, 20, tzinfo=timezone.utc)
    current = datetime(2026, 12, 26, 21, tzinfo=timezone.utc)

    assert should_refresh_daily_presence(previous, current)


def test_naive_database_timestamp_is_treated_as_utc():
    previous = datetime(2026, 12, 27, 2)
    current = datetime(2026, 12, 27, 10, tzinfo=timezone.utc)

    assert not should_refresh_daily_presence(previous, current)
