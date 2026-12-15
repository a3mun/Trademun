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


def test_position_preview_rejects_fractional_leverage():
    with pytest.raises(PaperRiskError, match="invalid_leverage"):
        calculate_paper_position_size(
            BASE, initial_equity="1000", entry_price="100",
            stop_loss="95", side="long", leverage="2.5",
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


def test_margin_percentage_is_calculated_from_bot_allocation():
    settings = {**BASE, "allocation_usdt": "1000", "max_margin_per_trade_pct": "10"}
    normalized = validate_paper_risk_settings(settings, initial_equity="1000")
    assert normalized["max_margin_per_trade_pct"] == "10"
    assert Decimal(normalized["max_margin_per_trade_usdt"]) == Decimal("100")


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

def test_small_account_position_size_respects_risk_before_margin_cap():
    settings = {
        **BASE,
        "allocation_usdt": "10",
        "max_margin_per_trade_usdt": "1",
        "risk_per_trade_pct": "0.5",
        "max_daily_loss_pct": "3",
        "max_concurrent_positions": 5,
        "max_leverage": 3,
    }
    tight_stop = calculate_paper_position_size(
        settings,
        initial_equity="10",
        entry_price="100",
        stop_loss="95",
        side="long",
        leverage=3,
    )
    wider_stop = calculate_paper_position_size(
        settings,
        initial_equity="10",
        entry_price="100",
        stop_loss="92.5",
        side="long",
        leverage=3,
    )

    # 0.5% of 10 USDT is 0.05 USDT risk. The risk cap, not the
    # 1 USDT margin ceiling, determines the actual position size.
    assert Decimal(tight_stop["risk_budget_usdt"]) == Decimal("0.05")
    assert Decimal(tight_stop["notional_usdt"]) == Decimal("1")
    assert Decimal(tight_stop["margin_required_usdt"]) == Decimal("0.3333333333333333333333333333")
    assert Decimal(wider_stop["notional_usdt"]) == Decimal("0.6666666666666666666666666667")
    assert Decimal(wider_stop["margin_required_usdt"]) < Decimal("0.23")
    assert Decimal(tight_stop["estimated_stop_loss_usdt"]) <= Decimal("0.05")
    assert Decimal(wider_stop["estimated_stop_loss_usdt"]) <= Decimal("0.05")
