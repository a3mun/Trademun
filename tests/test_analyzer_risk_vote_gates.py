from core.analyzer import _aggregate_votes


def _single_momentum_vote():
    return {
        "momentum": {"vote": 1, "score": 0.5, "reasons": [], "details": {}},
        "trend": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
        "volume": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
        "volatility": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
        "structure": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
    }


def test_conservative_scalp_keeps_three_vote_requirement_and_no_single_group_fallback():
    result = _aggregate_votes(
        _single_momentum_vote(),
        regime="trend",
        profile="conservative",
        adx=25,
        market_type="futures",
        tf_hint="۱ دقیقه",
        strategy="scalp",
        risk_profile="conservative",
    )

    assert result["required_votes"] == 3
    assert result["votes_long"] == 1
    assert result["direction"] == "neutral"


def test_aggressive_scalp_keeps_its_explicit_low_timeframe_vote_rule():
    result = _aggregate_votes(
        _single_momentum_vote(),
        regime="trend",
        profile="aggressive",
        adx=25,
        market_type="futures",
        tf_hint="۱ دقیقه",
        strategy="scalp",
        risk_profile="aggressive",
    )

    assert result["required_votes"] == 1
    assert result["direction"] == "long"
