from decimal import Decimal

import pytest

from services.trading_bot_paper_risk import (
    PaperRiskError,
    calculate_paper_position_size,
    validate_paper_risk_settings,
)


BASE = {
    "risk_profile": "conservative",
    "allocation_usdt": "700",
    "max_margin_per_trade_usdt": "100",
    "risk_per_trade_pct": "1",
    "max_daily_loss_pct": "3",
    "max_concurrent_positions": 2,
    "max_daily_trades": 5,
    "max_leverage": 3,
    "risk_disclaimer_accepted": True,
}


def test_risk_settings_are_normalized_and_never_enable_execution():
    result = validate_paper_risk_settings(BASE, initial_equity="1000")
    assert result["allocation_usdt"] == "700"
    assert result["max_leverage"] == 3
    assert result["move_stop_to_breakeven_after_tp1"] is True
    assert result["enabled"] is False
    assert result["execution_authorized"] is False


@pytest.mark.parametrize(
    ("updates", "expected"),
    [
        ({"allocation_usdt": "1001"}, "allocation_exceeds_paper_equity"),
        ({"max_margin_per_trade_usdt": "701"}, "per_trade_margin_exceeds_allocation"),
        ({"risk_per_trade_pct": "2.1"}, "risk_per_trade_out_of_range"),
        ({"max_daily_loss_pct": "10.1"}, "daily_loss_limit_out_of_range"),
        ({"max_concurrent_positions": 6}, "concurrent_position_limit_out_of_range"),
        ({"max_daily_trades": 21}, "daily_trade_limit_out_of_range"),
        ({"max_leverage": 4}, "leverage_outside_risk_profile"),
        ({"max_leverage": 11}, "leverage_outside_risk_profile"),
    ],
)
def test_risk_policy_rejects_limits_outside_hard_bounds(updates, expected):
    settings = {**BASE, **updates}
    with pytest.raises(PaperRiskError, match=expected):
        validate_paper_risk_settings(settings, initial_equity="1000")


def test_aggressive_profile_is_capped_at_five_even_if_exchange_allows_ten():
    settings = {
        **BASE,
        "risk_profile": "aggressive",
        "max_leverage": 5,
    }
    assert validate_paper_risk_settings(settings, initial_equity="1000")["max_leverage"] == 5
    with pytest.raises(PaperRiskError, match="leverage_outside_risk_profile"):
        validate_paper_risk_settings(
            {**settings, "max_leverage": 10}, initial_equity="1000"
        )


def test_general_risk_disclaimer_is_not_a_mandatory_checkbox():
    settings = validate_paper_risk_settings(
        {**BASE, "risk_disclaimer_accepted": False},
        initial_equity="1000",
    )
    assert settings["risk_disclaimer_accepted"] is False

def test_high_leverage_requires_separate_risk_acknowledgement():
    high = {**BASE, "risk_profile": "high_leverage", "max_leverage": 10}
    with pytest.raises(PaperRiskError, match="high_leverage_acknowledgement_required"):
        validate_paper_risk_settings(high, initial_equity="1000")
    accepted = validate_paper_risk_settings(
        {**high, "risk_acknowledged": True}, initial_equity="1000"
    )
    assert accepted["max_leverage"] == 10
    assert accepted["risk_acknowledged"] is True
    assert accepted["execution_authorized"] is False

def test_position_size_is_capped_by_margin_and_risk_budget():
    preview = calculate_paper_position_size(
        BASE,
        initial_equity="1000",
        entry_price="100",
        stop_loss="95",
        side="long",
        leverage=3,
    )
    assert Decimal(preview["margin_required_usdt"]) <= Decimal("100")
    assert Decimal(preview["estimated_stop_loss_usdt"]) <= Decimal("10")
    assert preview["position_created"] is False
    assert preview["execution_ready"] is False
    assert preview["execution_authorized"] is False


