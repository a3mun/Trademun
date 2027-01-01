"""Tenant-safe persistence for the exchange-independent paper engine.

No exchange client, credential, HTTP request, or live order path is imported here.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select
from sqlalchemy import Numeric, cast, func

from api.models import (
    TradingBotPaperEvent,
    TradingBotPaperFill,
    TradingBotPaperPosition,
    TradingBotPaperSession,
    User,
)
from services.trading_bot_paper_engine import PaperFill, PaperPosition, PaperUpdate


class PaperPersistenceError(ValueError):
    """Invalid or inaccessible paper-trading state."""


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperPersistenceError(f"invalid_{field}") from exc
    if not result.is_finite() or (positive and result <= 0):
        raise PaperPersistenceError(f"invalid_{field}")
    return result


def _strict_bool(payload: dict[str, Any], key: str, *, default: bool = False) -> bool:
    value = payload.get(key, default)
    if not isinstance(value, bool):
        raise PaperPersistenceError(f"invalid_{key}")
    return value


def _strict_indices(payload: dict[str, Any]) -> tuple[int, ...]:
    values = payload.get("executed_take_profits", [])
    if not isinstance(values, list) or any(
        isinstance(value, bool) or not isinstance(value, int) for value in values
    ):
        raise PaperPersistenceError("invalid_executed_take_profit_index")
    return tuple(values)


def _strict_take_profit_filled_quantities(payload: dict[str, Any], target_count: int) -> tuple[Decimal, ...]:
    values = payload.get("take_profit_filled_quantities")
    if values is None:
        return tuple(Decimal("0") for _ in range(target_count))
    if not isinstance(values, list) or len(values) != target_count:
        raise PaperPersistenceError("invalid_take_profit_fill_ledger")
    try:
        parsed = tuple(Decimal(str(value)) for value in values)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperPersistenceError("invalid_take_profit_fill_ledger") from exc
    if any(not value.is_finite() or value < 0 for value in parsed):
        raise PaperPersistenceError("invalid_take_profit_fill_ledger")
    return parsed


def _position_payload(position: PaperPosition) -> dict[str, Any]:
    return {
        "side": position.side,
        "entry_price": str(position.entry_price),
        "quantity": str(position.quantity),
        "remaining_quantity": str(position.remaining_quantity),
        "stop_loss": str(position.stop_loss),
        "take_profits": [[str(price), str(fraction)] for price, fraction in position.take_profits],
        "entry_fee_remaining": str(position.entry_fee_remaining),
        "realized_gross_pnl": str(position.realized_gross_pnl),
        "realized_fees": str(position.realized_fees),
        "renewal_fees": str(position.renewal_fees),
        "closed": bool(position.closed),
        "executed_take_profits": list(position.executed_take_profits),
        "take_profit_filled_quantities": [str(value) for value in (position.take_profit_filled_quantities or tuple(Decimal("0") for _ in position.take_profits))],
        "margin_usdt": str(position.margin_usdt),
        "initial_margin_usdt": str(position.initial_margin_usdt or position.margin_usdt),
        "leverage": str(position.leverage),
        "risk_profile": position.risk_profile,
        "move_stop_to_breakeven_after_tp1": position.move_stop_to_breakeven_after_tp1,
        "breakeven_activated": position.breakeven_activated,
        "stop_triggered": position.stop_triggered,
    }


def create_paper_session(
    db: Session, *, user_id: int, initial_equity: Any,
    provider: str = "nobitex", config: dict[str, Any] | None = None,
    started_at: datetime | None = None,
) -> TradingBotPaperSession:
    equity = _decimal(initial_equity, "initial_equity", positive=True)
    provider_id = str(provider).strip().lower()
    if provider_id != "nobitex":
        raise PaperPersistenceError("paper_provider_not_enabled")
    # Serialize session creation per user on PostgreSQL. This closes the
    # check-then-insert race when two requests arrive concurrently.
    owner = db.exec(
        select(User).where(User.id == user_id).with_for_update()
    ).first()
    if owner is None:
        raise PaperPersistenceError("paper_user_not_found")
    active = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if active is not None:
        raise PaperPersistenceError("active_paper_session_exists")
    row = TradingBotPaperSession(
        user_id=user_id,
        provider=provider_id,
        status="active",
        initial_equity=str(equity),
        current_equity=str(equity),
        config_json=json.dumps(config or {}, separators=(",", ":"), sort_keys=True),
        started_at=started_at or datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def stop_paper_session(
    db: Session, *, user_id: int, session_id: int,
    stopped_at: datetime | None = None,
) -> TradingBotPaperSession:
    row = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user_id,
        ).with_for_update()
    ).first()
    if row is None:
        raise PaperPersistenceError("paper_session_not_found")
    if row.status == "active":
        open_positions = db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.user_id == user_id,
                TradingBotPaperPosition.session_id == session_id,
                TradingBotPaperPosition.status == "open",
            ).limit(1)
        ).first()
        if open_positions is not None:
            raise PaperPersistenceError("paper_session_has_open_positions")
        row.status = "stopped"
        row.stopped_at = stopped_at or datetime.now(timezone.utc)
        row.updated_at = datetime.now(timezone.utc)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def persist_paper_update(
    db: Session, *, user_id: int, session_id: int, symbol: str,
    position: PaperPosition, update: PaperUpdate, event_key: str,
    candle_timestamp: datetime, timeframe: str = "5m",
    position_id: int | None = None, entry_fill: PaperFill | None = None,
    expected_updated_at: datetime | None = None,
    entry_mode: str | None = None,
    cost_profile_snapshot: dict[str, Any] | None = None,
    update_source: str = "candle",
) -> dict[str, Any]:
    """Atomically persist one candle or quote result; duplicate keys are no-ops."""
    key = str(event_key).strip()
    market = str(symbol).strip().upper()
    tf = str(timeframe).strip().lower()
    if not key or len(key) > 178 or not market or len(market) > 32 or not tf or len(tf) > 16:
        raise PaperPersistenceError("invalid_paper_event_identity")
    if update_source not in {"candle", "quote"}:
        raise PaperPersistenceError("invalid_paper_update_source")
    if update_source == "quote" and (position_id is None or entry_fill is not None):
        raise PaperPersistenceError("quote_update_requires_existing_position")

    owner_session = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().execution_options(populate_existing=True)
    ).first()
    if owner_session is None:
        raise PaperPersistenceError("paper_session_not_active")

    duplicate = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user_id,
            TradingBotPaperEvent.event_key == key,
        )
    ).first()
    if duplicate is not None:
        return {"processed": False, "position_id": duplicate.position_id, "event_id": duplicate.id}

    row = None
    if position_id is not None:
        row = db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.id == position_id,
                TradingBotPaperPosition.user_id == user_id,
                TradingBotPaperPosition.session_id == session_id,
            ).with_for_update().execution_options(populate_existing=True)
        ).first()
        if row is None:
            raise PaperPersistenceError("paper_position_not_found")
        if expected_updated_at is not None:
            stored_at = row.updated_at
            expected_at = expected_updated_at
            if stored_at.tzinfo is None or stored_at.utcoffset() is None:
                stored_at = stored_at.replace(tzinfo=timezone.utc)
            if expected_at.tzinfo is None or expected_at.utcoffset() is None:
                expected_at = expected_at.replace(tzinfo=timezone.utc)
            if stored_at.astimezone(timezone.utc) != expected_at.astimezone(timezone.utc):
                raise PaperPersistenceError("paper_position_changed_during_update")

    if row is not None and (
        row.symbol != market or row.timeframe != tf or row.side != position.side
    ):
        raise PaperPersistenceError("paper_position_identity_mismatch")
    if row is not None and row.status != "open":
        raise PaperPersistenceError("paper_position_not_open")

    now = datetime.now(timezone.utc)
    state = _position_payload(update.position)
    state["last_unrealized_gross_pnl"] = str(update.unrealized_gross_pnl)
    state["last_unrealized_exit_fee"] = str(update.unrealized_exit_fee)
    state["last_unrealized_exit_slippage"] = str(update.unrealized_exit_slippage)
    # Entry-time execution assumptions are immutable after the first save.
    previous_snapshot = None
    if row is not None:
        try:
            previous_state = json.loads(row.state_json or "{}")
        except (TypeError, json.JSONDecodeError):
            raise PaperPersistenceError("position_state_json_invalid") from None
        if isinstance(previous_state, dict):
            previous_snapshot = previous_state.get("cost_profile_snapshot")
            # Quote and candle updates share one position document but have
            # independent watermarks. Never erase the other source's progress.
            for watermark_key in ("last_candle_closed_at", "last_quote_exit_at"):
                previous_watermark = previous_state.get(watermark_key)
                if isinstance(previous_watermark, str):
                    state[watermark_key] = previous_watermark
    if cost_profile_snapshot is not None and not isinstance(cost_profile_snapshot, dict):
        raise PaperPersistenceError("invalid_cost_profile_snapshot")
    if previous_snapshot is not None:
        if cost_profile_snapshot is not None and cost_profile_snapshot != previous_snapshot:
            raise PaperPersistenceError("position_cost_snapshot_immutable")
        state["cost_profile_snapshot"] = previous_snapshot
    elif cost_profile_snapshot is not None:
        state["cost_profile_snapshot"] = cost_profile_snapshot
    watermark_key = "last_candle_closed_at" if update_source == "candle" else "last_quote_exit_at"
    previous_ts: datetime | None = None
    existing_watermark = state.get(watermark_key)
    if isinstance(existing_watermark, str):
        try:
            parsed_ts = datetime.fromisoformat(existing_watermark.replace("Z", "+00:00"))
        except ValueError:
            parsed_ts = None
        if parsed_ts is not None:
            if parsed_ts.tzinfo is None or parsed_ts.utcoffset() is None:
                parsed_ts = parsed_ts.replace(tzinfo=timezone.utc)
            previous_ts = parsed_ts.astimezone(timezone.utc)
    incoming_ts = candle_timestamp
    if incoming_ts.tzinfo is None or incoming_ts.utcoffset() is None:
        incoming_ts = incoming_ts.replace(tzinfo=timezone.utc)
    incoming_ts = incoming_ts.astimezone(timezone.utc)
    if previous_ts is None or incoming_ts >= previous_ts:
        state[watermark_key] = candle_timestamp.isoformat()
    position_realized = _decimal(update.net_realized_pnl, "realized_pnl")
    position_unrealized = _decimal(
        update.unrealized_gross_pnl
        - update.unrealized_exit_fee
        - update.unrealized_exit_slippage
        - update.position.entry_fee_remaining,
        "unrealized_pnl",
    )
    position_net_equity = _decimal(update.net_equity_pnl, "net_equity_pnl")
    if row is not None and entry_fill is not None:
        raise PaperPersistenceError("entry_fill_only_allowed_for_new_position")
    if row is None:
        row = TradingBotPaperPosition(
            user_id=user_id,
            session_id=session_id,
            symbol=market,
            timeframe=tf,
            side=position.side,
            status="closed" if update.position.closed else "open",
            state_json=json.dumps(state, separators=(",", ":"), sort_keys=True),
            realized_pnl=str(position_realized),
            unrealized_pnl=str(position_unrealized),
            net_equity_pnl=str(position_net_equity),
            opened_at=candle_timestamp,
            updated_at=now,
            closed_at=candle_timestamp if update.position.closed else None,
        )
        db.add(row)
        db.flush()
        if entry_fill is not None:
            db.add(TradingBotPaperFill(
                user_id=user_id,
                session_id=session_id,
                position_id=row.id,
                event_key=f"{key}:entry",
                reason="entry",
                price=str(entry_fill.price),
                quantity=str(entry_fill.quantity),
                fee=str(entry_fill.fee),
                slippage=str(entry_fill.slippage),
                created_at=candle_timestamp,
            ))
    else:
        row.symbol = market
        row.timeframe = tf
        row.side = update.position.side
        row.status = "closed" if update.position.closed else "open"
        row.state_json = json.dumps(state, separators=(",", ":"), sort_keys=True)
        row.realized_pnl = str(position_realized)
        row.unrealized_pnl = str(position_unrealized)
        row.net_equity_pnl = str(position_net_equity)
        row.updated_at = now
        row.closed_at = candle_timestamp if update.position.closed else None
        db.add(row)
        db.flush()

    for index, fill in enumerate(update.fills):
        db.add(TradingBotPaperFill(
            user_id=user_id,
            session_id=session_id,
            position_id=row.id,
            event_key=f"{key}:{index}",
            reason=fill.reason,
            price=str(fill.price),
            quantity=str(fill.quantity),
            fee=str(fill.fee),
            slippage=str(fill.slippage),
            created_at=candle_timestamp,
        ))

    # Aggregate every position in this paper session. Updating one position
    # must never overwrite another position's contribution to account equity.
    session_positions = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.session_id == session_id,
        )
    ).all()
    realized_total = sum(
        (_decimal(item.realized_pnl, "position_realized_pnl") for item in session_positions),
        Decimal("0"),
    )
    unrealized_total = sum(
        (_decimal(item.unrealized_pnl, "position_unrealized_pnl") for item in session_positions),
        Decimal("0"),
    )
    net_equity_total = sum(
        (_decimal(item.net_equity_pnl, "position_net_equity_pnl") for item in session_positions),
        Decimal("0"),
    )
    owner_session.realized_pnl = str(realized_total)
    owner_session.unrealized_pnl = str(unrealized_total)
    owner_session.current_equity = str(
        _decimal(owner_session.initial_equity, "initial_equity") + net_equity_total
    )
    owner_session.updated_at = now
    db.add(owner_session)
    event_type = (
        "paper_entry" if key.startswith("paper-entry:")
        else "paper_manual_close" if key.startswith("paper-manual-close:")
        else "quote_exit" if update_source == "quote"
        else "candle_update"
    )
    event_fills = list(update.fills)
    if entry_fill is not None:
        event_fills.insert(0, entry_fill)
    processed_at = datetime.now(timezone.utc)
    event = TradingBotPaperEvent(
        user_id=user_id,
        session_id=session_id,
        position_id=row.id,
        event_key=key,
        event_type=event_type,
        payload_json=json.dumps({
            "symbol": market,
            "timeframe": tf,
            **({"entry_mode": entry_mode} if event_type == "paper_entry" and entry_mode in {"manual", "automatic"} else {}),
            **({
                "entry_distance": cost_profile_snapshot.get("entry_distance")
            } if event_type == "paper_entry" and isinstance(cost_profile_snapshot, dict)
              and isinstance(cost_profile_snapshot.get("entry_distance"), dict) else {}),
            **({"quote_timestamp": candle_timestamp.isoformat()} if update_source == "quote" else {"candle_timestamp": candle_timestamp.isoformat()}),
            "processed_at": processed_at.isoformat(),
            "fill_count": len(event_fills),
            "stop_loss": str(update.position.stop_loss),
            "move_stop_to_breakeven_after_tp1": update.position.move_stop_to_breakeven_after_tp1,
            "breakeven_activated": update.position.breakeven_activated,
            "fills": [{
                "reason": fill.reason,
                "price": str(fill.price),
                "quantity": str(fill.quantity),
                "fee": str(fill.fee),
                "slippage": str(fill.slippage),
            } for fill in event_fills],
            "closed": update.position.closed,
            "ambiguous_intrabar": update.ambiguous_intrabar,
            "blocked_exit_reasons": list(update.blocked_exit_reasons),
            "remaining_quantity": str(update.position.remaining_quantity),
            "executed_take_profits": list(update.position.executed_take_profits),
            "take_profit_filled_quantities": [
                str(value) for value in (
                    update.position.take_profit_filled_quantities
                    or tuple(Decimal("0") for _ in update.position.take_profits)
                )
            ],
            "net_realized_pnl": str(update.net_realized_pnl),
            "net_equity_pnl": str(update.net_equity_pnl),
            "unrealized_exit_fee_estimate": str(update.unrealized_exit_fee),
            "unrealized_exit_slippage_estimate": str(update.unrealized_exit_slippage),
            "renewal_fees_total": str(update.position.renewal_fees),
        }, separators=(",", ":"), sort_keys=True),
        created_at=processed_at,
    )
    db.add(event)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        duplicate = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.user_id == user_id,
                TradingBotPaperEvent.event_key == key,
            )
        ).first()
        if duplicate is not None:
            return {"processed": False, "position_id": duplicate.position_id, "event_id": duplicate.id}
        raise
    db.refresh(row)
    db.refresh(event)
    return {"processed": True, "position_id": row.id, "event_id": event.id}


def load_user_paper_position(
    db: Session, *, user_id: int, session_id: int, position_id: int,
) -> PaperPosition:
    """Restore the exact Decimal engine state after a worker/process restart."""
    row = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.id == position_id,
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.session_id == session_id,
        )
    ).first()
    if row is None:
        raise PaperPersistenceError("paper_position_not_found")
    try:
        payload = json.loads(row.state_json)
        if not isinstance(payload, dict):
            raise PaperPersistenceError("paper_position_state_invalid")
        take_profits = tuple((_decimal(item[0], "take_profit_price", positive=True), _decimal(item[1], "take_profit_ratio")) for item in payload["take_profits"])
        filled_quantities = _strict_take_profit_filled_quantities(payload, len(take_profits))
        entry_price = _decimal(payload["entry_price"], "entry_price")
        quantity = _decimal(payload["quantity"], "quantity")
        remaining_quantity = _decimal(payload["remaining_quantity"], "remaining_quantity")
        stop_loss = _decimal(payload["stop_loss"], "stop_loss")
        entry_fee_remaining = _decimal(payload["entry_fee_remaining"], "entry_fee_remaining")
        realized_gross_pnl = _decimal(payload["realized_gross_pnl"], "realized_gross_pnl")
        realized_fees = _decimal(payload["realized_fees"], "realized_fees")
        renewal_fees = _decimal(payload["renewal_fees"], "renewal_fees")
        margin_usdt = _decimal(payload.get("margin_usdt", "0"), "margin_usdt")
        leverage = _decimal(payload.get("leverage", "1"), "leverage")
        if "initial_margin_usdt" in payload:
            initial_margin_usdt = _decimal(payload["initial_margin_usdt"], "initial_margin_usdt")
        elif remaining_quantity > 0:
            initial_margin_usdt = _decimal(
                margin_usdt * quantity / remaining_quantity,
                "initial_margin_usdt",
            )
        elif leverage > 0:
            initial_margin_usdt = _decimal(
                quantity * entry_price / leverage,
                "initial_margin_usdt",
            )
        else:
            initial_margin_usdt = Decimal("0")
        return PaperPosition(
            side=str(payload["side"]),
            entry_price=entry_price,
            quantity=quantity,
            remaining_quantity=remaining_quantity,
            stop_loss=stop_loss,
            take_profits=take_profits,
            entry_fee_remaining=entry_fee_remaining,
            realized_gross_pnl=realized_gross_pnl,
            realized_fees=realized_fees,
            renewal_fees=renewal_fees,
            closed=_strict_bool(payload, "closed"),
            executed_take_profits=_strict_indices(payload),
            take_profit_filled_quantities=filled_quantities,
            margin_usdt=margin_usdt,
            initial_margin_usdt=initial_margin_usdt,
            leverage=leverage,
            risk_profile=str(payload.get("risk_profile", "conservative")),
            move_stop_to_breakeven_after_tp1=_strict_bool(payload, "move_stop_to_breakeven_after_tp1"),
            breakeven_activated=_strict_bool(payload, "breakeven_activated"),
            stop_triggered=_strict_bool(payload, "stop_triggered", default=False),
        )
    except PaperPersistenceError:
        raise
    except (KeyError, TypeError, ValueError, InvalidOperation, json.JSONDecodeError) as exc:
        raise PaperPersistenceError("paper_position_state_corrupt") from exc


def _user_paper_positions_query(
    *, user_id: int, session_id: int, status: str | None = None,
):
    query = select(TradingBotPaperPosition).where(
        TradingBotPaperPosition.user_id == user_id,
        TradingBotPaperPosition.session_id == session_id,
    )
    if status in {"open", "closed"}:
        query = query.where(TradingBotPaperPosition.status == status)
    return query


def count_user_paper_positions(
    db: Session, *, user_id: int, session_id: int, status: str | None = None,
) -> int:
    """Count all tenant-owned positions independently of the current page."""
    query = _user_paper_positions_query(
        user_id=user_id, session_id=session_id, status=status
    )
    return int(db.exec(
        select(func.count()).select_from(query.subquery())
    ).one())


def list_user_paper_positions(
    db: Session, *, user_id: int, session_id: int,
    status: str | None = None, limit: int = 100, offset: int = 0,
    sort_by: str = "updated_at", sort_direction: str = "desc",
) -> list[TradingBotPaperPosition]:
    bounded_limit = max(1, min(int(limit), 200))
    bounded_offset = max(0, min(int(offset), 1_000_000))
    sort_columns = {
        "updated_at": TradingBotPaperPosition.updated_at,
        "opened_at": TradingBotPaperPosition.opened_at,
        "closed_at": TradingBotPaperPosition.closed_at,
        "symbol": TradingBotPaperPosition.symbol,
        "side": TradingBotPaperPosition.side,
        "realized_pnl": cast(TradingBotPaperPosition.realized_pnl, Numeric(28, 12)),
        "net_equity_pnl": cast(TradingBotPaperPosition.net_equity_pnl, Numeric(28, 12)),
    }
    column = sort_columns.get(sort_by)
    if column is None or sort_direction not in {"asc", "desc"}:
        raise PaperPersistenceError("invalid_position_sort")
    primary_order = column.asc() if sort_direction == "asc" else column.desc()
    query = _user_paper_positions_query(
        user_id=user_id, session_id=session_id, status=status
    )
    return db.exec(
        query.order_by(primary_order, TradingBotPaperPosition.id.desc())
        .offset(bounded_offset).limit(bounded_limit)
    ).all()
