"""Read-only analytics for the most recent verified Trademun signals.

This module deliberately does not make trading decisions or authorize live orders.
Signal outcomes (win/loss/expired) are kept distinct from simulated and live bot PnL.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable

from services.signal_entry_basis import has_verified_signal_entry_basis as _has_verified_entry_basis

from sqlmodel import Session, select
from sqlalchemy import or_

from api.models import SignalLog

DEFAULT_SAMPLE_SIZE = 500
MAX_SAMPLE_SIZE = 500
DEFAULT_MIN_GROUP_SAMPLES = 20
_SUPPORTED_USDT_BASES = {"BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "LTC", "TRX", "XAUT", "PAXG"}


def normalize_signal_symbol(value: Any) -> str:
    """Normalize known Trademun USD and exchange USDT ticker aliases."""
    symbol = str(value or "").strip().upper()
    compact = symbol.replace("_", "").replace("-", "")
    for suffix in ("USDT", "USD"):
        if compact.endswith(suffix):
            base = compact[:-len(suffix)]
            if base in _SUPPORTED_USDT_BASES:
                return base + "USDT"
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


def _realized_net_result(row: Any) -> tuple[float, float, str, int] | None:
    """Estimate net R from signal levels and the recorded modeled round-trip cost.

    This is not a fill-based realized result. The stored legacy fee_pct can
    include modeled spread/slippage when order-book cost data was available.
    """
    if _outcome(row) not in {"win", "loss"} or not _has_verified_entry_basis(row):
        return None
    try:
        entry = float(getattr(row, "price", 0) or 0)
        stop = float(getattr(row, "sl", 0) or 0)
        exit_price = float(getattr(row, "exit_price", 0) or 0)
        fee_pct = float(getattr(row, "fee_pct", None))
    except (TypeError, ValueError):
        return None
    if not all(value == value and abs(value) != float("inf") for value in (entry, stop, exit_price, fee_pct)):
        return None
    if entry <= 0 or stop <= 0 or exit_price <= 0 or fee_pct < 0:
        return None
    direction = str(getattr(row, "direction", "") or "").strip().lower()
    sign = 1.0 if direction in {"long", "buy", "bullish"} else -1.0 if direction in {"short", "sell", "bearish"} else 0.0
    if sign == 0:
        return None
    if (sign > 0 and stop >= entry) or (sign < 0 and stop <= entry):
        return None
    gross_risk = abs(entry - stop)
    fee_amount = entry * fee_pct / 100.0
    net_risk = gross_risk + fee_amount
    if net_risk <= 0:
        return None
    net_pnl = (exit_price - entry) * sign - fee_amount
    net_r = net_pnl / net_risk
    net_return_pct = net_pnl / entry * 100.0
    if not all(value == value and abs(value) != float("inf") for value in (net_r, net_return_pct)):
        return None
    timestamp = getattr(row, "result_time", None) or getattr(row, "timestamp", None)
    timestamp_key = timestamp.isoformat() if hasattr(timestamp, "isoformat") else str(timestamp or "")
    return net_r, net_return_pct, timestamp_key, int(getattr(row, "id", 0) or 0)


def _new_bucket() -> dict[str, Any]:
    return {
        "signals": 0,
        "wins": 0,
        "losses": 0,
        "expired": 0,
        "unclassified": 0,
        "rr_net_values": [],
        "realized_net_r_values": [],
        "realized_net_return_pct_values": [],
        "realized_curve": [],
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

    realized = _realized_net_result(row)
    if realized is not None:
        net_r, net_return_pct, timestamp_key, row_id = realized
        bucket["realized_net_r_values"].append(net_r)
        bucket["realized_net_return_pct_values"].append(net_return_pct)
        bucket["realized_curve"].append((timestamp_key, row_id, net_r))


def _finish(bucket: dict[str, Any], min_samples: int) -> dict[str, Any]:
    wins = bucket["wins"]
    losses = bucket["losses"]
    decided = wins + losses
    signals = bucket["signals"]
    rr_values = bucket["rr_net_values"]
    realized_values = bucket["realized_net_r_values"]
    return_values = bucket["realized_net_return_pct_values"]
    curve = sorted(bucket["realized_curve"], key=lambda item: (item[0], item[1]))
    equity_r = 0.0
    peak_r = 0.0
    max_drawdown_r = 0.0
    for _, _, value in curve:
        equity_r += value
        peak_r = max(peak_r, equity_r)
        max_drawdown_r = max(max_drawdown_r, peak_r - equity_r)
    positive_r = sum(value for value in realized_values if value > 0)
    negative_r = abs(sum(value for value in realized_values if value < 0))
    # Profit factor is undefined when there are no losing observations.
    # Do not replace an undefined value with an arbitrary ceiling such as 10.
    profit_factor = positive_r / negative_r if negative_r > 0 else None
    realized_sample = len(realized_values)
    return {
        "signals": signals,
        "decided": decided,
        "wins": wins,
        "losses": losses,
        "expired": bucket["expired"],
        "unclassified": bucket["unclassified"],
        "win_rate_pct": round(wins / decided * 100, 2) if decided else None,
        "win_rate_scope": "target_or_stop_outcome_not_net_profit",
        # Includes neutral/expired signals in the denominator, matching the all-signals success rate used in Trademun performance review.
        "signal_success_rate_pct": round(wins / signals * 100, 2) if signals else None,
        "resolution_rate_pct": round(decided / signals * 100, 2) if signals else None,
        "avg_planned_rr_net": round(sum(rr_values) / len(rr_values), 4) if rr_values else None,
        "realized_net_r_sample": realized_sample,
        "net_expectancy_r": round(sum(realized_values) / realized_sample, 4) if realized_sample else None,
        "avg_realized_net_return_pct": round(sum(return_values) / len(return_values), 4) if return_values else None,
        "profit_factor": round(profit_factor, 4) if profit_factor is not None else None,
        "max_drawdown_r": round(max_drawdown_r, 4) if realized_sample else None,
        "sample_sufficient": (
            bucket["signals"] >= min_samples
            and decided >= min_samples
            and realized_sample >= min_samples
        ),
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
    unverified_entry_basis_count = sum(
        1 for row in selected
        if _outcome(row) in {"win", "loss"} and not _has_verified_entry_basis(row)
    )
    dimensions: dict[str, dict[str, dict[str, Any]]] = {
        key: defaultdict(_new_bucket)
        for key in ("symbol", "timeframe", "confidence", "direction", "strategy",
                    "regime", "risk_profile", "symbol_timeframe", "symbol_confidence",
                    "timeframe_confidence", "symbol_timeframe_confidence",
                    "symbol_timeframe_confidence_strategy", "symbol_timeframe_strategy",
                    "timeframe_confidence_strategy", "timeframe_strategy", "symbol_strategy",
                    "symbol_timeframe_confidence_direction_regime",
                    "symbol_timeframe_confidence_direction_regime_strategy",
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
            "symbol_timeframe_confidence_strategy": f"{symbol}|{timeframe}|{confidence}|{strategy}",
            "symbol_timeframe_strategy": f"{symbol}|{timeframe}|{strategy}",
            "timeframe_confidence_strategy": f"{timeframe}|{confidence}|{strategy}",
            "timeframe_strategy": f"{timeframe}|{strategy}",
            "symbol_strategy": f"{symbol}|{strategy}",
            "symbol_timeframe_confidence_direction_regime": (
                f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}"
            ),
            "symbol_timeframe_confidence_direction_regime_strategy": (
                f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}|{strategy}"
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
            "return_metric_scope": "modeled_round_trip_cost_adjusted_signal_estimate_not_exchange_fills",
            "legacy_entry_basis_unverified": unverified_entry_basis_count,
            "note": (
                "Signal verification statistics only; not backtest results or live bot PnL. "
                "Expired outcomes are excluded from resolved-only win-rate and realized net-R metrics, "
                "but remain in signal_success_rate_pct denominator as neutral/non-winning outcomes. "
                "Fee/cost-adjusted signal return is an estimate based on recorded entry, stop, exit "
                "and modeled round-trip cost. When order-book data exists, that cost may include "
                "exchange fee, spread and assumed slippage; otherwise it uses the configured "
                "round-trip exchange-fee assumption. It is not an exchange fill or realized bot PnL. "
                "Rows missing any required value are excluded from expectancy, profit factor "
                "and drawdown. Margin renewal, pool share and funding are not included. "
                "Legacy TSETMC rows without a stored analysis-entry reference are excluded from net-R metrics. "
                "Profit factor is unavailable when no losing sample exists."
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