def test_position_size_supports_short_and_rejects_invalid_geometry():
    preview = calculate_paper_position_size(
        BASE,
        initial_equity="1000",
        entry_price="100",
        stop_loss="105",
        side="short",
        leverage=2,
    )
    assert preview["side"] == "short"
    with pytest.raises(PaperRiskError, match="stop_loss_geometry_invalid"):
        calculate_paper_position_size(
            BASE, initial_equity="1000", entry_price="100",
            stop_loss="95", side="short", leverage=2,
        )


def test_position_preview_rejects_leverage_above_user_limit():
    with pytest.raises(PaperRiskError, match="requested_leverage_exceeds_user_limit"):
        calculate_paper_position_size(
            BASE, initial_equity="1000", entry_price="100",
            stop_loss="95", side="long", leverage=4,
        )


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-1", "0"])
def test_risk_settings_reject_non_finite_or_non_positive_capital(value):
    with pytest.raises(PaperRiskError):
        validate_paper_risk_settings(
            {**BASE, "allocation_usdt": value}, initial_equity="1000"
        )


@pytest.mark.parametrize(
    "updates",
    [
        {"max_concurrent_positions": 1.5},
        {"max_concurrent_positions": True},
        {"max_daily_trades": "5.5"},
        {"max_leverage": "3.5"},
    ],
)
def test_risk_policy_rejects_fractional_or_boolean_integer_limits(updates):
    with pytest.raises(PaperRiskError):
        validate_paper_risk_settings({**BASE, **updates}, initial_equity="1000")


def test_position_preview_rejects_quarter_step_leverage():
    with pytest.raises(PaperRiskError, match="invalid_leverage_half_step"):
        calculate_paper_position_size(
            BASE, initial_equity="1000", entry_price="100",
            stop_loss="95", side="long", leverage="2.25",
        )


def test_breakeven_after_tp1_is_configurable_and_strict_boolean():
    enabled = validate_paper_risk_settings(
        {**BASE, "move_stop_to_breakeven_after_tp1": True},
        initial_equity="1000",
    )
    disabled = validate_paper_risk_settings(
        {**BASE, "move_stop_to_breakeven_after_tp1": False},
        initial_equity="1000",
    )
    assert enabled["move_stop_to_breakeven_after_tp1"] is True
    assert disabled["move_stop_to_breakeven_after_tp1"] is False
    with pytest.raises(PaperRiskError, match="invalid_breakeven_stop_setting"):
        validate_paper_risk_settings(
            {**BASE, "move_stop_to_breakeven_after_tp1": "false"},
            initial_equity="1000",
        )



def test_five_concurrent_positions_require_aggregate_risk_within_daily_loss():
    settings = {**BASE, "max_concurrent_positions": 5, "risk_per_trade_pct": "0.5"}
    result = validate_paper_risk_settings(settings, initial_equity="1000")
    assert result["max_concurrent_positions"] == 5
    with pytest.raises(PaperRiskError, match="aggregate_open_risk_exceeds_daily_loss_limit"):
        validate_paper_risk_settings(
            {**settings, "risk_per_trade_pct": "1"}, initial_equity="1000"
        )


def test_daily_trade_limit_can_be_configured_up_to_twenty():
    result = validate_paper_risk_settings({**BASE, "max_daily_trades": 20}, initial_equity="1000")
    assert result["max_daily_trades"] == 20

def test_missing_daily_trade_limit_defaults_to_ten():
    settings = {key: value for key, value in BASE.items() if key != "max_daily_trades"}
    result = validate_paper_risk_settings(settings, initial_equity="1000")
    assert result["max_daily_trades"] == 10


def test_margin_percentage_is_calculated_from_bot_allocation():
    settings = {**BASE, "allocation_usdt": "1000", "max_margin_per_trade_pct": "10"}
    normalized = validate_paper_risk_settings(settings, initial_equity="1000")
    assert normalized["max_margin_per_trade_pct"] == "10"
    assert Decimal(normalized["max_margin_per_trade_usdt"]) == Decimal("100")

