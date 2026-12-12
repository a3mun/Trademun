"""Bounded, fail-closed manager for already-open paper positions.

This worker never opens positions and has no exchange order/credential imports.
It only applies closed Nobitex candles to persisted paper positions after the
session has an explicit, validated execution-cost profile.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from typing import Callable

from sqlmodel import Session, select

from api.models import TradingBotPaperPosition, TradingBotPaperSession, TradingBotPaperEvent
from services.trading_bot_paper_engine import update_paper_position
from services.trading_bot_paper_market_data import (
    ClosedMarketCandle,
    get_latest_closed_nobitex_candle,
    normalize_paper_timeframe,
    _interval_seconds,
)
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    load_user_paper_position,
    persist_paper_update,
)
from services.trading_bot_paper_daily_risk import (
    PaperDailyRiskError,
    ensure_daily_paper_baseline,
)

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
) -> None:
    """Persist a bounded, non-sensitive worker audit event without masking the original failure."""
    try:
        existing = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.user_id == user_id,
                TradingBotPaperEvent.event_key == event_key,
            )
        ).first()
        if existing is not None:
            return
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
    except Exception as exc:
        db.rollback()
        logger.error(
            "[PaperWorker] Audit event persistence failed (session_id=%s, event_type=%s, error=%s)",
            session_id, event_type, type(exc).__name__,
        )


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


def process_open_paper_positions(
    db: Session,
    *,
    candle_loader: Callable[..., ClosedMarketCandle] | None = None,
    now: datetime | None = None,
    max_sessions: int = 50,
    max_positions_per_session: int = 100,
) -> dict[str, int]:
    """Process at most bounded active sessions/positions using closed candles only."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperWorkerError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)
    if not 1 <= max_sessions <= 200 or not 1 <= max_positions_per_session <= 200:
        raise PaperWorkerError("invalid_worker_batch_limit")

    load_candle = candle_loader or get_latest_closed_nobitex_candle
    stats = {"sessions_seen": 0, "positions_seen": 0, "processed": 0,
             "expired_positions": 0, "duplicates": 0, "blocked_cost_profile": 0, "skipped": 0,
             "daily_baselines_ready": 0, "daily_baseline_errors": 0, "errors": 0}
    sessions = db.exec(
        select(TradingBotPaperSession)
        .where(TradingBotPaperSession.status == "active",
               TradingBotPaperSession.provider == "nobitex")
        .order_by(TradingBotPaperSession.updated_at.asc())
        .limit(max_sessions)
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
            try:
                candle = load_candle(row.symbol, row.timeframe, now=current)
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
                    or candle.closed_at - candle.opened_at != timedelta(seconds=_interval_seconds(row.timeframe))
                    or candle.closed_at > current
                    # A position is opened at the close of its signal candle.
                    # Never replay that already-completed candle against the new position.
                    or row.opened_at is None
                    or row.opened_at.tzinfo is None
                    or row.opened_at.utcoffset() is None
                    or candle.closed_at <= row.opened_at.astimezone(timezone.utc)
                    or current - candle.closed_at > timedelta(seconds=_interval_seconds(row.timeframe) * 2)
                ):
                    stats["skipped"] += 1
                    continue

                event_key = (
                    f"paper:{paper_session.id}:position:{row.id}:"
                    f"{row.symbol}:{row.timeframe}:{candle.opened_at.isoformat()}"
                )
                restored = load_user_paper_position(
                    db, user_id=paper_session.user_id,
                    session_id=paper_session.id, position_id=row.id,
                )
                expires_at = row.opened_at.astimezone(timezone.utc) + timedelta(days=60)
                expired = candle.closed_at.astimezone(timezone.utc) >= expires_at
                update = update_paper_position(
                    restored,
                    candle_high=candle.high,
                    candle_low=candle.low,
                    mark_price=candle.close,
                    fee_rate=fee_rate,
                    exit_slippage_rate=exit_slippage,
                    renewal_fee=renewal_fee,
                    force_close=expired,
                    force_close_reason="expired" if expired else "manual_close",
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
                )
                if saved["processed"]:
                    stats["processed"] += 1
                    if any(fill.reason == "expired" for fill in update.fills):
                        stats["expired_positions"] += 1
                else:
                    stats["duplicates"] += 1
            except (PaperPersistenceError, PaperWorkerError, ValueError) as exc:
                stats["errors"] += 1
                db.rollback()
                _record_worker_event(
                    db,
                    user_id=paper_session.user_id,
                    session_id=paper_session.id,
                    position_id=row.id,
                    event_type="worker_error",
                    event_key=f"paper-worker:position:{paper_session.id}:{row.id}:{int(current.timestamp() // 60)}",
                    payload={
                        "stage": "position_update",
                        "symbol": row.symbol,
                        "timeframe": row.timeframe,
                        "error_code": str(exc)[:80],
                    },
                    occurred_at=current,
                )
                logger.warning(
                    "[PaperWorker] Position processing rejected (session_id=%s, position_id=%s, error=%s)",
                    paper_session.id, row.id, type(exc).__name__,
                )
            except Exception as exc:
                stats["errors"] += 1
                db.rollback()
                _record_worker_event(
                    db,
                    user_id=paper_session.user_id,
                    session_id=paper_session.id,
                    position_id=row.id,
                    event_type="worker_error",
                    event_key=f"paper-worker:unexpected:{paper_session.id}:{row.id}:{int(current.timestamp() // 60)}",
                    payload={
                        "stage": "position_update",
                        "symbol": row.symbol,
                        "timeframe": row.timeframe,
                        "error_code": type(exc).__name__,
                    },
                    occurred_at=current,
                )
                logger.error(
                    "[PaperWorker] Position processing failed (session_id=%s, position_id=%s, error=%s)",
                    paper_session.id, row.id, type(exc).__name__,
                )
    return stats
