from core.analyzer import _aggregate_votes


def _single_momentum_vote():
    return {
        "momentum": {"vote": 1, "score": 0.5, "reasons": [], "details": {}},
        "trend": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
        "volume": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
        "volatility": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
        "structure": {"vote": 0, "score": 0.0, "reasons": [], "details": {}},
    }


def test_deployed_low_timeframe_scalp_override_matches_analyzer_baseline():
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

    # The deployed baseline applies the low-timeframe scalp override to this profile too.
    assert result["required_votes"] == 1
    assert result["votes_long"] == 1
    assert result["direction"] == "long"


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
