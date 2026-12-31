"""Trading-bot signal adapter over Trademun's existing analysis engines.

This is an analysis-only integration layer. It never creates, modifies, or cancels
exchange orders. Live execution must be implemented behind a separate risk gate.
"""
from __future__ import annotations

import math
from typing import Any, Iterable

from core.contracts import Signal as SignalEnum
from core.strategies import get_min_confidence
from services.trading_bot_timeframes import ALLOWED_TIMEFRAMES

SUPPORTED_RISK_PROFILES = {"conservative", "aggressive"}
SUPPORTED_DIRECTIONS = {"long", "short"}


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _is_finite_positive_number(value: Any) -> bool:
    return _is_finite_number(value) and value > 0


def _engine_diagnostic(result: dict[str, Any]) -> dict[str, Any]:
    """Expose compact, JSON-safe evidence from the existing Trademun analyzer."""
    diagnostic: dict[str, Any] = {}
    for key in (
        "ticker", "timeframe", "source", "source_requested", "source_used",
        "signal_entry_price",
        "market_type", "direction", "signal", "consensus", "regime",
        "risk_profile", "strategy", "strategy_used", "is_fallback",
        "multi_tf_ok", "multi_tf_info", "is_worthwhile", "timeframe_viable", "adx_ok",
        "override_reason",
    ):
        value = result.get(key)
        if isinstance(value, (str, bool, int)) or value is None:
            diagnostic[key] = value

    for key in (
        "confidence", "trade_quality_score", "score", "raw_score", "adx", "votes_long",
        "votes_short", "votes_neutral", "required_votes", "rr_net", "rr_gross",
        "signal_entry_price",
        "round_trip_cost_pct",
    ):
        value = result.get(key)
        if _is_finite_number(value):
            diagnostic[key] = float(value) if isinstance(value, float) else value

    thresholds = result.get("thresholds_used")
    if isinstance(thresholds, dict):
        diagnostic["thresholds_used"] = {
            str(key): value
            for key, value in thresholds.items()
            if isinstance(value, (str, bool, int, float))
            and (not isinstance(value, float) or math.isfinite(value))
        }

    reasons = result.get("reasons")
    if isinstance(reasons, list):
        diagnostic["engine_reasons"] = [
            str(item)[:160] for item in reasons[:8] if isinstance(item, str)
        ]
    explanation = result.get("explanation")
    if isinstance(explanation, str) and explanation:
        diagnostic["explanation"] = explanation[:240]
    neutral_explain = result.get("neutral_explain")
    if isinstance(neutral_explain, dict):
        diagnostic["neutral_explain"] = {
            str(key): value[:3] if isinstance(value, list) else value
            for key, value in list(neutral_explain.items())[:8]
            if isinstance(value, (str, bool, int, float, list))
            and (not isinstance(value, float) or math.isfinite(value))
        }
    return diagnostic

def _validated_take_profit_levels(
    *,
    direction: str,
    entry_price: float,
    final_target: float,
    raw_levels: Any,
) -> tuple[dict[str, float] | None, str | None]:
    """Normalize analyzer TP levels or derive the same 33/66/100 ladder from its final TP."""
    def ordered(levels: dict[str, Any]) -> dict[str, float] | None:
        values = [levels.get(key) for key in ("tp1", "tp2", "tp3")]
        if not all(_is_finite_positive_number(value) for value in values):
            return None
        first, second, third = (float(value) for value in values)
        tolerance = max(abs(final_target) * 1e-9, 1e-12)
        if abs(third - final_target) > tolerance:
            return None
        if direction == "long" and entry_price < first < second < third:
            return {"tp1": first, "tp2": second, "tp3": final_target}
        if direction == "short" and entry_price > first > second > third:
            return {"tp1": first, "tp2": second, "tp3": final_target}
        return None

    if isinstance(raw_levels, dict):
        normalized = ordered(raw_levels)
        if normalized is not None:
            return normalized, "analyzer"

    distance = final_target - entry_price
    derived = {
        "tp1": entry_price + distance * 0.33,
        "tp2": entry_price + distance * 0.66,
        "tp3": final_target,
    }
    normalized = ordered(derived)
    if normalized is None:
        return None, None
    return normalized, "derived_from_analyzer_final_target"


