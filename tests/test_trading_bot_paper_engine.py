from dataclasses import replace
from decimal import Decimal

import pytest

from services.trading_bot_paper_engine import (
    PaperTradeError,
    open_paper_position,
    update_paper_position,
    apply_quote_exit_fill,
)


def position(side="long"):
    if side == "long":
        return open_paper_position(
            side=side, entry_price="100", quantity="1", stop_loss="95",
            take_profits=[("105", ".5"), ("110", ".3"), ("115", ".2")],
            fee_rate=".001", margin_usdt="100",
        )[0]
    return open_paper_position(
        side=side, entry_price="100", quantity="1", stop_loss="105",
        take_profits=[("95", ".5"), ("90", ".3"), ("85", ".2")],
        fee_rate=".001",
    )[0]


def test_long_partial_take_profit_uses_original_position_fractions():
    result = update_paper_position(
        position(), candle_high="111", candle_low="99", mark_price="108",
        fee_rate=".001",
    )
    assert [fill.reason for fill in result.fills] == ["take_profit", "take_profit"]
    assert [fill.quantity for fill in result.fills] == [Decimal(".5"), Decimal(".3")]
    assert result.position.remaining_quantity == Decimal(".2")
    assert result.position.margin_usdt == Decimal("20.0")
    assert result.position.initial_margin_usdt == Decimal("100")
    assert result.position.closed is False


def test_take_profit_level_is_not_executed_again_on_later_candles():
    opened = position()
    first = update_paper_position(
        opened, candle_high="106", candle_low="99", mark_price="104",
        fee_rate=".001",
    )
    assert first.position.remaining_quantity == Decimal(".5")
    assert first.position.executed_take_profits == (0,)

    second = update_paper_position(
        first.position, candle_high="106", candle_low="103", mark_price="105",
        fee_rate=".001",
    )
    assert second.fills == ()
    assert second.position.remaining_quantity == Decimal(".5")
    assert second.position.executed_take_profits == (0,)


@pytest.mark.parametrize("side", ["long", "short"])
def test_ambiguous_intrabar_stop_and_target_do_not_fabricate_a_fill(side):
    result = update_paper_position(
        position(side), candle_high="106", candle_low="94", mark_price="100",
        fee_rate=".001",
    )
    assert result.ambiguous_intrabar is True
    assert result.fills == ()
    assert result.position.remaining_quantity == Decimal("1")
    assert result.position.closed is False
    assert result.position.stop_triggered is True
    assert result.position.executed_take_profits == ()


def test_opening_gap_through_stop_resolves_stop_before_later_target_touch():
    result = update_paper_position(
        position(), candle_open="94", candle_high="106", candle_low="93",
        mark_price="100", fee_rate=".001",
    )
    assert result.ambiguous_intrabar is False
    assert len(result.fills) == 1
    assert result.fills[0].reason == "stop_loss"
    assert result.position.closed is True


@pytest.mark.parametrize(
    ("side", "opening", "high", "low", "mark", "expected_fill"),
    [
        ("long", "90", "92", "88", "91", "89.10"),
        ("short", "110", "112", "108", "109", "111.10"),
    ],
)
def test_stop_market_gap_uses_open_price_not_unreachable_stop(
    side, opening, high, low, mark, expected_fill
):
    opened = position(side)
    result = update_paper_position(
        opened,
        candle_open=opening,
        candle_high=high,
        candle_low=low,
        mark_price=mark,
        fee_rate=".001",
        exit_slippage_rate=".01",
    )
    assert len(result.fills) == 1
    assert result.fills[0].reason == "stop_loss"
    assert result.fills[0].price == Decimal(expected_fill)
    assert result.position.closed is True


def test_short_position_uses_adverse_stop_and_favorable_targets():
    result = update_paper_position(
        position("short"), candle_high="101", candle_low="89", mark_price="92",
        fee_rate=".001",
    )
    assert [fill.quantity for fill in result.fills] == [Decimal(".5"), Decimal(".3")]
    assert result.position.remaining_quantity == Decimal(".2")


