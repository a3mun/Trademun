from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from api.routers.extension import _get_active_paid_extension_subscription


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _FakeSession:
    def __init__(self, rows):
        self.rows = rows

    def exec(self, _statement):
        return _FakeResult(
            [row for row in self.rows if row.status in {"active", "expired"}]
        )


def _subscription(plan, *, status="active", start_date=None, end_date=None, id=1):
    return SimpleNamespace(
        plan=plan,
        status=status,
        start_date=start_date,
        end_date=end_date,
        id=id,
    )


def test_extension_access_uses_any_current_paid_subscription_not_latest_row():
    now = datetime.now(timezone.utc)
    older_valid = _subscription("pro", end_date=now + timedelta(days=10), id=1)
    newer_future_reservation = _subscription(
        "pro",
        status="reserved",
        start_date=now + timedelta(days=5),
        end_date=now + timedelta(days=35),
        id=2,
    )
    session = _FakeSession([older_valid, newer_future_reservation])

    assert _get_active_paid_extension_subscription(session, 7, now) is older_valid


def test_extension_access_rejects_free_expired_and_future_paid_subscriptions():
    now = datetime.now(timezone.utc)
    rows = [
        _subscription("free", end_date=now + timedelta(days=10), id=1),
        _subscription("pro", end_date=now - timedelta(seconds=1), id=2),
        _subscription(
            "pro",
            start_date=now + timedelta(seconds=1),
            end_date=now + timedelta(days=10),
            id=3,
        ),
    ]

    assert _get_active_paid_extension_subscription(_FakeSession(rows), 7, now) is None


def test_extension_access_accepts_legacy_expired_status_with_valid_date_window():
    now = datetime.now(timezone.utc)
    legacy_paid = _subscription(
        "pro",
        status="expired",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=1),
    )

    assert _get_active_paid_extension_subscription(
        _FakeSession([legacy_paid]), 7, now
    ) is legacy_paid
