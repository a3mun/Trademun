from datetime import datetime, timezone
from decimal import Decimal

import pytest

from services.trading_bot_paper_orderbook import (
    PaperOrderBookError,
    build_paper_orderbook_snapshot,
    simulate_depth_fill,
)


def book_payload():
    return {
        "ok": True,
        "ticker": "BTC-USD",
        "source": "nobitex",
        "best_bid": 99,
        "best_ask": 101,
        "bids": [
            {"price": 99, "quantity": 1},
            {"price": 98, "quantity": 2},
        ],
        "asks": [
            {"price": 101, "quantity": 0.5},
            {"price": 102, "quantity": 1},
        ],
    }


def snapshot():
    return build_paper_orderbook_snapshot(
        "BTC-USD",
        book_payload(),
        observed_at=datetime(2026, 12, 12, 10, tzinfo=timezone.utc),
    )


def test_orderbook_snapshot_normalizes_spread_and_observation_time():
    result = snapshot()
    assert result.source == "nobitex"
    assert result.ticker == "BTC-USD"
    assert result.mid == Decimal("100")
    assert result.spread_pct == Decimal("2")
    assert result.observed_at.tzinfo is not None


@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        (None, "orderbook_unavailable"),
        ({**book_payload(), "source": "bitpin"}, "orderbook_wrong_source"),
        ({**book_payload(), "best_bid": 101}, "crossed_or_inconsistent_orderbook"),
        ({**book_payload(), "bids": []}, "invalid_bids"),
        ({**book_payload(), "asks": [{"price": 100, "quantity": 1}]}, "crossed_or_inconsistent_orderbook"),
    ],
)
def test_invalid_orderbook_snapshots_fail_closed(payload, reason):
    with pytest.raises(PaperOrderBookError, match=reason):
        build_paper_orderbook_snapshot("BTC-USD", payload)


def test_orderbook_snapshot_rejects_naive_observation_time():
    with pytest.raises(PaperOrderBookError, match="timezone_aware_observation_required"):
        build_paper_orderbook_snapshot(
            "BTC-USD", book_payload(), observed_at=datetime(2026, 12, 12, 10)
        )


def test_buy_depth_walk_computes_weighted_average_and_slippage():
    result = simulate_depth_fill(snapshot(), side="buy", quantity="0.75")
    assert result.complete is True
    assert result.filled_quantity == Decimal("0.75")
    assert result.quote_notional == Decimal("76.00")
    assert result.average_price == Decimal("101.3333333333333333333333333")
    assert result.levels_consumed == 2
    assert result.slippage_pct_vs_mid > 0


def test_sell_depth_walk_uses_bids_and_exposes_partial_fill():
    result = simulate_depth_fill(snapshot(), side="sell", quantity="4")
    assert result.filled_quantity == Decimal("3")
    assert result.unfilled_quantity == Decimal("1")
    assert result.complete is False
    assert result.levels_consumed == 2


def test_depth_walk_rejects_invalid_side_and_quantity():
    with pytest.raises(PaperOrderBookError, match="invalid_order_side"):
        simulate_depth_fill(snapshot(), side="short", quantity="1")
    with pytest.raises(PaperOrderBookError, match="invalid_requested_quantity"):
        simulate_depth_fill(snapshot(), side="buy", quantity="NaN")
