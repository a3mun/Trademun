"""Rank directional analyzer candidates using verified Trademun history.

Historical data enriches ranking and transparency; it is never a mandatory gate.
User-specific paper execution costs are applied later during risk sizing and PnL.
"""
from __future__ import annotations

from typing import Any, Iterable

from services.trading_bot_signal_analytics import _confidence_band, normalize_signal_symbol
from services.trading_bot_profit_targets import weighted_gross_rr

DEFAULT_MIN_GROUP_SAMPLES = 20
PRIOR_STRENGTH = 20.0


def _finite_positive(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0 or number != number or abs(number) == float("inf"):
        return None
    return number


def _finite_number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or abs(number) == float("inf"):
        return None
    return number


def _finite_nonnegative(value: Any) -> float | None:
    number = _finite_number(value)
    return number if number is not None and number >= 0 else None


def _historical_evidence(
    candidate: dict[str, Any],
    report: dict[str, Any],
    min_group_samples: int,
) -> tuple[str, str, dict[str, Any]]:
    """Choose the most specific sufficiently populated comparable group."""
    symbol = normalize_signal_symbol(candidate.get("ticker"))
    timeframe = str(candidate.get("timeframe") or "").strip()
    confidence = _confidence_band(candidate.get("confidence"))
    direction = str(candidate.get("direction") or "unknown").strip().lower()
    regime = str(candidate.get("regime") or "unknown").strip().lower()
    strategy = str(candidate.get("strategy") or "unknown").strip().lower()
    risk_profile = str(candidate.get("risk_profile") or "unknown").strip().lower()

    by = report.get("by", {}) if isinstance(report, dict) else {}
    strict_key = f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}|{strategy}|{risk_profile}"
    lookups = [
        ("exact", "symbol_timeframe_confidence_direction_regime_strategy_risk", strict_key),
        ("symbol_timeframe_confidence_direction_regime_strategy",
         "symbol_timeframe_confidence_direction_regime_strategy",
         f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}|{strategy}"),
        ("symbol_timeframe_confidence_strategy", "symbol_timeframe_confidence_strategy",
         f"{symbol}|{timeframe}|{confidence}|{strategy}"),
        ("symbol_timeframe_strategy", "symbol_timeframe_strategy", f"{symbol}|{timeframe}|{strategy}"),
        ("timeframe_confidence_strategy", "timeframe_confidence_strategy",
         f"{timeframe}|{confidence}|{strategy}"),
        ("timeframe_strategy", "timeframe_strategy", f"{timeframe}|{strategy}"),
        ("symbol_strategy", "symbol_strategy", f"{symbol}|{strategy}"),
        ("strategy", "strategy", strategy),
        # Cross-strategy groups are last-resort fallbacks only when no
        # evidence exists for the candidate's own strategy.
        ("symbol_timeframe_confidence_direction_regime", "symbol_timeframe_confidence_direction_regime",
         f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}"),
        ("symbol_timeframe_confidence", "symbol_timeframe_confidence",
         f"{symbol}|{timeframe}|{confidence}"),
        ("symbol_timeframe", "symbol_timeframe", f"{symbol}|{timeframe}"),
        ("timeframe_confidence", "timeframe_confidence", f"{timeframe}|{confidence}"),
        ("timeframe", "timeframe", timeframe),
    ]

    available: list[tuple[str, str, dict[str, Any]]] = []
    for level, dimension, key in lookups:
        groups = by.get(dimension, {}) if isinstance(by, dict) else {}
        item = groups.get(key) if isinstance(groups, dict) else None
        if isinstance(item, dict) and int(item.get("signals") or 0) > 0:
            available.append((level, key, item))

    strategy_levels = {
        "exact",
        "symbol_timeframe_confidence_direction_regime_strategy",
        "symbol_timeframe_confidence_strategy",
        "symbol_timeframe_strategy",
        "timeframe_confidence_strategy",
        "timeframe_strategy",
        "symbol_strategy",
        "strategy",
    }
    strategy_available = [item for item in available if item[0] in strategy_levels]
    fallback_available = [item for item in available if item[0] not in strategy_levels]

    # Never prefer a larger cross-strategy sample over available evidence for
    # this strategy. Within the same strategy, prefer a sufficiently populated
    # narrow group; otherwise retain the most specific available sample.
    for level, key, item in strategy_available:
        if (
            int(item.get("signals") or 0) >= min_group_samples
            and int(item.get("decided") or 0) >= min_group_samples
            and int(item.get("realized_net_r_sample") or 0) >= min_group_samples
        ):
            return level, key, item
    if strategy_available:
        return max(
            strategy_available,
            key=lambda row: (
                int(row[2].get("realized_net_r_sample") or 0),
                int(row[2].get("decided") or 0),
                int(row[2].get("signals") or 0),
            ),
        )

    for level, key, item in fallback_available:
        if (
            int(item.get("signals") or 0) >= min_group_samples
            and int(item.get("decided") or 0) >= min_group_samples
            and int(item.get("realized_net_r_sample") or 0) >= min_group_samples
        ):
            return level, key, item
    if fallback_available:
        return max(
            fallback_available,
            key=lambda row: (
                int(row[2].get("realized_net_r_sample") or 0),
                int(row[2].get("decided") or 0),
                int(row[2].get("signals") or 0),
            ),
        )

    overall = report.get("overall") if isinstance(report, dict) else None
    if isinstance(overall, dict) and int(overall.get("signals") or 0) > 0:
        return "overall", "overall", overall
    return "unavailable", "", {}


