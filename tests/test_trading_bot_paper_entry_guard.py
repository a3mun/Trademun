from decimal import Decimal

import pytest

from services.trading_bot_paper_entry_guard import (
    PaperEntryGuardError,
    evaluate_paper_entry_guard,
)


def settings(**overrides):
    return {
        "allocation_usdt": "700",
        "max_margin_per_trade_usdt": "100",
        "max_daily_loss_pct": "3",
        "max_concurrent_positions": 2,
        "max_daily_trades": 5,
        "max_leverage": 3,
        "risk_profile": "conservative",
        "risk_acknowledged": False,
        **overrides,
    }


def evaluate(**overrides):
    values = {
        "initial_equity": "1000",
        "current_equity": "1000",
        "daily_start_equity": "1000",
        "committed_margin": "200",
        "requested_margin": "100",
        "requested_leverage": 3,
        "open_positions": 1,
        "trades_today": 2,
        "has_stop_loss": True,
        "market_data_fresh": True,
        "market_enabled": True,
        "kill_switch_active": False,
    }
    values.update(overrides)
    return evaluate_paper_entry_guard(settings(), **values)


def test_all_pre_entry_checks_pass_without_authorizing_execution():
    result = evaluate()
    assert result["paper_entry_gate_passed"] is True
    assert result["blocked_reasons"] == []
    assert result["remaining_allocation_usdt"] == "500"
    assert result["execution_authorized"] is False
    assert result["position_created"] is False


def test_second_entry_can_use_remaining_allocation_after_first_position():
    first = evaluate(
        committed_margin="0",
        requested_margin="100",
        open_positions=0,
        trades_today=0,
    )
    second = evaluate(
        committed_margin="100",
        requested_margin="100",
        open_positions=1,
        trades_today=1,
    )

    assert first["paper_entry_gate_passed"] is True
    assert first["remaining_allocation_usdt"] == "700"
    assert second["paper_entry_gate_passed"] is True
    assert second["remaining_allocation_usdt"] == "600"
    assert second["execution_authorized"] is False


def test_paper_entry_guard_accepts_margin_below_one_usdt():
    result = evaluate_paper_entry_guard(
        settings(allocation_usdt="10", max_margin_per_trade_usdt="1"),
        initial_equity="10",
        current_equity="10",
        daily_start_equity="10",
        committed_margin="0.05",
        requested_margin="0.01",
        requested_leverage=1,
        open_positions=1,
        trades_today=1,
        has_stop_loss=True,
        market_data_fresh=True,
        market_enabled=True,
        kill_switch_active=False,
    )

    assert result["paper_entry_gate_passed"] is True
    assert result["remaining_allocation_usdt"] == "9.95"
    assert result["execution_authorized"] is False


@pytest.mark.parametrize(
    ("override", "reason"),
    [
        ({"committed_margin": "650"}, "paper_allocation_exceeded"),
        ({"current_equity": "250", "committed_margin": "200", "requested_margin": "100"}, "paper_equity_insufficient"),
        ({"requested_margin": "101"}, "per_trade_margin_exceeded"),
        ({"open_positions": 2}, "concurrent_position_limit_reached"),
        ({"trades_today": 5}, "daily_trade_limit_reached"),
        ({"requested_leverage": 4}, "requested_leverage_exceeds_user_limit"),
        ({"has_stop_loss": False}, "mandatory_stop_loss_missing"),
        ({"market_data_fresh": False}, "market_data_not_fresh"),
        ({"market_enabled": False}, "market_not_enabled"),
        ({"kill_switch_active": True}, "paper_entry_kill_switch_active"),
        ({"current_equity": "960", "daily_start_equity": "1000"}, "daily_loss_limit_reached"),
    ],
)
def test_each_failed_guard_blocks_entry(override, reason):
    result = evaluate(**override)
    assert result["paper_entry_gate_passed"] is False
    assert reason in result["blocked_reasons"]
    assert result["position_created"] is False
    assert result["execution_authorized"] is False


