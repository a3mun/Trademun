from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from api.models import User
from services import trading_bot_paper_worker as paper_worker
from services.trading_bot_paper_orderbook import (
    _can_final_tp_settle_remaining,
    build_paper_orderbook_snapshot,
    evaluate_nobitex_quote_exit,
)
from services.trading_bot_paper_persistence import create_paper_session


def _quote_snapshot(*, bids, asks):
    payload = {
        "ok": True,
        "ticker": "BTC-USD",
        "source": "nobitex",
        "best_bid": bids[0]["price"],
        "best_ask": asks[0]["price"],
        "bids": bids,
        "asks": asks,
    }
    return build_paper_orderbook_snapshot(
        "BTC-USD",
        payload,
        observed_at=datetime(2026, 12, 18, 10, tzinfo=timezone.utc),
    )


def test_final_tp_can_settle_after_single_sub_minimum_prior_leg():
    targets = ((Decimal("105"), Decimal("0.5")), (Decimal("110"), Decimal("0.5")))

    assert (
        _can_final_tp_settle_remaining(
            targets,
            index=1,
            executed_targets=set(),
            original_quantity=Decimal("0.004"),
            remaining_quantity=Decimal("0.004"),
            quantity_step=Decimal("0.0001"),
            min_notional=Decimal("0.5"),
        )
        is False
    )
    assert (
        _can_final_tp_settle_remaining(
            targets,
            index=1,
            executed_targets=set(),
            original_quantity=Decimal("0.02"),
            remaining_quantity=Decimal("0.02"),
            quantity_step=Decimal("0.0001"),
            min_notional=Decimal("0.5"),
        )
        is False
    )
    three_targets = ((Decimal("105"), Decimal("0.3")), (Decimal("108"), Decimal("0.3")), (Decimal("110"), Decimal("0.4")))
    assert _can_final_tp_settle_remaining(three_targets, index=2, executed_targets=set(), original_quantity=Decimal("0.004"), remaining_quantity=Decimal("0.004"), quantity_step=Decimal("0.0001"), min_notional=Decimal("0.5")) is True
    

def test_quote_exit_skips_empty_tp1_depth_and_fills_tp2():
    book = _quote_snapshot(
        bids=[{"price": "111", "quantity": "1"}],
        asks=[{"price": "112", "quantity": "1"}],
    )
    result = evaluate_nobitex_quote_exit(
        book,
        side="long",
        remaining_quantity="1",
        original_quantity="1",
        stop_loss="95",
        take_profits=[("115", "0.5"), ("110", "0.5")],
        last_trade_price="115",
    )
    assert result.reason == "take_profit"
    assert result.target_index == 1
    assert result.blocked is False
    assert result.depth_fill is not None
    assert result.depth_fill.filled_quantity == Decimal("0.5")


@pytest.mark.parametrize(
    ("side", "trade", "stop", "bids", "asks", "tp", "expected_side"),
    [
        (
            "long",
            "94",
            "95",
            [{"price": "94", "quantity": "1"}],
            [{"price": "95", "quantity": "1"}],
            "110",
            "sell",
        ),
        (
            "short",
            "106",
            "105",
            [{"price": "105", "quantity": "1"}],
            [{"price": "106", "quantity": "1"}],
            "90",
            "buy",
        ),
    ],
)
def test_quote_exit_stops_reliably_for_long_and_short(
    side, trade, stop, bids, asks, tp, expected_side
):
    book = _quote_snapshot(bids=bids, asks=asks)
    result = evaluate_nobitex_quote_exit(
        book,
        side=side,
        remaining_quantity="1",
        original_quantity="1",
        stop_loss=stop,
        take_profits=[(tp, "1")],
        last_trade_price=trade,
    )
    assert result.reason == "stop_loss"
    assert result.blocked is False
    assert result.depth_fill is not None
    assert result.depth_fill.side == expected_side
    assert result.depth_fill.filled_quantity > Decimal("0")


def test_select_quote_worker_sessions_scoped_call_does_not_advance_global_cursor():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    previous_cursor = paper_worker._quote_worker_session_cursor
    try:
        with Session(engine) as db:
            db.add(User(id=901, phone="09120000901", is_active=True))
            db.commit()
            paper = create_paper_session(
                db,
                user_id=901,
                initial_equity="1000",
                config={
                    "mode": "paper",
                    "execution_authorized": False,
                    "paper_execution_costs": {
                        "fee_rate": "0.001",
                        "exit_slippage_rate": "0.001",
                        "renewal_fee_per_candle": "0",
                        "cost_source": "user_estimate",
                        "user_confirmed": True,
                    },
                },
            )
            paper_worker._quote_worker_session_cursor = 0
            selected = paper_worker._select_quote_worker_sessions(
                db,
                max_sessions=10,
                session_ids=[paper.id],
            )
            assert [row.id for row in selected] == [paper.id]
            assert paper_worker._quote_worker_session_cursor == 0
    finally:
        paper_worker._quote_worker_session_cursor = previous_cursor
        engine.dispose()