def rank_opportunity_candidates(
    candidates: Iterable[dict[str, Any]],
    signal_report: dict[str, Any],
    *,
    min_group_samples: int = DEFAULT_MIN_GROUP_SAMPLES,
    min_win_rate_pct: float = 50.0,
    min_planned_rr_net: float = 1.0,
) -> dict[str, Any]:
    """Rank candidates using weighted TP-ladder geometry and verified history.

    Cost-adjusted R:R depends on the user's actual fee tier. It is reported but
    never used as a mandatory gate here; the confirmed paper-session cost profile
    is applied by position sizing and simulated PnL. Legacy threshold arguments
    remain accepted for call compatibility.
    """
    if min_group_samples < 1:
        raise ValueError("min_group_samples must be positive")
    if not 0 <= min_win_rate_pct <= 100:
        raise ValueError("min_win_rate_pct must be between 0 and 100")
    if min_planned_rr_net <= 0:
        raise ValueError("min_planned_rr_net must be positive")

    ranked: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue

        direction = str(candidate.get("direction") or "unknown").strip().lower()
        regime = str(candidate.get("regime") or "unknown").strip().lower()
        strategy = str(candidate.get("strategy") or "unknown").strip().lower()
        risk_profile = str(candidate.get("risk_profile") or "unknown").strip().lower()
        planned_rr = _finite_positive(candidate.get("rr_gross"))
        if planned_rr is None:
            # Older analyzer adapters may expose only the entry/SL/TP levels.
            # Reconstruct gross geometry from those levels; never substitute
            # cost-adjusted rr_net, which depends on user-specific fee assumptions.
            entry = _finite_positive(candidate.get("price"))
            stop = _finite_positive(candidate.get("stop_loss"))
            target = _finite_positive(candidate.get("take_profit"))
            valid_geometry = (
                entry is not None and stop is not None and target is not None
                and (
                    (direction == "long" and stop < entry < target)
                    or (direction == "short" and target < entry < stop)
                )
            )
            if valid_geometry:
                planned_rr = abs(target - entry) / abs(entry - stop)

        reasons: list[str] = []
        if direction not in {"long", "short"}:
            reasons.append("candidate_direction_unavailable")
        if not regime or regime == "unknown":
            reasons.append("candidate_regime_unavailable")
        if strategy == "unknown":
            reasons.append("candidate_strategy_unavailable")
        if risk_profile not in {"conservative", "aggressive"}:
            reasons.append("candidate_risk_profile_unavailable")
        if planned_rr is None:
            reasons.append("candidate_gross_rr_unavailable")

        match_level, group_key, evidence = _historical_evidence(
            candidate, signal_report if isinstance(signal_report, dict) else {},
            min_group_samples,
        )
        signals = int(evidence.get("signals") or 0)
        decided = int(evidence.get("decided") or 0)
        wins = int(evidence.get("wins") or 0)
        win_rate = _finite_number(evidence.get("win_rate_pct"))
        signal_success_rate = _finite_number(evidence.get("signal_success_rate_pct"))
        if signal_success_rate is None and signals > 0:
            # Backward compatibility with older aggregate reports.
            signal_success_rate = wins / signals * 100.0
        realized_sample = int(evidence.get("realized_net_r_sample") or 0)
        net_expectancy_r = _finite_number(evidence.get("net_expectancy_r"))
        profit_factor = _finite_nonnegative(evidence.get("profit_factor"))
        max_drawdown_r = _finite_nonnegative(evidence.get("max_drawdown_r"))

        # Rank the chance of a win across all closed signals, including neutral/expired
        # outcomes in the denominator. Resolved-only win rate remains a separate metric.
        # Bayesian shrinkage is a ranking feature only, never a pass/fail gate.
        shrunk_signal_success_rate = (
            (
                max(0.0, min(100.0, signal_success_rate)) * signals
                + 50.0 * PRIOR_STRENGTH
            ) / (signals + PRIOR_STRENGTH)
            if signal_success_rate is not None else 50.0
        )
        # The final target overstates reward when the position exits in 50/30/20
        # tranches. Rank with the actual volume-weighted TP ladder where available.
        weighted_rr = weighted_gross_rr(candidate)
        rr_reference = float(weighted_rr) if weighted_rr is not None else planned_rr
        rr_component = min((rr_reference or 0.0) / 2.0, 1.0) * 100.0
        expectancy_component = (
            max(0.0, min(100.0, 50.0 + net_expectancy_r * 50.0))
            if net_expectancy_r is not None else 50.0
        )
        profit_factor_component = (
            min(profit_factor / 2.0, 1.0) * 100.0
            if profit_factor is not None else 50.0
        )
        drawdown_component = (
            100.0 / (1.0 + max_drawdown_r)
            if max_drawdown_r is not None else 50.0
        )
        score = round(
            0.40 * shrunk_signal_success_rate
            + 0.25 * rr_component
            + 0.20 * expectancy_component
            + 0.10 * profit_factor_component
            + 0.05 * drawdown_component,
            2,
        )

        sample_sufficient = (
            signals >= min_group_samples
            and decided >= min_group_samples
            and realized_sample >= min_group_samples
        )
        row = {
            **candidate,
            "final_target_rr_gross": planned_rr,
            "tp_ladder_weighted_rr_gross": (
                float(weighted_rr) if weighted_rr is not None else None
            ),
            "screening_rr_basis": (
                "weighted_tp_ladder" if weighted_rr is not None else "final_target"
            ),
            "historical_evidence": {
                "group_key": group_key,
                "match_level": match_level,
                "direction": direction,
                "regime": regime,
                "strategy": strategy,
                "risk_profile": risk_profile,
                "signals": signals,
                "decided": decided,
                "wins": wins,
                "losses": int(evidence.get("losses") or 0),
                "expired": int(evidence.get("expired") or 0),
                "win_rate_pct": win_rate,
                "signal_success_rate_pct": signal_success_rate,
                "shrunk_signal_success_rate_pct": round(shrunk_signal_success_rate, 2),
                "avg_planned_rr_net": evidence.get("avg_planned_rr_net"),
                "realized_net_r_sample": realized_sample,
                "net_expectancy_r": net_expectancy_r,
                "profit_factor": profit_factor,
                "max_drawdown_r": max_drawdown_r,
                "sample_sufficient": sample_sufficient,
                "used_for_blocking": False,
            },
            "screening_score": score,
            "screening_reasons": reasons,
            "screening_passed": not reasons,
            "execution_authorized": False,
        }
        if reasons:
            blocked.append(row)
        else:
            ranked.append(row)

    ranked.sort(
        key=lambda row: (
            row["screening_score"],
            row["historical_evidence"]["decided"],
        ),
        reverse=True,
    )
    return {
        "ranked_candidates": ranked,
        "blocked_candidates": blocked,
        "candidate_count": len(ranked) + len(blocked),
        "screenable_count": len(ranked),
        "blocked_count": len(blocked),
        "execution_authorized": False,
        "score_disclaimer": (
            "Screening index only; not a probability, expected profit, or live-trading "
            "permission. Historical signal verification is a ranking benchmark, not a "
            "mandatory local-data gate or bot backtest."
        ),
    }
