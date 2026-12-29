from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODAL_PATH = ROOT / "frontend" / "src" / "components" / "trading-bot" / "MainOrderDryRunModal.tsx"
PANEL_PATH = ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"


def test_main_dry_run_modal_is_read_only_and_locked() -> None:
    content = MODAL_PATH.read_text(encoding="utf-8")
    for token in (
        "disabled",
        'aria-disabled="true"',
        "Dry-Run",
        "بدون ارسال سفارش واقعی",
        "تأیید و ارسال سفارش واقعی",
        "اجرای واقعی قفل است",
    ):
        assert token in content, f"Missing expected lock/read-only token: {token}"


def test_main_dry_run_modal_shows_fees_tp_splits_and_preflight_keys() -> None:
    content = MODAL_PATH.read_text(encoding="utf-8")
    for token in (
        "0.13",
        "feeRatePerSidePct * 2",
        "feeRatePerSidePct",
        "TP1",
        "50%",
        "TP2",
        "30%",
        "TP3",
        "20%",
        "liabilityInOrder == 0",
        "account_preflight_passed",
        "order_book_checked",
        "final_risk_checked",
        "ready_for_manual_review",
    ):
        assert token in content, f"Missing expected fee/TP/preflight token: {token}"


def test_main_dry_run_modal_has_zero_order_submission_calls() -> None:
    content = MODAL_PATH.read_text(encoding="utf-8")
    for forbidden in (
        "add_margin_order",
        "/margin/orders/add",
        "/positions/",
        "api.post",
        "axios.post",
        "fetch(",
    ):
        assert forbidden not in content, f"Forbidden order submission token found: {forbidden}"


def test_trading_bot_panel_wires_main_dry_run_modal() -> None:
    content = PANEL_PATH.read_text(encoding="utf-8")
    assert "import MainOrderDryRunModal" in content or "MainOrderDryRunModal" in content
    assert "<MainOrderDryRunModal" in content
    assert "پیش‌نمایش تأیید دستی (Dry-Run)" in content
