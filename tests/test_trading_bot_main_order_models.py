from sqlalchemy import UniqueConstraint

from api.models import TradingBotMainOrder, TradingBotMainOrderEvent


def test_main_order_ledger_tables_are_user_scoped_and_idempotent():
    order_table = TradingBotMainOrder.__table__
    event_table = TradingBotMainOrderEvent.__table__

    assert order_table.name == "trading_bot_main_orders"
    assert event_table.name == "trading_bot_main_order_events"
    assert {"user_id", "idempotency_key", "client_reference", "state"} <= set(order_table.columns.keys())
    assert {"order_id", "user_id", "event_type", "payload_json"} <= set(event_table.columns.keys())

    unique_constraints = {
        tuple(column.name for column in constraint.columns)
        for constraint in order_table.constraints
        if isinstance(constraint, UniqueConstraint)
    }
    assert ("user_id", "idempotency_key") in unique_constraints
    assert ("user_id", "client_reference") in unique_constraints

    assert order_table.c.confirmation_hash.nullable
    assert order_table.c.entry_order_id.nullable
    assert order_table.c.position_id.nullable