def test_adverse_slippage_is_applied_to_entry_and_stop_market_exit():
    opened, entry = open_paper_position(
        side="long", entry_price="100", quantity="2", stop_loss="95",
        take_profits=[("110", "1")], fee_rate=".001",
        entry_slippage_rate=".01",
    )
    assert opened.entry_price == Decimal("101.00")
    assert entry.slippage == Decimal("2.00")
    result = update_paper_position(
        opened, candle_high="100", candle_low="94", mark_price="95",
        fee_rate=".001", exit_slippage_rate=".01",
    )
    assert result.fills[0].reason == "stop_loss"
    assert result.fills[0].price == Decimal("94.05")


@pytest.mark.parametrize(
    ("side", "high", "low", "target"),
    [
        ("long", "111", "99", "105"),
        ("short", "101", "89", "95"),
    ],
)
def test_take_profit_limit_fill_is_never_worse_than_target(
    side, high, low, target
):
    opened = position(side)
    result = update_paper_position(
        opened,
        candle_high=high,
        candle_low=low,
        mark_price=target,
        fee_rate=".001",
        exit_slippage_rate=".05",
    )
    assert result.fills
    assert result.fills[0].reason == "take_profit"
    assert result.fills[0].price == Decimal(target)
    assert result.fills[0].slippage == Decimal("0")


def test_exit_fill_fee_does_not_duplicate_entry_fee_in_fill_ledger():
    opened, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("110", "0.5"), ("120", "0.5")], fee_rate="0.01",
    )
    result = update_paper_position(
        opened, candle_high="111", candle_low="99", mark_price="110",
        fee_rate="0.01",
    )
    assert entry_fill.fee == Decimal("1.00")
    assert result.fills[0].fee == Decimal("0.55")
    assert entry_fill.fee + sum((fill.fee for fill in result.fills), Decimal("0")) == Decimal("1.55")
    assert result.position.realized_fees == Decimal("1.05")


def test_fee_rate_013_percent_is_charged_once_per_side_and_net_pnl_is_correct():
    opened, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="90",
        take_profits=[("120", "1")], fee_rate="0.0013",
    )
    result = update_paper_position(
        opened, candle_high="110", candle_low="110", mark_price="110",
        fee_rate="0.0013", force_close=True,
    )
    assert entry_fill.fee == Decimal("0.1300")
    assert result.fills[0].fee == Decimal("0.1430")
    assert result.position.realized_fees == Decimal("0.2730")
    assert result.net_realized_pnl == Decimal("9.7270")


def test_open_position_equity_includes_unallocated_entry_fee():
    opened, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="2", stop_loss="95",
        take_profits=[("110", "1")], fee_rate="0.01",
    )
    assert entry_fill.fee == Decimal("2.00")
    result = update_paper_position(
        opened, candle_high="101", candle_low="99", mark_price="100",
        fee_rate="0.01",
    )
    # Flat mark-to-market still has both the paid entry fee and estimated exit fee.
    assert result.net_equity_pnl == Decimal("-4.0000")


def test_unrealized_long_pnl_includes_adverse_exit_slippage_and_fee():
    opened, _ = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("110", "1")], fee_rate="0.0013",
    )
    result = update_paper_position(
        opened, candle_high="100", candle_low="100", mark_price="100",
        fee_rate="0.0013", exit_slippage_rate="0.005",
    )
    assert result.unrealized_exit_slippage == Decimal("0.500")
    assert result.unrealized_exit_fee == Decimal("0.1293500")
    assert result.net_equity_pnl == Decimal("-0.7593500")


def test_unrealized_short_pnl_includes_adverse_exit_slippage_and_fee():
    opened, _ = open_paper_position(
        side="short", entry_price="100", quantity="1", stop_loss="105",
        take_profits=[("90", "1")], fee_rate="0.0013",
    )
    result = update_paper_position(
        opened, candle_high="100", candle_low="100", mark_price="100",
        fee_rate="0.0013", exit_slippage_rate="0.005",
    )
    assert result.unrealized_exit_slippage == Decimal("0.500")
    assert result.unrealized_exit_fee == Decimal("0.1306500")
    assert result.net_equity_pnl == Decimal("-0.7606500")


