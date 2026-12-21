from types import SimpleNamespace

from services.backtest_service import _compute_core_stats


def _row(**overrides):
    values = {
        "expired": False,
        "expired_bias": None,
        "exit_reason": None,
        "tp_hit_level": 0,
        "result": None,
        "trend_predicted_at_entry": "up",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_unknown_timeouts_are_reported_but_excluded_from_accuracy_denominators():
    rows = [
        _row(exit_reason="tp1_hit", tp_hit_level=1, result="win"),
        _row(exit_reason="sl_hit", result="loss"),
        _row(expired=True, expired_bias="flat", exit_reason="timeout"),
        _row(expired=True, expired_bias="unknown", exit_reason="timeout"),
    ]

    stats = _compute_core_stats(rows)

    assert stats["total"] == 4
    assert stats["unknown"] == 1
    assert stats["closed_real"] == 3
    assert stats["timeout_flats"] == 1
    assert stats["tp_hits"] == 1
    assert stats["sl_hits"] == 1
    assert stats["win_rate"] == 33.33
    assert stats["loss_rate"] == 33.33
    assert stats["direction_accuracy"] == 33.33
    assert stats["trend_correct"] == 1
    assert stats["trend_wrong"] == 1
    assert stats["trend_accuracy"] == 50.0
