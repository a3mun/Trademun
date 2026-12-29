from pathlib import Path

PANEL = Path(__file__).resolve().parents[1] / "frontend/src/components/trading-bot/TradingBotPanel.tsx"

def test_trading_bot_panel_fetches_gate_status_read_only() -> None:
    text = PANEL.read_text(encoding="utf-8")
    assert "/trading-bot/main/gate-status" in text
    assert "api.get" in text

def test_trading_bot_panel_displays_truthful_gate_status_labels() -> None:
    text = PANEL.read_text(encoding="utf-8")
    for token in ("execution_authorized", "live_orders_enabled", "withdrawals_enabled", "trade_allowlist_locked", "مجوز اجرا", "سفارش واقعی", "برداشت", "نیمه‌خودکار + تأیید دستی", "allowlist"):
        assert token in text

def test_trading_bot_panel_has_no_direct_nobitex_write_calls() -> None:
    text = PANEL.read_text(encoding="utf-8")
    for forbidden in ("add_margin_order", "/margin/orders/add", "close_position", "cancel_order"):
        assert forbidden not in text