def test_margin_percentage_uses_small_demo_equity_and_keeps_risk_cap_separate():
    settings = {
        **BASE,
        "allocation_usdt": "10",
        "max_margin_per_trade_pct": "10",
        "max_margin_per_trade_mode": "percentage",
    }
    normalized = validate_paper_risk_settings(settings, initial_equity="10")
    assert Decimal(normalized["max_margin_per_trade_usdt"]) == Decimal("1")
    assert normalized["max_margin_per_trade_mode"] == "percentage"


def test_fixed_margin_amount_is_supported_without_percentage_override():
    settings = {
        **BASE,
        "allocation_usdt": "10",
        "max_margin_per_trade_usdt": "1",
        "max_margin_per_trade_pct": None,
        "max_margin_per_trade_mode": "fixed",
    }
    normalized = validate_paper_risk_settings(settings, initial_equity="10")
    assert Decimal(normalized["max_margin_per_trade_usdt"]) == Decimal("1")
    assert Decimal(normalized["max_margin_per_trade_pct"]) == Decimal("10")
    assert normalized["max_margin_per_trade_mode"] == "fixed"

def test_ten_usdt_demo_can_use_one_usdt_margin_when_risk_budget_allows():
    settings = {
        **BASE,
        "allocation_usdt": "10",
        "max_margin_per_trade_pct": "10",
        "max_margin_per_trade_mode": "percentage",
        "risk_per_trade_pct": "0.5",
    }
    preview = calculate_paper_position_size(
        settings,
        initial_equity="10",
        entry_price="100",
        stop_loss="99.5",
        side="long",
        leverage=3,
    )
    assert Decimal(preview["margin_required_usdt"]) == Decimal("1")
    assert Decimal(preview["estimated_stop_loss_usdt"]) <= Decimal("0.05")


def test_second_trade_sizing_keeps_original_allocation_after_entry_fees():
    settings = {
        **BASE,
        "allocation_usdt": "10",
        "max_margin_per_trade_pct": "10",
        "max_margin_per_trade_mode": "percentage",
        "risk_per_trade_pct": "0.5",
    }
    preview = calculate_paper_position_size(
        settings,
        initial_equity="9.99",
        allocation_equity="10",
        entry_price="100",
        stop_loss="99.5",
        side="long",
        leverage=3,
    )
    assert Decimal(preview["margin_required_usdt"]) <= Decimal("1")
    assert Decimal(preview["risk_budget_usdt"]) < Decimal("0.05")


def test_risk_budget_can_reduce_actual_margin_below_percentage_cap():
    settings = {
        **BASE,
        "allocation_usdt": "10",
        "max_margin_per_trade_pct": "10",
        "max_margin_per_trade_mode": "percentage",
        "risk_per_trade_pct": "0.5",
    }
    preview = calculate_paper_position_size(
        settings,
        initial_equity="10",
        entry_price="100",
        stop_loss="95",
        side="long",
        leverage=3,
    )
    assert Decimal(preview["margin_required_usdt"]) < Decimal("1")
    assert Decimal(preview["estimated_stop_loss_usdt"]) <= Decimal("0.05")


@pytest.mark.parametrize(
    ("updates", "expected"),
    [
        ({"max_margin_per_trade_pct": "0"}, "invalid_max_margin_per_trade_pct"),
        ({"max_margin_per_trade_pct": "100.1"}, "per_trade_margin_pct_out_of_range"),
        ({"max_concurrent_positions": 6}, "concurrent_position_limit_out_of_range"),
        ({"max_daily_trades": 21}, "daily_trade_limit_out_of_range"),
    ],
)
def test_percentage_margin_and_product_caps_fail_closed(updates, expected):
    with pytest.raises(PaperRiskError, match=expected):
        validate_paper_risk_settings({**BASE, **updates}, initial_equity="1000")


def test_position_sizing_uses_only_remaining_allocation_after_prior_entries():
    settings = {
        **BASE,
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "1000",
        "max_margin_per_trade_mode": "fixed",
        "max_margin_per_trade_pct": None,
        "risk_per_trade_pct": "1",
    }
    preview = calculate_paper_position_size(
        settings,
        initial_equity="1000",
        allocation_equity="1000",
        committed_margin="900",
        entry_price="100",
        stop_loss="99",
        side="long",
        leverage=3,
    )
    assert Decimal(preview["remaining_allocation_usdt"]) == Decimal("100")
    assert Decimal(preview["margin_required_usdt"]) <= Decimal("100")
    assert Decimal(preview["committed_margin_usdt"]) == Decimal("900")
    assert preview["execution_authorized"] is False


