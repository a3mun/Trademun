from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from services.trading_bot_paper_analytics import build_paper_performance_report


def row(status, pnl, stamp):
    return SimpleNamespace(
        status=status,
        realized_pnl=str(pnl),
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )


def test_report_calculates_closed_trade_metrics_and_realized_drawdown():
    base = datetime(2026, 12, 11, tzinfo=timezone.utc)
    closed_positions = [
        row("closed", "10", base),
        row("closed", "-4", base.replace(minute=5)),
        row("closed", "2", base.replace(minute=10)),
    ]
    for position_id, position in enumerate(closed_positions, start=1):
        position.id = position_id
        position.side = "long"
        position.state_json = '{"renewal_fees":"0","quantity":"1","remaining_quantity":"0"}'
    open_position = row("open", "0", None)
    open_position.id = 99
    open_position.state_json = '{"renewal_fees":"0","quantity":"1","remaining_quantity":"1"}'
    positions = [*closed_positions, open_position]
    fills = [
        SimpleNamespace(position_id=1, reason="entry", price="100", quantity="1", fee="0", slippage="0"),
        SimpleNamespace(position_id=1, reason="manual_close", price="110.1", quantity="1", fee="0.1", slippage="0.02"),
        SimpleNamespace(position_id=2, reason="entry", price="100", quantity="1", fee="0", slippage="0"),
        SimpleNamespace(position_id=2, reason="stop_loss", price="96.1", quantity="1", fee="0.1", slippage="0.02"),
        SimpleNamespace(position_id=3, reason="entry", price="100", quantity="1", fee="0", slippage="0"),
        SimpleNamespace(position_id=3, reason="take_profit", price="102.1", quantity="1", fee="0.1", slippage="0.01"),
        SimpleNamespace(position_id=99, reason="entry", price="100", quantity="1", fee="0", slippage="0"),
    ]

    report = build_paper_performance_report(
        positions,
        fills,
        initial_equity="1000",
        realized_pnl="8",
        unrealized_pnl="1.5",
        current_equity="1009.5",
    )

    assert report["closed_trades"] == 3
    assert report["open_positions"] == 1
    assert report["wins"] == 2
    assert report["losses"] == 1
    assert report["win_rate_pct"] == "66.67"
    assert report["net_closed_pnl"] == "8"
    assert report["expectancy_per_closed_trade"] == "2.66666667"
    assert report["profit_factor"] == "3.0000"
    assert report["max_drawdown_usdt"] == "4"
    assert report["max_drawdown_pct"] == "0.40"
    assert report["simulated_fill_fees"] == "0.3"
    assert report["simulated_fill_slippage"] == "0.05"
    assert report["scope"] == "paper_trading_only"
    assert report["period_days"] == 30
    assert report["period_start"] is None
    assert report["period_end"] is None
    assert report["execution_authorized"] is False


def test_report_handles_empty_history_without_inventing_win_rate_or_profit_factor():
    report = build_paper_performance_report(
        [],
        [],
        initial_equity="250",
        realized_pnl="0",
        unrealized_pnl="0",
        current_equity="250",
    )

    assert report["closed_trades"] == 0
    assert report["win_rate_pct"] is None
    assert report["expectancy_per_closed_trade"] is None
    assert report["profit_factor"] is None
    assert report["max_drawdown_usdt"] is None
    assert report["max_drawdown_pct"] is None
    assert report["drawdown_available"] is False
    assert report["sample_complete"] is True


def test_report_does_not_count_unclosed_position_as_a_closed_trade():
    open_position = row("open", "99", datetime(2026, 12, 11, tzinfo=timezone.utc))
    report = build_paper_performance_report(
        [open_position],
        [],
        initial_equity="100",
        realized_pnl="0",
        unrealized_pnl="99",
        current_equity="199",
    )
    assert report["closed_trades"] == 0
    assert report["open_positions"] == 1
    assert report["net_closed_pnl"] == "0"
    assert report["open_fill_data_complete"] is False
    assert report["drawdown_available"] is False



def test_report_reconstructs_closed_trade_metrics_from_fills_and_excludes_renewal():
    import json

    stamp = datetime(2026, 12, 12, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=42,
        status="closed",
        side="long",
        realized_pnl="18.954",
        state_json=json.dumps({"renewal_fees": "0.5", "quantity": "2", "remaining_quantity": "0"}),
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=42, reason="entry", price="100", quantity="2", fee="0.260", slippage="0"),
        SimpleNamespace(position_id=42, reason="manual_close", price="110", quantity="2", fee="0.286", slippage="0.1"),
    ]

    report = build_paper_performance_report(
        [position],
        fills,
        initial_equity="1000",
        realized_pnl="18.954",
        unrealized_pnl="0",
        current_equity="1018.954",
    )

    assert report["closed_trades"] == 1
    assert report["auditable_closed_trades"] == 1
    assert report["unreconciled_closed_trades"] == 0
    assert report["wins"] == 1
    assert report["net_closed_pnl"] == "19.454"
    assert report["realized_pnl"] == "19.454"
    assert report["realized_pnl_scope"] == "reconstructed_simulated_fills_excluding_renewal"
    assert report["simulated_fill_fees"] == "0.546"
    assert report["simulated_fill_slippage"] == "0.1"
    assert report["renewal_fees_detected"] == "0.5"
    assert report["drawdown_available"] is False
    assert report["max_drawdown_usdt"] is None


