from decimal import Decimal

import pytest

from services.trading_bot_main_settings import (
    MainTradingSettingsError,
    normalize_main_trading_settings,
)


BASE = {
    "allocation_usdt": "1000",
    "max_margin_per_trade_usdt": "100",
    "risk_per_trade_pct": "1",
    "max_daily_loss_pct": "3",
    "max_concurrent_positions": 2,
    "max_daily_trades": 5,
    "max_leverage": 3,
    "risk_profile": "conservative",
    "risk_acknowledged": False,
    "fee_rate": "0.0013",
    "slippage_rate": "0.0005",
    "symbols": ["BTCUSDT", "ETHUSDT"],
    "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
    "direction": "both",
    "analysis_risk_profile": "conservative",
    "move_stop_to_breakeven_after_tp1": True,
    "manual_approval_required": True,
}


def normalize(payload=BASE, *, admin=False):
    return normalize_main_trading_settings(
        payload, is_admin=admin, valid_timeframes={"۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "۴ ساعت", "روزانه"}
    )


def test_main_settings_accept_up_to_three_supported_timeframes():
    result = normalize({**BASE, "timeframes": ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه"]})
    assert result["timeframes"] == ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه"]


def test_main_settings_reject_more_than_three_timeframes():
    with pytest.raises(MainTradingSettingsError, match="invalid_main_timeframes"):
        normalize({**BASE, "timeframes": ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت"]})


def test_main_settings_match_demo_symbol_and_scan_workload_limits():
    ten_symbols = [f"COIN{i}USDT" for i in range(10)]
    result = normalize({**BASE, "symbols": ten_symbols, "timeframes": ["۵ دقیقه", "۱۵ دقیقه", "۱ ساعت"]})
    assert len(result["symbols"]) == 10
    with pytest.raises(MainTradingSettingsError, match="invalid_main_symbols"):
        normalize({**BASE, "symbols": ten_symbols + ["EXTRAUSDT"]})


def test_main_margin_percentage_is_calculated_from_allocated_capital():
    result = normalize({**BASE, "max_margin_per_trade_mode": "percentage", "max_margin_per_trade_pct": "15"})
    assert Decimal(result["max_margin_per_trade_usdt"]) == Decimal("150")
    assert result["max_margin_per_trade_mode"] == "percentage"
    assert result["max_margin_per_trade_pct"] == "15"
    with pytest.raises(MainTradingSettingsError, match="main_margin_percentage_out_of_range"):
        normalize({**BASE, "max_margin_per_trade_mode": "percentage", "max_margin_per_trade_pct": "100.1"})


def test_main_settings_are_separate_and_never_authorize_execution():
    result = normalize()
    assert result["mode"] == "semi_auto"
    assert result["manual_approval_required"] is True
    assert result["live_orders_enabled"] is False
    assert result["withdrawals_enabled"] is False
    assert result["execution_authorized"] is False


@pytest.mark.parametrize(
    ("updates", "error"),
    [
        ({"manual_approval_required": False}, "manual_order_approval_must_remain_enabled"),
        ({"max_margin_per_trade_usdt": "1001"}, "main_margin_exceeds_allocation"),
        ({"max_leverage": 11}, "main_leverage_limit_out_of_range"),
        ({"max_concurrent_positions": 9}, "main_concurrent_position_limit_out_of_range"),
        ({"max_concurrent_positions": 11}, "main_concurrent_position_limit_out_of_range"),
        ({"max_daily_trades": 16}, "main_daily_entry_limit_out_of_range"),
        ({"max_daily_trades": 21}, "main_daily_entry_limit_out_of_range"),
        ({"risk_per_trade_pct": "2", "max_concurrent_positions": 2, "max_daily_loss_pct": "3"}, "main_aggregate_risk_exceeds_daily_loss"),
        ({"fee_rate": "NaN"}, "invalid_fee_rate"),
        ({"slippage_rate": "-0.01"}, "invalid_slippage_rate"),
        ({"symbols": ["BTCUSDT", "BTCUSDT"]}, "invalid_main_symbols"),
        ({"timeframes": ["۲ دقیقه"]}, "invalid_main_timeframes"),
        ({"timeframes": ["۱ دقیقه"]}, "invalid_main_timeframes"),
        ({"timeframes": ["روزانه"]}, "invalid_main_timeframes"),
        ({"timeframes": ["۴ ساعت"]}, "invalid_main_timeframes"),
    ],
)
def test_main_settings_fail_closed(updates, error):
    with pytest.raises(MainTradingSettingsError, match=error):
        normalize({**BASE, **updates})


def test_main_risk_per_trade_matches_demo_ceiling():
    result = normalize({**BASE, "risk_per_trade_pct": "2", "max_concurrent_positions": 2, "max_daily_loss_pct": "4"})
    assert result["risk_per_trade_pct"] == "2"
    with pytest.raises(MainTradingSettingsError, match="main_risk_per_trade_out_of_range"):
        normalize({**BASE, "risk_per_trade_pct": "2.6", "max_daily_loss_pct": "10", "max_concurrent_positions": 1})


def test_account_limits_are_uniform_for_all_roles():
    payload = {**BASE, "risk_per_trade_pct": "1.0", "max_daily_loss_pct": "10", "max_concurrent_positions": 8, "max_daily_trades": 15, "max_leverage": 10, "risk_profile": "high_leverage", "risk_acknowledged": True}
    regular = normalize(payload, admin=False)
    admin = normalize(payload, admin=True)
    assert regular["max_concurrent_positions"] == admin["max_concurrent_positions"] == 8
    assert regular["max_daily_trades"] == admin["max_daily_trades"] == 15
    assert regular["max_leverage"] == admin["max_leverage"] == 10
    with pytest.raises(MainTradingSettingsError, match="main_concurrent_position_limit_out_of_range"):
        normalize({**payload, "max_concurrent_positions": 9}, admin=True)


def test_main_settings_reject_boolean_leverage():
    with pytest.raises(MainTradingSettingsError, match="invalid_max_leverage"):
        normalize({**BASE, "max_leverage": True})


def test_main_analysis_profile_defaults_to_demo_aggressive():
    payload = {key: value for key, value in BASE.items() if key != "analysis_risk_profile"}
    result = normalize(payload)
    assert result["analysis_risk_profile"] == "aggressive"


def test_main_analysis_profile_is_validated_and_stored_separately():
    result = normalize({**BASE, "analysis_risk_profile": "aggressive"})
    assert result["analysis_risk_profile"] == "aggressive"
    with pytest.raises(MainTradingSettingsError, match="invalid_main_analysis_risk_profile"):
        normalize({**BASE, "analysis_risk_profile": "high_leverage"})



def test_main_risk_profile_matches_demo_leverage_bands():
    conservative = normalize({**BASE, "max_leverage": 3, "risk_profile": "conservative"})
    aggressive = normalize({**BASE, "max_leverage": 5, "risk_profile": "aggressive"})
    high = normalize({**BASE, "max_leverage": 10, "risk_profile": "high_leverage", "risk_acknowledged": True})
    assert conservative["risk_profile"] == "conservative"
    assert aggressive["risk_profile"] == "aggressive"
    assert high["risk_profile"] == "high_leverage"
    assert high["risk_acknowledged"] is True


def test_legacy_main_settings_infer_profile_without_silently_approving_high_leverage():
    aggressive = normalize({**BASE, "max_leverage": 5, "risk_profile": None})
    assert aggressive["risk_profile"] == "aggressive"
    with pytest.raises(MainTradingSettingsError, match="main_high_leverage_acknowledgement_required"):
        normalize({**BASE, "max_leverage": 10, "risk_profile": None})
    high = normalize({**BASE, "max_leverage": 10, "risk_profile": None, "risk_acknowledged": True})
    assert high["risk_profile"] == "high_leverage"


def test_main_high_leverage_requires_explicit_acknowledgement():
    with pytest.raises(MainTradingSettingsError, match="main_high_leverage_acknowledgement_required"):
        normalize({**BASE, "max_leverage": 6, "risk_profile": "high_leverage"})
    with pytest.raises(MainTradingSettingsError, match="main_leverage_outside_risk_profile"):
        normalize({**BASE, "max_leverage": 4, "risk_profile": "conservative"})
    with pytest.raises(MainTradingSettingsError, match="main_leverage_outside_risk_profile"):
        normalize({**BASE, "max_leverage": 6, "risk_profile": "aggressive"})


def test_main_break_even_setting_is_strict_boolean():
    assert normalize({**BASE, "move_stop_to_breakeven_after_tp1": False})["move_stop_to_breakeven_after_tp1"] is False
    with pytest.raises(MainTradingSettingsError, match="invalid_main_breakeven_setting"):
        normalize({**BASE, "move_stop_to_breakeven_after_tp1": 1})


def test_main_settings_accept_half_step_leverage_and_reject_quarter_steps():
    result = normalize({**BASE, "max_leverage": "2.5", "risk_profile": "conservative"})
    assert result["max_leverage"] == 2.5

    with pytest.raises(MainTradingSettingsError, match="main_leverage_half_step_required"):
        normalize({**BASE, "max_leverage": "2.25", "risk_profile": "conservative"})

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
def test_main_settings_preserve_supported_leverage_boundaries(profile, leverage, acknowledged):
    result = normalize({
        **BASE,
        "risk_profile": profile,
        "max_leverage": leverage,
        "risk_acknowledged": acknowledged,
    })
    assert Decimal(str(result["max_leverage"])) == Decimal(leverage)
    assert result["execution_authorized"] is False


def test_main_aggressive_profile_accepts_5_5x():
    result = normalize({**BASE, "max_leverage": "5.5", "risk_profile": "aggressive"})
    assert result["max_leverage"] == 5.5
