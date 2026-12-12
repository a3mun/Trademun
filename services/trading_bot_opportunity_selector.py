"""Rank analyzer candidates using comparable historical signal verification data.

The score is a screening index, not a win probability, expected return, or
authorization to trade. Planned RR remains distinct from realized outcomes.
"""
from __future__ import annotations

from typing import Any, Iterable

from services.trading_bot_signal_analytics import _confidence_band, normalize_signal_symbol

DEFAULT_MIN_GROUP_SAMPLES = 20
PRIOR_STRENGTH = 20.0


def _finite_positive(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0 or number != number or number == float("inf"):
        return None
    return number


def rank_opportunity_candidates(
    candidates: Iterable[dict[str, Any]],
    signal_report: dict[str, Any],
    *,
    min_group_samples: int = DEFAULT_MIN_GROUP_SAMPLES,
    min_win_rate_pct: float = 50.0,
    min_planned_rr_net: float = 1.0,
) -> dict[str, Any]:
    """Attach exact symbol/timeframe/confidence evidence and rank screenable rows."""
    if min_group_samples < 1:
        raise ValueError("min_group_samples must be positive")
    if not 0 <= min_win_rate_pct <= 100:
        raise ValueError("min_win_rate_pct must be between 0 and 100")
    if min_planned_rr_net <= 0:
        raise ValueError("min_planned_rr_net must be positive")

    groups = (
        signal_report.get("by", {}).get("symbol_timeframe_confidence_direction_regime_strategy_risk", {})
        if isinstance(signal_report, dict)
        else {}
    )
    ranked: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        symbol = normalize_signal_symbol(candidate.get("ticker"))
        timeframe = str(candidate.get("timeframe") or "").strip()
        confidence = _confidence_band(candidate.get("confidence"))
        direction = str(candidate.get("direction") or "unknown").strip().lower()
        regime = str(candidate.get("regime") or "unknown").strip().lower()
        strategy = str(candidate.get("strategy") or "unknown").strip().lower()
        risk_profile = str(candidate.get("risk_profile") or "unknown").strip().lower()
        key = (
            f"{symbol}|{timeframe}|{confidence}|{direction}|{regime}|"
            f"{strategy}|{risk_profile}"
        )
        evidence = groups.get(key) if isinstance(groups, dict) else None
        evidence = evidence if isinstance(evidence, dict) else {}

        reasons: list[str] = []
        signals = int(evidence.get("signals") or 0)
        decided = int(evidence.get("decided") or 0)
        win_rate = evidence.get("win_rate_pct")
        planned_rr = _finite_positive(candidate.get("rr_net"))
        historical_rr = _finite_positive(evidence.get("avg_planned_rr_net"))

        if direction not in {"long", "short"}:
            reasons.append("candidate_direction_unavailable")
        if not regime or regime == "unknown":
            reasons.append("candidate_regime_unavailable")
        if strategy == "unknown":
            reasons.append("candidate_strategy_unavailable")
        if risk_profile not in {"conservative", "aggressive"}:
            reasons.append("candidate_risk_profile_unavailable")
        if signals < min_group_samples or decided < min_group_samples:
            reasons.append("insufficient_historical_sample")
        if win_rate is None:
            reasons.append("historical_win_rate_unavailable")
        elif float(win_rate) < min_win_rate_pct:
            reasons.append("historical_win_rate_below_threshold")
        if planned_rr is None or planned_rr < min_planned_rr_net:
            reasons.append("candidate_net_rr_below_threshold")
        if historical_rr is None:
            reasons.append("historical_planned_rr_unavailable")
        elif historical_rr < min_planned_rr_net:
            reasons.append("historical_planned_rr_below_threshold")

        # Bayesian-style shrinkage toward a neutral 50% prior prevents tiny
        # samples from dominating. This remains descriptive, not predictive.
        shrunk_win_rate = None
        if win_rate is not None and decided >= 0:
            shrunk_win_rate = (
                float(win_rate) * decided + 50.0 * PRIOR_STRENGTH
            ) / (decided + PRIOR_STRENGTH)

        score = None
        if shrunk_win_rate is not None and planned_rr is not None:
            # Penalize candidates whose comparable historical group had weak planned RR.
            rr_component = min(min(planned_rr, historical_rr or 0.0) / 2.0, 1.0) * 100.0
            score = round(0.7 * shrunk_win_rate + 0.3 * rr_component, 2)

        row = {
            **candidate,
            "historical_evidence": {
                "group_key": key,
                "direction": direction,
                "regime": regime,
                "strategy": strategy,
                "risk_profile": risk_profile,
                "signals": signals,
                "decided": decided,
                "wins": int(evidence.get("wins") or 0),
                "losses": int(evidence.get("losses") or 0),
                "expired": int(evidence.get("expired") or 0),
                "win_rate_pct": win_rate,
                "shrunk_win_rate_pct": (
                    round(shrunk_win_rate, 2) if shrunk_win_rate is not None else None
                ),
                "avg_planned_rr_net": evidence.get("avg_planned_rr_net"),
                "sample_sufficient": signals >= min_group_samples
                and decided >= min_group_samples,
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
            row["screening_score"] if row["screening_score"] is not None else -1,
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
            "permission. Historical signal verification is not bot backtest or live PnL."
        ),
    }
