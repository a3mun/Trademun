"""Explicit manual close for paper positions using fresh visible Nobitex depth."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlmodel import Session, select

from api.models import TradingBotPaperEvent, TradingBotPaperPosition, TradingBotPaperSession
from services.trading_bot_paper_engine import update_paper_position
from services.trading_bot_paper_orderbook import (
    PaperOrderBookError,
    fetch_nobitex_paper_orderbook,
    simulate_depth_fill,
)
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    load_user_paper_position,
    persist_paper_update,
)
from services.trading_bot_paper_market_data import normalize_paper_timeframe
from services.nobitex_market_rules import MARGIN_POSITION_CLOSE_AMOUNT_STEP
from services.trading_bot_paper_entry import PaperEntryError, _SYMBOLS


class PaperCloseError(ValueError):
    """Manual paper close was blocked or could not be simulated."""


def _decimal(value: Any, field: str) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperCloseError(f"invalid_{field}") from exc
    if not number.is_finite() or number < 0:
        raise PaperCloseError(f"invalid_{field}")
    return number


def _validate_partial_close_minimum(depth_fill, position, market_rules) -> None:
    if not isinstance(market_rules, dict) or market_rules.get("margin_min_notional_enforced") is not True:
        return
    raw_minimum = market_rules.get("margin_min_notional_usdt")
    if raw_minimum is None:
        return
    minimum = _decimal(raw_minimum, "margin_min_notional")
    if minimum <= 0:
        raise PaperCloseError("paper_position_market_rules_invalid")
    # Final settlement may clear a sub-minimum residual; partial fills may not.
    if (
        depth_fill.filled_quantity < position.remaining_quantity
        and depth_fill.quote_notional < minimum
    ):
        raise PaperCloseError("paper_close_partial_below_exchange_minimum")


def preview_paper_position_close(
    db: Session,
    *,
    user_id: int,
    position_id: int,
) -> dict[str, Any]:
    """Return a read-only, depth-aware estimate for a manual paper close."""
    row = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.id == position_id,
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.status == "open",
        )
    ).first()
    if row is None:
        raise PaperCloseError("paper_position_not_found")
    owner = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == row.session_id,
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        )
    ).first()
    if owner is None:
        raise PaperCloseError("active_paper_session_required")
    try:
        config = json.loads(owner.config_json or "{}")
        if not isinstance(config, dict) or config.get("mode") != "paper" or config.get("execution_authorized") is not False:
            raise PaperCloseError("paper_session_mode_not_safe")
        costs = config.get("paper_execution_costs")
        if (
            not isinstance(costs, dict)
            or costs.get("cost_source") != "user_estimate"
            or costs.get("user_confirmed") is not True
        ):
            raise PaperCloseError("paper_execution_cost_profile_required")
        fee_rate = _decimal(costs.get("fee_rate"), "fee_rate")
        if fee_rate > Decimal("0.1"):
            raise PaperCloseError("paper_execution_cost_profile_invalid")
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        if isinstance(exc, PaperCloseError):
            raise
        raise PaperCloseError("paper_session_config_invalid") from exc

    symbol = str(row.symbol or "").upper()
    internal_ticker = _SYMBOLS.get(symbol)
    if internal_ticker is None:
        raise PaperCloseError("unsupported_paper_market")
    try:
        position_state = json.loads(row.state_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        raise PaperCloseError("paper_position_state_unavailable") from None
    cost_snapshot = position_state.get("cost_profile_snapshot") if isinstance(position_state, dict) else None
    if isinstance(cost_snapshot, dict) and cost_snapshot.get("fee_rate") is not None:
        fee_rate = _decimal(cost_snapshot.get("fee_rate"), "fee_rate")
        if fee_rate > Decimal("0.1"):
            raise PaperCloseError("paper_position_cost_snapshot_invalid")
    position = load_user_paper_position(
        db, user_id=user_id, session_id=row.session_id, position_id=position_id
    )
    # All required position state is now detached into the engine model.
    # Do not hold a checked-out DB connection during the public order-book call.
    db.close()
    close_side = "sell" if position.side == "long" else "buy"
    snapshot = fetch_nobitex_paper_orderbook(internal_ticker, depth=10)
    observed_age = (datetime.now(timezone.utc) - snapshot.observed_at).total_seconds()
    if observed_age < 0 or observed_age > 8:
        raise PaperCloseError("paper_orderbook_snapshot_stale")
    market_rules = cost_snapshot.get("market_rules") if isinstance(cost_snapshot, dict) else None
    # Margin position close uses its own documented 10-decimal settlement precision.
    quantity_step = MARGIN_POSITION_CLOSE_AMOUNT_STEP
    if market_rules is not None:
        if not isinstance(market_rules, dict):
            raise PaperCloseError("paper_position_market_rules_invalid")
        quantity_step = _decimal(
            market_rules.get("close_amount_step", str(MARGIN_POSITION_CLOSE_AMOUNT_STEP)),
            "close_amount_step",
        )
        if quantity_step <= 0:
            raise PaperCloseError("paper_position_market_rules_invalid")
    depth_fill = simulate_depth_fill(
        snapshot, side=close_side, quantity=position.remaining_quantity,
        quantity_step=quantity_step,
    )
    if depth_fill.filled_quantity <= 0 or depth_fill.average_price is None:
        raise PaperCloseError("paper_close_orderbook_depth_unavailable")
    _validate_partial_close_minimum(depth_fill, position, market_rules)

    slippage_rate = abs(depth_fill.average_price - snapshot.mid) / snapshot.mid
    estimate = update_paper_position(
        position,
        candle_high=snapshot.mid,
        candle_low=snapshot.mid,
        mark_price=snapshot.mid,
        fee_rate=fee_rate,
        exit_slippage_rate=slippage_rate,
        force_close=True,
        force_close_quantity=depth_fill.filled_quantity,
        quantity_step=quantity_step,
    )
    return {
        "position_id": position_id,
        "symbol": symbol,
        "side": position.side,
        "best_bid": str(snapshot.best_bid),
        "best_ask": str(snapshot.best_ask),
        "mid_price": str(snapshot.mid),
        "estimated_average_exit_price": str(depth_fill.average_price),
        "requested_quantity": str(depth_fill.requested_quantity),
        "estimated_filled_quantity": str(depth_fill.filled_quantity),
        "estimated_unfilled_quantity": str(depth_fill.unfilled_quantity),
        "depth_complete": depth_fill.complete,
        "estimated_net_realized_pnl_usdt": str(estimate.net_realized_pnl),
        "estimated_exit_fee_usdt": str(sum((fill.fee for fill in estimate.fills), Decimal("0"))),
        "estimated_exit_slippage_usdt": str(sum((fill.slippage for fill in estimate.fills), Decimal("0"))),
        "observed_at": snapshot.observed_at.isoformat(),
        "quote_max_age_seconds": 8,
        "execution_authorized": False,
        "live_order_submitted": False,
    }


def close_paper_position_manually(
    db: Session,
    *,
    user_id: int,
    position_id: int,
    idempotency_key: str,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Close all or part of an owned paper position; never submits an exchange order."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperCloseError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)
    key = str(idempotency_key or "").strip()
    if not 16 <= len(key) <= 64 or not all(ch.isalnum() or ch in "._:-" for ch in key):
        raise PaperCloseError("invalid_idempotency_key")

    row = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.id == position_id,
            TradingBotPaperPosition.user_id == user_id,
        )
    ).first()
    if row is None:
        raise PaperCloseError("paper_position_not_found")
    session_id = row.session_id
    owner = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        ).with_for_update()
    ).first()
    if owner is None:
        raise PaperCloseError("active_paper_session_required")

    event_key = f"paper-manual-close:{session_id}:{position_id}:{key}"
    duplicate = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user_id,
            TradingBotPaperEvent.event_key == event_key,
        )
    ).first()
    if duplicate is not None:
        try:
            state = json.loads(row.state_json or "{}")
            remaining_quantity = str(state.get("remaining_quantity", "0"))
        except (TypeError, ValueError, json.JSONDecodeError):
            raise PaperCloseError("paper_position_state_unavailable") from None
        return {
            "created": False,
            "duplicate": True,
            "position_id": duplicate.position_id,
            "closed": row.status != "open",
            "remaining_quantity": remaining_quantity,
            "execution_authorized": False,
            "live_order_submitted": False,
        }

    locked_row = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.id == position_id,
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.session_id == session_id,
            TradingBotPaperPosition.status == "open",
        ).with_for_update().execution_options(populate_existing=True)
    ).first()
    if locked_row is None:
        raise PaperCloseError("paper_position_not_open")

    try:
        config = json.loads(owner.config_json or "{}")
        if not isinstance(config, dict) or config.get("mode") != "paper" or config.get("execution_authorized") is not False:
            raise PaperCloseError("paper_session_mode_not_safe")
        costs = config.get("paper_execution_costs")
        if (
            not isinstance(costs, dict)
            or costs.get("cost_source") != "user_estimate"
            or costs.get("user_confirmed") is not True
        ):
            raise PaperCloseError("paper_execution_cost_profile_required")
        fee_rate = _decimal(costs.get("fee_rate"), "fee_rate")
        if fee_rate > Decimal("0.1"):
            raise PaperCloseError("paper_execution_cost_profile_invalid")
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        if isinstance(exc, PaperCloseError):
            raise
        raise PaperCloseError("paper_session_config_invalid") from exc

    try:
        position_state = json.loads(locked_row.state_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        raise PaperCloseError("paper_position_state_unavailable") from None
    cost_snapshot = position_state.get("cost_profile_snapshot") if isinstance(position_state, dict) else None
    if isinstance(cost_snapshot, dict) and cost_snapshot.get("fee_rate") is not None:
        fee_rate = _decimal(cost_snapshot.get("fee_rate"), "fee_rate")
        if fee_rate > Decimal("0.1"):
            raise PaperCloseError("paper_position_cost_snapshot_invalid")
    symbol = str(locked_row.symbol or "").upper()
    internal_ticker = _SYMBOLS.get(symbol)
    if internal_ticker is None:
        raise PaperCloseError("unsupported_paper_market")
    position = load_user_paper_position(
        db, user_id=user_id, session_id=session_id, position_id=position_id
    )
    side = "sell" if position.side == "long" else "buy"
    expected_updated_at = locked_row.updated_at
    normalized_timeframe = normalize_paper_timeframe(locked_row.timeframe)

    # The order-book request is external and may take seconds. Release the
    # session/position row locks before waiting; persist_paper_update reacquires
    # them and checks expected_updated_at so a concurrent close/update cannot
    # be overwritten with this now-stale quote.
    db.commit()
    snapshot = fetch_nobitex_paper_orderbook(internal_ticker, depth=10)
    observed_age = (datetime.now(timezone.utc) - snapshot.observed_at).total_seconds()
    if observed_age < 0 or observed_age > 8:
        raise PaperCloseError("paper_orderbook_snapshot_stale")
    market_rules = cost_snapshot.get("market_rules") if isinstance(cost_snapshot, dict) else None
    # Margin position close uses its own documented 10-decimal settlement precision.
    quantity_step = Decimal("0.0000000001")
    if market_rules is not None:
        if not isinstance(market_rules, dict):
            raise PaperCloseError("paper_position_market_rules_invalid")
        quantity_step = _decimal(
            market_rules.get("close_amount_step", "0.0000000001"),
            "close_amount_step",
        )
        if quantity_step <= 0:
            raise PaperCloseError("paper_position_market_rules_invalid")
    depth_fill = simulate_depth_fill(
        snapshot, side=side, quantity=position.remaining_quantity,
        quantity_step=quantity_step,
    )
    if depth_fill.filled_quantity <= 0 or depth_fill.average_price is None:
        raise PaperCloseError("paper_close_orderbook_depth_unavailable")
    _validate_partial_close_minimum(depth_fill, position, market_rules)

    slippage_rate = abs(depth_fill.average_price - snapshot.mid) / snapshot.mid
    update = update_paper_position(
        position,
        candle_high=snapshot.mid,
        candle_low=snapshot.mid,
        mark_price=snapshot.mid,
        fee_rate=fee_rate,
        exit_slippage_rate=slippage_rate,
        force_close=True,
        force_close_quantity=depth_fill.filled_quantity,
        quantity_step=quantity_step,
    )
    saved = persist_paper_update(
        db,
        user_id=user_id,
        session_id=session_id,
        symbol=symbol,
        timeframe=normalized_timeframe,
        position=position,
        update=update,
        event_key=event_key,
        candle_timestamp=current,
        position_id=position_id,
        expected_updated_at=expected_updated_at,
    )
    if not saved["processed"]:
        current_row = db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.id == position_id,
                TradingBotPaperPosition.user_id == user_id,
                TradingBotPaperPosition.session_id == session_id,
            )
        ).first()
        if current_row is None:
            raise PaperCloseError("paper_position_not_found")
        try:
            current_state = json.loads(current_row.state_json or "{}")
            remaining_quantity = str(current_state.get("remaining_quantity", "0"))
        except (TypeError, ValueError, json.JSONDecodeError):
            raise PaperCloseError("paper_position_state_unavailable") from None
        return {
            "created": False,
            "duplicate": True,
            "session_id": session_id,
            "position_id": position_id,
            "closed": current_row.status != "open",
            "remaining_quantity": remaining_quantity,
            "execution_authorized": False,
            "live_order_submitted": False,
        }
    return {
        "created": bool(saved["processed"]),
        "duplicate": not bool(saved["processed"]),
        "session_id": session_id,
        "position_id": position_id,
        "symbol": symbol,
        "closed": update.position.closed,
        "filled_quantity": str(depth_fill.filled_quantity),
        "remaining_quantity": str(update.position.remaining_quantity),
        "average_exit_price": str(depth_fill.average_price),
        "exit_fee_usdt": str(sum((fill.fee for fill in update.fills), Decimal("0"))),
        "exit_slippage_usdt": str(sum((fill.slippage for fill in update.fills), Decimal("0"))),
        "net_realized_pnl_usdt": str(update.net_realized_pnl),
        "execution_authorized": False,
        "live_order_submitted": False,
    }