def test_report_excludes_closed_positions_with_incomplete_fill_coverage():
    stamp = datetime(2026, 12, 13, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=43,
        status="closed",
        side="long",
        realized_pnl="50",
        state_json="{}",
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=43, reason="entry", price="100", quantity="2", fee="0.26", slippage="0"),
        SimpleNamespace(position_id=43, reason="manual_close", price="110", quantity="1", fee="0.143", slippage="0"),
    ]
    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="50",
        unrealized_pnl="0", current_equity="1050",
    )
    assert report["closed_trades"] == 1
    assert report["auditable_closed_trades"] == 0
    assert report["unreconciled_closed_trades"] == 1
    assert report["wins"] == 0
    assert report["losses"] == 0
    assert report["win_rate_pct"] is None
    assert report["drawdown_available"] is False
    assert report["max_drawdown_usdt"] is None
    assert report["max_drawdown_pct"] is None


def test_report_does_not_treat_unknown_fill_reason_as_an_exit():
    stamp = datetime(2026, 12, 14, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=44,
        status="closed",
        side="long",
        realized_pnl="100",
        state_json="{}",
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=44, reason="entry", price="100", quantity="1", fee="0.13", slippage="0"),
        SimpleNamespace(position_id=44, reason="exchange_adjustment", price="120", quantity="1", fee="0", slippage="0"),
    ]
    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="100",
        unrealized_pnl="0", current_equity="1100",
    )
    assert report["closed_trades"] == 1
    assert report["auditable_closed_trades"] == 0
    assert report["unreconciled_closed_trades"] == 1
    assert report["wins"] == 0
    assert report["losses"] == 0
    assert report["win_rate_pct"] is None


def test_report_excludes_fills_when_reconstructed_pnl_does_not_match_stored_pnl():
    stamp = datetime(2026, 12, 15, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=45,
        status="closed",
        side="long",
        realized_pnl="25",
        state_json='{"renewal_fees":"0","quantity":"1","remaining_quantity":"0"}',
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=45, reason="entry", price="100", quantity="1", fee="0.13", slippage="0"),
        SimpleNamespace(position_id=45, reason="manual_close", price="110", quantity="1", fee="0.143", slippage="0"),
    ]
    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="25",
        unrealized_pnl="0", current_equity="1025",
    )
    assert report["auditable_closed_trades"] == 0
    assert report["unreconciled_closed_trades"] == 1
    assert report["mismatched_closed_trades"] == 1
    assert report["wins"] == 0
    assert report["losses"] == 0
    assert report["drawdown_available"] is False


def test_report_hides_cost_totals_and_drawdown_when_fill_cost_data_is_invalid():
    stamp = datetime(2026, 12, 16, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=46,
        status="closed",
        side="long",
        realized_pnl="9.727",
        state_json='{"renewal_fees":"0","quantity":"2","remaining_quantity":"0"}',
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=46, reason="entry", price="100", quantity="1", fee="invalid", slippage="0"),
        SimpleNamespace(position_id=46, reason="manual_close", price="110", quantity="1", fee="0.143", slippage="0"),
    ]
    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="9.727",
        unrealized_pnl="0", current_equity="1009.727",
    )
    assert report["auditable_closed_trades"] == 0
    assert report["unreconciled_closed_trades"] == 1
    assert report["simulated_fill_fees"] is None
    assert report["drawdown_available"] is False
    assert report["max_drawdown_usdt"] is None


def test_report_reconstructs_short_position_with_multiple_exit_fills():
    stamp = datetime(2026, 12, 17, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=47,
        status="closed",
        side="short",
        realized_pnl="17.00275",
        state_json='{"renewal_fees":"0","quantity":"2","remaining_quantity":"0"}',
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=47, reason="entry", price="100", quantity="2", fee="0.260", slippage="0"),
        SimpleNamespace(position_id=47, reason="take_profit", price="95", quantity="0.5", fee="0.06175", slippage="0.1"),
        SimpleNamespace(position_id=47, reason="manual_close", price="90", quantity="1.5", fee="0.1755", slippage="0.2"),
    ]
    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="17.00275",
        unrealized_pnl="0", current_equity="1017.00275",
    )
    assert report["auditable_closed_trades"] == 1
    assert report["wins"] == 1
    assert report["net_closed_pnl"] == "17.00275"
    assert report["mismatched_closed_trades"] == 0
    assert report["drawdown_available"] is True
    assert report["max_drawdown_usdt"] == "0"