def test_renewal_fee_reduces_net_equity_not_gross_pnl():
    result = update_paper_position(
        position(), candle_high="101", candle_low="99", mark_price="100",
        fee_rate=".001", renewal_fee="0.25",
    )
    assert result.position.renewal_fees == Decimal(".25")
    assert result.net_equity_pnl < result.unrealized_gross_pnl


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("entry_price", Decimal("NaN")),
        ("quantity", Decimal("Infinity")),
        ("stop_loss", Decimal("-Infinity")),
        ("entry_fee_remaining", Decimal("-0.01")),
        ("realized_fees", Decimal("NaN")),
        ("renewal_fees", Decimal("-1")),
        ("margin_usdt", Decimal("Infinity")),
        ("leverage", Decimal("NaN")),
        ("closed", 1),
        ("executed_take_profits", (True,)),
        ("take_profits", ((Decimal("NaN"), Decimal("0.5")),)),
    ],
)
def test_position_state_rejects_non_finite_or_invalid_persisted_values(field, value):
    opened = position()
    corrupted = replace(opened, **{field: value})
    with pytest.raises(PaperTradeError):
        update_paper_position(
            corrupted, candle_high="101", candle_low="99", mark_price="100",
        )


def test_invalid_take_profit_fraction_is_rejected():
    with pytest.raises(PaperTradeError):
        open_paper_position(
            side="long", entry_price="100", quantity="1", stop_loss="95",
            take_profits=[("105", ".7"), ("110", ".5")],
        )


def test_market_update_rejects_impossible_ohlc():
    with pytest.raises(PaperTradeError):
        update_paper_position(
            position(), candle_high="90", candle_low="95", mark_price="92",
        )


def test_closed_position_is_idempotent():
    opened = position()
    closed = update_paper_position(
        opened, candle_high="101", candle_low="94", mark_price="95",
    ).position
    repeated = update_paper_position(
        closed, candle_high="120", candle_low="90", mark_price="100",
    )
    assert repeated.fills == ()
    assert repeated.position == closed


def test_manual_close_closes_remaining_quantity_at_requested_mark():
    position, _ = open_paper_position(
        side="long", entry_price="100", quantity="2", stop_loss="90",
        take_profits=[("110", "0.5"), ("120", "0.3"), ("130", "0.2")],
        fee_rate="0.001",
    )
    result = update_paper_position(
        position,
        candle_high="105", candle_low="105", mark_price="105",
        fee_rate="0.001", force_close=True,
    )
    assert result.position.closed is True
    assert result.position.remaining_quantity == Decimal("0")
    assert result.fills[-1].reason == "manual_close"
    assert result.fills[-1].price == Decimal("105")


def test_manual_close_supports_partial_depth_fill_and_preserves_position():
    position, _ = open_paper_position(
        side="short", entry_price="100", quantity="2", stop_loss="110",
        take_profits=[("90", "0.5"), ("80", "0.3"), ("70", "0.2")],
        margin_usdt="100",
    )
    result = update_paper_position(
        position,
        candle_high="98", candle_low="98", mark_price="98",
        force_close=True, force_close_quantity="0.75",
    )
    assert result.position.closed is False
    assert result.position.remaining_quantity == Decimal("1.25")
    assert result.position.margin_usdt == Decimal("62.5")
    assert result.position.initial_margin_usdt == Decimal("100")
    assert result.fills[-1].reason == "manual_close"
    assert result.fills[-1].quantity == Decimal("0.75")


def test_manual_close_rejects_quantity_above_remaining():
    position, _ = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="90",
        take_profits=[("110", "0.5"), ("120", "0.3"), ("130", "0.2")],
    )
    with pytest.raises(PaperTradeError, match="invalid_force_close_quantity"):
        update_paper_position(
            position, candle_high="100", candle_low="100", mark_price="100",
            force_close=True, force_close_quantity="1.1",
        )


def test_expired_position_closes_residual_after_stop_and_take_profit_processing():
    opened = position()
    result = update_paper_position(
        opened, candle_high="111", candle_low="99", mark_price="108",
        fee_rate=".001", force_close=True, force_close_reason="expired",
    )
    assert [fill.reason for fill in result.fills] == [
        "take_profit", "take_profit", "expired"
    ]
    assert result.position.closed is True
    assert result.position.remaining_quantity == Decimal("0")
    assert result.position.margin_usdt == Decimal("0")
    assert result.position.initial_margin_usdt == Decimal("100")


