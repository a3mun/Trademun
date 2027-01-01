"""Safety checks for the admin signal reset date range."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from api.routers.backtest import _reset_range


def test_reset_range_allows_only_december_2_2026_onward():
    start = datetime(2026, 12, 2, tzinfo=timezone.utc)
    # Use a deterministic timestamp after the allowed reset boundary.
    end = datetime(2026, 12, 3, tzinfo=timezone.utc)
    parsed_start, parsed_end = _reset_range(start, end)
    assert parsed_start == start
    assert parsed_end == end


def test_reset_range_rejects_any_start_before_december_2():
    start = datetime(2026, 12, 1, 23, 59, tzinfo=timezone.utc)
    end = datetime.now(timezone.utc)
    with pytest.raises(HTTPException) as exc:
        _reset_range(start, end)
    assert exc.value.status_code == 400


def test_reset_range_rejects_naive_datetimes():
    with pytest.raises(HTTPException) as exc:
        _reset_range(datetime(2026, 12, 2), datetime.now(timezone.utc))
    assert exc.value.status_code == 422


def test_reset_range_rejects_future_end():
    start = datetime(2026, 12, 2, tzinfo=timezone.utc)
    end = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(days=30)
    with pytest.raises(HTTPException) as exc:
        _reset_range(start, end)
    assert exc.value.status_code == 400
