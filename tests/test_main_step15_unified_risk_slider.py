from decimal import Decimal
from pathlib import Path
import pytest

from services.trading_bot_main_settings import (
    DEFAULT_MAIN_SETTINGS,
    normalize_main_trading_settings,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _base_payload(**overrides):
    payload = dict(DEFAULT_MAIN_SETTINGS)
    payload.update(
        {
            "symbols": ["BTCUSDT"],
            "timeframes": ["15m"],
            "allocation_usdt": "100",
            "max_margin_per_trade_usdt": "10",
            "risk_acknowledged": False,
        }
    )
    payload.update(overrides)
    return payload


def test_step15_defaults_and_caps():
    assert DEFAULT_MAIN_SETTINGS["max_concurrent_positions"] == 4
    assert DEFAULT_MAIN_SETTINGS["max_daily_trades"] == 8
    assert DEFAULT_MAIN_SETTINGS["max_leverage"] == 4
    assert Decimal(str(DEFAULT_MAIN_SETTINGS["risk_per_trade_pct"])) == Decimal("1.5")
    assert Decimal(str(DEFAULT_MAIN_SETTINGS["max_daily_loss_pct"])) == Decimal("6")

    ok = normalize_main_trading_settings(
        _base_payload(
            max_concurrent_positions=8,
            max_daily_trades=15,
            risk_per_trade_pct="1.2",
            max_daily_loss_pct="10",
            max_leverage=4,
            risk_profile="aggressive",
        )
    )
    assert ok["max_concurrent_positions"] == 8
    assert ok["max_daily_trades"] == 15
    assert ok["mode"] == "semi_auto"
    assert ok["manual_approval_required"] is True
    assert ok["withdrawals_enabled"] is False

    with pytest.raises(ValueError, match="main_concurrent_position_limit_out_of_range"):
        normalize_main_trading_settings(_base_payload(max_concurrent_positions=9))

    with pytest.raises(ValueError, match="main_daily_entry_limit_out_of_range"):
        normalize_main_trading_settings(_base_payload(max_daily_trades=16))

    with pytest.raises(ValueError, match="main_risk_per_trade_out_of_range"):
        normalize_main_trading_settings(_base_payload(risk_per_trade_pct="2.6"))


@pytest.mark.parametrize(
    "profile,leverage,risk_pct,daily_loss,ack",
    [
        ("conservative", 3, "0.5", "3", False),
        ("aggressive", 4, "1.5", "6", False),
        ("high_leverage", 10, "2.5", "10", True),
    ],
)
def test_step15_three_risk_profiles_valid_at_default_four_positions(
    profile, leverage, risk_pct, daily_loss, ack
):
    result = normalize_main_trading_settings(
        _base_payload(
            risk_profile=profile,
            max_leverage=leverage,
            risk_per_trade_pct=risk_pct,
            max_daily_loss_pct=daily_loss,
            max_concurrent_positions=4,
            risk_acknowledged=ack,
        )
    )
    assert result["risk_profile"] == profile
    assert result["max_leverage"] == leverage
    assert Decimal(str(result["risk_per_trade_pct"])) == Decimal(risk_pct)
    assert Decimal(str(result["max_daily_loss_pct"])) == Decimal(daily_loss)
    assert Decimal(str(result["risk_per_trade_pct"])) * 4 <= Decimal(str(result["max_daily_loss_pct"]))
    assert result["mode"] == "semi_auto"
    assert result["manual_approval_required"] is True
    assert result["withdrawals_enabled"] is False


def test_step15_margin_shortfall_2_8_vs_3_0_no_rounding_up():
    available = Decimal("2.8")
    required = Decimal("3.0")
    insufficient = required > available
    shortfall = required - available if insufficient else Decimal("0")
    assert insufficient is True
    assert format(available, "f") == "2.8"
    assert format(shortfall, "f") == "0.2"

    router_src = (REPO_ROOT / "api" / "routers" / "trading_bot.py").read_text(encoding="utf-8")
    assert '"available_margin_usdt":' in router_src
    assert '"min_notional_usdt":' in router_src
    assert '"insufficient_margin": insufficient_margin' in router_src
    assert '"margin_shortfall_usdt":' in router_src

    modal_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "MainOrderDryRunModal.tsx"
    ).read_text(encoding="utf-8")
    assert "availableMarginUsdt" in modal_src
    assert "minNotionalUsdt" in modal_src
    assert "hasMarginShortfall" in modal_src
    assert "مارجین آزاد حساب" in modal_src
    assert "موجودی آزاد مارجین کمتر از مارجین موردنیاز این سفارش است" in modal_src
    assert "&& !hasMarginShortfall" in modal_src


def test_step15_unified_risk_slider_ui_contracts():
    slider_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "RiskProfileSlider.tsx"
    ).read_text(encoding="utf-8")
    assert "محتاط" in slider_src
    assert "متعادل" in slider_src
    assert "جسورتر" in slider_src
    assert "تنظیمات پیشرفته" in slider_src
    assert "advancedOpenDefault = false" in slider_src

    panel_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    assert panel_src.count("<RiskProfileSlider") == 2
    assert "mainAutoLeverage" in panel_src
    assert "paperAutoLeverage" in panel_src
    assert "availableMarginUsdt=" in panel_src
    assert "minNotionalUsdt=" in panel_src
    assert "insufficientMargin=" in panel_src
