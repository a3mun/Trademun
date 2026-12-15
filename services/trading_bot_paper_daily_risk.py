"""Persist daily paper-equity baselines for fail-closed loss limits.

Baselines live inside the user's paper-session config to avoid a new table or
schema migration. All writes lock the owning session and preserve other config.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
from typing import Any

from sqlmodel import Session, select

from api.models import TradingBotPaperSession

_TEHRAN = ZoneInfo("Asia/Tehran")
_MAX_BASELINE_DAYS = 30


class PaperDailyRiskError(ValueError):
    """Missing or invalid daily paper-equity baseline."""


def _positive_amount(value: Any, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperDailyRiskError(f"invalid_{field}") from exc
    if not amount.is_finite() or amount <= 0:
        raise PaperDailyRiskError(f"invalid_{field}")
    return amount


def _nonnegative_amount(value: Any, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperDailyRiskError(f"invalid_{field}") from exc
    if not amount.is_finite() or amount < 0:
        raise PaperDailyRiskError(f"invalid_{field}")
    return amount


def ensure_daily_paper_baseline(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    captured_at: datetime | None = None,
) -> dict[str, str | bool]:
    """Create exactly one baseline per Tehran day and return today's loss state."""
    now = captured_at or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise PaperDailyRiskError("timezone_aware_clock_required")
    now = now.astimezone(timezone.utc)
    tehran_date = now.astimezone(_TEHRAN).date().isoformat()

    row = db.exec(
        select(TradingBotPaperSession)
        .where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        )
        .with_for_update()
    ).first()
    if row is None:
        raise PaperDailyRiskError("active_paper_session_not_found")

    try:
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        baselines = config.get("daily_equity_baselines", [])
        if not isinstance(baselines, list):
            raise ValueError("invalid_baselines")
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise PaperDailyRiskError("paper_session_config_invalid") from exc

    today = next(
        (
            item for item in baselines
            if isinstance(item, dict) and item.get("tehran_date") == tehran_date
        ),
        None,
    )
    if today is None:
        equity = _positive_amount(row.current_equity, "current_equity")
        today = {
            "tehran_date": tehran_date,
            "equity_usdt": format(equity, "f"),
            "captured_at": now.isoformat(),
        }
        baselines = [item for item in baselines if isinstance(item, dict)]
        baselines.append(today)
        config["daily_equity_baselines"] = baselines[-_MAX_BASELINE_DAYS:]
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = now
        db.add(row)
        db.commit()
        db.refresh(row)

    baseline = _positive_amount(today.get("equity_usdt"), "daily_start_equity")
    current = _nonnegative_amount(row.current_equity, "current_equity")
    change = current - baseline
    loss_pct = max(Decimal("0"), -change / baseline * Decimal("100"))
    return {
        "available": True,
        "tehran_date": tehran_date,
        "daily_start_equity_usdt": format(baseline, "f"),
        "current_equity_usdt": format(current, "f"),
        "daily_change_usdt": format(change, "f"),
        "daily_change_pct": format(change / baseline * Decimal("100"), "f"),
        "daily_loss_pct": format(loss_pct.normalize(), "f"),
        "baseline_captured_at": str(today.get("captured_at") or ""),
    }


def read_daily_paper_baseline(
    db: Session,
    *,
    user_id: int,
    session_id: int,
    captured_at: datetime | None = None,
) -> dict[str, str | bool | None]:
    """Read today's stored baseline without creating or changing any state."""
    now = captured_at or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise PaperDailyRiskError("timezone_aware_clock_required")
    now = now.astimezone(timezone.utc)
    tehran_date = now.astimezone(_TEHRAN).date().isoformat()
    row = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user_id,
        )
    ).first()
    if row is None:
        raise PaperDailyRiskError("paper_session_not_found")
    try:
        config = json.loads(row.config_json or "{}")
        baselines = config.get("daily_equity_baselines", []) if isinstance(config, dict) else None
        if not isinstance(baselines, list):
            raise ValueError("invalid_baselines")
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise PaperDailyRiskError("paper_session_config_invalid") from exc
    today = next(
        (
            item for item in baselines
            if isinstance(item, dict) and item.get("tehran_date") == tehran_date
        ),
        None,
    )
    kill_switch_active = config.get("paper_kill_switch_active") is True
    if today is None:
        return {
            "available": False,
            "tehran_date": tehran_date,
            "daily_start_equity_usdt": None,
            "current_equity_usdt": row.current_equity,
            "daily_change_usdt": None,
            "daily_change_pct": None,
            "daily_loss_pct": None,
            "baseline_captured_at": None,
            "paper_kill_switch_active": kill_switch_active,
            "paper_auto_entry_enabled": config.get("paper_auto_entry_enabled") is True,
        }
    baseline = _positive_amount(today.get("equity_usdt"), "daily_start_equity")
    current = _nonnegative_amount(row.current_equity, "current_equity")
    change = current - baseline
    loss_pct = max(Decimal("0"), -change / baseline * Decimal("100"))
    return {
        "available": True,
        "tehran_date": tehran_date,
        "daily_start_equity_usdt": format(baseline, "f"),
        "current_equity_usdt": format(current, "f"),
        "daily_change_usdt": format(change, "f"),
        "daily_change_pct": format(change / baseline * Decimal("100"), "f"),
        "daily_loss_pct": format(loss_pct.normalize(), "f"),
        "baseline_captured_at": str(today.get("captured_at") or ""),
        "paper_kill_switch_active": kill_switch_active,
        "paper_auto_entry_enabled": config.get("paper_auto_entry_enabled") is True,
    }
