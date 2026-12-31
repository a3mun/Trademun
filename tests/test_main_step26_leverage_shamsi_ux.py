import math
from pathlib import Path

from api.routers.trading_bot import _normalize_nobitex_past_position


REPO_ROOT = Path(__file__).resolve().parents[1]


def _clamp_risk_per_trade_pct(risk_per_trade_pct: float, max_daily_loss_pct: float, max_concurrent: int) -> float:
    safe_concurrent = max(1, min(8, int(round(max_concurrent))))
    safe_daily_loss = max(0.5, min(10.0, float(max_daily_loss_pct)))
    max_allowed = math.floor((safe_daily_loss / safe_concurrent) * 100) / 100
    clamped = min(risk_per_trade_pct, max_allowed)
    return max(0.1, round(clamped * 100) / 100)


def test_step26_10x_slider_and_concurrent_positions_never_exceed_10pct_daily_loss():
    presets = [
        (1, 0.4, 2.0),
        (2, 0.5, 2.5),
        (3, 0.6, 3.0),
        (4, 1.0, 4.5),
        (5, 1.25, 5.5),
        (6, 1.5, 6.5),
        (7, 1.75, 7.5),
        (8, 2.0, 8.5),
        (9, 2.25, 9.5),
        (10, 2.5, 10.0),
    ]
    for _step, raw_risk, daily_loss in presets:
        for concurrent in range(1, 9):
            safe_risk = _clamp_risk_per_trade_pct(raw_risk, daily_loss, concurrent)
            assert safe_risk >= 0.1
            assert round(safe_risk * concurrent, 6) <= daily_loss
            assert daily_loss <= 10.0

    # Explicit 10x checks for 4, 5, 8 concurrent positions
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 4) == 2.5
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 5) == 2.0
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 8) == 1.25


def test_step26_nobitex_past_position_includes_opened_at():
    row = {
        "id": 99,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "leverage": "5",
        "openedAt": "2026-12-01T10:00:00Z",
        "closedAt": "2026-12-02T14:30:00Z",
        "status": "closed",
    }
    normalized = _normalize_nobitex_past_position(row)
    assert normalized["opened_at"] == "2026-12-01T10:00:00Z"
    assert normalized["closed_at"] == "2026-12-02T14:30:00Z"


def test_step26_ui_jalali_tehran_clamp_rose_card_and_main_top_save_bar():
    slider_tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "RiskProfileSlider.tsx"
    ).read_text(encoding="utf-8")
    panel_tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")

    assert "export function clampRiskPerTradePct(" in slider_tsx
    assert "maxConcurrentPositions?: number;" in slider_tsx

    assert "clampRiskPerTradePct(" in panel_tsx
    assert "fa-IR-u-ca-persian" in panel_tsx
    assert 'timeZone: "Asia/Tehran"' in panel_tsx
    assert "تاریخ بازشدن" in panel_tsx
    assert "مدت" in panel_tsx
    assert "تاریخ بسته‌شدن" in panel_tsx
    assert "border-rose-500/40 bg-rose-500/10" in panel_tsx
    assert 'data-bot-action="main-settings-top-save"' in panel_tsx


def test_step26_background_scan_worker_flag_isolated_in_paper_api_tests():
    paper_tests = (REPO_ROOT / "tests" / "test_trading_bot_paper_api.py").read_text(encoding="utf-8")
    assert paper_tests.count('"TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED", False') >= 2