def test_missing_daily_baseline_fails_closed():
    result = evaluate(daily_start_equity=None)
    assert result["paper_entry_gate_passed"] is False
    assert "daily_loss_baseline_unavailable" in result["blocked_reasons"]
    assert result["daily_loss_pct"] is None


def test_daily_loss_uses_daily_equity_baseline_not_session_initial_equity():
    result = evaluate(current_equity="985", daily_start_equity="1000", open_positions=0)
    assert result["daily_loss_pct"] == "1.5"
    assert result["paper_entry_gate_passed"] is True


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-1", "not-a-number"])
def test_invalid_committed_margin_is_rejected(value):
    with pytest.raises(PaperEntryGuardError):
        evaluate(committed_margin=value)


def test_daily_loss_limit_is_strictly_blocked_at_or_above_threshold():
    result = evaluate(current_equity="970", daily_start_equity="1000")
    assert result["daily_loss_pct"] == "3"
    assert "daily_loss_limit_reached" in result["blocked_reasons"]


@pytest.mark.parametrize(
    "override",
    [
        {"open_positions": 1.5},
        {"trades_today": True},
        {"current_equity": "1000", "daily_start_equity": "1000", "requested_leverage": "2.25"},
    ],
)
def test_guard_rejects_fractional_or_boolean_counts_and_leverage(override):
    with pytest.raises(PaperEntryGuardError):
        evaluate(**override)


def test_second_position_can_use_remaining_allocation_after_first_margin_commitment():
    policy = settings(allocation_usdt="10", max_margin_per_trade_usdt="1")
    result = evaluate_paper_entry_guard(
        policy,
        initial_equity="10",
        current_equity="9.99",
        daily_start_equity="10",
        committed_margin="1",
        requested_margin="1",
        requested_leverage=3,
        open_positions=1,
        trades_today=1,
        has_stop_loss=True,
        market_data_fresh=True,
        market_enabled=True,
    )
    assert result["paper_entry_gate_passed"] is True
    assert result["remaining_allocation_usdt"] == "9"


def test_guard_rejects_allocation_above_initial_paper_equity():
    with pytest.raises(PaperEntryGuardError, match="allocation_exceeds_paper_equity"):
        evaluate_paper_entry_guard(
            settings(allocation_usdt="1200"),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="100", requested_leverage=2,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"max_leverage": "2.25"},
        {"max_leverage": "11"},
        {"max_daily_loss_pct": "0.1"},
    ],
)
def test_guard_rejects_invalid_hard_risk_caps(overrides):
    with pytest.raises(PaperEntryGuardError, match="invalid_risk_settings"):
        evaluate_paper_entry_guard(
            settings(**overrides),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="100", requested_leverage=2,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
        )


def test_guard_supports_configured_position_limit_up_to_five():
    policy = settings(max_concurrent_positions=5, max_daily_loss_pct="5")
    allowed = evaluate_paper_entry_guard(
        policy,
        initial_equity="1000", current_equity="1000",
        daily_start_equity="1000", committed_margin="600",
        requested_margin="50", requested_leverage=3,
        open_positions=4, trades_today=2, has_stop_loss=True,
        market_data_fresh=True, market_enabled=True,
    )
    assert allowed["paper_entry_gate_passed"] is True

    blocked = evaluate_paper_entry_guard(
        policy,
        initial_equity="1000", current_equity="1000",
        daily_start_equity="1000", committed_margin="600",
        requested_margin="50", requested_leverage=3,
        open_positions=5, trades_today=2, has_stop_loss=True,
        market_data_fresh=True, market_enabled=True,
    )
    assert "concurrent_position_limit_reached" in blocked["blocked_reasons"]


def test_guard_allows_10x_only_with_high_leverage_profile_and_separate_acknowledgement():
    allowed = evaluate_paper_entry_guard(
        settings(
            max_leverage=10,
            risk_profile="high_leverage",
            risk_acknowledged=True,
        ),
        initial_equity="1000", current_equity="1000",
        daily_start_equity="1000", committed_margin="0",
        requested_margin="50", requested_leverage=10,
        open_positions=0, trades_today=0, has_stop_loss=True,
        market_data_fresh=True, market_enabled=True,
    )
    assert allowed["paper_entry_gate_passed"] is True

    with pytest.raises(PaperEntryGuardError, match="high_leverage_acknowledgement_required"):
        evaluate_paper_entry_guard(
            settings(max_leverage=10, risk_profile="high_leverage"),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="50", requested_leverage=10,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
        )


