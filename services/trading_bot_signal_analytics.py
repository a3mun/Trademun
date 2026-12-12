"""Read-only analytics for the most recent verified Trademun signals.

This module deliberately does not make trading decisions or authorize live orders.
Signal outcomes (win/loss/expired) are kept distinct from simulated and live bot PnL.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlmodel import Session, select
from sqlalchemy import or_

from api.models import SignalLog

DEFAULT_SAMPLE_SIZE = 500
MAX_SAMPLE_SIZE = 500
DEFAULT_MIN_GROUP_SAMPLES = 20
_SUPPORTED_USDT_BASES = {"BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "LTC", "TRX", "XAUT", "PAXG"}


def normalize_signal_symbol(value: Any) -> str:
    """Normalize Trademun USD analyzer tickers and exchange USDT tickers to one key."""
    symbol = str(value or "").strip().upper()
    if symbol.endswith("-USD") and symbol[:-4] in _SUPPORTED_USDT_BASES:
        return symbol[:-4] + "USDT"
    return symbol


def _confidence_band(value: Any) -> str:
    try:
        confidence = int(value or 0)
    except (TypeError, ValueError):
        confidence = 0
    confidence = max(0, min(100, confidence))
    if confidence >= 80:
        return "80-100"
    if confidence >= 70:
        return "70-79"
    if confidence >= 60:
        return "60-69"
    if confidence >= 50:
        return "50-59"
    return "0-49"


def _outcome(row: Any) -> str:
    result = str(getattr(row, "result", "") or "").lower()
    if result in {"win", "loss"}:
        return result
    if bool(getattr(row, "expired", False)):
        bias = str(getattr(row, "expired_bias", None) or "unknown").lower()
        return f"expired_{bias}"
    return "unclassified"


def _new_bucket() -> dict[str, Any]:
    return {
        "signals": 0,
        "wins": 0,
        "losses": 0,
        "expired": 0,
        "unclassified": 0,
        "rr_net_values": [],
    }


def _add(bucket: dict[str, Any], row: Any) -> None:
    bucket["signals"] += 1
    outcome = _outcome(row)
    if outcome == "win":
        bucket["wins"] += 1
    elif outcome == "loss":
        bucket["losses"] += 1
    elif outcome.startswith("expired_"):
        bucket["expired"] += 1
    else:
        bucket["unclassified"] += 1

    # rr_net is a planned net reward/risk estimate, not realized trade PnL.
    value = getattr(row, "rr_net", None)
    if value is not None:
        try:
            number = float(value)
            if number == number and abs(number) != float("inf"):
                bucket["rr_net_values"].append(number)
        except (TypeError, ValueError):
            pass


def _finish(bucket: dict[str, Any], min_samples: int) -> dict[str, Any]:
    wins = bucket["wins"]
    losses = bucket["losses"]
    decided = wins + losses
    rr_values = bucket["rr_net_values"]
    return {
        "signals": bucket["signals"],
        "decided": decided,
        "wins": wins,
        "losses": losses,
        "expired": bucket["expired"],
        "unclassified": bucket["unclassified"],
        "win_rate_pct": round(wins / decided * 100, 2) if decided else None,
        "avg_planned_rr_net": round(sum(rr_values) / len(rr_values), 4) if rr_values else None,
        "sample_sufficient": bucket["signals"] >= min_samples and decided >= min_samples,
        # Historical signal statistics alone must never unlock live execution.
        "live_trading_eligible": False,
    }


def build_signal_report(
    rows: Iterable[Any],
    *,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    min_group_samples: int = DEFAULT_MIN_GROUP_SAMPLES,
) -> dict[str, Any]:
    """Build a deterministic report from already ordered, recent verified rows."""
    if not 1 <= sample_size <= MAX_SAMPLE_SIZE:
        raise ValueError(f"sample_size must be between 1 and {MAX_SAMPLE_SIZE}")
    if min_group_samples < 1:
        raise ValueError("min_group_samples must be positive")

    selected = list(rows)[:sample_size]
    dimensions: dict[str, dict[str, dict[str, Any]]] = {
        key: defaultdict(_new_bucket)
        for key in ("symbol", "timeframe", "confidence", "direction", "strategy",
                    "regime", "risk_profile", "symbol_timeframe", "symbol_confidence",
                    "timeframe_confidence", "symbol_timeframe_confidence",
                    "symbol_timeframe_confidence_direction_regime",
                    "symbol_timeframe_confidence_direction_regime_strategy_risk")
    }
    overall = _new_bucket()

    for row in selected:
        _add(overall, row)
        symbol = normalize_signal_symbol(getattr(row, "ticker", None) or "unknown")
        timeframe = str(getattr(row, "tf", None) or "unknown")
        confidence = _confidence_band(getattr(row, "confidence", 0))
        direction = str(getattr(row, "direction", None) or "unknown").lower()
        strategy = str(getattr(row, "strategy", None) or "unknown").lower()
        regime = str(getattr(row, "regime", None) or "unknown").strip().lower()
        risk_profile = str(getattr(row, "risk_profile", None) or "unknown").strip().lower()

        keys = {
            "symbol": symbol,
            "timeframe": timeframe,
            "confidence": confidence,
            "direction": direction,
            "strategy": strategy,
            "regime": regime,
            "risk_profile": risk_profile,
            "symbol_timeframe": f"{symbol}|{timeframe}",
            "symbol_confidence": f"{symbol}|{confidence}",
            "timeframe_confidence": f"{timeframe}|{confidence}",
            "symbol_timeframe_confidence": f"{symbol}|{timeframe}|{confidence}",
            "symbol_timeframe_confidence_direction_regime": (
                f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}"
            ),
            "symbol_timeframe_confidence_direction_regime_strategy_risk": (
                f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}|{strategy}|{risk_profile}"
            ),
        }
        for dimension, key in keys.items():
            _add(dimensions[dimension][key], row)

    return {
        "meta": {
            "sample_size": len(selected),
            "requested_sample_size": sample_size,
            "min_group_samples": min_group_samples,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "signals_log",
            "scope": "latest_closed_signals",
            "note": (
                "Signal verification statistics only; not backtest results or live bot PnL. "
                "Expired outcomes are excluded from win-rate denominator."
            ),
        },
        "overall": _finish(overall, min_group_samples),
        "by": {
            dimension: {
                key: _finish(bucket, min_group_samples)
                for key, bucket in sorted(groups.items())
            }
            for dimension, groups in dimensions.items()
        },
    }


def load_recent_verified_signal_report(
    session: Session,
    *,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    min_group_samples: int = DEFAULT_MIN_GROUP_SAMPLES,
) -> dict[str, Any]:
    """Load up to 500 most recent closed signals; performs SELECT only."""
    if not 1 <= sample_size <= MAX_SAMPLE_SIZE:
        raise ValueError(f"sample_size must be between 1 and {MAX_SAMPLE_SIZE}")

    statement = (
        select(SignalLog)
        .where(
            SignalLog.source == "nobitex",
            SignalLog.market_type == "futures",
            or_(
                SignalLog.result.in_(("win", "loss")),
                SignalLog.expired.is_(True),
            ),
        )
        .order_by(SignalLog.timestamp.desc(), SignalLog.id.desc())
        .limit(sample_size)
    )
    rows = session.exec(statement).all()
    return build_signal_report(
        rows,
        sample_size=sample_size,
        min_group_samples=min_group_samples,
    )
