"""Append-only paper cost evidence and verified-charge records.

Snapshots are observations, not debits. This module deliberately does not
change fills, position state, session equity, or realized/unrealized PnL.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from api.models import (
    TradingBotPaperCostEvent,
    TradingBotPaperPosition,
    TradingBotPaperSession,
)


class PaperCostLedgerError(ValueError):
    """Invalid, conflicting, or inaccessible paper cost ledger event."""


_COST_TYPES = {"renewal_fee", "pool_share", "exchange_fee", "slippage", "other"}


def _aware(value: datetime, field: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise PaperCostLedgerError(f"{field}_must_be_timezone_aware")
    return value.astimezone(timezone.utc)


def _amount(value: Any) -> str:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperCostLedgerError("invalid_cost_amount") from exc
    if not amount.is_finite() or amount <= 0:
        raise PaperCostLedgerError("invalid_cost_amount")
    return format(amount, "f")


def _canonical_json(value: dict[str, Any]) -> str:
    if not isinstance(value, dict):
        raise PaperCostLedgerError("cost_evidence_must_be_object")
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise PaperCostLedgerError("invalid_cost_evidence") from exc


def append_paper_cost_event(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    idempotency_key: str,
    event_kind: str,
    cost_type: str,
    source: str,
    evidence: dict[str, Any],
    observed_at: datetime,
    position_id: int | None = None,
    amount: Any | None = None,
    currency: str | None = None,
    occurred_at: datetime | None = None,
    verification_reference: str | None = None,
) -> tuple[TradingBotPaperCostEvent, bool]:
    """Append one immutable observation or explicitly verified charge.

    Replaying the same key and payload is a no-op. Reusing a key with a
    different payload is rejected. A snapshot can never carry a debit amount.
    """
    key = str(idempotency_key or "").strip()
    kind = str(event_kind or "").strip().lower()
    cost = str(cost_type or "").strip().lower()
    origin = str(source or "").strip()
    currency_code = str(currency or "").strip().upper() or None
    verification = str(verification_reference or "").strip() or None

    if not key or len(key) > 180:
        raise PaperCostLedgerError("invalid_cost_idempotency_key")
    if kind not in {"evidence_snapshot", "verified_charge"}:
        raise PaperCostLedgerError("invalid_cost_event_kind")
    if cost not in _COST_TYPES:
        raise PaperCostLedgerError("invalid_cost_type")
    if not origin or len(origin) > 64:
        raise PaperCostLedgerError("invalid_cost_source")
    if currency_code is not None and len(currency_code) > 16:
        raise PaperCostLedgerError("invalid_cost_currency")

    observed = _aware(observed_at, "observed_at")
    occurred = _aware(occurred_at, "occurred_at") if occurred_at is not None else None
    normalized_amount = None
    if kind == "evidence_snapshot":
        if amount is not None or currency_code is not None or verification is not None:
            raise PaperCostLedgerError("snapshot_cannot_be_a_charge")
    else:
        if amount is None or currency_code is None or verification is None:
            raise PaperCostLedgerError("verified_charge_requires_amount_currency_and_reference")
        if len(verification) > 180:
            raise PaperCostLedgerError("invalid_verification_reference")
        normalized_amount = _amount(amount)

    evidence_json = _canonical_json(evidence)
    payload = {
        "user_id": int(user_id),
        "session_id": int(session_id),
        "position_id": int(position_id) if position_id is not None else None,
        "event_kind": kind,
        "cost_type": cost,
        "amount": normalized_amount,
        "currency": currency_code,
        "source": origin,
        "verification_reference": verification,
        "occurred_at": occurred.isoformat() if occurred else None,
        "observed_at": observed.isoformat(),
        "evidence_json": evidence_json,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    owner_session = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user_id,
        ).with_for_update()
    ).first()
    if owner_session is None:
        raise PaperCostLedgerError("paper_session_not_found")

    if position_id is not None:
        position = db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.id == position_id,
                TradingBotPaperPosition.user_id == user_id,
                TradingBotPaperPosition.session_id == session_id,
            )
        ).first()
        if position is None:
            raise PaperCostLedgerError("paper_position_not_found")

    existing = db.exec(
        select(TradingBotPaperCostEvent).where(
            TradingBotPaperCostEvent.user_id == user_id,
            TradingBotPaperCostEvent.idempotency_key == key,
        )
    ).first()
    if existing is not None:
        if existing.payload_sha256 != digest:
            raise PaperCostLedgerError("cost_idempotency_payload_mismatch")
        return existing, False

    row = TradingBotPaperCostEvent(
        user_id=user_id,
        session_id=session_id,
        position_id=position_id,
        idempotency_key=key,
        event_kind=kind,
        cost_type=cost,
        amount=normalized_amount,
        currency=currency_code,
        source=origin,
        verification_reference=verification,
        occurred_at=occurred,
        observed_at=observed,
        evidence_json=evidence_json,
        payload_sha256=digest,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.exec(
            select(TradingBotPaperCostEvent).where(
                TradingBotPaperCostEvent.user_id == user_id,
                TradingBotPaperCostEvent.idempotency_key == key,
            )
        ).first()
        if existing is not None and existing.payload_sha256 == digest:
            return existing, False
        if existing is not None:
            raise PaperCostLedgerError("cost_idempotency_payload_mismatch")
        raise
    db.refresh(row)
    return row, True


def list_user_paper_cost_events(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    position_id: int | None = None,
    limit: int = 100,
    before_id: int | None = None,
) -> list[TradingBotPaperCostEvent]:
    """Return a stable, tenant-scoped page ordered by insertion id descending."""
    bounded_limit = max(1, min(int(limit), 200))
    query = select(TradingBotPaperCostEvent).where(
        TradingBotPaperCostEvent.user_id == user_id,
        TradingBotPaperCostEvent.session_id == session_id,
    )
    if position_id is not None:
        query = query.where(TradingBotPaperCostEvent.position_id == position_id)
    if before_id is not None:
        query = query.where(TradingBotPaperCostEvent.id < int(before_id))
    return db.exec(
        query.order_by(TradingBotPaperCostEvent.id.desc()).limit(bounded_limit)
    ).all()
