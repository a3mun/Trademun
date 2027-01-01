from datetime import datetime, timezone
from decimal import Decimal

import pytest

from services.trading_bot_paper_orderbook import (
    PaperOrderBookError,
    build_paper_orderbook_snapshot,
    simulate_depth_fill,
    evaluate_nobitex_quote_exit,
)


def book_payload():
    return {
        "ok": True,
        "ticker": "BTC-USD",
        "source": "nobitex",
        "best_bid": 99,
        "best_ask": 101,
        "last_trade_price": "100.25",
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
    assert result.last_trade_price == Decimal("100.25")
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



def quote_snapshot(*, bids, asks):
    best_bid = bids[0]["price"]
    best_ask = asks[0]["price"]
    payload = {
        "ok": True, "ticker": "BTC-USD", "source": "nobitex",
        "best_bid": best_bid, "best_ask": best_ask,
        "bids": bids, "asks": asks,
    }
    return build_paper_orderbook_snapshot(
        "BTC-USD", payload,
        observed_at=datetime(2026, 12, 18, 10, tzinfo=timezone.utc),
    )


def test_long_quote_take_profit_only_consumes_bid_depth_at_or_above_target():
    book = quote_snapshot(
        bids=[{"price": 106, "quantity": "0.2"}, {"price": 104, "quantity": "2"}],
        asks=[{"price": 107, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity="1", original_quantity="1",
        stop_loss="95", take_profits=[("105", ".5"), ("110", ".5")],
        last_trade_price="106",
    )
    assert result.reason == "take_profit"
    assert result.target_index == 0
    assert result.blocked is False
    assert result.depth_fill is not None
    assert result.depth_fill.complete is False
    assert result.depth_fill.filled_quantity == Decimal("0.2")
    assert result.depth_fill.unfilled_quantity == Decimal("0.3")


def test_short_quote_take_profit_only_consumes_ask_depth_at_or_below_target():
    book = quote_snapshot(
        bids=[{"price": 93, "quantity": "2"}],
        asks=[{"price": 94, "quantity": "0.25"}, {"price": 96, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="short", remaining_quantity="1", original_quantity="1",
        stop_loss="105", take_profits=[("95", ".5"), ("90", ".5")],
        last_trade_price="94",
    )
    assert result.reason == "take_profit"
    assert result.target_index == 0
    assert result.blocked is False
    assert result.depth_fill is not None
    assert result.depth_fill.complete is False
    assert result.depth_fill.filled_quantity == Decimal("0.25")
    assert result.depth_fill.unfilled_quantity == Decimal("0.25")


@pytest.mark.parametrize(
    ("side", "trade", "stop", "bids", "asks", "expected_side"),
    [
        ("long", "94", "95", [{"price": 94, "quantity": ".4"}], [{"price": 95, "quantity": "2"}], "sell"),
        ("short", "106", "105", [{"price": 105, "quantity": "2"}], [{"price": 106, "quantity": ".3"}], "buy"),
    ],
)
def test_quote_stop_uses_executable_depth_and_exposes_partial_fill(
    side, trade, stop, bids, asks, expected_side
):
    book = quote_snapshot(bids=bids, asks=asks)
    result = evaluate_nobitex_quote_exit(
        book, side=side, remaining_quantity="1", original_quantity="1",
        stop_loss=stop, take_profits=[("110" if side == "long" else "90", "1")],
        last_trade_price=trade,
    )
    assert result.reason == "stop_loss"
    assert result.depth_fill.side == expected_side
    assert result.depth_fill.complete is False
    assert result.depth_fill.filled_quantity in {Decimal(".4"), Decimal(".3")}


@pytest.mark.parametrize(
    ("side", "stop", "bids", "asks", "expected_side"),
    [
        ("long", "95", [{"price": "94", "quantity": "0.4"}], [{"price": "95", "quantity": "2"}], "sell"),
        ("short", "105", [{"price": "105", "quantity": "2"}], [{"price": "106", "quantity": "0.3"}], "buy"),
    ],
)
def test_quote_stop_uses_fresh_executable_book_without_last_trade(
    side, stop, bids, asks, expected_side
):
    book = quote_snapshot(bids=bids, asks=asks)
    result = evaluate_nobitex_quote_exit(
        book,
        side=side,
        remaining_quantity="1",
        original_quantity="1",
        stop_loss=stop,
        take_profits=[("110" if side == "long" else "90", "1")],
        last_trade_price=None,
    )
    assert result.reason == "stop_loss"
    assert result.ambiguous is False
    assert result.depth_fill is not None
    assert result.depth_fill.side == expected_side
    assert result.depth_fill.complete is False


def test_quote_exit_fails_closed_when_stop_and_target_are_both_indicated():
    book = quote_snapshot(
        bids=[{"price": 106, "quantity": "2"}],
        asks=[{"price": 107, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity="1", original_quantity="1",
        stop_loss="95", take_profits=[("105", "1")],
        last_trade_price="94",
    )
    assert result.ambiguous is True
    assert result.depth_fill is None



def test_quote_take_profit_executes_only_when_entire_target_quantity_is_visible():
    book = quote_snapshot(
        bids=[{"price": 106, "quantity": ".5"}],
        asks=[{"price": 107, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity="1", original_quantity="1",
        stop_loss="95", take_profits=[("105", ".5")],
        last_trade_price="106",
    )
    assert result.reason == "take_profit"
    assert result.blocked is False
    assert result.depth_fill.complete is True
    assert result.depth_fill.filled_quantity == Decimal(".5")
    assert result.depth_fill.average_price == Decimal("106")


def test_partially_triggered_stop_remains_active_after_price_rebounds():
    book = quote_snapshot(
        bids=[{"price": 99, "quantity": ".25"}],
        asks=[{"price": 100, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".75", original_quantity="1",
        stop_loss="95", take_profits=[("110", "1")],
        last_trade_price="99", stop_already_triggered=True,
    )
    assert result.reason == "stop_loss"
    assert result.depth_fill.filled_quantity == Decimal(".25")
    assert result.depth_fill.unfilled_quantity == Decimal(".5")


def test_latched_stop_takes_priority_over_target_after_market_rebound():
    book = quote_snapshot(
        bids=[{"price": 111, "quantity": ".25"}],
        asks=[{"price": 112, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".75", original_quantity="1",
        stop_loss="95", take_profits=[("110", "1")],
        last_trade_price="111", stop_already_triggered=True,
    )
    assert result.reason == "stop_loss"
    assert result.ambiguous is False
    assert result.depth_fill.filled_quantity == Decimal(".25")
    assert result.depth_fill.unfilled_quantity == Decimal(".5")



def test_rest_orderbook_uses_exchange_timestamp_and_request_latency_counts(monkeypatch):
    import time
    from datetime import datetime, timezone
    from services import trading_bot_paper_orderbook as adapter

    exchange_update = datetime.now(timezone.utc)

    def slow_book(*args, **kwargs):
        time.sleep(0.04)
        return {
            "ok": True,
            "source": "nobitex",
            "last_update": int(exchange_update.timestamp() * 1000),
            "best_bid": "99",
            "best_ask": "101",
            "bids": [{"price": "99", "quantity": "2"}],
            "asks": [{"price": "101", "quantity": "2"}],
        }

    monkeypatch.setattr("core.orderbook.get_orderbook", slow_book)
    snapshot = adapter.fetch_nobitex_paper_orderbook("BTC-USD", depth=10)
    after = datetime.now(timezone.utc)

    assert abs((snapshot.observed_at - exchange_update).total_seconds()) < 0.002
    assert (after - snapshot.observed_at).total_seconds() >= 0.03


def test_rest_orderbook_fails_closed_without_exchange_timestamp(monkeypatch):
    from services import trading_bot_paper_orderbook as adapter

    monkeypatch.setattr(
        "core.orderbook.get_orderbook",
        lambda *args, **kwargs: {
            "ok": True, "source": "nobitex",
            "best_bid": "99", "best_ask": "101",
            "bids": [{"price": "99", "quantity": "2"}],
            "asks": [{"price": "101", "quantity": "2"}],
        },
    )
    with pytest.raises(PaperOrderBookError, match="exchange_orderbook_timestamp_missing_or_invalid"):
        adapter.fetch_nobitex_paper_orderbook("BTC-USD", depth=10)


def test_rest_orderbook_fails_closed_on_future_exchange_timestamp(monkeypatch):
    from datetime import timedelta
    from services import trading_bot_paper_orderbook as adapter

    future_ms = int((datetime.now(timezone.utc) + timedelta(seconds=10)).timestamp() * 1000)
    monkeypatch.setattr(
        "core.orderbook.get_orderbook",
        lambda *args, **kwargs: {
            "ok": True, "source": "nobitex", "last_update": future_ms,
            "best_bid": "99", "best_ask": "101",
            "bids": [{"price": "99", "quantity": "2"}],
            "asks": [{"price": "101", "quantity": "2"}],
        },
    )
    with pytest.raises(PaperOrderBookError, match="exchange_orderbook_timestamp_in_future"):
        adapter.fetch_nobitex_paper_orderbook("BTC-USD", depth=10)



def test_depth_fill_rounds_partial_visible_liquidity_down_to_exchange_step():
    book = quote_snapshot(
        bids=[{"price": "99", "quantity": ".019"}],
        asks=[{"price": "100", "quantity": "2"}],
    )
    result = simulate_depth_fill(
        book, side="sell", quantity=".05", quantity_step=".01",
    )
    assert result.requested_quantity == Decimal(".05")
    assert result.filled_quantity == Decimal(".01")
    assert result.unfilled_quantity == Decimal(".04")
    assert result.quote_notional == Decimal(".99")
    assert result.average_price == Decimal("99")


def test_quote_tp_rounds_fractional_quantity_down_and_final_leg_closes_residual():
    book = quote_snapshot(
        bids=[{"price": "111", "quantity": "2"}],
        asks=[{"price": "112", "quantity": "2"}],
    )
    first = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".1", original_quantity=".1",
        stop_loss="90", take_profits=[("105", ".333"), ("110", ".667")],
        last_trade_price="111", quantity_step=".01",
    )
    assert first.reason == "take_profit"
    assert first.depth_fill.requested_quantity == Decimal(".03")
    second = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".07", original_quantity=".1",
        stop_loss="90", take_profits=[("105", ".333"), ("110", ".667")],
        executed_take_profits=(0,), last_trade_price="111", quantity_step=".01",
    )
    assert second.reason == "take_profit"
    assert second.target_index == 1
    assert second.depth_fill.requested_quantity == Decimal(".07")


def test_quote_tp_blocks_when_fraction_is_below_amount_step():
    book = quote_snapshot(
        bids=[{"price": "111", "quantity": "2"}],
        asks=[{"price": "112", "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".01", original_quantity=".01",
        stop_loss="90", take_profits=[("105", ".1"), ("110", ".9")],
        last_trade_price="111", quantity_step=".01",
    )
    assert result.blocked is True
    assert result.blocked_reason == "target_quantity_below_amount_precision"
    assert result.depth_fill is None


def test_margin_partial_tp_respects_minimum_but_final_settlement_is_exempt():
    book = quote_snapshot(
        bids=[{"price": "111", "quantity": "0.01"}],
        asks=[{"price": "112", "quantity": "0.01"}],
    )
    partial = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".001", original_quantity=".001",
        stop_loss="90", take_profits=[("105", ".5"), ("110", ".5")],
        last_trade_price="111", quantity_step=".0000000001", min_notional="0.5",
    )
    assert partial.blocked is True
    assert partial.blocked_reason == "target_quantity_below_exchange_minimum"
    assert partial.depth_fill is None

    final = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".0005", original_quantity=".001",
        stop_loss="90", take_profits=[("105", ".5"), ("110", ".5")],
        executed_take_profits=(0,), last_trade_price="111",
        quantity_step=".0000000001", min_notional="0.5",
    )
    assert final.reason == "take_profit"
    assert final.depth_fill.requested_quantity == Decimal(".0005")


def test_quote_can_use_final_tp_to_settle_after_intermediate_legs_are_too_small():
    book = quote_snapshot(
        bids=[{"price": "116", "quantity": "2"}],
        asks=[{"price": "117", "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity=".001", original_quantity=".001",
        stop_loss="90",
        take_profits=[("105", ".5"), ("110", ".3"), ("115", ".2")],
        last_trade_price="116", quantity_step=".0000000001", min_notional="0.5",
    )
    assert result.reason == "take_profit"
    assert result.target_index == 2
    assert result.depth_fill.requested_quantity == Decimal(".001")
    assert result.depth_fill.average_price == Decimal("116")

def test_quote_take_profit_returns_partial_visible_depth_for_residual_tracking():
    book = quote_snapshot(
        bids=[{"price": 106, "quantity": ".2"}],
        asks=[{"price": 107, "quantity": "2"}],
    )
    result = evaluate_nobitex_quote_exit(
        book, side="long", remaining_quantity="1", original_quantity="1",
        stop_loss="95", take_profits=[("105", ".5"), ("110", ".3"), ("115", ".2")],
        last_trade_price="106",
    )
    assert result.reason == "take_profit"
    assert result.target_index == 0
    assert result.depth_fill.complete is False
    assert result.depth_fill.filled_quantity == Decimal(".2")
    assert result.depth_fill.unfilled_quantity == Decimal(".3")