def analyze_bot_symbol(
    ticker: str,
    *,
    timeframes: Iterable[str],
    risk_profile: str = "aggressive",
    strategy: str = "swing",
) -> dict[str, Any]:
    """Run the existing multi-timeframe analyzer for a futures-market candidate."""
    symbol = str(ticker or "").strip().upper()
    tfs = list(dict.fromkeys(str(tf).strip() for tf in timeframes if str(tf).strip()))
    if not symbol:
        raise ValueError("ticker is required")
    if not tfs:
        raise ValueError("at least one timeframe is required")
    if any(timeframe not in ALLOWED_TIMEFRAMES for timeframe in tfs):
        raise ValueError("unsupported bot timeframe")
    if risk_profile not in SUPPORTED_RISK_PROFILES:
        raise ValueError("unsupported risk profile")

    # Reuse the production analyzer, its strategies, indicator stack, fee model,
    # cache, and multi-timeframe implementation. No parallel indicator logic.
    from services.analyzer_service import analyze_multi_tf

    analyses = analyze_multi_tf(
        ticker=symbol,
        source="nobitex",
        tf_list=tfs,
        market_type="futures",
        risk_profile=risk_profile,
        strategy=strategy,
    )
    if not isinstance(analyses, dict):
        analyses = {}

    candidates: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for timeframe in tfs:
        result = analyses.get(timeframe)
        if not isinstance(result, dict):
            rejected.append({
                "timeframe": timeframe,
                "reason": "analysis_unavailable",
                "engine": {
                    "ticker": symbol,
                    "timeframe": timeframe,
                    "source_requested": "nobitex",
                    "market_type": "futures",
                    "risk_profile": risk_profile,
                    "strategy": strategy,
                    "analysis_result_missing": True,
                },
            })
            continue

        # Never trade on fallback candles that are not from the requested venue.
        if result.get("source_requested", result.get("source")) != "nobitex":
            rejected.append({"timeframe": timeframe, "reason": "wrong_source", "engine": _engine_diagnostic(result)})
            continue
        if result.get("is_fallback"):
            rejected.append({"timeframe": timeframe, "reason": "fallback_data", "engine": _engine_diagnostic(result)})
            continue

        direction = str(result.get("direction") or "neutral").lower()
        if direction not in SUPPORTED_DIRECTIONS:
            rejected.append({"timeframe": timeframe, "reason": "no_directional_signal", "engine": _engine_diagnostic(result)})
            continue

        raw_confidence = result.get("trade_quality_score", result.get("confidence", 0))
        if (
            isinstance(raw_confidence, bool)
            or not isinstance(raw_confidence, (int, float))
            or not _is_finite_number(raw_confidence)
            or not 0 <= raw_confidence <= 100
        ):
            rejected.append({"timeframe": timeframe, "reason": "invalid_confidence", "engine": _engine_diagnostic(result)})
            continue
        confidence = int(raw_confidence)
        minimum_quality_score = get_min_confidence(strategy, risk_profile)
        if confidence < minimum_quality_score:
            rejected.append({
                "timeframe": timeframe,
                "reason": "trade_quality_score_below_minimum",
                "engine": {
                    **_engine_diagnostic(result),
                    "minimum_trade_quality_score": minimum_quality_score,
                },
            })
            continue

        # Aggregate direction may exist while the user-facing signal is still
        # neutral, far, or forming. Never trade that pre-signal state.
        signal_text = str(result.get("signal") or "")
        if not SignalEnum.is_directional(signal_text):
            rejected.append({
                "timeframe": timeframe,
                "reason": "signal_not_active",
                "engine": _engine_diagnostic(result),
            })
            continue
        signal_direction = "long" if SignalEnum.is_long(signal_text) else "short"
        if signal_direction != direction:
            rejected.append({
                "timeframe": timeframe,
                "reason": "signal_direction_mismatch",
                "engine": _engine_diagnostic(result),
            })
            continue
        # Swing alignment is a bot-only eligibility gate. It must not rewrite
        # the site signal or its shared analysis score.
        if str(strategy or "").lower() == "swing" and result.get("multi_tf_ok") is False:
            rejected.append({
                "timeframe": timeframe,
                "reason": "multi_timeframe_not_aligned",
                "engine": _engine_diagnostic(result),
            })
            continue

        # SL/TP are generated from the analyzer's reference price. Never
        # substitute a separately refreshed display quote as the bot's entry basis.
        price = result.get("signal_entry_price")
        if not _is_finite_positive_number(price):
            price = result.get("price")
        stop_loss = result.get("sl")
        take_profit = result.get("tp")
        rr_net = result.get("rr_net")
        rr_gross = result.get("rr_gross", result.get("rr"))
        if not all(_is_finite_positive_number(v) for v in (price, stop_loss, take_profit)):
            rejected.append({"timeframe": timeframe, "reason": "invalid_trade_levels", "engine": _engine_diagnostic(result)})
            continue
        if direction == "long" and not (stop_loss < price < take_profit):
            rejected.append({"timeframe": timeframe, "reason": "invalid_long_geometry", "engine": _engine_diagnostic(result)})
            continue
        if direction == "short" and not (take_profit < price < stop_loss):
            rejected.append({"timeframe": timeframe, "reason": "invalid_short_geometry", "engine": _engine_diagnostic(result)})
            continue

        # Candidate qualification is based on the directional plan and its
        # gross geometry. Cost-adjusted flags depend on assumed fees; the actual
        # confirmed paper-session cost profile is applied later by risk sizing
        # and PnL accounting, so a user's fee tier cannot erase a valid signal.
        computed_rr_gross = abs(float(take_profit) - float(price)) / abs(float(price) - float(stop_loss))
        safe_rr_net = (
            float(rr_net)
            if _is_finite_number(rr_net)
            else None
        )
        safe_rr_gross = (
            float(rr_gross)
            if _is_finite_positive_number(rr_gross)
            else computed_rr_gross
        )

        take_profit_levels, take_profit_levels_source = _validated_take_profit_levels(
            direction=direction,
            entry_price=float(price),
            final_target=float(take_profit),
            raw_levels=result.get("tp_levels"),
        )
        if take_profit_levels is None:
            rejected.append({
                "timeframe": timeframe,
                "reason": "invalid_take_profit_ladder",
                "engine": _engine_diagnostic(result),
            })
            continue

        candidates.append({
            "ticker": symbol,
            "source": "nobitex",
            "market_type": "futures",
            "timeframe": timeframe,
            "risk_profile": risk_profile,
            "strategy": strategy,
            "direction": direction,
            "confidence": confidence,
            "trade_quality_score": confidence,
            "confidence_tier": result.get("confidence_tier"),
            "price": float(price),
            "stop_loss": float(stop_loss),
            "take_profit": float(take_profit),
            "take_profit_levels": take_profit_levels,
            "take_profit_levels_source": take_profit_levels_source,
            "rr_gross": safe_rr_gross,
            "rr_net": safe_rr_net,
            "fee_pct": result.get("fee_pct"),
            "fee_ratio": result.get("fee_ratio"),
            "breakeven_pct": result.get("breakeven_pct"),
            "execution_cost": result.get("execution_cost"),
            "regime": result.get("regime"),
            "consensus": result.get("consensus"),
            "multi_tf_ok": result.get("multi_tf_ok"),
            "analyzer_version": result.get("analyzer_version"),
            "analysis_fingerprint": result.get("fingerprint"),
            "is_worthwhile": result.get("is_worthwhile"),
            "timeframe_viable": result.get("timeframe_viable"),
            # Candidate means passed analyzer-level checks only. It is not
            # authorization to send an order.
            "execution_authorized": False,
        })

    return {
        "ticker": symbol,
        "source": "nobitex",
        "market_type": "futures",
        "risk_profile": risk_profile,
        "strategy": strategy,
        "requested_timeframes": tfs,
        "candidate_count": len(candidates),
        "candidates": candidates,
        "rejected": rejected,
        "execution_authorized": False,
        "note": (
            "Directional signals are not rejected solely by fee-assumption flags. "
            "The confirmed paper-session fee and slippage profile is applied during "
            "TP-ladder cost validation, risk sizing and simulated PnL. Exchange contract limits, permissions, "
            "live spread/liquidity, margin, funding, and portfolio risk remain separate gates."
        ),
    }
