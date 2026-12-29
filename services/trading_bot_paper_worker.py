"""Bounded, fail-closed manager for already-open paper positions.

This worker never opens positions and has no exchange order/credential imports.
It only applies closed Nobitex candles to persisted paper positions after the
session has an explicit, validated execution-cost profile.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import replace
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from typing import Callable

from sqlmodel import Session, select

from api.models import TradingBotPaperPosition, TradingBotPaperSession, TradingBotPaperEvent
from services.trading_bot_paper_engine import PaperUpdate, update_paper_position, apply_quote_exit_fill
from services.trading_bot_paper_market_data import (
    ClosedMarketCandle,
    get_latest_closed_nobitex_candle,
    get_closed_nobitex_candles_since,
    normalize_paper_timeframe,
    _interval_seconds,
)
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    load_user_paper_position,
    persist_paper_update,
)
from services.trading_bot_paper_orderbook import (
    build_paper_orderbook_snapshot,
    evaluate_nobitex_quote_exit,
)
from services.trading_bot_paper_daily_risk import (
    PaperDailyRiskError,
    ensure_daily_paper_baseline,
)
from services.nobitex_market_rules import MARGIN_POSITION_CLOSE_AMOUNT_STEP

logger = logging.getLogger(__name__)


class PaperWorkerError(ValueError):
    """Invalid worker configuration or paper state."""


def _record_worker_event(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    position_id: int | None,
    event_type: str,
    event_key: str,
    payload: dict,
    occurred_at: datetime,
) -> bool | None:
    """Persist a bounded worker audit event; return False when rate-limited."""
    try:
        # Worker failures can recur every minute. Use a sliding five-minute
        # window per position rather than wall-clock buckets, which can emit
        # duplicate alerts one minute apart at a bucket boundary.
        if event_type == "worker_error" and position_id is not None:
            recent_error = db.exec(
                select(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.user_id == user_id,
                    TradingBotPaperEvent.session_id == session_id,
                    TradingBotPaperEvent.position_id == position_id,
                    TradingBotPaperEvent.event_type == "worker_error",
                    TradingBotPaperEvent.created_at >= occurred_at - timedelta(minutes=5),
                    TradingBotPaperEvent.created_at <= occurred_at,
                ).order_by(TradingBotPaperEvent.created_at.desc()).limit(1)
            ).first()
            if recent_error is not None:
                return False
        existing = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.user_id == user_id,
                TradingBotPaperEvent.event_key == event_key,
            )
        ).first()
        if existing is not None:
            return False
        db.add(TradingBotPaperEvent(
            user_id=user_id,
            session_id=session_id,
            position_id=position_id,
            event_key=event_key,
            event_type=event_type,
            payload_json=json.dumps(payload, separators=(",", ":"), sort_keys=True),
            created_at=occurred_at,
        ))
        db.commit()
        return True
    except Exception as exc:
        db.rollback()
        current_monotonic = time.monotonic()
        last_logged = _audit_persistence_error_last_logged_at.get(session_id)
        if last_logged is None or current_monotonic - last_logged >= 60.0:
            if session_id not in _audit_persistence_error_last_logged_at and len(_audit_persistence_error_last_logged_at) >= 1000:
                _audit_persistence_error_last_logged_at.pop(next(iter(_audit_persistence_error_last_logged_at)), None)
            _audit_persistence_error_last_logged_at[session_id] = current_monotonic
            logger.error(
                "[PaperWorker] Audit event persistence failed (session_id=%s, event_type=%s, error=%s)",
                session_id, event_type, type(exc).__name__,
            )
        return None




_audit_persistence_error_last_logged_at: dict[int, float] = {}
_quote_worker_session_cursor = 0
_quote_worker_session_cursor_lock = threading.Lock()


def _select_quote_worker_sessions(
    db: Session, *, max_sessions: int, session_ids: set[int] | None = None
) -> list[TradingBotPaperSession]:
    """Select a bounded round-robin batch, optionally restricted to explicit sessions."""
    global _quote_worker_session_cursor
    base_query = select(TradingBotPaperSession).where(
        TradingBotPaperSession.status == "active",
        TradingBotPaperSession.provider == "nobitex",
    )
    if session_ids is not None:
        if not session_ids or any(not isinstance(value, int) or value <= 0 for value in session_ids):
            raise PaperWorkerError("invalid_worker_session_scope")
        base_query = base_query.where(TradingBotPaperSession.id.in_(sorted(session_ids)))
    with _quote_worker_session_cursor_lock:
        cursor = _quote_worker_session_cursor
    selected = db.exec(
        base_query.where(TradingBotPaperSession.id > cursor)
        .order_by(TradingBotPaperSession.id.asc())
        .limit(max_sessions)
    ).all()
    # Do not fill a short tail by wrapping in the same batch: that would
    # revisit high IDs before the next cycle reaches the unprocessed middle.
    if not selected and cursor > 0:
        selected = db.exec(
            base_query.order_by(TradingBotPaperSession.id.asc())
            .limit(max_sessions)
        ).all()
    if selected and session_ids is None:
        with _quote_worker_session_cursor_lock:
            _quote_worker_session_cursor = int(selected[-1].id)
    return selected


def _touch_session(db: Session, *, session_id: int, current: datetime) -> None:
    """Advance the worker scheduling watermark even when positions were skipped."""
    row = db.exec(
        select(TradingBotPaperSession)
        .where(TradingBotPaperSession.id == session_id)
        .with_for_update()
    ).first()
    if row is None or row.status != "active":
        return
    row.updated_at = current
    db.add(row)
    db.commit()

def _cost_profile(config_json: str) -> tuple[Decimal, Decimal, Decimal]:
    try:
        config = json.loads(config_json or "{}")
        if config.get("mode") != "paper" or config.get("execution_authorized") is not False:
            raise PaperWorkerError("paper_session_mode_not_safe")
        costs = config["paper_execution_costs"]
        fee = Decimal(str(costs["fee_rate"]))
        slippage = Decimal(str(costs["exit_slippage_rate"]))
        renewal = Decimal(str(costs["renewal_fee_per_candle"]))
        if costs.get("cost_source") != "user_estimate" or costs.get("user_confirmed") is not True:
            raise PaperWorkerError("paper_execution_cost_profile_unconfirmed")
    except (KeyError, TypeError, ValueError, InvalidOperation, json.JSONDecodeError) as exc:
        raise PaperWorkerError("paper_execution_cost_profile_missing") from exc
    if (
        not all(value.is_finite() for value in (fee, slippage, renewal))
        or fee < 0 or fee > Decimal("0.1")
        or slippage < 0 or slippage > Decimal("0.05")
        or renewal < 0
    ):
        raise PaperWorkerError("paper_execution_cost_profile_invalid")
    # Nobitex margin renewal is time-based, not candle-based. Until the
    # position ledger stores a renewal watermark and the exact account/market
    # rate, charging a positive amount on every candle would overstate costs.
    if renewal != 0:
        raise PaperWorkerError("paper_renewal_fee_model_not_supported")
    return fee, slippage, Decimal("0")


def _position_candle_watermark(row: TradingBotPaperPosition) -> datetime:
    if row.opened_at is None or row.opened_at.tzinfo is None or row.opened_at.utcoffset() is None:
        raise PaperWorkerError("position_opened_at_timezone_required")
    try:
        state = json.loads(row.state_json or "{}")
    except (TypeError, json.JSONDecodeError):
        raise PaperWorkerError("position_state_json_invalid") from None
    raw = state.get("last_candle_closed_at") if isinstance(state, dict) else None
    if raw is None:
        return row.opened_at.astimezone(timezone.utc)
    if not isinstance(raw, str):
        raise PaperWorkerError("position_candle_watermark_invalid")
    try:
        watermark = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise PaperWorkerError("position_candle_watermark_invalid") from None
    if watermark.tzinfo is None or watermark.utcoffset() is None:
        raise PaperWorkerError("position_candle_watermark_timezone_required")
    return watermark.astimezone(timezone.utc)




def _nobitex_ws_ticker(symbol: str) -> str:
    """Map persisted market symbols to the normalized WebSocket cache key."""
    value = str(symbol or "").strip().upper().replace("_", "").replace("-", "")
    if value.endswith("USDT"):
        return value[:-4] + "-USD"
    if value.endswith("IRT"):
        return value[:-3] + "-IRT"
    if value.endswith("USD"):
        return value[:-3] + "-USD"
    return str(symbol or "").strip().upper()




def _persist_quote_stop_latch(
    db: Session,
    *,
    row: TradingBotPaperPosition,
    paper_session: TradingBotPaperSession,
    position,
    snapshot,
    fee_rate: Decimal,
    exit_slippage: Decimal,
    cost_snapshot: dict,
    event_key: str,
    book_at: datetime,
) -> dict:
    """Persist a triggered stop even when current depth cannot fill any valid amount."""
    latched = replace(position, stop_triggered=True)
    mark = snapshot.best_bid if position.side == "long" else snapshot.best_ask
    remaining = position.remaining_quantity
    direction = Decimal("1") if position.side == "long" else Decimal("-1")
    unrealized = (mark - position.entry_price) * remaining * direction
    estimated_exit_price = mark * (
        Decimal("1") - exit_slippage
        if position.side == "long"
        else Decimal("1") + exit_slippage
    )
    unrealized_exit_fee = estimated_exit_price * remaining * fee_rate
    unrealized_exit_slippage = abs(estimated_exit_price - mark) * remaining
    net_realized = (
        position.realized_gross_pnl - position.realized_fees - position.renewal_fees
    )
    net_equity = (
        net_realized + unrealized - unrealized_exit_fee
        - unrealized_exit_slippage - position.entry_fee_remaining
    )
    update = PaperUpdate(
        latched,
        (),
        unrealized,
        unrealized_exit_fee,
        net_realized,
        net_equity,
        unrealized_exit_slippage,
        False,
    )
    return persist_paper_update(
        db,
        user_id=paper_session.user_id,
        session_id=paper_session.id,
        symbol=row.symbol,
        timeframe=row.timeframe,
        position=latched,
        update=update,
        event_key=event_key,
        candle_timestamp=book_at,
        position_id=row.id,
        expected_updated_at=row.updated_at,
        cost_profile_snapshot=cost_snapshot,
        update_source="quote",
    )

def process_nobitex_quote_exits(
    db: Session,
    *,
    now: datetime | None = None,
    max_sessions: int = 20,
    max_positions_per_session: int = 10,
    max_book_age_seconds: float = 5.0,
    max_trade_age_seconds: float = 5.0,
    session_ids: set[int] | None = None,
) -> dict[str, int]:
    """Apply only observed Nobitex quote/depth exits to existing paper positions.

    No REST fallback, entry path, credential access, or exchange order exists
    here. Missing/stale/ambiguous market evidence is a no-op with an audit event.
    """
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperWorkerError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)
    if (
        not 1 <= max_sessions <= 200
        or not 1 <= max_positions_per_session <= 200
        or not 0 < max_book_age_seconds <= 30
        or not 0 < max_trade_age_seconds <= 30
    ):
        raise PaperWorkerError("invalid_quote_worker_limits")

    from core.nobitex_ws import (
        get_nobitex_execution_snapshot,
        get_nobitex_execution_snapshot_diagnostic,
        get_nobitex_ws_subscription_status,
        refresh_nobitex_orderbooks_rest,
        set_nobitex_ws_symbols,
    )

    stats = {
        "sessions_seen": 0, "positions_seen": 0, "fills": 0,
        "closed_positions": 0, "partial_stops": 0, "partial_take_profits": 0,
        "stale_quotes": 0, "stale_trades": 0, "ambiguous": 0, "blocked_depth": 0, "stop_latches": 0,
        "duplicates": 0, "errors": 0,
        "active_symbols": 0, "subscribed_symbols": 0, "symbol_universe_overflow": 0,
        "orderbook_subscriptions_acknowledged": 0, "trade_subscriptions_acknowledged": 0,
        "stale_quote_missing_book": 0, "stale_quote_missing_timestamp": 0,
        "stale_quote_future_timestamp": 0, "stale_quote_stale_book": 0,
        "stale_quote_invalid_depth": 0, "stale_quote_invalid_book": 0,
        "rest_orderbook_refresh_updated": 0, "rest_orderbook_refresh_failures": 0,
    }
    # A 2-second quote cycle must not update session.updated_at on every pass.
    # Use an in-process cursor to rotate through all active sessions without DB write amplification.
    sessions = _select_quote_worker_sessions(
        db, max_sessions=max_sessions, session_ids=session_ids
    )

    # The subscription universe must cover every active open position, not
    # only this cycle's round-robin session batch. Otherwise each 2-second
    # batch switch unsubscribes symbols belonging to sessions not selected now.
    active_symbols = db.exec(
        select(TradingBotPaperPosition.symbol)
        .join(
            TradingBotPaperSession,
            TradingBotPaperSession.id == TradingBotPaperPosition.session_id,
        )
        .where(
            TradingBotPaperSession.status == "active",
            TradingBotPaperSession.provider == "nobitex",
            TradingBotPaperPosition.status == "open",
            *(
                [TradingBotPaperSession.id.in_(sorted(session_ids))]
                if session_ids is not None else []
            ),
        )
        .distinct()
        .order_by(TradingBotPaperPosition.symbol.asc())
    ).all()
    normalized_active_symbols = [_nobitex_ws_ticker(symbol) for symbol in active_symbols]
    subscribed_symbol_count = set_nobitex_ws_symbols(normalized_active_symbols)
    stats["active_symbols"] = len(set(normalized_active_symbols))
    stats["subscribed_symbols"] = subscribed_symbol_count
    stats["symbol_universe_overflow"] = max(0, stats["active_symbols"] - subscribed_symbol_count)
    subscription_status = get_nobitex_ws_subscription_status(normalized_active_symbols)
    stats["orderbook_subscriptions_acknowledged"] = subscription_status["orderbook_acknowledged"]
    stats["trade_subscriptions_acknowledged"] = subscription_status["trade_acknowledged"]

    # The Scheduler is a separate process from FastAPI. Keep quote exits usable
    # during a WebSocket reconnect by refreshing stale books through Nobitex's
    # timestamped public REST snapshot, with the WS module's shared 5s throttle.
    # Explicit clocks are used by deterministic tests and must never trigger I/O.
    if now is None and normalized_active_symbols:
        rest_refresh = refresh_nobitex_orderbooks_rest()
        stats["rest_orderbook_refresh_updated"] = max(
            0, int(rest_refresh.get("updated") or 0)
        )
        stats["rest_orderbook_refresh_failures"] = int(
            rest_refresh.get("status") in {"request_failed", "invalid_payload"}
        )

    # Processing remains bounded to the selected round-robin session batch.
    positions_by_session = {}
    for paper_session in sessions:
        positions_by_session[paper_session.id] = db.exec(
            select(TradingBotPaperPosition)
            .where(
                TradingBotPaperPosition.user_id == paper_session.user_id,
                TradingBotPaperPosition.session_id == paper_session.id,
                TradingBotPaperPosition.status == "open",
            )
            .order_by(TradingBotPaperPosition.updated_at.asc())
            .limit(max_positions_per_session)
        ).all()

    for paper_session in sessions:
        stats["sessions_seen"] += 1
        try:
            session_fee, session_slippage, _ = _cost_profile(paper_session.config_json)
        except PaperWorkerError as exc:
            _record_worker_event(
                db, user_id=paper_session.user_id, session_id=paper_session.id,
                position_id=None, event_type="worker_blocked",
                event_key=f"paper-quote:cost-profile:{paper_session.id}:{int(current.timestamp() // 300)}",
                payload={"stage": "quote_cost_profile", "error_code": str(exc)[:80]},
                occurred_at=current,
            )
            continue

        positions = positions_by_session.get(paper_session.id, [])

        for row in positions:
            stats["positions_seen"] += 1
            try:
                raw = get_nobitex_execution_snapshot(
                    _nobitex_ws_ticker(row.symbol),
                    max_book_age_seconds=max_book_age_seconds,
                    max_trade_age_seconds=max_trade_age_seconds,
                    now=current,
                )
                if not isinstance(raw, dict):
                    stats["stale_quotes"] += 1
                    diagnostic = get_nobitex_execution_snapshot_diagnostic(_nobitex_ws_ticker(row.symbol), max_book_age_seconds=max_book_age_seconds, now=current)
                    reason = str(diagnostic.get("reason") or "book_invalid")
                    counter = {
                        "book_missing": "stale_quote_missing_book",
                        "exchange_timestamp_missing": "stale_quote_missing_timestamp",
                        "book_timestamp_missing": "stale_quote_missing_timestamp",
                        "book_timestamp_invalid": "stale_quote_missing_timestamp",
                        "book_timestamp_timezone_missing": "stale_quote_missing_timestamp",
                        "book_timestamp_in_future": "stale_quote_future_timestamp",
                        "book_stale": "stale_quote_stale_book",
                        "book_depth_missing": "stale_quote_invalid_depth",
                        "best_bid_ask_invalid": "stale_quote_invalid_book",
                        "book_crossed_or_invalid": "stale_quote_invalid_book",
                    }.get(reason, "stale_quote_invalid_book")
                    stats[counter] += 1
                    diag_snapshot = diagnostic.get("snapshot")
                    diagnostic_event_recorded = _record_worker_event(
                        db, user_id=paper_session.user_id, session_id=paper_session.id,
                        position_id=row.id, event_type="quote_data_quality",
                        event_key=f"paper-quote:book-unavailable:{paper_session.id}:{row.id}:{int(current.timestamp() // 300)}",
                        payload={
                            "stage": "quote_exit", "symbol": row.symbol,
                            "issue": "executable_orderbook_unavailable", "reason": reason,
                            "book_age_seconds": diagnostic.get("book_age_seconds"),
                            "book_received_age_seconds": diagnostic.get("book_received_age_seconds"),
                            "book_transport_source": diag_snapshot.get("book_transport_source") if isinstance(diag_snapshot, dict) else None,
                            "max_book_age_seconds": max_book_age_seconds,
                        },
                        occurred_at=current,
                    )
                    if diagnostic_event_recorded is True:
                        logger.warning(
                            "[PaperQuoteWorker] executable orderbook unavailable: "
                            "symbol=%s reason=%s exchange_book_age_seconds=%s received_age_seconds=%s transport=%s max_age_seconds=%.1f",
                            row.symbol,
                            reason,
                            diagnostic.get("book_age_seconds"),
                            diagnostic.get("book_received_age_seconds"),
                            diag_snapshot.get("book_transport_source") if isinstance(diag_snapshot, dict) else None,
                            max_book_age_seconds,
                        )
                    continue

                book_at = datetime.fromisoformat(str(raw["book_observed_at"]).replace("Z", "+00:00"))
                if book_at.tzinfo is None or book_at.utcoffset() is None:
                    raise PaperWorkerError("quote_book_timestamp_timezone_required")
                book_at = book_at.astimezone(timezone.utc)
                if book_at > current:
                    stats["stale_quotes"] += 1
                    stats["stale_quote_future_timestamp"] += 1
                    continue
                quote_at = book_at.isoformat()
                if (
                    not stats.get("last_quote_observed_at")
                    or quote_at > stats["last_quote_observed_at"]
                ):
                    stats["last_quote_observed_at"] = quote_at

                # A fresh executable book is sufficient evidence for stop and
                # target checks. The independent last-trade stream is corroborating
                # evidence only and must not block a book-confirmed stop.
                trade_price = None
                trade_at = None
                trade_at_raw = raw.get("price_observed_at")
                if trade_at_raw:
                    try:
                        parsed_trade_at = datetime.fromisoformat(str(trade_at_raw).replace("Z", "+00:00"))
                        if parsed_trade_at.tzinfo is not None and parsed_trade_at.utcoffset() is not None:
                            trade_at = parsed_trade_at.astimezone(timezone.utc)
                    except (TypeError, ValueError, OverflowError):
                        trade_at = None
                freshness_flag = raw.get("trade_is_fresh")
                if isinstance(freshness_flag, bool):
                    trade_is_fresh = freshness_flag
                else:
                    # Backward-compatible validation for callers/tests that
                    # provide the pre-flag snapshot shape.
                    trade_is_fresh = (
                        trade_at is not None
                        and raw.get("price_timestamp_source") == "exchange_trade_time"
                        and 0 <= (current - trade_at).total_seconds() <= max_trade_age_seconds
                    )
                if trade_is_fresh and trade_at is not None and trade_at <= current:
                    try:
                        parsed_trade_price = Decimal(str(raw.get("price")))
                        if parsed_trade_price.is_finite() and parsed_trade_price > 0:
                            trade_price = parsed_trade_price
                        else:
                            trade_is_fresh = False
                    except (InvalidOperation, TypeError, ValueError):
                        trade_is_fresh = False
                else:
                    trade_is_fresh = False
                if not trade_is_fresh:
                    stats["stale_trades"] += 1
                    _record_worker_event(
                        db, user_id=paper_session.user_id, session_id=paper_session.id,
                        position_id=row.id, event_type="quote_data_quality",
                        event_key=(
                            f"paper-quote:data-quality:{paper_session.id}:{row.id}:"
                            f"{int(current.timestamp() // 300)}"
                        ),
                        payload={
                            "stage": "quote_exit",
                            "symbol": row.symbol,
                            "issue": "last_trade_unavailable_or_stale",
                            "reason": raw.get("trade_stale_reason") or "trade_timestamp_missing_or_stale",
                            "book_age_seconds": raw.get("book_age_seconds"),
                            "trade_age_seconds": raw.get("trade_age_seconds"),
                            "book_timestamp_source": raw.get("book_timestamp_source"),
                            "trade_timestamp_source": raw.get("price_timestamp_source"),
                            "take_profit_uses_fresh_orderbook": True,
                            "stop_loss_uses_fresh_executable_book": True,
                        },
                        occurred_at=current,
                    )

                snapshot = build_paper_orderbook_snapshot(
                    row.symbol,
                    {
                        "ok": True,
                        "source": "nobitex",
                        "best_bid": raw["best_bid"],
                        "best_ask": raw["best_ask"],
                        "bids": raw["bids"],
                        "asks": raw["asks"],
                    },
                    observed_at=book_at,
                )
                restored = load_user_paper_position(
                    db, user_id=paper_session.user_id,
                    session_id=paper_session.id, position_id=row.id,
                )

                try:
                    state = json.loads(row.state_json or "{}")
                except (TypeError, json.JSONDecodeError):
                    raise PaperWorkerError("position_state_json_invalid") from None
                if not isinstance(state, dict):
                    raise PaperWorkerError("position_state_json_invalid")
                if (
                    row.opened_at is None
                    or row.opened_at.tzinfo is None
                    or row.opened_at.utcoffset() is None
                ):
                    raise PaperWorkerError("position_opened_at_timezone_required")
                opened_at = row.opened_at.astimezone(timezone.utc)
                # Never evaluate a quote or trade that predates this position.
                if book_at <= opened_at:
                    stats["stale_quotes"] += 1
                    continue
                if trade_is_fresh and trade_at is not None and trade_at <= opened_at:
                    trade_is_fresh = False
                    trade_price = None
                quote_watermark_raw = state.get("last_quote_exit_at")
                if quote_watermark_raw is not None:
                    if not isinstance(quote_watermark_raw, str):
                        raise PaperWorkerError("position_quote_watermark_invalid")
                    try:
                        quote_watermark = datetime.fromisoformat(
                            quote_watermark_raw.replace("Z", "+00:00")
                        )
                    except ValueError:
                        raise PaperWorkerError("position_quote_watermark_invalid") from None
                    if quote_watermark.tzinfo is None or quote_watermark.utcoffset() is None:
                        raise PaperWorkerError("position_quote_watermark_timezone_required")
                    if book_at <= quote_watermark.astimezone(timezone.utc):
                        stats["duplicates"] += 1
                        continue
                cost_snapshot = state.get("cost_profile_snapshot")
                if cost_snapshot is not None:
                    if not isinstance(cost_snapshot, dict) or cost_snapshot.get("version") != 1:
                        raise PaperWorkerError("position_cost_snapshot_invalid")
                    try:
                        fee_rate = Decimal(str(cost_snapshot["fee_rate"]))
                        exit_slippage = Decimal(str(cost_snapshot["exit_slippage_rate"]))
                    except (KeyError, TypeError, ValueError, InvalidOperation):
                        raise PaperWorkerError("position_cost_snapshot_invalid") from None
                    if (
                        not fee_rate.is_finite() or not exit_slippage.is_finite()
                        or fee_rate < 0 or fee_rate > Decimal("0.1")
                        or exit_slippage < 0 or exit_slippage > Decimal("0.05")
                    ):
                        raise PaperWorkerError("position_cost_snapshot_invalid")
                else:
                    fee_rate, exit_slippage = session_fee, session_slippage
                    cost_snapshot = {
                        "version": 1,
                        "fee_rate": str(fee_rate),
                        "exit_slippage_rate": str(exit_slippage),
                        "captured_at": current.isoformat(),
                        "source": "legacy_session_settings_fallback",
                    }

                market_rules = cost_snapshot.get("market_rules")
                # Margin position settlement has its own documented 10-decimal
                # precision; do not reuse spot amountPrecisions here.
                quantity_step = MARGIN_POSITION_CLOSE_AMOUNT_STEP
                min_notional = None
                if market_rules is not None:
                    if not isinstance(market_rules, dict):
                        raise PaperWorkerError("position_market_rules_invalid")
                    try:
                        quantity_step = Decimal(str(
                            market_rules.get("close_amount_step", str(MARGIN_POSITION_CLOSE_AMOUNT_STEP))
                        ))
                        raw_minimum = (
                            market_rules.get("margin_min_notional_usdt")
                            if market_rules.get("margin_min_notional_enforced") is True
                            else None
                        )
                        min_notional = Decimal(str(raw_minimum)) if raw_minimum is not None else None
                    except (TypeError, ValueError, InvalidOperation):
                        raise PaperWorkerError("position_market_close_rules_invalid") from None
                    if not quantity_step.is_finite() or quantity_step <= 0:
                        raise PaperWorkerError("position_market_close_amount_step_invalid")
                    if min_notional is not None and (
                        not min_notional.is_finite() or min_notional <= 0
                    ):
                        raise PaperWorkerError("position_market_minimum_invalid")

                decision = evaluate_nobitex_quote_exit(
                    snapshot,
                    side=restored.side,
                    remaining_quantity=restored.remaining_quantity,
                    original_quantity=restored.quantity,
                    stop_loss=restored.stop_loss,
                    take_profits=restored.take_profits,
                    executed_take_profits=restored.executed_take_profits,
                    take_profit_filled_quantities=restored.take_profit_filled_quantities,
                    last_trade_price=trade_price,
                    stop_already_triggered=restored.stop_triggered,
                    quantity_step=quantity_step,
                    min_notional=min_notional,
                )
                # A missing last-trade timestamp is valid for book-based exits.
                # Keep the quote event idempotent without dereferencing None.
                trade_key = (
                    str(int(trade_at.timestamp() * 1000))
                    if trade_at is not None else "no-trade"
                )
                quote_key = (
                    f"paper-quote:{paper_session.id}:{row.id}:"
                    f"{trade_key}:{int(book_at.timestamp() * 1000)}"
                )
                if decision.ambiguous:
                    stats["ambiguous"] += 1
                    _record_worker_event(
                        db, user_id=paper_session.user_id, session_id=paper_session.id,
                        position_id=row.id, event_type="quote_exit_ambiguous",
                        event_key=(
                            f"paper-quote-ambiguous:{paper_session.id}:{row.id}:"
                            f"{int(book_at.timestamp() // 300)}"
                        ),
                        payload={
                            "symbol": row.symbol, "side": restored.side,
                            "last_trade_price": str(raw["price"]) if raw.get("price") is not None else None,
                            "best_bid": str(snapshot.best_bid),
                            "best_ask": str(snapshot.best_ask),
                            "stop_loss": str(restored.stop_loss),
                            "reason": "stop_and_take_profit_both_triggered",
                        },
                        occurred_at=book_at,
                    )
                    continue
                if decision.blocked:
                    stats["blocked_depth"] += 1
                    if decision.reason == "stop_loss" and not restored.stop_triggered:
                        latched = _persist_quote_stop_latch(
                            db,
                            row=row,
                            paper_session=paper_session,
                            position=restored,
                            snapshot=snapshot,
                            fee_rate=fee_rate,
                            exit_slippage=exit_slippage,
                            cost_snapshot=cost_snapshot,
                            event_key=f"{quote_key}:stop-latch",
                            book_at=book_at,
                        )
                        if latched["processed"]:
                            stats["stop_latches"] += 1
                        else:
                            stats["duplicates"] += 1
                        db.refresh(row)
                    _record_worker_event(
                        db, user_id=paper_session.user_id, session_id=paper_session.id,
                        position_id=row.id, event_type="quote_exit_blocked",
                        event_key=(
                            f"paper-quote-blocked:{paper_session.id}:{row.id}:"
                            f"{str(decision.blocked_reason or decision.reason or 'unknown')[:40]}:"
                            f"{decision.target_index if decision.target_index is not None else 'none'}:"
                            f"{int(book_at.timestamp() // 300)}"
                        ),
                        payload={
                            "symbol": row.symbol, "side": restored.side,
                            "target_index": decision.target_index,
                            "target_price": (
                                str(restored.take_profits[decision.target_index][0])
                                if decision.target_index is not None
                                and 0 <= decision.target_index < len(restored.take_profits)
                                else None
                            ),
                            "last_trade_price": str(raw["price"]) if raw.get("price") is not None else None,
                            "best_bid": str(snapshot.best_bid),
                            "best_ask": str(snapshot.best_ask),
                            "requested_quantity": (
                                str(decision.depth_fill.requested_quantity)
                                if decision.depth_fill is not None else None
                            ),
                            "available_quantity": (
                                str(decision.depth_fill.filled_quantity)
                                if decision.depth_fill is not None else None
                            ),
                            "unfilled_quantity": (
                                str(decision.depth_fill.unfilled_quantity)
                                if decision.depth_fill is not None else None
                            ),
                            "reason": decision.blocked_reason or "insufficient_target_price_depth",
                        },
                        occurred_at=book_at,
                    )
                    continue
                if decision.reason is None or decision.depth_fill is None:
                    continue

                depth = decision.depth_fill
                if depth.filled_quantity <= 0 or depth.average_price is None:
                    stats["blocked_depth"] += 1
                    if decision.reason == "stop_loss" and not restored.stop_triggered:
                        latched = _persist_quote_stop_latch(
                            db,
                            row=row,
                            paper_session=paper_session,
                            position=restored,
                            snapshot=snapshot,
                            fee_rate=fee_rate,
                            exit_slippage=exit_slippage,
                            cost_snapshot=cost_snapshot,
                            event_key=f"{quote_key}:stop-latch",
                            book_at=book_at,
                        )
                        if latched["processed"]:
                            stats["stop_latches"] += 1
                        else:
                            stats["duplicates"] += 1
                        db.refresh(row)
                    _record_worker_event(
                    db, user_id=paper_session.user_id, session_id=paper_session.id,
                    position_id=row.id, event_type="quote_exit_blocked",
                    event_key=(
                        f"paper-quote-blocked:{paper_session.id}:{row.id}:"
                        f"no-executable-depth:{int(book_at.timestamp() // 300)}"
                    ),
                    payload={
                        "symbol": row.symbol, "side": restored.side,
                        "reason": "stop_triggered_but_no_executable_depth",
                        "unfilled_quantity": str(depth.unfilled_quantity),
                    },
                    occurred_at=book_at,
                    )
                    continue

                update = apply_quote_exit_fill(
                    restored,
                    fill_price=depth.average_price,
                    fill_quantity=depth.filled_quantity,
                    reason=decision.reason,
                    # Mark the remaining position at its executable exit side,
                    # not the optimistic midpoint: bid for LONG, ask for SHORT.
                    mark_price=(
                        snapshot.best_bid if restored.side == "long" else snapshot.best_ask
                    ),
                    fee_rate=fee_rate,
                    exit_slippage_rate=exit_slippage,
                    reference_mid=snapshot.mid,
                    target_index=decision.target_index,
                    quantity_step=quantity_step,
                    min_notional=min_notional,
                )
                saved = persist_paper_update(
                    db,
                    user_id=paper_session.user_id,
                    session_id=paper_session.id,
                    symbol=row.symbol,
                    timeframe=row.timeframe,
                    position=update.position,
                    update=update,
                    event_key=quote_key,
                    candle_timestamp=book_at,
                    position_id=row.id,
                    expected_updated_at=row.updated_at,
                    cost_profile_snapshot=cost_snapshot,
                    update_source="quote",
                )
                db.refresh(row)
                if not saved["processed"]:
                    refreshed_wm = None
                    try:
                        refreshed_state = json.loads(row.state_json or "{}")
                        if isinstance(refreshed_state, dict):
                            refreshed_wm_raw = refreshed_state.get("last_quote_exit_at")
                            if isinstance(refreshed_wm_raw, str):
                                parsed_wm = datetime.fromisoformat(refreshed_wm_raw.replace("Z", "+00:00"))
                                if parsed_wm.tzinfo is not None and parsed_wm.utcoffset() is not None:
                                    refreshed_wm = parsed_wm.astimezone(timezone.utc)
                    except (ValueError, TypeError):
                        refreshed_wm = None
                    if not (refreshed_wm is not None and refreshed_wm >= book_at):
                        raise PaperWorkerError("duplicate_quote_without_watermark_advance")
                    stats["duplicates"] += 1
                    continue
                stats["fills"] += len(update.fills)
                if decision.reason == "take_profit" and decision.target_index is not None and decision.target_index not in update.position.executed_take_profits:
                    stats["partial_take_profits"] += 1
                if update.position.closed:
                    stats["closed_positions"] += 1
                elif decision.reason == "stop_loss":
                    stats["partial_stops"] += 1

            except (PaperWorkerError, PaperPersistenceError, ValueError) as exc:
                stats["errors"] += 1
                db.rollback()
                error_code = getattr(exc, "code", str(exc)[:80])
                recorded = _record_worker_event(
                    db, user_id=paper_session.user_id, session_id=paper_session.id,
                    position_id=row.id, event_type="worker_error",
                    event_key=f"paper-quote:error:{paper_session.id}:{row.id}:{int(current.timestamp() // 300)}",
                    payload={
                        "stage": "quote_exit", "position_id": row.id,
                        "symbol": row.symbol, "error_code": str(error_code)[:80],
                    },
                    occurred_at=current,
                )
                if recorded is True:
                    logger.warning(
                        "[PaperQuoteWorker] Position rejected (session_id=%s, position_id=%s, error_code=%s)",
                        paper_session.id, row.id, str(error_code)[:80],
                    )
            except Exception as exc:
                stats["errors"] += 1
                db.rollback()
                recorded = _record_worker_event(
                    db, user_id=paper_session.user_id, session_id=paper_session.id,
                    position_id=row.id, event_type="worker_error",
                    event_key=f"paper-quote:unexpected:{paper_session.id}:{row.id}:{int(current.timestamp() // 300)}",
                    payload={
                        "stage": "quote_exit", "position_id": row.id,
                        "symbol": row.symbol, "error_type": type(exc).__name__,
                    },
                    occurred_at=current,
                )
                if recorded is True:
                    logger.error(
                        "[PaperQuoteWorker] Position processing failed (session_id=%s, position_id=%s, error=%s)",
                        paper_session.id, row.id, type(exc).__name__,
                        exc_info=True,
                    )
    return stats


def process_open_paper_positions(
    db: Session,
    *,
    candle_loader: Callable[..., ClosedMarketCandle] | None = None,
    candles_loader: Callable[..., list[ClosedMarketCandle]] | None = None,
    now: datetime | None = None,
    max_sessions: int = 50,
    max_positions_per_session: int = 100,
    session_ids: set[int] | None = None,
) -> dict[str, int]:
    """Process at most bounded active sessions/positions using closed candles only."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperWorkerError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)
    if not 1 <= max_sessions <= 200 or not 1 <= max_positions_per_session <= 200:
        raise PaperWorkerError("invalid_worker_batch_limit")

    if candle_loader is not None and candles_loader is not None:
        raise PaperWorkerError("provide_only_one_candle_loader")
    stats = {"sessions_seen": 0, "positions_seen": 0, "processed": 0,
             "expired_positions": 0, "positions_closed": 0, "take_profit_fills": 0,
             "duplicates": 0, "blocked_cost_profile": 0, "skipped": 0,
             "skip_no_new_closed_candles": 0, "skip_stale_closed_candles": 0,
             "daily_baselines_ready": 0, "daily_baseline_errors": 0, "errors": 0, "last_error_code": "",
             "ambiguous_intrabar": 0}
    session_query = select(TradingBotPaperSession).where(
        TradingBotPaperSession.status == "active",
        TradingBotPaperSession.provider == "nobitex",
    )
    if session_ids is not None:
        if not session_ids or any(not isinstance(value, int) or value <= 0 for value in session_ids):
            raise PaperWorkerError("invalid_worker_session_scope")
        session_query = session_query.where(TradingBotPaperSession.id.in_(sorted(session_ids)))
    sessions = db.exec(
        session_query.order_by(TradingBotPaperSession.updated_at.asc()).limit(max_sessions)
    ).all()

    for paper_session in sessions:
        stats["sessions_seen"] += 1
        try:
            ensure_daily_paper_baseline(
                db,
                user_id=paper_session.user_id,
                session_id=paper_session.id,
                captured_at=current,
            )
            db.refresh(paper_session)
            stats["daily_baselines_ready"] += 1
        except PaperDailyRiskError as exc:
            stats["daily_baseline_errors"] += 1
            db.rollback()
            _record_worker_event(
                db,
                user_id=paper_session.user_id,
                session_id=paper_session.id,
                position_id=None,
                event_type="worker_error",
                event_key=f"paper-worker:baseline:{paper_session.id}:{int(current.timestamp() // 300)}",
                payload={"stage": "daily_baseline", "error_code": str(exc)[:80]},
                occurred_at=current,
            )
        try:
            fee_rate, exit_slippage, renewal_fee = _cost_profile(paper_session.config_json)
        except PaperWorkerError as exc:
            stats["blocked_cost_profile"] += 1
            _record_worker_event(
                db,
                user_id=paper_session.user_id,
                session_id=paper_session.id,
                position_id=None,
                event_type="worker_blocked",
                event_key=f"paper-worker:cost-profile:{paper_session.id}:{int(current.timestamp() // 300)}",
                payload={"stage": "cost_profile", "error_code": str(exc)[:80]},
                occurred_at=current,
            )
            _touch_session(db, session_id=paper_session.id, current=current)
            continue

        positions = db.exec(
            select(TradingBotPaperPosition)
            .where(
                TradingBotPaperPosition.user_id == paper_session.user_id,
                TradingBotPaperPosition.session_id == paper_session.id,
                TradingBotPaperPosition.status == "open",
            )
            .order_by(TradingBotPaperPosition.updated_at.asc())
            .limit(max_positions_per_session)
        ).all()

        for row in positions:
            stats["positions_seen"] += 1
            position_started_at = time.perf_counter()
            correlation_id = f"paper-position:{paper_session.id}:{row.id}:{int(current.timestamp())}"
            try:
                watermark = _position_candle_watermark(row)
                if candles_loader is not None:
                    candles = candles_loader(row.symbol, row.timeframe, since=watermark, now=current)
                elif candle_loader is not None:
                    single = candle_loader(row.symbol, row.timeframe, now=current)
                    candles = [single] if single is not None else []
                else:
                    candles = get_closed_nobitex_candles_since(
                        row.symbol, row.timeframe, since=watermark, now=current,
                    )
                if not isinstance(candles, (list, tuple)):
                    raise PaperWorkerError("invalid_candle_batch")
                if not candles:
                    # A no-new-candle result is the normal idle state between
                    # candle closes. Count it in cycle metrics; do not persist a
                    # per-position event on every scheduler pass.
                    stats["skipped"] += 1
                    stats["skip_no_new_closed_candles"] += 1
                    continue

                interval = _interval_seconds(row.timeframe)
                previous_open: datetime | None = None
                validated: list[ClosedMarketCandle] = []
                pending_candles = []
                for candle in candles:
                    if isinstance(candle, ClosedMarketCandle):
                        try:
                            candle_close = candle.closed_at
                            if (
                                candle.source == "nobitex"
                                and candle.symbol == row.symbol
                                and normalize_paper_timeframe(candle.timeframe) == normalize_paper_timeframe(row.timeframe)
                                and candle.opened_at.tzinfo is not None
                                and candle.opened_at.utcoffset() is not None
                                and candle_close.tzinfo is not None
                                and candle_close.utcoffset() is not None
                                and candle_close > candle.opened_at
                                and candle_close - candle.opened_at == timedelta(seconds=_interval_seconds(row.timeframe))
                                and candle_close.astimezone(timezone.utc) <= watermark
                            ):
                                try:
                                    position_state = json.loads(row.state_json or "{}")
                                except (TypeError, json.JSONDecodeError):
                                    position_state = {}
                                has_processed_candle = (
                                    isinstance(position_state, dict)
                                    and position_state.get("last_candle_closed_at") is not None
                                )
                                if candle_close.astimezone(timezone.utc) < watermark or has_processed_candle:
                                    stats["duplicates"] += 1
                                else:
                                    stats["skipped"] += 1
                                continue
                        except (AttributeError, TypeError, ValueError):
                            pass
                    pending_candles.append(candle)
                if not pending_candles:
                    continue

                for candle in pending_candles:
                    if (
                        not isinstance(candle, ClosedMarketCandle)
                        or candle.source != "nobitex"
                        or candle.symbol != row.symbol
                        or normalize_paper_timeframe(candle.timeframe) != normalize_paper_timeframe(row.timeframe)
                        or candle.opened_at.tzinfo is None
                        or candle.opened_at.utcoffset() is None
                        or candle.closed_at.tzinfo is None
                        or candle.closed_at.utcoffset() is None
                        or candle.closed_at <= candle.opened_at
                        or candle.closed_at - candle.opened_at != timedelta(seconds=interval)
                        or candle.closed_at > current
                        or candle.closed_at <= watermark
                    ):
                        raise PaperWorkerError("invalid_or_stale_closed_candle")
                    opened_at = candle.opened_at.astimezone(timezone.utc)
                    if previous_open is not None and opened_at - previous_open != timedelta(seconds=interval):
                        raise PaperWorkerError("paper_market_data_gap_detected")
                    previous_open = opened_at
                    validated.append(candle)
                if not validated:
                    stats["skipped"] += 1
                    continue
                if current - validated[-1].closed_at.astimezone(timezone.utc) > timedelta(seconds=interval * 2):
                    raise PaperWorkerError("latest_closed_candle_stale")

                for candle in validated:
                    if row.status != "open":
                        break
                    last_processed = _position_candle_watermark(row)
                    candle_closed_at = candle.closed_at.astimezone(timezone.utc)
                    if candle_closed_at <= row.opened_at.astimezone(timezone.utc):
                        stats["skipped"] += 1
                        continue
                    if candle_closed_at <= last_processed:
                        stats["duplicates"] += 1
                        continue
                    event_key = (
                        f"paper:{paper_session.id}:position:{row.id}:"
                        f"{row.symbol}:{row.timeframe}:{candle.opened_at.isoformat()}"
                    )
                    restored = load_user_paper_position(
                        db, user_id=paper_session.user_id,
                        session_id=paper_session.id, position_id=row.id,
                    )
                    try:
                        position_state = json.loads(row.state_json or "{}")
                    except (TypeError, json.JSONDecodeError):
                        raise PaperWorkerError("position_state_json_invalid") from None
                    snapshot = position_state.get("cost_profile_snapshot") if isinstance(position_state, dict) else None
                    if snapshot is not None:
                        if not isinstance(snapshot, dict) or snapshot.get("version") != 1:
                            raise PaperWorkerError("position_cost_snapshot_invalid")
                        try:
                            position_fee_rate = Decimal(str(snapshot["fee_rate"]))
                            position_exit_slippage = Decimal(str(snapshot["exit_slippage_rate"]))
                        except (KeyError, TypeError, ValueError, InvalidOperation):
                            raise PaperWorkerError("position_cost_snapshot_invalid") from None
                        if (
                            not position_fee_rate.is_finite()
                            or not position_exit_slippage.is_finite()
                            or position_fee_rate < 0 or position_fee_rate > Decimal("0.1")
                            or position_exit_slippage < 0 or position_exit_slippage > Decimal("0.05")
                        ):
                            raise PaperWorkerError("position_cost_snapshot_invalid")
                        cost_snapshot = snapshot
                    else:
                        # Freeze legacy positions to the current session assumptions on first update.
                        position_fee_rate = fee_rate
                        position_exit_slippage = exit_slippage
                        cost_snapshot = {
                            "version": 1,
                            "fee_rate": str(fee_rate),
                            "exit_slippage_rate": str(exit_slippage),
                            "renewal_fee_model": "not_modeled_time_based",
                            "captured_at": current.isoformat(),
                            "source": "legacy_session_settings_fallback",
                        }
                    market_rules = cost_snapshot.get("market_rules")
                    # Margin settlement precision is independent from spot amountPrecisions.
                    quantity_step = Decimal("0.0000000001")
                    min_notional = None
                    if market_rules is not None:
                        if not isinstance(market_rules, dict):
                            raise PaperWorkerError("position_market_rules_invalid")
                        try:
                            quantity_step = Decimal(str(
                                market_rules.get("close_amount_step", "0.0000000001")
                            ))
                            raw_minimum = (
                                market_rules.get("margin_min_notional_usdt")
                                if market_rules.get("margin_min_notional_enforced") is True
                                else None
                            )
                            min_notional = Decimal(str(raw_minimum)) if raw_minimum is not None else None
                        except (TypeError, ValueError, InvalidOperation):
                            raise PaperWorkerError("position_market_close_rules_invalid") from None
                        if not quantity_step.is_finite() or quantity_step <= 0:
                            raise PaperWorkerError("position_market_close_amount_step_invalid")
                        if min_notional is not None and (
                            not min_notional.is_finite() or min_notional <= 0
                        ):
                            raise PaperWorkerError("position_market_minimum_invalid")
                    expires_at = row.opened_at.astimezone(timezone.utc) + timedelta(days=30)
                    expired = candle_closed_at >= expires_at
                    update = update_paper_position(
                        restored,
                        candle_high=candle.high,
                        candle_low=candle.low,
                        mark_price=candle.close,
                        candle_open=candle.open,
                        fee_rate=position_fee_rate,
                        exit_slippage_rate=position_exit_slippage,
                        renewal_fee=renewal_fee,
                        force_close=expired,
                        force_close_reason="expired" if expired else "manual_close",
                        quantity_step=quantity_step,
                        min_notional=min_notional,
                    )
                    saved = persist_paper_update(
                        db,
                        user_id=paper_session.user_id,
                        session_id=paper_session.id,
                        symbol=row.symbol,
                        timeframe=row.timeframe,
                        position=update.position,
                        update=update,
                        event_key=event_key,
                        candle_timestamp=candle.closed_at,
                        position_id=row.id,
                        expected_updated_at=row.updated_at,
                        cost_profile_snapshot=cost_snapshot,
                    )
                    db.refresh(row)
                    if saved["processed"]:
                        stats["processed"] += 1
                        if update.ambiguous_intrabar:
                            stats["ambiguous_intrabar"] += 1
                        if any(fill.reason == "take_profit" for fill in update.fills):
                            stats["take_profit_fills"] += 1
                        if update.position.closed:
                            stats["positions_closed"] += 1
                        if any(fill.reason == "expired" for fill in update.fills):
                            stats["expired_positions"] += 1
                    else:
                        stats["duplicates"] += 1
                        if _position_candle_watermark(row) < candle_closed_at:
                            raise PaperWorkerError("duplicate_candle_without_watermark_advance")
            except PaperWorkerError as exc:
                db.rollback()
                if str(exc) in {"invalid_or_stale_closed_candle", "latest_closed_candle_stale"}:
                    # Invalid/stale market data is safely ignored, not a worker failure.
                    # Do not show routine data-quality skips as "خطا در بررسی خودکار".
                    # Still fail-closed: no candle decision is executed on stale data.
                    stats["skipped"] += 1
                    stats["skip_stale_closed_candles"] += 1
                    continue
                stats["errors"] += 1
                stats["last_error_code"] = str(exc)[:80]
                recorded = _record_worker_event(
                    db,
                    user_id=paper_session.user_id,
                    session_id=paper_session.id,
                    position_id=row.id,
                    event_type="worker_error",
                    event_key=f"paper-worker:position:{paper_session.id}:{row.id}:{int(current.timestamp() // 300)}",
                    payload={
                        "stage": "position_update",
                        "correlation_id": correlation_id,
                        "position_id": row.id,
                        "provider": "nobitex",
                        "symbol": row.symbol,
                        "timeframe": row.timeframe,
                        "error_type": type(exc).__name__,
                        "error_code": str(exc)[:80],
                        "duration_ms": round((time.perf_counter() - position_started_at) * 1000, 2),
                    },
                    occurred_at=current,
                )
                if recorded is True:
                    logger.warning(
                        "[PaperWorker] Position processing rejected (session_id=%s, position_id=%s, error_code=%s)",
                        paper_session.id, row.id, str(exc)[:80],
                    )
            except (PaperPersistenceError, ValueError) as exc:
                stats["errors"] += 1
                db.rollback()
                error_code = getattr(exc, "code", str(exc)[:80])
                stats["last_error_code"] = str(error_code)[:80]
                diagnostics = getattr(exc, "diagnostics", {})
                recorded = _record_worker_event(
                    db,
                    user_id=paper_session.user_id,
                    session_id=paper_session.id,
                    position_id=row.id,
                    event_type="worker_error",
                    event_key=f"paper-worker:position:{paper_session.id}:{row.id}:{int(current.timestamp() // 300)}",
                    payload={
                        "stage": "position_update",
                        "correlation_id": correlation_id,
                        "position_id": row.id,
                        "provider": "nobitex",
                        "symbol": row.symbol,
                        "timeframe": row.timeframe,
                        "error_type": type(exc).__name__,
                        "error_code": str(error_code)[:80],
                        "duration_ms": round((time.perf_counter() - position_started_at) * 1000, 2),
                        "diagnostics": diagnostics if isinstance(diagnostics, dict) else {},
                    },
                    occurred_at=current,
                )
                if recorded is True:
                    logger.warning(
                        "[PaperWorker] Position processing rejected (session_id=%s, position_id=%s, error_code=%s, diagnostics=%s)",
                        paper_session.id, row.id, str(error_code)[:80], diagnostics,
                    )
            except Exception as exc:
                stats["errors"] += 1
                stats["last_error_code"] = type(exc).__name__
                db.rollback()
                recorded = _record_worker_event(
                    db,
                    user_id=paper_session.user_id,
                    session_id=paper_session.id,
                    position_id=row.id,
                    event_type="worker_error",
                    event_key=f"paper-worker:unexpected:{paper_session.id}:{row.id}:{int(current.timestamp() // 300)}",
                    payload={
                        "stage": "position_update",
                        "correlation_id": correlation_id,
                        "position_id": row.id,
                        "provider": "nobitex",
                        "symbol": row.symbol,
                        "timeframe": row.timeframe,
                        "error_type": type(exc).__name__,
                        "error_code": type(exc).__name__,
                        "duration_ms": round((time.perf_counter() - position_started_at) * 1000, 2),
                    },
                    occurred_at=current,
                )
                if recorded is True:
                    logger.error(
                        "[PaperWorker] Position processing failed (session_id=%s, position_id=%s, error=%s)",
                        paper_session.id, row.id, type(exc).__name__,
                    )
        try:
            _touch_session(db, session_id=paper_session.id, current=current)
        except Exception as exc:
            stats["errors"] += 1
            stats["last_error_code"] = f"session_watermark:{type(exc).__name__}"[:80]
            db.rollback()
            recorded = _record_worker_event(
                db,
                user_id=paper_session.user_id,
                session_id=paper_session.id,
                position_id=None,
                event_type="worker_error",
                event_key=f"paper-worker:session-watermark:{paper_session.id}:{int(current.timestamp() // 300)}",
                payload={
                    "stage": "session_watermark",
                    "error_type": type(exc).__name__,
                },
                occurred_at=current,
            )
            if recorded is True:
                logger.error(
                    "[PaperWorker] Session scheduling watermark update failed (session_id=%s, error=%s)",
                    paper_session.id, type(exc).__name__,
                )
    return stats
