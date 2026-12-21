from decimal import Decimal

from services.trading_bot_profit_targets import (
    TP_FRACTIONS,
    weighted_gross_rr,
    weighted_net_rr,
)


def test_weighted_gross_rr_matches_50_30_20_partial_exit_plan():
    candidate = {
        "direction": "long",
        "price": "100",
        "stop_loss": "95",
        "take_profit_levels": {"tp1": "104", "tp2": "108", "tp3": "112"},
    }
    assert TP_FRACTIONS == (
        Decimal("0.5"), Decimal("0.3"), Decimal("0.2")
    )
    assert weighted_gross_rr(candidate) == Decimal("1.36")


def test_weighted_net_rr_accounts_for_both_side_fees_and_adverse_slippage():
    result = weighted_net_rr(
        entry_price="100",
        stop_loss="95",
        direction="long",
        take_profit_levels=(
            (Decimal("104"), TP_FRACTIONS[0]),
            (Decimal("108"), TP_FRACTIONS[1]),
            (Decimal("112"), TP_FRACTIONS[2]),
        ),
        fee_rate="0.0013",
        entry_slippage_rate="0",
        exit_slippage_rate="0.0005",
    )
    assert result is not None
    assert result < Decimal("1.36")
    assert result > 0


def test_weighted_net_rr_rejects_ladder_when_costs_exceed_weighted_reward():
    result = weighted_net_rr(
        entry_price="100",
        stop_loss="99.5",
        direction="long",
        take_profit_levels=(
            (Decimal("100.1"), TP_FRACTIONS[0]),
            (Decimal("100.2"), TP_FRACTIONS[1]),
            (Decimal("100.3"), TP_FRACTIONS[2]),
        ),
        fee_rate="0.01",
        entry_slippage_rate="0",
        exit_slippage_rate="0.001",
    )
    assert result is not None
    assert result <= 0


def test_weighted_net_rr_handles_short_positions_symmetrically():
    result = weighted_net_rr(
        entry_price="100",
        stop_loss="105",
        direction="short",
        take_profit_levels=(
            (Decimal("96"), TP_FRACTIONS[0]),
            (Decimal("92"), TP_FRACTIONS[1]),
            (Decimal("88"), TP_FRACTIONS[2]),
        ),
        fee_rate="0.0013",
        entry_slippage_rate="0",
        exit_slippage_rate="0.0005",
    )
    assert result is not None
    assert result > 0