def test_report_equity_baseline_includes_partial_realized_pnl_from_open_positions():
    stamp = datetime(2026, 12, 18, tzinfo=timezone.utc)
    closed = SimpleNamespace(
        id=48, status="closed", side="long", realized_pnl="9.727",
        state_json='{"renewal_fees":"0","quantity":"1","remaining_quantity":"0"}',
        closed_at=stamp, updated_at=stamp, opened_at=stamp,
    )
    open_position = SimpleNamespace(
        id=49, status="open", side="long", realized_pnl="3",
        unrealized_pnl="8",
        net_equity_pnl="10.5",
        state_json='{"renewal_fees":"0","quantity":"2","remaining_quantity":"1.5"}',
        closed_at=None, updated_at=stamp, opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=48, reason="entry", price="100", quantity="1", fee="0.13", slippage="0"),
        SimpleNamespace(position_id=48, reason="manual_close", price="110", quantity="1", fee="0.143", slippage="0"),
        SimpleNamespace(position_id=49, reason="entry", price="100", quantity="2", fee="0.26", slippage="0"),
        SimpleNamespace(position_id=49, reason="take_profit", price="105", quantity="0.5", fee="0.065", slippage="0.1"),
    ]
    report = build_paper_performance_report(
        [closed, open_position], fills, initial_equity="1000",
        realized_pnl="12.727", unrealized_pnl="8",
        open_equity_contribution="10.5", current_equity="1020.227",
        period_start=stamp - timedelta(days=1),
        period_end=stamp + timedelta(days=1),
    )
    assert report["net_closed_pnl"] == "9.727"
    assert report["unrealized_pnl"] == "8"
    assert report["net_open_equity_pnl"] == "10.5"
    assert report["open_equity_contribution"] == "10.5"
    assert report["period_start_equity"] == "1000.000"
    assert report["drawdown_available"] is True



def test_report_withholds_period_return_for_cross_boundary_trade_and_scopes_fill_costs():
    period_start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    period_end = period_start + timedelta(days=30)
    opened_at = period_start - timedelta(days=2)
    closed_at = period_start + timedelta(days=2)
    position = SimpleNamespace(
        id=64,
        status="closed",
        side="long",
        realized_pnl="9.727",
        state_json='{"renewal_fees":"0","quantity":"1","remaining_quantity":"0"}',
        opened_at=opened_at,
        closed_at=closed_at,
        updated_at=closed_at,
    )
    fills = [
        SimpleNamespace(
            position_id=64, reason="entry", price="100", quantity="1",
            fee="0.13", slippage="0.1", created_at=opened_at,
        ),
        SimpleNamespace(
            position_id=64, reason="take_profit", price="110", quantity="1",
            fee="0.143", slippage="0.2", created_at=closed_at,
        ),
    ]

    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="9.727",
        unrealized_pnl="0", current_equity="1009.727",
        period_start=period_start, period_end=period_end,
    )

    assert report["auditable_closed_trades"] == 1
    assert report["net_closed_pnl"] == "9.727"
    assert report["closed_trade_pnl_scope"] == "full_lifecycle_of_positions_closed_in_period_excluding_renewal"
    assert report["period_boundary_complete"] is False
    assert report["period_boundary_trade_count"] == 1
    assert report["period_start_equity"] is None
    assert report["drawdown_available"] is False
    assert report["simulated_fill_fees"] == "0.143"
    assert report["simulated_fill_slippage"] == "0.2"
    assert report["period_fill_count"] == 1
    assert report["period_costs_complete"] is True


def test_report_withholds_drawdown_when_position_renewal_model_is_unverified():
    stamp = datetime(2026, 12, 18, tzinfo=timezone.utc)
    position = SimpleNamespace(
        id=50,
        status="closed",
        side="long",
        realized_pnl="9.727",
        state_json=(
            '{"renewal_fees":"0","quantity":"1","remaining_quantity":"0",'
            '"cost_profile_snapshot":{"version":1,"renewal_fee_model":"not_modeled_time_based"}}'
        ),
        closed_at=stamp,
        updated_at=stamp,
        opened_at=stamp,
    )
    fills = [
        SimpleNamespace(position_id=50, reason="entry", price="100", quantity="1", fee="0.13", slippage="0"),
        SimpleNamespace(position_id=50, reason="take_profit", price="110", quantity="1", fee="0.143", slippage="0"),
    ]
    report = build_paper_performance_report(
        [position], fills, initial_equity="1000", realized_pnl="9.727",
        unrealized_pnl="0", current_equity="1009.727",
    )
    assert report["auditable_closed_trades"] == 1
    assert report["renewal_fee_scope_complete"] is False
    assert report["renewal_fees_detected"] is None
    assert report["drawdown_available"] is False
    assert report["max_drawdown_usdt"] is None



