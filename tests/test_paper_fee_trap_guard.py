from decimal import Decimal
from pathlib import Path

from services.trading_bot_profit_targets import TP_FRACTIONS, weighted_net_rr


def test_weighted_net_rr_positive_after_round_trip_fees() -> None:
    rr = weighted_net_rr(
        entry_price=Decimal("100"),
        stop_loss=Decimal("98"),
        direction="long",
        take_profit_levels=(
            (Decimal("101"), TP_FRACTIONS[0]),
            (Decimal("102"), TP_FRACTIONS[1]),
            (Decimal("104"), TP_FRACTIONS[2]),
        ),
        fee_rate=Decimal("0.0013"),
    )
    assert isinstance(rr, Decimal)
    assert rr > 0


def test_weighted_net_rr_blocks_fee_trap_when_tp1_under_round_trip_fees() -> None:
    rr = weighted_net_rr(
        entry_price=Decimal("100"),
        stop_loss=Decimal("98"),
        direction="long",
        take_profit_levels=(
            (Decimal("100.2"), TP_FRACTIONS[0]),
            (Decimal("101.0"), TP_FRACTIONS[1]),
            (Decimal("102.0"), TP_FRACTIONS[2]),
        ),
        fee_rate=Decimal("0.0013"),
    )
    assert rr is None


def test_auto_worker_skips_fee_trapped_candidates() -> None:
    source = Path("services/trading_bot_paper_auto_worker.py").read_text(encoding="utf-8")
    assert '"paper_tp_ladder_net_reward_not_positive"' in source
