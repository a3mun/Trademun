from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from services import payment_cleanup, payment_zibal, subscription_service


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _FakeSession:
    def __init__(self, rows):
        self._rows = rows
        self.added = []
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def exec(self, statement):
        return _FakeResult(self._rows)

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True


def _make_stale_payment():
    return SimpleNamespace(
        id=1,
        status="pending",
        payment_method="zibal",
        created_at=datetime.now(timezone.utc) - timedelta(minutes=20),
        zibal_track_id="123",
        amount=100000,
        user_id=1,
        plan="pro",
        admin_note=None,
        zibal_ref_id=None,
    )


def test_verify_payment_valid_100(monkeypatch):
    monkeypatch.setattr(
        payment_zibal.requests,
        "post",
        lambda *args, **kwargs: _FakeResponse(
            {"result": 100, "amount": 1000000, "refNumber": "REF1"}
        ),
    )

    result = payment_zibal.verify_payment("123")

    assert result["ok"] is True
    assert result["duplicate"] is False
    assert result["amount"] == 1000000
    assert result["ref_id"] == "REF1"


def test_verify_payment_duplicate_201(monkeypatch):
    monkeypatch.setattr(
        payment_zibal.requests,
        "post",
        lambda *args, **kwargs: _FakeResponse({"result": 201}),
    )

    result = payment_zibal.verify_payment("123")

    assert result["ok"] is True
    assert result["duplicate"] is True


def test_verify_payment_gateway_rejection_non_transient(monkeypatch):
    monkeypatch.setattr(
        payment_zibal.requests,
        "post",
        lambda *args, **kwargs: _FakeResponse({"result": 202, "message": "failed"}),
    )

    result = payment_zibal.verify_payment("123")

    assert result["ok"] is False
    assert result["transient"] is False
    assert result["result_code"] == 202


def test_verify_payment_timeout_is_transient(monkeypatch):
    def _raise_timeout(*args, **kwargs):
        raise TimeoutError("timeout")

    monkeypatch.setattr(payment_zibal.requests, "post", _raise_timeout)

    result = payment_zibal.verify_payment("123")

    assert result["ok"] is False
    assert result["transient"] is True


def test_cleanup_preserves_pending_on_transient_error(monkeypatch):
    pr = _make_stale_payment()
    fake_session = _FakeSession([pr])
    activation_called = False

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": False, "transient": True, "error": "timeout"},
    )

    def _fail_if_called(*args, **kwargs):
        nonlocal activation_called
        activation_called = True
        return {"ok": True}

    monkeypatch.setattr(
        subscription_service, "activate_or_reserve_subscription", _fail_if_called
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "pending"
    assert activation_called is False
    assert fake_session.committed is False


def test_cleanup_rejects_on_non_transient_failure(monkeypatch):
    pr = _make_stale_payment()
    fake_session = _FakeSession([pr])

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": False, "transient": False, "error": "failed"},
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "rejected"
    assert fake_session.committed is True


def test_cleanup_flags_missing_amount_as_needs_review(monkeypatch):
    pr = _make_stale_payment()
    fake_session = _FakeSession([pr])
    activation_called = False

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": True, "amount": None, "ref_id": "R1"},
    )

    def _fail_if_called(*args, **kwargs):
        nonlocal activation_called
        activation_called = True
        return {"ok": True}

    monkeypatch.setattr(
        subscription_service, "activate_or_reserve_subscription", _fail_if_called
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "needs_review"
    assert activation_called is False
    assert fake_session.committed is True


def test_cleanup_flags_mismatched_amount_as_needs_review(monkeypatch):
    pr = _make_stale_payment()
    fake_session = _FakeSession([pr])
    activation_called = False

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": True, "amount": 555, "ref_id": "R1"},
    )

    def _fail_if_called(*args, **kwargs):
        nonlocal activation_called
        activation_called = True
        return {"ok": True}

    monkeypatch.setattr(
        subscription_service, "activate_or_reserve_subscription", _fail_if_called
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "needs_review"
    assert activation_called is False
    assert fake_session.committed is True


def test_cleanup_flags_activation_failure_as_needs_review(monkeypatch):
    pr = _make_stale_payment()
    fake_session = _FakeSession([pr])

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": True, "amount": 1000000, "ref_id": "R1"},
    )
    monkeypatch.setattr(
        subscription_service,
        "activate_or_reserve_subscription",
        lambda *args, **kwargs: {"ok": False, "error": "boom"},
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "needs_review"
    assert fake_session.committed is True


def test_cleanup_approves_valid_matching_payment(monkeypatch):
    pr = _make_stale_payment()
    fake_session = _FakeSession([pr])
    activation_calls = []

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": True, "amount": 1000000, "ref_id": "R1"},
    )

    def _activate(session, user_id, plan):
        activation_calls.append((session, user_id, plan))
        return {"ok": True}

    monkeypatch.setattr(
        subscription_service, "activate_or_reserve_subscription", _activate
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "approved"
    assert pr.zibal_ref_id == "R1"
    assert activation_calls == [(fake_session, 1, "pro")]
    assert fake_session.committed is True

def test_cleanup_flags_missing_expected_amount_as_needs_review(monkeypatch):
    pr = _make_stale_payment()
    pr.amount = 0
    fake_session = _FakeSession([pr])
    activation_called = False

    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)
    monkeypatch.setattr(
        payment_zibal,
        "verify_payment",
        lambda _track_id: {"ok": True, "amount": 1000000, "ref_id": "R1"},
    )

    def _fail_if_called(*args, **kwargs):
        nonlocal activation_called
        activation_called = True
        return {"ok": True}

    monkeypatch.setattr(
        subscription_service, "activate_or_reserve_subscription", _fail_if_called
    )

    payment_cleanup.cleanup_stale_zibal_payments()

    assert pr.status == "needs_review"
    assert activation_called is False
    assert fake_session.committed is True
