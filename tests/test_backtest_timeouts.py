"""Regression tests for timeout outcomes and directional accuracy."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from services import backtest_service


def _closed(**overrides):
    values = {
        "expired": False,
        "expired_bias": None,
        "exit_reason": None,
        "result": None,
        "trend_predicted_at_entry": None,
        "tp_hit_level": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _pending_signal(entry_time):
    return SimpleNamespace(
        result=None,
        expired=False,
        sl=80.0,
        tp=120.0,
        price=100.0,
        timestamp=entry_time,
        timeout_planned_min=7,
        tf="۱ دقیقه",
        market_type="futures",
        ticker="TEST-USDT",
        source="nobitex",
        direction="long",
        tp_levels_json=None,
        tp_hit_level=None,
        exit_reason=None,
        expired_at_price=None,
        exit_price=None,
        expired_pnl_pct=None,
        expired_bias=None,
        result_time=None,
    )


@pytest.mark.parametrize(
    ("last_close", "expected_bias", "expected_pnl"),
    [(110.0, "win", 10.0), (90.0, "loss", -10.0), (100.0, "flat", 0.0)],
)
def test_due_signal_is_recorded_as_positive_or_negative_timeout(
    monkeypatch, last_close, expected_bias, expected_pnl
):
    now = datetime.now(timezone.utc)
    entry = now - timedelta(minutes=10)
    index = pd.date_range(entry + timedelta(minutes=1), periods=7, freq="min")
    candles = pd.DataFrame(
        {
            "high": [105.0] * 5 + [max(105.0, last_close), 105.0],
            "low": [95.0] * 5 + [min(95.0, last_close), 95.0],
            # The final fully closed candle is entry+6m; entry+7m closes
            # after the seven-minute timeout boundary and must be ignored.
            "close": [100.0] * 5 + [last_close, 100.0],
        },
        index=index,
    )
    monkeypatch.setattr(backtest_service, "fetch_ohlcv", lambda *args, **kwargs: candles)

    signal = _pending_signal(entry)
    outcome = backtest_service._check_one(signal)

    assert outcome == "expired"
    assert signal.expired is True
    assert signal.exit_reason == "timeout"
    assert signal.expired_bias == expected_bias
    assert signal.expired_pnl_pct == expected_pnl


def test_direction_accuracy_counts_timeout_win_loss_and_flat():
    rows = [
        _closed(exit_reason="tp_hit"),
        _closed(exit_reason="tp1_hit"),
        _closed(exit_reason="sl_hit", result="loss"),
        _closed(expired=True, expired_bias="win", exit_reason="timeout"),
        _closed(expired=True, expired_bias="loss", exit_reason="timeout"),
        _closed(expired=True, expired_bias="flat", exit_reason="timeout"),
    ]

    stats = backtest_service._compute_core_stats(rows)

    assert stats["tp_hits"] == 2
    assert stats["sl_hits"] == 1
    assert stats["timeout_wins"] == 1
    assert stats["timeout_losses"] == 1
    assert stats["timeout_flats"] == 1
    # (2 TP + 1 timeout-positive) / all 6 closed outcomes
    assert stats["direction_accuracy"] == 50.0
    assert stats["trend_accuracy"] is None


def test_uncomputed_backtest_profitability_metrics_are_unavailable_not_zero():
    from api.schemas import BacktestStats

    stats = BacktestStats()
    assert stats.profit_factor is None
    assert stats.expectancy is None
    assert stats.avg_rr is None
    assert stats.avg_rr_net is None
    assert stats.tp_hit_rate is None
    assert stats.avg_tp_level is None


def test_trend_accuracy_uses_only_non_neutral_trend_predictions():
    rows = [
        _closed(exit_reason="tp_hit", result="win", trend_predicted_at_entry="bull"),
        _closed(exit_reason="sl_hit", result="loss", trend_predicted_at_entry="bear"),
        _closed(expired=True, expired_bias="flat", exit_reason="timeout", trend_predicted_at_entry="flat"),
    ]
    stats = backtest_service._compute_core_stats(rows)
    assert stats["direction_accuracy"] == pytest.approx(33.33)
    assert stats["trend_correct"] == 1
    assert stats["trend_wrong"] == 1
    assert stats["trend_accuracy"] == 50.0


def test_legacy_tsetmc_timeout_does_not_calculate_return_from_live_display_price():
    from types import SimpleNamespace

    log = SimpleNamespace(
        source="tsetmc",
        ticker="IRO1ABC",
        execution_cost_json=None,
        price=100.0,
        direction="long",
        expired=False,
        expired_pnl_pct=0.0,
        expired_bias=None,
        exit_reason=None,
        expired_at_price=None,
        exit_price=None,
        result=None,
        result_time=None,
    )
    outcome = backtest_service._mark_expired(log, 110.0)
    assert outcome == "expired"
    assert log.expired is True
    assert log.expired_bias == "unknown"
    assert log.expired_pnl_pct is None

def test_core_stats_falls_back_to_legacy_result_and_tp_level_fields():
    rows = [
        _closed(result="win", exit_reason=None, tp_hit_level=1),
        _closed(result="win", exit_reason=None, tp_hit_level=3),
        _closed(result="loss", exit_reason=None, tp_hit_level=None),
        _closed(expired=True, expired_bias="win", exit_reason="timeout"),
        _closed(expired=True, expired_bias="flat", exit_reason="timeout"),
    ]

    stats = backtest_service._compute_core_stats(rows)

    assert stats["tp_hits"] == 2
    assert stats["sl_hits"] == 1
    assert stats["timeout_wins"] == 1
    assert stats["timeout_flats"] == 1
    assert stats["win_rate"] == 40.0
    assert stats["loss_rate"] == 20.0
    assert stats["direction_accuracy"] == 60.0




def test_candle_closing_after_timeout_cannot_trigger_take_profit(monkeypatch):
    now = datetime.now(timezone.utc)
    entry = now - timedelta(minutes=10)
    index = pd.date_range(entry + timedelta(minutes=1), periods=7, freq="min")
    candles = pd.DataFrame(
        {
            "high": [105.0] * 6 + [130.0],
            "low": [95.0] * 7,
            "close": [100.0] * 5 + [110.0, 125.0],
        },
        index=index,
    )
    monkeypatch.setattr(backtest_service, "fetch_ohlcv", lambda *args, **kwargs: candles)

    signal = _pending_signal(entry)
    outcome = backtest_service._check_one(signal)

    assert outcome == "expired"
    assert signal.exit_reason == "timeout"
    assert signal.result is None
    assert signal.exit_price == 110.0
    assert signal.tp_hit_level is None


def test_timeout_without_market_history_is_unknown_not_flat(monkeypatch):
    now = datetime.now(timezone.utc)
    entry = now - timedelta(minutes=10)
    monkeypatch.setattr(backtest_service, "fetch_ohlcv", lambda *args, **kwargs: None)

    signal = _pending_signal(entry)
    outcome = backtest_service._check_one(signal)

    assert outcome == "expired"
    assert signal.expired is True
    assert signal.expired_bias == "unknown"
    assert signal.expired_pnl_pct is None
    assert signal.expired_at_price is None
    assert signal.exit_price is None


def test_timeout_with_stale_candle_tail_is_unknown_not_flat(monkeypatch):
    now = datetime.now(timezone.utc)
    entry = now - timedelta(minutes=10)
    index = pd.DatetimeIndex([entry + timedelta(minutes=1)])
    candles = pd.DataFrame(
        {"high": [105.0], "low": [95.0], "close": [100.0]},
        index=index,
    )
    monkeypatch.setattr(backtest_service, "fetch_ohlcv", lambda *args, **kwargs: candles)

    signal = _pending_signal(entry)
    outcome = backtest_service._check_one(signal)

    assert outcome == "expired"
    assert signal.expired_bias == "unknown"
    assert signal.expired_pnl_pct is None
    assert signal.exit_price is None

def _swing_timeout_candles(entry, closes):
    entry_naive = entry.replace(tzinfo=None)
    pre_times = [
        entry_naive - timedelta(minutes=30 * (20 - index))
        for index in range(20)
    ]
    pre_lows = [99.0] * 20
    pre_lows[10:15] = [98.0, 97.0, 95.0, 97.0, 98.0]
    pre = pd.DataFrame(
        {
            "high": [101.0] * 20,
            "low": pre_lows,
            "close": [100.0] * 20,
        },
        index=pd.DatetimeIndex(pre_times),
    )
    post_times = [
        entry_naive + timedelta(minutes=30 * index)
        for index in range(len(closes))
    ]
    post = pd.DataFrame(
        {
            "high": [max(101.0, value + 1.0) for value in closes],
            "low": [min(99.0, value - 1.0) for value in closes],
            "close": closes,
        },
        index=pd.DatetimeIndex(post_times),
    )
    return pd.concat([pre, post]).sort_index()


def _swing_pending_signal(entry):
    signal = _pending_signal(entry)
    signal.tf = "۳۰ دقیقه"
    signal.strategy = "swing"
    signal.timeout_planned_min = 180
    return signal


def test_swing_structure_break_with_adverse_momentum_expires_signal(monkeypatch):
    now = datetime.now(timezone.utc)
    entry = now - timedelta(minutes=240)
    candles = _swing_timeout_candles(entry, [100.0, 99.0, 94.0, 93.0, 92.0, 91.0])
    monkeypatch.setattr(backtest_service, "fetch_ohlcv", lambda *args, **kwargs: candles)

    signal = _swing_pending_signal(entry)
    outcome = backtest_service._check_one(signal)

    assert outcome == "expired"
    assert signal.expired is True
    assert signal.exit_reason == "structure_invalidated"
    assert signal.expired_bias == "loss"
    assert signal.exit_price == 93.0
    assert signal.result_time == entry + timedelta(minutes=120)


def test_swing_timeout_extends_only_when_momentum_and_structure_remain_valid(monkeypatch):
    now = datetime.now(timezone.utc)
    entry = now - timedelta(minutes=240)
    candles = _swing_timeout_candles(entry, [100.0, 101.0, 102.0, 103.0, 104.0, 105.0])
    monkeypatch.setattr(backtest_service, "fetch_ohlcv", lambda *args, **kwargs: candles)

    signal = _swing_pending_signal(entry)
    outcome = backtest_service._check_one(signal)

    assert outcome == "extended"
    assert signal.expired is False
    assert signal.timeout_planned_min == 300


@pytest.mark.parametrize(
    ("timeframe", "expected_max"),
    [("۳۰ دقیقه", 300), ("۱ ساعت", 600)],
)
def test_swing_signal_timeout_respects_ten_candle_strategy_horizon(
    timeframe, expected_max
):
    from services.analyzer_service import _compute_timeout_planned_min

    result = {
        "signal_entry_price": 100.0,
        "atr": 1.0,
        "sl_tp": {"tp": 130.0},
    }

    assert (
        _compute_timeout_planned_min(
            result, timeframe, "futures", strategy="swing"
        )
        == expected_max
    )


def test_scalp_timeout_is_not_capped_by_swing_horizon():
    from services.analyzer_service import _compute_timeout_planned_min

    result = {
        "signal_entry_price": 100.0,
        "atr": 1.0,
        "sl_tp": {"tp": 130.0},
    }

    assert (
        _compute_timeout_planned_min(
            result, "۳۰ دقیقه", "futures", strategy="scalp"
        )
        == 1350
    )
