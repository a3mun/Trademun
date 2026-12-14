"""Persist conservative wallet-value snapshots; never label raw balance changes as profit."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from sqlmodel import Session, delete, select

from api.models import TradingBotEquitySnapshot

_TEHRAN = ZoneInfo("Asia/Tehran")
_SNAPSHOT_INTERVAL_SECONDS = 300
_SNAPSHOT_RETENTION_DAYS = 30


def _amount(value: object) -> Decimal | None:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return result if result.is_finite() and result >= 0 else None


def record_wallet_equity_snapshot(
    session: Session,
    *,
    user_id: int,
    totals: dict[str, str | None],
    captured_at: datetime | None = None,
) -> dict[str, str | bool | None]:
    """Record complete valuations at most every five minutes and summarize today's change.

    The result is explicitly an account-value change, not trading PnL: wallet
    deposits/withdrawals and transfers are not yet reconciled against a ledger.
    """
    now = captured_at or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now = now.astimezone(timezone.utc)
    tehran_date = now.astimezone(_TEHRAN).date().isoformat()

    spot = _amount(totals.get("spot"))
    margin = _amount(totals.get("margin"))
    total = _amount(totals.get("total"))
    if (
        totals.get("valuation_complete") != "true"
        or spot is None
        or margin is None
        or total is None
    ):
        return {
            "available": False,
            "reason": "valuation_incomplete",
            "daily_change_toman": None,
            "daily_change_percent": None,
            "baseline_at": None,
            "latest_at": now.isoformat(),
            "is_profit": False,
        }

    latest = session.exec(
        select(TradingBotEquitySnapshot)
        .where(
            TradingBotEquitySnapshot.user_id == user_id,
            TradingBotEquitySnapshot.tehran_date == tehran_date,
            TradingBotEquitySnapshot.valuation_complete.is_(True),
        )
        .order_by(TradingBotEquitySnapshot.captured_at.desc())
        .limit(1)
    ).first()

    should_insert = latest is None
    if latest is not None:
        last_at = latest.captured_at
        if last_at.tzinfo is None:
            last_at = last_at.replace(tzinfo=timezone.utc)
        should_insert = (now - last_at.astimezone(timezone.utc)).total_seconds() >= _SNAPSHOT_INTERVAL_SECONDS

    if should_insert:
        session.add(TradingBotEquitySnapshot(
            user_id=user_id,
            captured_at=now,
            tehran_date=tehran_date,
            spot_toman=format(spot, "f"),
            margin_toman=format(margin, "f"),
            total_toman=format(total, "f"),
            valuation_complete=True,
        ))
        session.commit()
        # Bound per-user history so repeated dashboard refreshes cannot grow the
        # snapshot table indefinitely.
        session.exec(
            delete(TradingBotEquitySnapshot).where(
                TradingBotEquitySnapshot.user_id == user_id,
                TradingBotEquitySnapshot.captured_at < now - timedelta(days=_SNAPSHOT_RETENTION_DAYS),
            )
        )
        session.commit()

    first = session.exec(
        select(TradingBotEquitySnapshot)
        .where(
            TradingBotEquitySnapshot.user_id == user_id,
            TradingBotEquitySnapshot.tehran_date == tehran_date,
            TradingBotEquitySnapshot.valuation_complete.is_(True),
        )
        .order_by(TradingBotEquitySnapshot.captured_at.asc())
        .limit(1)
    ).first()
    latest = session.exec(
        select(TradingBotEquitySnapshot)
        .where(
            TradingBotEquitySnapshot.user_id == user_id,
            TradingBotEquitySnapshot.tehran_date == tehran_date,
            TradingBotEquitySnapshot.valuation_complete.is_(True),
        )
        .order_by(TradingBotEquitySnapshot.captured_at.desc())
        .limit(1)
    ).first()

    if first is None or latest is None or first.id == latest.id:
        return {
            "available": False,
            "reason": "daily_baseline_pending",
            "daily_change_toman": None,
            "daily_change_percent": None,
            "baseline_at": first.captured_at.isoformat() if first else None,
            "latest_at": latest.captured_at.isoformat() if latest else now.isoformat(),
            "is_profit": False,
        }

    baseline = _amount(first.total_toman)
    current = _amount(latest.total_toman)
    if baseline is None or current is None or baseline == 0:
        return {
            "available": False,
            "reason": "daily_baseline_invalid",
            "daily_change_toman": None,
            "daily_change_percent": None,
            "baseline_at": first.captured_at.isoformat(),
            "latest_at": latest.captured_at.isoformat(),
            "is_profit": False,
        }

    change = current - baseline
    percent = (change / baseline) * Decimal("100")
    return {
        "available": True,
        "reason": None,
        "daily_change_toman": format(change, "f"),
        "daily_change_percent": format(percent.normalize(), "f"),
        "baseline_at": first.captured_at.isoformat(),
        "latest_at": latest.captured_at.isoformat(),
        "is_profit": False,
    }