def test_ambiguous_stop_and_target_at_expiry_closes_as_expiry_not_guessed_stop():
    result = update_paper_position(
        position(), candle_high="106", candle_low="94", mark_price="100",
        force_close=True, force_close_reason="expired",
    )
    assert result.ambiguous_intrabar is True
    assert [fill.reason for fill in result.fills] == ["expired"]
    assert result.position.closed is True


def test_expiry_close_reason_requires_explicit_force_close():
    with pytest.raises(PaperTradeError, match="force_close_reason_requires_force_close"):
        update_paper_position(
            position(), candle_high="101", candle_low="99", mark_price="100",
            force_close_reason="expired",
        )


def test_long_stop_moves_to_fee_aware_breakeven_after_tp1_and_activates_next_candle():
    opened = position()
    first = update_paper_position(
        opened, candle_high="106", candle_low="99", mark_price="104",
        fee_rate=".001",
    )
    assert first.position.executed_take_profits == (0,)
    assert first.position.breakeven_activated is True
    assert first.position.stop_loss >= first.position.entry_price

    second = update_paper_position(
        first.position, candle_high="104", candle_low="99", mark_price="100",
        fee_rate=".001",
    )
    assert second.fills[0].reason == "stop_loss"
    assert second.fills[0].price == first.position.stop_loss
    assert second.position.closed is True


def test_short_stop_moves_to_breakeven_after_tp1():
    opened = position("short")
    result = update_paper_position(
        opened, candle_high="101", candle_low="94", mark_price="96",
        fee_rate=".001",
    )
    assert result.position.executed_take_profits == (0,)
    assert result.position.breakeven_activated is True
    assert result.position.stop_loss <= result.position.entry_price


def test_breakeven_stop_can_be_disabled_per_position():
    opened, _ = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("105", ".5"), ("110", ".3"), ("115", ".2")],
        fee_rate=".001", move_stop_to_breakeven_after_tp1=False,
    )
    result = update_paper_position(
        opened, candle_high="106", candle_low="99", mark_price="104",
        fee_rate=".001",
    )
    assert result.position.executed_take_profits == (0,)
    assert result.position.breakeven_activated is False
    assert result.position.stop_loss == Decimal("95")

def test_acknowledged_high_leverage_position_can_be_opened_and_processed():
    opened, entry_fill = open_paper_position(
        side="long",
        entry_price="100",
        quantity="1",
        stop_loss="90",
        take_profits=[("120", "1")],
        fee_rate="0.0013",
        margin_usdt="10",
        leverage="10",
        risk_profile="high_leverage",
    )
    assert entry_fill.reason == "entry"
    assert opened.leverage == Decimal("10")
    assert opened.risk_profile == "high_leverage"

    update = update_paper_position(
        opened,
        candle_high="105",
        candle_low="99",
        mark_price="103",
        fee_rate="0.0013",
    )
    assert update.position.leverage == Decimal("10")
    assert update.position.risk_profile == "high_leverage"



@pytest.mark.parametrize(
    ("side", "candle_open", "high", "low", "mark", "expected_fill"),
    [
        ("long", "90", "100", "89", "98", "90"),
        ("short", "110", "111", "100", "104", "110"),
    ],
)
def test_stop_market_fill_uses_candle_open_when_price_gaps_through_stop(
    side, candle_open, high, low, mark, expected_fill
):
    result = update_paper_position(
        position(side),
        candle_open=candle_open,
        candle_high=high,
        candle_low=low,
        mark_price=mark,
        fee_rate="0",
    )
    assert result.fills[0].reason == "stop_loss"
    assert result.fills[0].price == Decimal(expected_fill)


def test_market_update_rejects_candle_open_outside_ohlc_range():
    with pytest.raises(PaperTradeError, match="invalid_market_update"):
        update_paper_position(
            position(),
            candle_open="110",
            candle_high="105",
            candle_low="94",
            mark_price="100",
        )


def test_long_quote_take_profit_fill_updates_realized_accounting_and_breakeven():
    opened = position("long")
    result = apply_quote_exit_fill(
        opened, fill_price="106", fill_quantity=".5",
        reason="take_profit", target_index=0,
        mark_price="106", reference_mid="105.5",
        fee_rate=".001", exit_slippage_rate=".0005",
    )
    assert result.position.remaining_quantity == Decimal(".5")
    assert result.position.executed_take_profits == (0,)
    assert result.position.breakeven_activated is True
    assert result.position.stop_loss >= Decimal("100")
    assert result.fills[0].price == Decimal("106")
    assert result.fills[0].fee == Decimal(".053")
    assert result.fills[0].slippage == Decimal(".25")
    assert result.net_realized_pnl == Decimal("2.897")