def test_report_exposes_auditable_average_win_loss_and_trade_breakdowns():
    stamp = datetime(2026, 12, 20, tzinfo=timezone.utc)
    positions = []
    fills = []
    specs = [
        (61, "BTCUSDT", "۵ دقیقه", "long", "take_profit", "10"),
        (62, "BTCUSDT", "۵ دقیقه", "short", "stop_loss", "-4"),
        (63, "ETHUSDT", "۱۵ دقیقه", "long", "manual_close", "2"),
    ]
    for position_id, symbol, timeframe, side, reason, stored_pnl in specs:
        position = SimpleNamespace(
            id=position_id, status="closed", symbol=symbol, timeframe=timeframe,
            side=side, realized_pnl=stored_pnl,
            state_json='{"renewal_fees":"0","quantity":"1","remaining_quantity":"0","strategy":"swing"}',
            closed_at=stamp, updated_at=stamp, opened_at=stamp,
        )
        positions.append(position)
        exit_price = "110.1" if stored_pnl == "10" else "103.9" if stored_pnl == "-4" else "102.1"
        fills.extend([
            SimpleNamespace(position_id=position_id, reason="entry", price="100", quantity="1", fee="0", slippage="0"),
            SimpleNamespace(position_id=position_id, reason=reason, price=exit_price, quantity="1", fee="0.1", slippage="0"),
        ])

    report = build_paper_performance_report(
        positions, fills, initial_equity="1000", realized_pnl="8",
        unrealized_pnl="0", current_equity="1008",
    )

    assert report["auditable_closed_trades"] == 3
    assert report["avg_win_usdt"] == "6"
    assert report["avg_loss_usdt_abs"] == "4"
    assert report["avg_win_to_loss_ratio"] == "1.5000"
    assert report["breakdown_by_symbol"]["BTCUSDT"]["trades"] == 2
    assert report["breakdown_by_timeframe"]["۵ دقیقه"]["trades"] == 2
    assert report["breakdown_by_direction"]["short"]["losses"] == 1
    assert report["breakdown_by_exit_reason"]["stop_loss"]["net_pnl_usdt"] == "-4"


def test_report_keeps_period_return_when_open_fill_coverage_is_incomplete():
    period_start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    period_end = period_start + timedelta(days=30)
    closed_at = period_start + timedelta(days=2)
    closed = SimpleNamespace(
        id=71, status="closed", side="long", symbol="BTCUSDT", timeframe="15m",
        realized_pnl="9.727",
        state_json='{"renewal_fees":"0","quantity":"1","remaining_quantity":"0"}',
        opened_at=period_start + timedelta(days=1), closed_at=closed_at, updated_at=closed_at,
    )
    open_position = SimpleNamespace(
        id=72, status="open", side="long", symbol="ETHUSDT", timeframe="15m",
        realized_pnl="0",
        state_json='{"renewal_fees":"0","quantity":"1","remaining_quantity":"1"}',
        opened_at=period_start + timedelta(days=3), closed_at=None, updated_at=period_start + timedelta(days=3),
    )
    fills = [
        SimpleNamespace(position_id=71, reason="entry", price="100", quantity="1", fee="0.13", slippage="0", created_at=period_start + timedelta(days=1)),
        SimpleNamespace(position_id=71, reason="take_profit", price="110", quantity="1", fee="0.143", slippage="0", created_at=closed_at),
    ]

    report = build_paper_performance_report(
        [closed, open_position], fills,
        initial_equity="1000", realized_pnl="9.727", unrealized_pnl="2.5",
        current_equity="1012.227", open_equity_contribution="2.5",
        open_equity_contribution_complete=True,
        period_start=period_start, period_end=period_end,
    )

    assert report["auditable_closed_trades"] == 1
    assert report["open_fill_data_complete"] is False
    assert report["period_return_available"] is True
    assert report["period_start_equity"] == "1000.000"
    assert report["drawdown_available"] is False
    assert report["max_drawdown_pct"] is None


def test_report_does_not_fall_back_to_unrealized_pnl_when_open_equity_contribution_is_none():
    report = build_paper_performance_report(
        [],
        [],
        initial_equity="1000",
        realized_pnl="0",
        unrealized_pnl="2.5",
        current_equity="1002.5",
        open_equity_contribution=None,
        open_equity_contribution_complete=True,
    )

    assert report["unrealized_pnl"] == "2.5"
    assert report["open_equity_contribution"] is None
    assert report["net_open_equity_pnl"] is None