def test_guard_rejects_position_limit_above_five():
    with pytest.raises(PaperEntryGuardError, match="invalid_count_limit"):
        evaluate_paper_entry_guard(
            settings(max_concurrent_positions=6),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="50", requested_leverage=3,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
        )

def test_admin_guard_accepts_ten_concurrent_positions_and_twenty_daily_entries():
    policy = settings(max_concurrent_positions=10, max_daily_trades=20, max_daily_loss_pct="10")
    result = evaluate_paper_entry_guard(
        policy,
        initial_equity="1000", current_equity="1000",
        daily_start_equity="1000", committed_margin="600",
        requested_margin="50", requested_leverage=3,
        open_positions=9, trades_today=19, has_stop_loss=True,
        market_data_fresh=True, market_enabled=True,
        max_allowed_concurrent_positions=10,
        max_allowed_daily_trades=20,
    )
    assert result["paper_entry_gate_passed"] is True

    blocked = evaluate_paper_entry_guard(
        policy,
        initial_equity="1000", current_equity="1000",
        daily_start_equity="1000", committed_margin="600",
        requested_margin="50", requested_leverage=3,
        open_positions=10, trades_today=20, has_stop_loss=True,
        market_data_fresh=True, market_enabled=True,
        max_allowed_concurrent_positions=10,
        max_allowed_daily_trades=20,
    )
    assert "concurrent_position_limit_reached" in blocked["blocked_reasons"]
    assert "daily_trade_limit_reached" in blocked["blocked_reasons"]


def test_regular_user_guard_rejects_admin_only_limits():
    with pytest.raises(PaperEntryGuardError, match="invalid_count_limit"):
        evaluate_paper_entry_guard(
            settings(max_concurrent_positions=6),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="50", requested_leverage=3,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
        )
    with pytest.raises(PaperEntryGuardError, match="invalid_count_limit"):
        evaluate_paper_entry_guard(
            settings(max_daily_trades=11),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="50", requested_leverage=3,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
            max_allowed_daily_trades=10,
        )


def test_entry_guard_accepts_half_step_leverage_and_preserves_profile_acknowledgement():
    result = evaluate_paper_entry_guard(
        settings(max_leverage="2.5"),
        initial_equity="1000", current_equity="1000",
        daily_start_equity="1000", committed_margin="200",
        requested_margin="100", requested_leverage="2.5",
        open_positions=1, trades_today=2, has_stop_loss=True,
        market_data_fresh=True, market_enabled=True,
    )
    assert result["paper_entry_gate_passed"] is True


def test_entry_guard_rejects_quarter_step_leverage():
    with pytest.raises(PaperEntryGuardError, match="invalid_requested_leverage"):
        evaluate(requested_leverage="2.25")

def test_daily_loss_guard_reserves_risk_for_open_and_proposed_positions():
    result = evaluate(
        current_equity="985",
        daily_start_equity="1000",
        open_positions=1,
    )
    assert result["daily_loss_pct"] == "1.5"
    assert result["paper_entry_gate_passed"] is False
    assert "daily_loss_limit_reached" in result["blocked_reasons"]


def test_guard_rejects_aggregate_risk_above_daily_loss_limit():
    with pytest.raises(PaperEntryGuardError, match="invalid_risk_settings"):
        evaluate_paper_entry_guard(
            settings(max_concurrent_positions=5, max_daily_loss_pct="3"),
            initial_equity="1000", current_equity="1000",
            daily_start_equity="1000", committed_margin="0",
            requested_margin="50", requested_leverage=3,
            open_positions=0, trades_today=0, has_stop_loss=True,
            market_data_fresh=True, market_enabled=True,
        )