def test_short_quote_take_profit_fill_uses_buy_side_pnl_direction():
    opened = position("short")
    result = apply_quote_exit_fill(
        opened, fill_price="94", fill_quantity=".5",
        reason="take_profit", target_index=0,
        mark_price="94", reference_mid="94.5",
        fee_rate=".001",
    )
    assert result.position.remaining_quantity == Decimal(".5")
    assert result.position.executed_take_profits == (0,)
    assert result.net_realized_pnl == Decimal("2.903")


def test_quote_stop_can_persist_partial_depth_fill_without_double_slippage():
    opened = position("long")
    result = apply_quote_exit_fill(
        opened, fill_price="94", fill_quantity=".4",
        reason="stop_loss", mark_price="94", reference_mid="95",
        fee_rate=".001", exit_slippage_rate=".0005",
    )
    assert result.position.remaining_quantity == Decimal(".6")
    assert result.position.closed is False
    assert result.position.executed_take_profits == ()
    assert result.fills[0].quantity == Decimal(".4")
    assert result.fills[0].slippage == Decimal(".4")
    # Realized PnL uses the observed depth VWAP once; no second 0.05% haircut.
    assert result.net_realized_pnl == Decimal("-2.4776")


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"reason": "take_profit", "target_index": 0, "fill_quantity": ".6"}, "quote_take_profit_fill_exceeds_remaining_target"),
        ({"reason": "take_profit", "target_index": 8, "fill_quantity": ".5"}, "invalid_quote_take_profit_index"),
    ],
)
def test_quote_take_profit_rejects_overfill_or_invalid_target(kwargs, error):
    opened = position("long")
    args = {
        "fill_price": "106", "fill_quantity": ".5",
        "reason": "take_profit", "target_index": 0,
        "mark_price": "106", "fee_rate": ".001",
    }
    args.update(kwargs)
    with pytest.raises(PaperTradeError, match=error):
        apply_quote_exit_fill(opened, **args)


def test_candle_update_does_not_clear_or_replace_pending_quote_stop():
    pending = replace(position("long"), stop_triggered=True)
    result = update_paper_position(
        pending, candle_high="111", candle_low="99", mark_price="108",
        fee_rate=".001",
    )
    assert result.fills == ()
    assert result.position.remaining_quantity == Decimal("1")
    assert result.position.stop_triggered is True
    assert result.position.executed_take_profits == ()


def test_candle_take_profit_rounds_to_amount_step_and_final_leg_closes_dust():
    opened = open_paper_position(
        side="long", entry_price="100", quantity=".1", stop_loss="90",
        take_profits=[("105", ".333"), ("110", ".667")], fee_rate="0",
    )[0]
    first = update_paper_position(
        opened, candle_high="106", candle_low="99", mark_price="105",
        quantity_step=".01",
    )
    assert first.fills[0].quantity == Decimal(".03")
    assert first.position.remaining_quantity == Decimal(".07")
    second = update_paper_position(
        first.position, candle_high="111", candle_low="106", mark_price="110",
        quantity_step=".01",
    )
    assert second.fills[0].quantity == Decimal(".07")
    assert second.position.remaining_quantity == Decimal("0")
    assert second.position.closed is True


def test_quote_take_profit_accepts_exchange_rounded_fraction():
    opened = open_paper_position(
        side="long", entry_price="100", quantity=".1", stop_loss="90",
        take_profits=[("105", ".333"), ("110", ".667")], fee_rate="0",
    )[0]
    result = apply_quote_exit_fill(
        opened, fill_price="106", fill_quantity=".03", reason="take_profit",
        target_index=0, mark_price="106", quantity_step=".01",
    )
    assert result.position.remaining_quantity == Decimal(".07")
    assert result.position.executed_take_profits == (0,)


