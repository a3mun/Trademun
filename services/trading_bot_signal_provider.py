"""Trading-bot signal adapter over Trademun's existing analysis engines.

This is an analysis-only integration layer. It never creates, modifies, or cancels
exchange orders. Live execution must be implemented behind a separate risk gate.
"""
from __future__ import annotations

import math
from typing import Any, Iterable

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


def analyze_bot_symbol(
    ticker: str,
    *,
    timeframes: Iterable[str],
    risk_profile: str = "conservative",
    strategy: str = "swing",
) -> dict[str, Any]:
    """Run the existing multi-timeframe analyzer for a futures-market candidate."""
    symbol = str(ticker or "").strip().upper()
    tfs = list(dict.fromkeys(str(tf).strip() for tf in timeframes if str(tf).strip()))
    if not symbol:
        raise ValueError("ticker is required")
    if not tfs:
        raise ValueError("at least one timeframe is required")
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
    rejected: list[dict[str, str]] = []
    for timeframe in tfs:
        result = analyses.get(timeframe)
        if not isinstance(result, dict):
            rejected.append({"timeframe": timeframe, "reason": "analysis_unavailable"})
            continue

        # Never trade on fallback candles that are not from the requested venue.
        if result.get("source_requested", result.get("source")) != "nobitex":
            rejected.append({"timeframe": timeframe, "reason": "wrong_source"})
            continue
        if result.get("is_fallback"):
            rejected.append({"timeframe": timeframe, "reason": "fallback_data"})
            continue

        direction = str(result.get("direction") or "neutral").lower()
        raw_confidence = result.get("confidence", 0)
        if (
            isinstance(raw_confidence, bool)
            or not isinstance(raw_confidence, (int, float))
            or not _is_finite_number(raw_confidence)
            or not 0 <= raw_confidence <= 100
        ):
            rejected.append({"timeframe": timeframe, "reason": "invalid_confidence"})
            continue
        confidence = int(raw_confidence)
        price = result.get("price")
        stop_loss = result.get("sl")
        take_profit = result.get("tp")
        rr_net = result.get("rr_net")
        if direction not in SUPPORTED_DIRECTIONS:
            rejected.append({"timeframe": timeframe, "reason": "no_directional_signal"})
            continue
        if not result.get("is_worthwhile"):
            rejected.append({"timeframe": timeframe, "reason": "not_worthwhile_after_costs"})
            continue
        if result.get("timeframe_viable") is False:
            rejected.append({"timeframe": timeframe, "reason": "timeframe_not_viable"})
            continue
        if not all(_is_finite_positive_number(v) for v in (price, stop_loss, take_profit)):
            rejected.append({"timeframe": timeframe, "reason": "invalid_trade_levels"})
            continue
        if not _is_finite_positive_number(rr_net):
            rejected.append({"timeframe": timeframe, "reason": "non_positive_net_rr"})
            continue
        if direction == "long" and not (stop_loss < price < take_profit):
            rejected.append({"timeframe": timeframe, "reason": "invalid_long_geometry"})
            continue
        if direction == "short" and not (take_profit < price < stop_loss):
            rejected.append({"timeframe": timeframe, "reason": "invalid_short_geometry"})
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
            "confidence_tier": result.get("confidence_tier"),
            "price": float(price),
            "stop_loss": float(stop_loss),
            "take_profit": float(take_profit),
            "take_profit_levels": result.get("tp_levels"),
            "rr_net": float(rr_net),
            "fee_pct": result.get("fee_pct"),
            "fee_ratio": result.get("fee_ratio"),
            "breakeven_pct": result.get("breakeven_pct"),
            "execution_cost": result.get("execution_cost"),
            "regime": result.get("regime"),
            "consensus": result.get("consensus"),
            "multi_tf_ok": result.get("multi_tf_ok"),
            "analyzer_version": result.get("analyzer_version"),
            "analysis_fingerprint": result.get("fingerprint"),
            "is_worthwhile": True,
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
            "Existing Trademun analyzer output only. Exchange contract limits, "
            "account permissions, live spread/liquidity, margin, funding, and "
            "portfolio risk must pass separate checks before any order."
        ),
    }
