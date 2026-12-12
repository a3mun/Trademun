from services.trading_bot_opportunity_selector import rank_opportunity_candidates


def candidate(**overrides):
    row = {
        "ticker": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "confidence": 82,
        "direction": "long",
        "regime": "range",
        "strategy": "swing",
        "risk_profile": "conservative",
        "rr_net": 1.8,
        "execution_authorized": False,
    }
    row.update(overrides)
    return row


def report(group):
    return {"by": {"symbol_timeframe_confidence_direction_regime_strategy_risk": group}}


def evidence(**overrides):
    row = {
        "signals": 30,
        "decided": 25,
        "wins": 15,
        "losses": 10,
        "expired": 5,
        "win_rate_pct": 60.0,
        "avg_planned_rr_net": 1.4,
        "realized_net_r_sample": 25,
        "net_expectancy_r": 0.22,
        "profit_factor": 1.35,
        "max_drawdown_r": 2.4,
        "sample_sufficient": True,
    }
    row.update(overrides)
    return row


def test_candidate_is_ranked_only_with_exact_comparable_history():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    result = rank_opportunity_candidates(
        [candidate()], report({key: evidence()}), min_group_samples=20
    )

    assert result["screenable_count"] == 1
    row = result["ranked_candidates"][0]
    assert row["historical_evidence"]["group_key"] == key
    assert row["screening_passed"] is True
    assert row["execution_authorized"] is False
    assert result["execution_authorized"] is False


def test_small_sample_is_blocked_even_with_high_win_rate():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    result = rank_opportunity_candidates(
        [candidate()], report({key: evidence(signals=8, decided=8, win_rate_pct=100)}),
        min_group_samples=20,
    )

    assert result["screenable_count"] == 0
    assert "insufficient_historical_sample" in result["blocked_candidates"][0]["screening_reasons"]


def test_confidence_or_timeframe_mismatch_does_not_borrow_other_group():
    result = rank_opportunity_candidates(
        [candidate(confidence=75)],
        report({"BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative": evidence()}),
    )

    assert result["screenable_count"] == 0
    assert "insufficient_historical_sample" in result["blocked_candidates"][0]["screening_reasons"]


def test_weak_win_rate_and_net_rr_are_blocked():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    result = rank_opportunity_candidates(
        [candidate(rr_net=0.8)],
        report({key: evidence(win_rate_pct=42)}),
    )

    reasons = result["blocked_candidates"][0]["screening_reasons"]
    assert "historical_win_rate_below_threshold" in reasons
    assert "candidate_net_rr_below_threshold" in reasons


def test_empty_report_never_authorizes_execution():
    result = rank_opportunity_candidates([candidate()], {})
    assert result["screenable_count"] == 0
    assert result["execution_authorized"] is False


def test_opposite_direction_history_cannot_be_reused():
    result = rank_opportunity_candidates(
        [candidate(direction="short")],
        report({"BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative": evidence()}),
    )
    assert result["screenable_count"] == 0
    assert "insufficient_historical_sample" in result["blocked_candidates"][0]["screening_reasons"]


def test_different_market_regime_history_cannot_be_reused():
    result = rank_opportunity_candidates(
        [candidate(regime="trend")],
        report({"BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative": evidence()}),
    )
    assert result["screenable_count"] == 0
    assert "insufficient_historical_sample" in result["blocked_candidates"][0]["screening_reasons"]


def test_historical_planned_rr_below_threshold_blocks_candidate():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    result = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence(avg_planned_rr_net=0.7)}),
    )
    assert result["screenable_count"] == 0
    assert "historical_planned_rr_below_threshold" in result["blocked_candidates"][0]["screening_reasons"]


def test_different_strategy_history_cannot_be_reused():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|scalp|conservative"
    result = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence()}),
    )
    assert result["screenable_count"] == 0
    assert "insufficient_historical_sample" in result["blocked_candidates"][0]["screening_reasons"]


def test_different_risk_profile_history_cannot_be_reused():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive"
    result = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence()}),
    )
    assert result["screenable_count"] == 0
    assert "insufficient_historical_sample" in result["blocked_candidates"][0]["screening_reasons"]


def test_missing_strategy_is_blocked():
    result = rank_opportunity_candidates(
        [candidate(strategy=None)],
        report({}),
    )
    assert result["screenable_count"] == 0
    assert "candidate_strategy_unavailable" in result["blocked_candidates"][0]["screening_reasons"]


def test_missing_risk_profile_is_blocked():
    result = rank_opportunity_candidates(
        [candidate(risk_profile=None)],
        report({}),
    )
    assert result["screenable_count"] == 0
    assert "candidate_risk_profile_unavailable" in result["blocked_candidates"][0]["screening_reasons"]


def test_non_positive_historical_net_expectancy_blocks_candidate():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    result = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence(net_expectancy_r=-0.05)}),
    )
    assert result["screenable_count"] == 0
    assert "historical_net_expectancy_not_positive" in result["blocked_candidates"][0]["screening_reasons"]


def test_profit_factor_below_one_blocks_candidate():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    result = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence(profit_factor=0.92)}),
    )
    assert result["screenable_count"] == 0
    assert "historical_profit_factor_below_threshold" in result["blocked_candidates"][0]["screening_reasons"]


def test_realized_sample_and_drawdown_are_mandatory():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"
    insufficient = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence(realized_net_r_sample=12)}),
    )
    assert "insufficient_realized_outcome_sample" in insufficient["blocked_candidates"][0]["screening_reasons"]
    missing_drawdown = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence(max_drawdown_r=None)}),
    )
    assert "historical_drawdown_unavailable" in missing_drawdown["blocked_candidates"][0]["screening_reasons"]