def test_candle_partial_tp_respects_minimum_and_final_settlement_can_close_dust():
    opened = open_paper_position(
        side="long", entry_price="100", quantity=".001", stop_loss="90",
        take_profits=[("105", ".5"), ("110", ".5")], fee_rate="0",
    )[0]
    partial = update_paper_position(
        opened, candle_high="106", candle_low="99", mark_price="105",
        quantity_step=".0000000001", min_notional="0.5",
    )
    assert partial.fills == ()
    assert partial.position.executed_take_profits == ()
    assert partial.blocked_exit_reasons == ("target_quantity_below_exchange_minimum",)

    after_first = replace(
        opened, remaining_quantity=Decimal(".0005"),
        executed_take_profits=(0,),
    )
    final = update_paper_position(
        after_first, candle_high="111", candle_low="106", mark_price="110",
        quantity_step=".0000000001", min_notional="0.5",
    )
    assert final.fills[0].quantity == Decimal(".0005")
    assert final.position.closed is True
    assert final.blocked_exit_reasons == ()


def test_quote_engine_rejects_below_minimum_partial_but_allows_final_settlement():
    opened = open_paper_position(
        side="long", entry_price="100", quantity=".001", stop_loss="90",
        take_profits=[("105", ".5"), ("110", ".5")], fee_rate="0",
    )[0]
    with pytest.raises(PaperTradeError, match="quote_take_profit_below_exchange_minimum"):
        apply_quote_exit_fill(
            opened, fill_price="106", fill_quantity=".0005", reason="take_profit",
            target_index=0, mark_price="106", quantity_step=".0000000001",
            min_notional="0.5",
        )
    after_first = replace(
        opened, remaining_quantity=Decimal(".0005"),
        executed_take_profits=(0,),
    )
    final = apply_quote_exit_fill(
        after_first, fill_price="111", fill_quantity=".0005", reason="take_profit",
        target_index=1, mark_price="111", quantity_step=".0000000001",
        min_notional="0.5",
    )
    assert final.position.closed is True


def test_paper_ledger_accepts_half_step_leverage():
    opened, _ = open_paper_position(
        side="long",
        entry_price="100",
        quantity="1",
        stop_loss="95",
        take_profits=[("105", "0.5"), ("110", "0.5")],
        margin_usdt="40",
        leverage="2.5",
    )
    assert opened.leverage == Decimal("2.5")


def test_paper_ledger_rejects_quarter_step_leverage():
    with pytest.raises(PaperTradeError, match="invalid_position_risk_metadata"):
        open_paper_position(
            side="long",
            entry_price="100",
            quantity="1",
            stop_loss="95",
            take_profits=[("105", "0.5"), ("110", "0.5")],
            margin_usdt="40",
            leverage="2.25",
        )
def test_quote_tp_partial_fills_accumulate_before_target_is_marked_complete():
    opened = position()
    first = apply_quote_exit_fill(
        opened, fill_price="105", fill_quantity=".2", reason="take_profit",
        target_index=0, mark_price="105", fee_rate=".001",
    )
    assert first.position.remaining_quantity == Decimal(".8")
    assert first.position.executed_take_profits == ()
    assert first.position.take_profit_filled_quantities == (
        Decimal(".2"), Decimal("0"), Decimal("0")
    )
    assert first.position.breakeven_activated is False

    second = apply_quote_exit_fill(
        first.position, fill_price="105", fill_quantity=".3", reason="take_profit",
        target_index=0, mark_price="105", fee_rate=".001",
    )
    assert second.position.remaining_quantity == Decimal(".5")
    assert second.position.executed_take_profits == (0,)
    assert second.position.take_profit_filled_quantities == (
        Decimal(".5"), Decimal("0"), Decimal("0")
    )
    assert second.position.breakeven_activated is True


def test_candle_tp_closes_only_the_unfilled_residual_after_partial_quote_fill():
    opened = position()
    partial = apply_quote_exit_fill(
        opened, fill_price="105", fill_quantity=".2", reason="take_profit",
        target_index=0, mark_price="105", fee_rate=".001",
    )
    candle = update_paper_position(
        partial.position, candle_high="106", candle_low="101", mark_price="106",
        fee_rate=".001",
    )
    assert [fill.quantity for fill in candle.fills] == [Decimal(".3")]
    assert candle.position.remaining_quantity == Decimal(".5")
    assert candle.position.executed_take_profits == (0,)
    assert candle.position.take_profit_filled_quantities[0] == Decimal(".5")

