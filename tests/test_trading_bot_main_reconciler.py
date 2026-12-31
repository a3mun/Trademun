from datetime import datetime, timezone
from types import SimpleNamespace

from api.models import TradingBotMainOrder, User
from services.trading_bot_main_reconciler import (
    process_next_main_order_reconciliation,
)


class _Result:
    def __init__(self, row):
        self.row = row

    def first(self):
        return self.row


class _Session:
    def __init__(self, order=None, user=None):
        self.order = order
        self.user = user
        self.commits = 0
        self.rollbacks = 0

    def exec(self, _statement):
        return _Result(self.order)

    def get(self, model, _identity):
        if model is User:
            return self.user
        if model is TradingBotMainOrder:
            return self.order
        return None

    def add(self, _row):
        return None

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def _order(state="protection_active"):
    return SimpleNamespace(
        id=101,
        user_id=7,
        state=state,
        exit_orders_json='[{"target":"TP1","exchange_order_ids":[11,12]},{"target":"TP2","exchange_order_ids":[21,22]},{"target":"TP3","exchange_order_ids":[31,32]}]',
        updated_at=None,
        last_error_code=None,
    )


def _now():
    return datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)


def test_main_reconciler_is_idle_without_orders():
    session = _Session()
    result = process_next_main_order_reconciliation(
        session,
        reconcile_entry_fn=lambda *_args: None,
        reconcile_oco_fn=lambda *_args: None,
        now=_now(),
    )
    assert result == {
        "orders_seen": 0,
        "reconciled": 0,
        "unresolved": 0,
        "errors": 0,
    }
    assert session.commits == 0


def test_main_reconciler_calls_oco_reconcile_for_one_order_and_rotates_it():
    order = _order()
    session = _Session(order=order, user=SimpleNamespace(id=7))
    calls = []

    def reconcile(order_id, request, user, passed_session):
        calls.append((order_id, request.state._trademun_internal_oco_reconcile, user.id, passed_session))
        return {
            "ok": True,
            "state": "protection_active",
            "position_verification": {"verified": True, "error_code": None},
        }

    result = process_next_main_order_reconciliation(
        session,
        reconcile_entry_fn=lambda *_args: (_ for _ in ()).throw(AssertionError("wrong path")),
        reconcile_oco_fn=reconcile,
        now=_now(),
    )

    assert calls == [(101, True, 7, session)]
    assert result["orders_seen"] == 1
    assert result["reconciled"] == 1
    assert result["unresolved"] == 0
    assert result["errors"] == 0
    assert order.updated_at == _now()
    assert order.last_error_code is None
    assert session.commits == 1


def test_main_reconciler_calls_entry_reconcile_for_unprotected_position():
    order = _order("position_open_unprotected")
    order.exit_orders_json = "[]"
    session = _Session(order=order, user=SimpleNamespace(id=7))
    calls = []

    def reconcile(order_id, request, user, passed_session):
        calls.append((order_id, request.state._trademun_internal_entry_reconcile))
        return {"ok": True, "state": "position_open_unprotected"}

    result = process_next_main_order_reconciliation(
        session,
        reconcile_entry_fn=reconcile,
        reconcile_oco_fn=lambda *_args: (_ for _ in ()).throw(AssertionError("wrong path")),
        now=_now(),
    )

    assert calls == [(101, True)]
    assert result["unresolved"] == 1
    assert result["errors"] == 0
    assert order.updated_at == _now()


def test_main_reconciler_persists_sanitized_error_and_rotates_failed_order():
    order = _order()
    session = _Session(order=order, user=SimpleNamespace(id=7))

    def fail(*_args):
        raise RuntimeError("exchange timeout while reading order")

    result = process_next_main_order_reconciliation(
        session,
        reconcile_entry_fn=lambda *_args: None,
        reconcile_oco_fn=fail,
        now=_now(),
    )

    assert result["orders_seen"] == 1
    assert result["reconciled"] == 0
    assert result["unresolved"] == 1
    assert result["errors"] == 1
    assert result["last_error_code"] == "exchange_timeout"
    assert order.last_error_code == "exchange_timeout"
    assert order.updated_at == _now()
    assert session.rollbacks == 1
    assert session.commits == 1


def test_main_reconciler_records_missing_user_without_exchange_call():
    order = _order()
    session = _Session(order=order, user=None)
    called = False

    def reconcile(*_args):
        nonlocal called
        called = True
        return {"ok": True, "state": "protection_active"}

    result = process_next_main_order_reconciliation(
        session,
        reconcile_entry_fn=reconcile,
        reconcile_oco_fn=reconcile,
        now=_now(),
    )

    assert called is False
    assert result["errors"] == 0
    assert result["unresolved"] == 1
    assert result["last_error_code"] == "main_order_user_not_found"
    assert order.last_error_code == "main_order_user_not_found"
