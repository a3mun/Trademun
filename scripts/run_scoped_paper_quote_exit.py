"""One-shot, explicitly scoped Paper quote-exit runner.

This tool does not start FastAPI, run migrations, open entries, or submit exchange
orders. It only evaluates existing Paper exits for the pinned local Session 7.
"""
from __future__ import annotations

import argparse
import logging
from contextlib import closing
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
# Direct script execution sets sys.path[0] to scripts/, not the repository root.
# Add the pinned project root before importing api/models/services modules.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATABASE_PATH = (ROOT / "data" / "trademun.db").resolve()
EXPECTED_USER_ID = 1
EXPECTED_SESSION_ID = 7
EXPECTED_POSITIONS = {20: "ETHUSDT", 21: "XAUTUSDT"}
CONFIRMATION = "USER1-SESSION7-POSITIONS20,21"
WS_TICKERS = ("ETH-USD", "XAUT-USD")
WS_WAIT_SECONDS = 60.0
POLL_SECONDS = 0.5


class ScopeValidationError(RuntimeError):
    """The local database no longer matches the explicitly approved target."""


def open_readonly_database(path: Path) -> sqlite3.Connection:
    if path.resolve() != DATABASE_PATH:
        raise ScopeValidationError("database_path_must_be_the_pinned_local_trademun_db")
    if not path.is_file():
        raise ScopeValidationError("local_trademun_database_missing")
    uri = path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


def validate_scope(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    """Fail closed unless exactly the two approved open positions remain in Session 7."""
    session = connection.execute(
        """
        SELECT id, user_id, provider, status
        FROM trading_bot_paper_sessions
        WHERE id = ?
        """,
        (EXPECTED_SESSION_ID,),
    ).fetchone()
    if session is None or (
        int(session["user_id"]) != EXPECTED_USER_ID
        or str(session["provider"]).lower() != "nobitex"
        or str(session["status"]).lower() != "active"
    ):
        raise ScopeValidationError("approved_paper_session_identity_or_status_mismatch")

    rows = connection.execute(
        """
        SELECT id, user_id, session_id, symbol, side, status
        FROM trading_bot_paper_positions
        WHERE session_id = ? AND status = 'open'
        ORDER BY id
        """,
        (EXPECTED_SESSION_ID,),
    ).fetchall()
    actual = {int(row["id"]): str(row["symbol"]).upper() for row in rows}
    if actual != EXPECTED_POSITIONS:
        raise ScopeValidationError(
            f"open_position_scope_changed: expected={EXPECTED_POSITIONS}; actual={actual}"
        )
    for row in rows:
        if (
            int(row["user_id"]) != EXPECTED_USER_ID
            or int(row["session_id"]) != EXPECTED_SESSION_ID
            or str(row["side"]).lower() != "short"
        ):
            raise ScopeValidationError("position_owner_session_or_side_mismatch")
    return [dict(row) for row in rows]


def _wait_for_fresh_books(ws_module, timeout: float = WS_WAIT_SECONDS) -> dict[str, dict]:
    deadline = time.monotonic() + timeout
    latest: dict[str, dict] = {}
    while time.monotonic() < deadline:
        now = datetime.now(timezone.utc)
        latest = {
            ticker: ws_module.get_nobitex_execution_snapshot(
                ticker, max_book_age_seconds=5.0, max_trade_age_seconds=5.0, now=now
            )
            for ticker in WS_TICKERS
        }
        if all(isinstance(value, dict) for value in latest.values()):
            return latest
        time.sleep(POLL_SECONDS)
    missing = [ticker for ticker, value in latest.items() if not isinstance(value, dict)]
    raise TimeoutError("fresh_executable_orderbook_unavailable:" + ",".join(missing))


def run_once(*, apply: bool, confirmation: str | None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    if apply and confirmation != CONFIRMATION:
        print("ERROR: exact --confirm-target value is required.", file=sys.stderr)
        return 2

    try:
        with closing(open_readonly_database(DATABASE_PATH)) as connection:
            positions = validate_scope(connection)
    except (sqlite3.Error, ScopeValidationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 3

    print(
        f"TARGET_OK database={DATABASE_PATH} user_id={EXPECTED_USER_ID} "
        f"session_id={EXPECTED_SESSION_ID} positions="
        + ",".join(f"{row['id']}:{row['symbol']}" for row in positions),
        flush=True,
    )
    if not apply:
        print("DRY_RUN_ONLY: no WebSocket started and no database writes performed.")
        return 0

    # Import the application model/service only after the read-only scope check.
    # Deliberately do not import api.database: that module performs DDL on import.
    from sqlalchemy import create_engine
    from sqlmodel import Session
    from api.models import TradingBotPaperPosition, TradingBotPaperSession  # noqa: F401
    from services.trading_bot_paper_worker import process_nobitex_quote_exits
    import core.nobitex_ws as nobitex_ws

    engine = create_engine(
        f"sqlite:///{DATABASE_PATH.as_posix()}",
        connect_args={"check_same_thread": False},
        echo=False,
    )
    try:
        # Revalidate immediately before opening the public market-data feed.
        with open_readonly_database(DATABASE_PATH) as connection:
            validate_scope(connection)

        subscribed = nobitex_ws.set_nobitex_ws_symbols(WS_TICKERS)
        if subscribed != len(WS_TICKERS):
            raise ScopeValidationError("could_not_subscribe_to_exact_target_symbol_set")
        ws_thread = nobitex_ws.start_nobitex_ws_background_thread()
        if ws_thread is None or not ws_thread.is_alive():
            raise RuntimeError("nobitex_public_websocket_thread_not_alive")

        snapshots = _wait_for_fresh_books(nobitex_ws)
        for ticker, snapshot in snapshots.items():
            print(
                f"FRESH_BOOK {ticker} bid={snapshot.get('best_bid')} "
                f"ask={snapshot.get('best_ask')} "
                f"observed_at={snapshot.get('book_observed_at')}",
                flush=True,
            )

        # A final read-only identity check closes the race between startup and
        # processing. The service receives only Session 7 and at most 2 positions.
        with open_readonly_database(DATABASE_PATH) as connection:
            validate_scope(connection)
        with Session(engine) as db:
            stats = process_nobitex_quote_exits(
                db,
                max_sessions=1,
                max_positions_per_session=2,
                max_book_age_seconds=5.0,
                max_trade_age_seconds=5.0,
                session_ids={EXPECTED_SESSION_ID},
            )
        print("QUOTE_EXIT_RESULT:", stats, flush=True)
        return 0
    except Exception as exc:
        print(f"ERROR: scoped_quote_exit_failed:{type(exc).__name__}:{exc}", file=sys.stderr)
        return 4
    finally:
        engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="One-shot quote-based exits for the explicitly pinned local Paper Session 7."
    )
    parser.add_argument("--apply", action="store_true", help="Allow one scoped quote-exit cycle.")
    parser.add_argument("--confirm-target", help="Required exact confirmation string when --apply is used.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    raise SystemExit(run_once(apply=args.apply, confirmation=args.confirm_target))
