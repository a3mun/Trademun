from pathlib import Path
import pytest

from api.routers.trading_bot import _normalize_nobitex_past_position
from services.trading_bot_main_settings import (
    MainTradingSettingsError,
    normalize_main_trading_settings,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_step20_auto_leverage_persists_in_main_settings():
    base = {
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "100",
        "risk_per_trade_pct": "1.25",
        "max_daily_loss_pct": "5.5",
        "max_concurrent_positions": 4,
        "max_daily_trades": 8,
        "max_leverage": 5,
        "risk_profile": "aggressive",
        "risk_acknowledged": False,
        "fee_rate": "0.0013",
        "slippage_rate": "0.0005",
        "symbols": ["BTCUSDT"],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "both",
        "analysis_risk_profile": "conservative",
        "move_stop_to_breakeven_after_tp1": True,
        "manual_approval_required": True,
    }
    res_default = normalize_main_trading_settings(
        base, is_admin=False, valid_timeframes={"۱۵ دقیقه", "۱ ساعت"}
    )
    assert res_default["auto_leverage"] is False

    res_true = normalize_main_trading_settings(
        {**base, "auto_leverage": True},
        is_admin=False,
        valid_timeframes={"۱۵ دقیقه", "۱ ساعت"},
    )
    assert res_true["auto_leverage"] is True

    with pytest.raises(MainTradingSettingsError, match="invalid_main_auto_leverage_setting"):
        normalize_main_trading_settings(
            {**base, "auto_leverage": "yes"},
            is_admin=False,
            valid_timeframes={"۱۵ دقیقه", "۱ ساعت"},
        )


def test_step20_collateral_leverage_estimated_pnl_and_total_gain():
    row_gain = {
        "id": 301,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "leverage": "5",
        "entryPrice": "49000",
        "exitPrice": "49500",
        "totalVolume": "0.002",
        "totalGain": "1.0",
        "status": "closed",
        "closedAt": "2026-12-29T18:30:00Z",
    }
    mapped_gain = _normalize_nobitex_past_position(row_gain)
    assert mapped_gain["realized_pnl"] == "1.0"
    assert mapped_gain["amount"] == "0.002"
    assert mapped_gain["is_estimated_pnl"] is False
    assert mapped_gain["closed_at"] == "2026-12-29T18:30:00Z"

    # Real Nobitex row omitting amount & pnl, providing collateral + leverage + entry/exit
    row_est = {
        "id": 302,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "leverage": "5",
        "collateral": "10",
        "entryPrice": "50000",
        "exitPrice": "51000",
        "status": "closed",
    }
    mapped_est = _normalize_nobitex_past_position(row_est)
    # notional = 10 * 5 = 50 -> qty = 50 / 50000 = 0.001 -> PnL = (51000 - 50000) * 0.001 = 1
    assert mapped_est["amount"] == ""
    assert mapped_est["realized_pnl"] == "1"
    assert mapped_est["is_estimated_pnl"] is True


def test_step20_no_duplicate_wallet_strip_closed_at_grid_and_no_main_leak():
    panel_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    assert "موجودی واقعی کیف پول نوبیتکس (آزاد)" not in panel_src
    assert "lg:grid-cols-4" in panel_src
    assert "هنوز معامله بسته‌شده‌ای ثبت نشده" in panel_src
    assert "تاریخ بسته‌شدن" in panel_src
    assert "trade.closed_at" in panel_src
    assert "odd:bg-white/[0.015]" in panel_src

    card_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotDashboardCard.tsx"
    ).read_text(encoding="utf-8")
    assert "موجودی نوبیتکس:" in card_src
    assert "margin_active_usdt" in card_src
