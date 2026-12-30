from pathlib import Path

from api.routers.trading_bot import (
    _normalize_nobitex_past_position,
    is_main_new_entries_paused,
    set_main_new_entries_paused,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_step19_admin_emergency_pause_toggle_and_default_false():
    previous = is_main_new_entries_paused()
    try:
        assert set_main_new_entries_paused(False) is False
        assert is_main_new_entries_paused() is False
        assert set_main_new_entries_paused(True) is True
        assert is_main_new_entries_paused() is True
    finally:
        set_main_new_entries_paused(previous)

    router_src = (REPO_ROOT / "api" / "routers" / "trading_bot.py").read_text(encoding="utf-8")
    assert '@router.get("/admin/emergency-pause")' in router_src
    assert '@router.post("/admin/emergency-pause")' in router_src
    assert "Depends(require_admin)" in router_src
    assert "main_new_entries_paused_by_admin" in router_src
    assert "status_code=423" in router_src


def test_step19_nobitex_margin_position_extended_keys():
    row = {
        "id": 909,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "leverage": "5",
        "averagePrice": "49005.02",
        "settlementPrice": "49500.00",
        "totalVolume": "0.004",
        "gain": "1.98",
        "status": "closed",
    }
    mapped = _normalize_nobitex_past_position(row)
    assert mapped["entry_price"] == "49005.02"
    assert mapped["exit_price"] == "49500.00"
    assert mapped["amount"] == "0.004"
    assert mapped["realized_pnl"] == "1.98"
    assert mapped["is_estimated_pnl"] is False


def test_step19_ui_contracts_dirty_guard_grid_save_30d_wallet_admin():
    panel_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    assert "demoDirty" in panel_src
    assert "mainDirty" in panel_src
    assert "grid-cols-2" in panel_src
    assert "lg:grid-cols-4" in panel_src
    assert "30 روز اخیر" in panel_src
    assert "موجودی واقعی کیف پول نوبیتکس" in panel_src
    assert "جدا از موجودی دمو" in panel_src
    assert 'activeBotView === "settings"' in panel_src

    card_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotDashboardCard.tsx"
    ).read_text(encoding="utf-8")
    assert "دمو" in card_src
    assert "اصلی (نوبیتکس)" in card_src
    assert "#d6ad60" in card_src

    admin_src = (
        REPO_ROOT / "frontend" / "src" / "components" / "admin" / "TradingBotDiagnosticsPanel.tsx"
    ).read_text(encoding="utf-8")
    assert "توقف اضطراری ورودی‌های جدید" in admin_src
    assert "از سرگیری ورودی‌های جدید" in admin_src
    assert "/trading-bot/admin/emergency-pause" in admin_src
    assert "موقعیت‌های باز فعلی بسته یا رها نمی‌شوند." in admin_src