def test_position_sizing_rejects_only_when_allocation_is_fully_committed():
    with pytest.raises(PaperRiskError, match="paper_allocation_exhausted"):
        calculate_paper_position_size(
            BASE,
            initial_equity="1000",
            allocation_equity="1000",
            committed_margin="700",
            entry_price="100",
            stop_loss="99",
            side="long",
            leverage=3,
        )


def test_admin_concurrency_policy_allows_ten_but_regular_policy_stays_at_five():
    admin_settings = {**BASE, "max_concurrent_positions": 10, "max_daily_loss_pct": "10"}
    result = validate_paper_risk_settings(
        admin_settings,
        initial_equity="1000",
        max_allowed_concurrent_positions=10,
    )
    assert result["max_concurrent_positions"] == 10
    with pytest.raises(PaperRiskError, match="concurrent_position_limit_out_of_range"):
        validate_paper_risk_settings(
            admin_settings,
            initial_equity="1000",
            max_allowed_concurrent_positions=5,
        )

def test_role_specific_daily_entry_caps_are_enforced():
    with pytest.raises(PaperRiskError, match="daily_trade_limit_out_of_range"):
        validate_paper_risk_settings(
            {**BASE, "max_daily_trades": 11},
            initial_equity="1000",
            max_allowed_daily_trades=10,
        )
    regular = validate_paper_risk_settings(
        {**BASE, "max_daily_trades": 10},
        initial_equity="1000",
        max_allowed_daily_trades=10,
    )
    admin = validate_paper_risk_settings(
        {**BASE, "max_daily_trades": 20},
        initial_equity="1000",
        max_allowed_daily_trades=20,
    )
    assert regular["max_daily_trades"] == 10
    assert admin["max_daily_trades"] == 20

 
def test_cost_aware_sizing_caps_total_stop_loss_including_both_fees_and_slippage():
    preview = calculate_paper_position_size(
        BASE,
        initial_equity="1000",
        entry_price="100",
        stop_loss="95",
        side="long",
        leverage=3,
        fee_rate="0.0013",
        entry_slippage_rate="0.0005",
        exit_slippage_rate="0.0005",
    )
    total_loss = Decimal(preview["estimated_stop_loss_usdt"])
    price_loss = Decimal(preview["estimated_price_loss_usdt"])
    entry_fee = Decimal(preview["estimated_entry_fee_usdt"])
    exit_fee = Decimal(preview["estimated_exit_fee_usdt"])
    assert total_loss == price_loss + entry_fee + exit_fee
    assert total_loss <= Decimal(preview["risk_budget_usdt"])
    assert Decimal(preview["estimated_total_cost_usdt"]) == entry_fee + exit_fee
    assert Decimal(preview["risk_budget_utilization_pct"]) <= Decimal("100")
    assert preview["execution_authorized"] is False


def test_cost_aware_sizing_applies_directional_adverse_fills_for_short():
    preview = calculate_paper_position_size(
        BASE,
        initial_equity="1000",
        entry_price="100",
        stop_loss="105",
        side="short",
        leverage=3,
        fee_rate="0.0013",
        entry_slippage_rate="0.0005",
        exit_slippage_rate="0.0005",
    )
    assert Decimal(preview["estimated_stop_loss_usdt"]) <= Decimal(preview["risk_budget_usdt"])
    assert Decimal(preview["estimated_price_loss_usdt"]) > Decimal("0")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("fee_rate", "NaN"),
        ("fee_rate", "-0.1"),
        ("entry_slippage_rate", "Infinity"),
        ("exit_slippage_rate", "-0.01"), ("fee_rate", "0.11"), ("entry_slippage_rate", "0.06"), ("exit_slippage_rate", "0.06"),
    ],
)
def test_cost_aware_sizing_rejects_invalid_cost_assumptions(field, value):
    kwargs = {
        "fee_rate": "0",
        "entry_slippage_rate": "0",
        "exit_slippage_rate": "0",
    }
    kwargs[field] = value
    with pytest.raises(PaperRiskError, match="invalid_"):
        calculate_paper_position_size(
            BASE, initial_equity="1000", entry_price="100",
            stop_loss="95", side="long", leverage=3, **kwargs,
        )


