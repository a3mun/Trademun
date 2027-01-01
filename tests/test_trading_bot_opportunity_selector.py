import pytest

from services.trading_bot_opportunity_selector import rank_opportunity_candidates


def candidate(**overrides):
    row = {
        "ticker": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "confidence": 82,
        "direction": "long",
        "regime": "range",
        "strategy": "swing",
        "risk_profile": "aggressive",
        "rr_gross": 2.4,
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


def test_candidate_is_ranked_with_exact_comparable_history():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive"
    result = rank_opportunity_candidates([candidate()], report({key: evidence()}))

    assert result["screenable_count"] == 1
    row = result["ranked_candidates"][0]
    assert row["historical_evidence"]["group_key"] == key
    assert row["historical_evidence"]["match_level"] == "exact"
    assert row["historical_evidence"]["sample_sufficient"] is True
    assert row["screening_passed"] is True
    assert row["execution_authorized"] is False
    assert result["execution_authorized"] is False


def test_empty_local_history_does_not_block_analyzer_candidate():
    result = rank_opportunity_candidates([candidate()], {})

    assert result["screenable_count"] == 1
    row = result["ranked_candidates"][0]
    assert row["historical_evidence"]["match_level"] == "unavailable"
    assert row["historical_evidence"]["signals"] == 0
    assert row["historical_evidence"]["used_for_blocking"] is False
    assert row["screening_score"] is not None
    assert row["execution_authorized"] is False


def test_small_exact_sample_falls_back_to_broader_same_strategy_history_first():
    exact_key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive"
    strategy_key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing"
    broad_key = "BTCUSDT|۱۵ دقیقه|80-100|long|range"
    payload = {
        "by": {
            "symbol_timeframe_confidence_direction_regime_strategy_risk": {
                exact_key: evidence(signals=3, decided=2, realized_net_r_sample=2)
            },
            "symbol_timeframe_confidence_direction_regime_strategy": {
                strategy_key: evidence(signals=12, decided=9, realized_net_r_sample=8)
            },
            "symbol_timeframe_confidence_direction_regime": {
                broad_key: evidence(signals=60, decided=45, realized_net_r_sample=40)
            },
        }
    }

    result = rank_opportunity_candidates([candidate()], payload)
    row = result["ranked_candidates"][0]

    assert row["historical_evidence"]["match_level"] == "symbol_timeframe_confidence_direction_regime_strategy"
    assert row["historical_evidence"]["signals"] == 12
    assert row["historical_evidence"]["sample_sufficient"] is False


def test_low_win_rate_and_negative_historical_expectancy_are_ranking_only():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive"
    result = rank_opportunity_candidates(
        [candidate()],
        report({key: evidence(win_rate_pct=20, net_expectancy_r=-0.2, profit_factor=0.7)}),
    )

    assert result["screenable_count"] == 1
    assert result["ranked_candidates"][0]["historical_evidence"]["win_rate_pct"] == 20
    assert result["ranked_candidates"][0]["screening_reasons"] == []



def test_ranking_uses_all_signal_hit_rate_not_resolved_only_win_rate():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive"
    historical = evidence(
        signals=184,
        decided=90,
        wins=80,
        losses=10,
        expired=94,
        win_rate_pct=88.89,
        signal_success_rate_pct=43.48,
        realized_net_r_sample=90,
    )
    result = rank_opportunity_candidates([candidate()], report({key: historical}))
    row = result["ranked_candidates"][0]["historical_evidence"]

    assert row["win_rate_pct"] == 88.89
    assert row["signal_success_rate_pct"] == 43.48
    assert row["shrunk_signal_success_rate_pct"] == pytest.approx(44.12, abs=0.01)



def test_positive_net_rr_below_one_is_not_blocked_by_duplicate_rr_gate():
    result = rank_opportunity_candidates([candidate(rr_net=0.95)], {})

    assert result["screenable_count"] == 1
    assert result["ranked_candidates"][0]["rr_net"] == 0.95


def test_non_positive_or_missing_cost_adjusted_rr_does_not_block_candidate():
    for value in (None, 0, -0.1):
        result = rank_opportunity_candidates([candidate(rr_net=value)], {})
        assert result["screenable_count"] == 1
        assert result["ranked_candidates"][0]["rr_net"] == value


def test_missing_or_invalid_gross_rr_is_blocked():
    for value in (None, 0, -0.1, float("inf"), float("nan")):
        result = rank_opportunity_candidates([candidate(rr_gross=value)], {})
        assert result["screenable_count"] == 0
        assert "candidate_gross_rr_unavailable" in result["blocked_candidates"][0]["screening_reasons"]


def test_missing_direction_regime_strategy_or_risk_profile_is_blocked():
    for overrides, reason in (
        ({"direction": "neutral"}, "candidate_direction_unavailable"),
        ({"regime": None}, "candidate_regime_unavailable"),
        ({"strategy": None}, "candidate_strategy_unavailable"),
        ({"risk_profile": None}, "candidate_risk_profile_unavailable"),
    ):
        result = rank_opportunity_candidates([candidate(**overrides)], {})
        assert result["screenable_count"] == 0
        assert reason in result["blocked_candidates"][0]["screening_reasons"]


def test_opposite_direction_history_is_not_misrepresented_as_exact_match():
    result = rank_opportunity_candidates(
        [candidate(direction="short")],
        report({"BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive": evidence()}),
    )

    row = result["ranked_candidates"][0]
    assert row["historical_evidence"]["match_level"] == "unavailable"


def test_overall_history_is_used_when_no_comparable_subgroup_exists():
    result = rank_opportunity_candidates(
        [candidate()],
        {"overall": evidence(signals=500, decided=300, realized_net_r_sample=280)},
    )

    row = result["ranked_candidates"][0]
    assert row["historical_evidence"]["match_level"] == "overall"
    assert row["historical_evidence"]["signals"] == 500


def test_gross_rr_is_not_compared_with_historical_net_rr():
    key = "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|aggressive"
    result = rank_opportunity_candidates(
        [candidate(rr_gross=2.4, rr_net=-0.3)],
        report({key: evidence(avg_planned_rr_net=0.4)}),
    )
    assert result["screenable_count"] == 1
    assert result["ranked_candidates"][0]["screening_reasons"] == []



def test_screening_score_uses_weighted_tp_ladder_not_only_final_target():
    row = candidate(
        price=100,
        stop_loss=95,
        take_profit=112,
        take_profit_levels={"tp1": 104, "tp2": 108, "tp3": 112},
        rr_gross=2.4,
    )
    result = rank_opportunity_candidates([row], {})
    ranked = result["ranked_candidates"][0]

    assert ranked["final_target_rr_gross"] == pytest.approx(2.4)
    assert ranked["tp_ladder_weighted_rr_gross"] == pytest.approx(1.36)
    assert ranked["screening_rr_basis"] == "weighted_tp_ladder"


def test_weighted_tp_ladder_rejects_invalid_target_geometry_for_scoring_fallback():
    row = candidate(
        price=100,
        stop_loss=95,
        take_profit=112,
        take_profit_levels={"tp1": 108, "tp2": 104, "tp3": 112},
        rr_gross=2.4,
    )
    result = rank_opportunity_candidates([row], {})
    ranked = result["ranked_candidates"][0]

    assert ranked["tp_ladder_weighted_rr_gross"] is None
    assert ranked["screening_rr_basis"] == "final_target"
