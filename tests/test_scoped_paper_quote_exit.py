import sqlite3

import pytest

from scripts.run_scoped_paper_quote_exit import (
    EXPECTED_POSITIONS,
    EXPECTED_SESSION_ID,
    EXPECTED_USER_ID,
    ScopeValidationError,
    validate_scope,
)


def make_scope_db(*, session=(7, 1, "nobitex", "active"), positions=None):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE trading_bot_paper_sessions (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            status TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE trading_bot_paper_positions (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            session_id INTEGER NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            status TEXT NOT NULL
        )
    """)
    connection.execute(
        "INSERT INTO trading_bot_paper_sessions VALUES (?, ?, ?, ?)", session
    )
    if positions is None:
        positions = [(21, 1, 7, "XAUTUSDT", "short", "open")]
    connection.executemany(
        "INSERT INTO trading_bot_paper_positions VALUES (?, ?, ?, ?, ?, ?)",
        positions,
    )
    return connection


def test_scoped_quote_runner_accepts_only_the_pinned_active_session_and_position():
    connection = make_scope_db()
    try:
        rows = validate_scope(connection)
        assert {row["id"]: row["symbol"] for row in rows} == EXPECTED_POSITIONS
        assert EXPECTED_USER_ID == 1
        assert EXPECTED_SESSION_ID == 7
    finally:
        connection.close()


@pytest.mark.parametrize(
    "session",
    [
        (7, 2, "nobitex", "active"),
        (7, 1, "other", "active"),
        (7, 1, "nobitex", "paused"),
        (8, 1, "nobitex", "active"),
    ],
)
def test_scoped_quote_runner_rejects_wrong_session_identity_or_status(session):
    connection = make_scope_db(session=session)
    try:
        with pytest.raises(ScopeValidationError):
            validate_scope(connection)
    finally:
        connection.close()


@pytest.mark.parametrize(
    "positions",
    [
        [(20, 1, 7, "ETHUSDT", "short", "open")],
        [
            (21, 1, 7, "XAUTUSDT", "short", "open"),
            (22, 1, 7, "BTCUSDT", "short", "open"),
        ],
        [(21, 2, 7, "XAUTUSDT", "short", "open")],
        [(21, 1, 7, "BTCUSDT", "short", "open")],
        [(21, 1, 7, "XAUTUSDT", "long", "open")],
    ],
)
def test_scoped_quote_runner_rejects_position_scope_drift(positions):
    connection = make_scope_db(positions=positions)
    try:
        with pytest.raises(ScopeValidationError):
            validate_scope(connection)
    finally:
        connection.close()


def test_scoped_quote_runner_ignores_closed_and_other_session_positions():
    connection = make_scope_db(
        positions=[
            (20, 1, 7, "ETHUSDT", "short", "closed"),
            (21, 1, 7, "XAUTUSDT", "short", "open"),
            (22, 2, 5, "BTCUSDT", "short", "open"),
        ]
    )
    try:
        rows = validate_scope(connection)
        assert {row["id"] for row in rows} == {21}
    finally:
        connection.close()