def test_half_step_leverage_is_preserved_in_policy_and_position_sizing():
    settings = {**BASE, "max_leverage": "2.5"}
    policy = validate_paper_risk_settings(settings, initial_equity="1000")
    assert policy["max_leverage"] == 2.5

    preview = calculate_paper_position_size(
        settings,
        initial_equity="1000",
        entry_price="100",
        stop_loss="95",
        side="long",
        leverage="2.5",
    )
    assert preview["leverage"] == 2.5
    assert Decimal(preview["margin_required_usdt"]) == Decimal(preview["notional_usdt"]) / Decimal("2.5")


def test_quarter_step_leverage_is_rejected():
    with pytest.raises(PaperRiskError, match="leverage_outside_risk_profile"):
        validate_paper_risk_settings({**BASE, "max_leverage": "2.25"}, initial_equity="1000")

@pytest.mark.parametrize(
    ("profile", "leverage", "acknowledged"),
    [
        ("conservative", "1", False),
        ("conservative", "1.5", False),
        ("conservative", "2", False),
        ("aggressive", "5", False),
        ("aggressive", "5.5", False),
        ("high_leverage", "6", True),
        ("high_leverage", "10", True),
    ],
)
def test_supported_leverage_boundaries_are_preserved_by_policy_and_sizing(profile, leverage, acknowledged):
    settings = {
        **BASE,
        "risk_profile": profile,
        "max_leverage": leverage,
        "risk_acknowledged": acknowledged,
    }
    policy = validate_paper_risk_settings(settings, initial_equity="1000")
    assert Decimal(str(policy["max_leverage"])) == Decimal(leverage)

    preview = calculate_paper_position_size(
        settings,
        initial_equity="1000",
        entry_price="100",
        stop_loss="95",
        side="long",
        leverage=leverage,
    )
    assert Decimal(str(preview["leverage"])) == Decimal(leverage)
    assert Decimal(preview["margin_required_usdt"]) == (
        Decimal(preview["notional_usdt"]) / Decimal(leverage)
    )


def test_aggressive_profile_accepts_5_5x_without_high_leverage_acknowledgement():
    settings = {**BASE, "risk_profile": "aggressive", "max_leverage": "5.5"}
    result = validate_paper_risk_settings(settings, initial_equity="1000")
    assert result["max_leverage"] == 5.5
    assert result["risk_acknowledged"] is False

def test_position_size_rejects_notional_below_nobitex_margin_minimum():
    settings = {
        **BASE,
        "allocation_usdt": "0.1",
        "max_margin_per_trade_usdt": "0.1",
        "risk_per_trade_pct": "2",
        "max_concurrent_positions": 1,
    }
    with pytest.raises(PaperRiskError, match="position_below_exchange_minimum"):
        calculate_paper_position_size(
            settings,
            initial_equity="0.1",
            entry_price="100",
            stop_loss="99",
            side="long",
            leverage=1,
            min_notional="0.5",
        )


def test_position_size_accepts_exact_nobitex_margin_minimum():
    settings = {
        **BASE,
        "allocation_usdt": "0.5",
        "max_margin_per_trade_usdt": "0.5",
        "risk_per_trade_pct": "2",
        "max_concurrent_positions": 1,
    }
    preview = calculate_paper_position_size(
        settings,
        initial_equity="0.5",
        entry_price="100",
        stop_loss="99",
        side="long",
        leverage=1,
        min_notional="0.5",
    )
    assert Decimal(preview["notional_usdt"]) == Decimal("0.5")
    assert Decimal(preview["margin_required_usdt"]) == Decimal("0.5")
