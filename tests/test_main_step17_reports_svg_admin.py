from pathlib import Path

from api.routers.trading_bot import _normalize_nobitex_past_position

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_step17_normalize_nobitex_past_position_volume_and_pnl():
    row_filled = {
        "id": 101,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "leverage": 5,
        "entryPrice": "49005.02",
        "exitPrice": "48690",
        "filledAmount": "0.0025",
        "realizedPnl": "-0.78",
        "status": "closed",
    }
    mapped = _normalize_nobitex_past_position(row_filled)
    assert mapped["symbol"] == "BTCUSDT"
    assert mapped["side"] == "buy"
    assert mapped["amount"] == "0.0025"
    assert mapped["realized_pnl"] == "-0.78"
    assert mapped["status"] == "closed"

    row_alt = {
        "position_id": "202",
        "market": "XAUTUSDT",
        "side": "sell",
        "leverage": "10",
        "openPrice": "2650.5",
        "closePrice": "2630.0",
        "size": "0.1",
        "netProfit": "2.05",
        "status": "liquidated",
    }
    mapped_alt = _normalize_nobitex_past_position(row_alt)
    assert mapped_alt["symbol"] == "XAUTUSDT"
    assert mapped_alt["entry_price"] == "2650.5"
    assert mapped_alt["exit_price"] == "2630.0"
    assert mapped_alt["amount"] == "0.1"
    assert mapped_alt["realized_pnl"] == "2.05"
    assert mapped_alt["status"] == "liquidated"

    row_blank = {"srcCurrency": "btc", "dstCurrency": "usdt", "side": "buy", "status": "closed"}
    mapped_blank = _normalize_nobitex_past_position(row_blank)
    assert mapped_blank["amount"] == ""
    assert mapped_blank["realized_pnl"] == ""


def test_step17_trade_history_dedupe_save_advanced_and_auto_leverage_dirty():
    panel_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    assert "formatNobitexPositionStatus" in panel_src
    assert "XAUTTETHER" in panel_src
    assert "بسته‌شده" in panel_src
    assert "لیکوییدشده" in panel_src
    assert "LockedFloatingLeverageOption" not in panel_src
    assert panel_src.count("onSaveAdvanced=") == 2
    assert "mainAutoLeverageDirty" in panel_src
    assert "paperAutoLeverageDirty" in panel_src
    assert "trademun_main_auto_leverage" in panel_src
    assert "trademun_paper_auto_leverage" in panel_src

    slider_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "RiskProfileSlider.tsx"
    ).read_text(encoding="utf-8")
    assert "تأیید و ذخیره تنظیمات پیشرفته" in slider_src
    assert "onSaveAdvanced" in slider_src


def test_step17_overview_inline_svg_dashboard_card_and_admin_refresh():
    overview_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotOverview.tsx"
    ).read_text(encoding="utf-8")
    assert "<svg" in overview_src
    assert "<polyline" in overview_src
    assert "<circle" in overview_src
    assert "#d6ad60" in overview_src
    assert "5.5%" in overview_src
    assert "15m / 1h" in overview_src

    card_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotDashboardCard.tsx"
    ).read_text(encoding="utf-8")
    assert "text-sky-300" not in card_src
    assert "#d6ad60" in card_src
    assert "5× پیش‌فرض · سقف 10×" in card_src
    assert "4/8 هم‌زمان" in card_src
    assert "8/15 روزانه" in card_src
    assert "15m / 1h" in card_src
    assert "نیمه‌خودکار با تأیید دستی" in card_src

    admin_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "admin" / "TradingBotDiagnosticsPanel.tsx"
    ).read_text(encoding="utf-8")
    assert "TRADEMUN_LIVE_SEMI_AUTO_ENABLED" in admin_src
    assert "withdrawals_enabled=False" in admin_src
    assert "semi_auto" in admin_src
    assert "10×" in admin_src
    assert "15m / 1h" in admin_src
