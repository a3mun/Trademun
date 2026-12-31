import math
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _clamp_risk_per_trade_pct(
    risk_per_trade_pct: float,
    max_daily_loss_pct: float,
    max_concurrent: int,
    max_risk_per_trade_pct: float = 2.5,
) -> float:
    safe_concurrent = max(1, min(8, int(round(max_concurrent))))
    safe_daily_loss = max(0.5, min(10.0, float(max_daily_loss_pct)))
    max_allowed = math.floor((safe_daily_loss / safe_concurrent) * 100) / 100
    clamped = min(risk_per_trade_pct, max_allowed, max_risk_per_trade_pct)
    return max(0.1, round(clamped * 100) / 100)


def test_step27_demo_2pct_cap_and_risk_clamping():
    # Step 10x x 4 concurrent positions MUST clamp to <= 2.0% for Demo
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 4, 2.0) == 2.0
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 5, 2.0) == 2.0
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 8, 2.0) == 1.25
    # Main default ceiling stays 2.5%
    assert _clamp_risk_per_trade_pct(2.5, 10.0, 4) == 2.5


def test_step27_demo_risk_validation_and_sliders_clamp_and_round():
    panel_tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")
    slider_tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "RiskProfileSlider.tsx"
    ).read_text(encoding="utf-8")

    assert "maxRiskPerTradePct: number = 2.5" in slider_tsx
    assert "maxRiskPerTradePct={2.0}" in panel_tsx
    assert "const safeRisk = clampRiskPerTradePct(rawRisk, 10, rawPositions, 2.0);" in panel_tsx
    assert "derivedDailyLossPct > 10.0001" in panel_tsx
    assert "risk_per_trade_pct: String(safeRisk)" in panel_tsx
    assert (
        "const positions = Number(e.target.value); const safeRisk = clampRiskPerTradePct(Number(v.risk_per_trade_pct), 10, positions, 2.0);"
        in panel_tsx
    )


def test_step27_demo_save_syncs_full_normalized_baseline_and_numeric_dirty_checks():
    panel_tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "trading-bot" / "TradingBotPanel.tsx"
    ).read_text(encoding="utf-8")

    assert "risk_profile: normalizedSettings.risk_profile," in panel_tsx
    assert "allocation_usdt: normalizedSettings.allocation_usdt," in panel_tsx
    assert (
        'max_margin_per_trade_mode: normalizedSettings.max_margin_per_trade_pct ? "percentage" : "fixed",'
        in panel_tsx
    )
    assert "risk_per_trade_pct: normalizedSettings.risk_per_trade_pct," in panel_tsx
    assert (
        "move_stop_to_breakeven_after_tp1: normalizedSettings.move_stop_to_breakeven_after_tp1,"
        in panel_tsx
    )
    assert (
        "Number(paperRiskDraft.max_daily_loss_pct) !== Number(paperRiskSettings.max_daily_loss_pct)"
        in panel_tsx
    )
    assert (
        "Number((Number(paperExecutionCosts.fee_rate) * 100).toFixed(6))"
        in panel_tsx
    )
