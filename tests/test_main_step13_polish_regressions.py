"""Regression tests for Step 13 supervisor fee guard and modal UX polish."""

from __future__ import annotations

from pathlib import Path

import pytest

from services.trading_bot_main_supervisor import (
    MainSupervisorError,
    compute_fee_aware_breakeven_stop,
)


@pytest.mark.parametrize("side", ["long", "short"])
@pytest.mark.parametrize("fee_rate_per_side", ["0.5", "0.75"])
def test_compute_breakeven_stop_rejects_extreme_fee_rate(
    side: str,
    fee_rate_per_side: str,
) -> None:
    with pytest.raises(MainSupervisorError, match="invalid_fee_rate_per_side"):
        compute_fee_aware_breakeven_stop(
            side=side,
            entry_price="100",
            current_stop_price="95" if side == "long" else "105",
            price_step="0.01",
            fee_rate_per_side=fee_rate_per_side,
        )


@pytest.mark.parametrize("price_step", ["0", "-1"])
def test_compute_breakeven_stop_rejects_zero_or_negative_price_step(
    price_step: str,
) -> None:
    with pytest.raises(MainSupervisorError, match="invalid_price_step"):
        compute_fee_aware_breakeven_stop(
            side="long",
            entry_price="100",
            current_stop_price="95",
            price_step=price_step,
            fee_rate_per_side="0.0013",
        )


def test_modal_hides_raw_step2_preflight_dev_label() -> None:
    modal_path = (
        Path(__file__).resolve().parent.parent
        / "frontend"
        / "src"
        / "components"
        / "trading-bot"
        / "MainOrderDryRunModal.tsx"
    )
    content = modal_path.read_text(encoding="utf-8")
    assert "(Step 2 Preflight)" not in content
    assert "data-preflight-key" in content
    assert "\u0686\u06a9\u200c\u0644\u06cc\u0633\u062a \u067e\u06cc\u0634\u200c\u0628\u0631\u0631\u0633\u06cc \u0627\u06cc\u0645\u0646\u06cc" in content
