from pathlib import Path

from api.routers.trading_bot import _normalize_nobitex_past_position

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_step18_estimated_pnl_only_when_amount_present():
    # Buy position omitting realized_pnl but providing entry/exit/amount
    buy_row = {
        "id": 1,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "entryPrice": "49000",
        "exitPrice": "50000",
        "filledAmount": "0.002",
        "status": "closed",
    }
    res_buy = _normalize_nobitex_past_position(buy_row)
    assert res_buy["is_estimated_pnl"] is True
    assert res_buy["realized_pnl"] == "2"

    # Sell position omitting realized_pnl
    sell_row = {
        "id": 2,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "sell",
        "entryPrice": "50000",
        "exitPrice": "49000",
        "size": "0.003",
        "status": "closed",
    }
    res_sell = _normalize_nobitex_past_position(sell_row)
    assert res_sell["is_estimated_pnl"] is True
    assert res_sell["realized_pnl"] == "3"

    # Missing amount -> MUST NOT guess PnL
    no_amt = {
        "id": 3,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "entryPrice": "49000",
        "exitPrice": "50000",
        "status": "closed",
    }
    res_no_amt = _normalize_nobitex_past_position(no_amt)
    assert res_no_amt["is_estimated_pnl"] is False
    assert res_no_amt["realized_pnl"] == ""


def test_step18_dashboard_card_shows_both_demo_and_main():
    card_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotDashboardCard.tsx"
    ).read_text(encoding="utf-8")
    assert "5× پیش‌فرض · سقف 10×" in card_src
    assert "4/8 هم‌زمان" in card_src
    assert "8/15 روزانه" in card_src
    assert "15m / 1h" in card_src
    assert "دمو" in card_src
    assert "اصلی (نوبیتکس)" in card_src


def test_step18_tab_guard_trade_history_controls_and_svg_strip():
    panel_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    assert "pendingTabSwitch" in panel_src
    assert "requestBotTabSwitch" in panel_src
    assert "تغییرات ذخیره‌نشده دارید" in panel_src
    assert "ذخیره و ادامه" in panel_src
    assert "نادیده گرفتن تغییرات" in panel_src
    assert "tradeHistoryFilter" in panel_src
    assert "selectedTradeIds" in panel_src
    assert "جمع سود/زیان انتخابی" in panel_src
    assert "is_estimated_pnl" in panel_src
    assert '["۱۵ دقیقه", "۱ ساعت"]' in panel_src
