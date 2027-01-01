from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy.dialects import postgresql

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
        self.statements = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def exec(self, statement):
        self.statements.append(statement)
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

class _CallbackResult:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row


class _CallbackSession:
    def __init__(self, payment):
        self.payment = payment
        self.added = []
        self.committed = False
        self.statements = []

    def exec(self, statement):
        self.statements.append(statement)
        return _CallbackResult(self.payment)

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True

    def get(self, model, object_id):
        return SimpleNamespace(phone="09120000000")


def _make_callback_payment(status="pending"):
    return SimpleNamespace(
        id=9,
        status=status,
        zibal_track_id="123",
        zibal_ref_id=None,
        amount=100000,
        user_id=1,
        plan="pro",
        admin_note=None,
        reviewed_at=None,
        reviewed_by=None,
    )


def test_zibal_callback_keeps_payment_pending_on_transient_verify(monkeypatch):
    import asyncio
    from api.routers import subscription as subscription_router

    payment = _make_callback_payment()
    session = _CallbackSession(payment)
    monkeypatch.setattr(
        subscription_router,
        "zibal_verify_payment",
        lambda _track_id: {"ok": False, "transient": True, "error": "timeout"},
    )

    response = asyncio.run(
        subscription_router.verify_zibal_payment(
            trackId="123", success="1", status="2", session=session
        )
    )

    assert payment.status == "pending"
    assert session.committed is True
    assert "status=pending" in response.headers["location"]
    assert session.statements[0]._for_update_arg is not None


def test_zibal_callback_sends_unverifiable_amount_to_manual_review(monkeypatch):
    import asyncio
    from api.routers import subscription as subscription_router

    payment = _make_callback_payment()
    session = _CallbackSession(payment)
    monkeypatch.setattr(
        subscription_router,
        "zibal_verify_payment",
        lambda _track_id: {"ok": True, "amount": None, "ref_id": "R1", "duplicate": True},
    )

    response = asyncio.run(
        subscription_router.verify_zibal_payment(
            trackId="123", success="1", status="2", session=session
        )
    )

    assert payment.status == "needs_review"
    assert "status=review" in response.headers["location"]
    assert session.committed is True


def test_zibal_callback_success_is_idempotent(monkeypatch):
    import asyncio
    from api.routers import subscription as subscription_router

    payment = _make_callback_payment()
    session = _CallbackSession(payment)
    verify_calls = []
    activation_calls = []
    monkeypatch.setattr(
        subscription_router,
        "zibal_verify_payment",
        lambda _track_id: verify_calls.append(_track_id)
        or {"ok": True, "amount": 1000000, "ref_id": "R1"},
    )
    monkeypatch.setattr(
        subscription_router,
        "activate_or_reserve_subscription",
        lambda *_args: activation_calls.append(True)
        or {"ok": True, "new_sub_end": None, "plan_info": {"title": "Pro"}},
    )

    first = asyncio.run(
        subscription_router.verify_zibal_payment(
            trackId="123", success="1", status="2", session=session
        )
    )
    second = asyncio.run(
        subscription_router.verify_zibal_payment(
            trackId="123", success="1", status="2", session=session
        )
    )

    assert payment.status == "approved"
    assert payment.zibal_ref_id == "R1"
    assert "status=success" in first.headers["location"]
    assert "status=success" in second.headers["location"]
    assert verify_calls == ["123"]
    assert activation_calls == [True]

def test_admin_payment_queue_includes_needs_review_with_reason():
    import asyncio
    from api.routers import admin as admin_router

    created_at = datetime.now(timezone.utc)
    payment = SimpleNamespace(
        id=77,
        user_id=9,
        plan="pro",
        amount=250000,
        status="needs_review",
        admin_note="Amount does not match",
        zibal_track_id="987654",
        payment_method="zibal",
        receipt_note=None,
        created_at=created_at,
        ip_address=None,
        user_agent=None,
        full_name=None,
        payment_time=None,
    )
    user = SimpleNamespace(id=9, phone="09120000000", created_at=None, last_login=None)

    class _Result:
        def __init__(self, rows):
            self.rows = rows

        def all(self):
            return self.rows

    class _Session:
        def __init__(self):
            self.calls = 0

        def exec(self, _statement):
            self.calls += 1
            return _Result([payment] if self.calls == 1 else [user])

    result = asyncio.run(
        admin_router.list_payments(
            admin=SimpleNamespace(is_admin=True),
            session=_Session(),
        )
    )

    assert result["items"][0]["status"] == "needs_review"
    assert result["items"][0]["admin_note"] == "Amount does not match"
    assert result["items"][0]["zibal_track_id"] == "987654"


def test_cleanup_locks_only_stale_pending_zibal_rows_with_skip_locked(monkeypatch):
    payment = _make_stale_payment()
    payment.created_at = datetime.now(timezone.utc)
    fake_session = _FakeSession([payment])
    monkeypatch.setattr(payment_cleanup, "Session", lambda _engine: fake_session)

    payment_cleanup.cleanup_stale_zibal_payments()

    assert len(fake_session.statements) == 1
    sql = str(fake_session.statements[0].compile(dialect=postgresql.dialect()))
    assert "payment_method" in sql
    assert "status" in sql
    assert "created_at" in sql
    assert "FOR UPDATE SKIP LOCKED" in sql
    assert fake_session.committed is False
