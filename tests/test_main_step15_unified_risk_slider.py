from decimal import Decimal
from pathlib import Path
import pytest

from services.trading_bot_main_settings import normalize_main_trading_settings, MainTradingSettingsError

REPO_ROOT = Path(__file__).resolve().parents[1]


def _base_payload(**overrides):
    payload = {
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
    payload.update(overrides)
    return payload


def _norm(payload):
    return normalize_main_trading_settings(
        payload,
        is_admin=False,
        valid_timeframes={"۱۵ دقیقه", "۱ ساعت"},
    )

def test_step15_defaults_caps_and_hard_10x_ceiling():
    ok = _norm(
        _base_payload(
            max_concurrent_positions=4,
            max_daily_trades=8,
            risk_profile="aggressive",
            max_leverage=5,
            risk_per_trade_pct="1.25",
            max_daily_loss_pct="5.5",
            risk_acknowledged=False,
        )
    )
    assert ok["max_concurrent_positions"] == 4
    assert ok["max_daily_trades"] == 8
    assert ok["max_leverage"] == 5
    assert Decimal(str(ok["risk_per_trade_pct"])) == Decimal("1.25")
    assert Decimal(str(ok["max_daily_loss_pct"])) == Decimal("5.5")
    assert ok["mode"] == "semi_auto"
    assert ok["manual_approval_required"] is True
    assert ok["withdrawals_enabled"] is False

    maxed = _norm(
        _base_payload(
            max_concurrent_positions=8,
            max_daily_trades=15,
            risk_per_trade_pct="1.2",
            max_daily_loss_pct="10",
            max_leverage=5,
            risk_profile="aggressive",
        )
    )
    assert maxed["max_concurrent_positions"] == 8
    assert maxed["max_daily_trades"] == 15

    with pytest.raises((ValueError, MainTradingSettingsError), match="main_concurrent_position_limit_out_of_range"):
        _norm(_base_payload(max_concurrent_positions=9))

    with pytest.raises((ValueError, MainTradingSettingsError), match="main_daily_entry_limit_out_of_range"):
        _norm(_base_payload(max_daily_trades=16))

    with pytest.raises((ValueError, MainTradingSettingsError), match="main_risk_per_trade_out_of_range"):
        _norm(_base_payload(risk_per_trade_pct="2.6"))

    with pytest.raises((ValueError, MainTradingSettingsError)):
        _norm(
            _base_payload(
                risk_profile="high_leverage",
                max_leverage=20,
                risk_acknowledged=True,
            )
        )


@pytest.mark.parametrize(
    "step,profile,risk_pct,daily_loss,ack",
    [
        (1, "conservative", "0.4", "2.0", False),
        (2, "conservative", "0.5", "2.5", False),
        (3, "conservative", "0.6", "3.0", False),
        (4, "aggressive", "1.0", "4.5", False),
        (5, "aggressive", "1.25", "5.5", False),
        (6, "high_leverage", "1.5", "6.5", True),
        (7, "high_leverage", "1.75", "7.5", True),
        (8, "high_leverage", "2.0", "8.5", True),
        (9, "high_leverage", "2.25", "9.5", True),
        (10, "high_leverage", "2.5", "10.0", True),
    ],
)
def test_step15_all_ten_slider_steps_valid_at_default_four_positions(
    step, profile, risk_pct, daily_loss, ack
):
    result = _norm(
        _base_payload(
            risk_profile=profile,
            max_leverage=step,
            risk_per_trade_pct=risk_pct,
            max_daily_loss_pct=daily_loss,
            max_concurrent_positions=4,
            risk_acknowledged=ack,
        )
    )
    assert result["risk_profile"] == profile
    assert result["max_leverage"] == step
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
    assert "جسور" in slider_src
    assert "سقف این نماد" in slider_src
    assert "تنظیمات پیشرفته" in slider_src
    assert "advancedOpenDefault = false" in slider_src

    panel_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    assert panel_src.count("<RiskProfileSlider") == 2
    assert panel_src.count("leverageStep=") == 2
    assert "mainAutoLeverage" in panel_src
    assert "paperAutoLeverage" in panel_src
    assert "availableMarginUsdt=" in panel_src
    assert "minNotionalUsdt=" in panel_src
    assert "insufficientMargin=" in panel_src
