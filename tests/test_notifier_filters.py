"""Regression tests for notification quality gates and duplicate suppression."""

from services import notifier


def _signal(**overrides):
    signal = {
        "ticker": "BTC-USD",
        "source": "nobitex",
        "tf": "۵ دقیقه",
        "strategy": "swing",
        "market_type": "futures",
        "risk_profile": "aggressive",
        "direction": "long",
        "signal": "LONG",
        "confidence": 60,
        "price": 100.0,
        "sl": 95.0,
        "tp": 110.0,
        "rr": 2.0,
        "rr_net": 1.5,
        "is_worthwhile": True,
    }
    signal.update(overrides)
    return signal


def test_negative_or_missing_net_rr_is_rejected():
    assert notifier._should_skip(_signal(rr_net=-0.01), "telegram")
    assert notifier._should_skip(_signal(rr_net=0.0), "bale")
    assert notifier._should_skip(_signal(rr_net=None), "telegram")


def test_wrong_entry_sl_tp_geometry_is_rejected():
    assert notifier._should_skip(_signal(tp=99.0), "telegram")
    assert notifier._should_skip(
        _signal(direction="short", signal="SHORT", sl=95.0, tp=90.0), "bale"
    )


def test_low_worthwhile_swing_is_blocked_but_strong_bypass_survives():
    assert notifier._should_skip(_signal(confidence=60, is_worthwhile=False), "telegram")
    assert not notifier._should_skip(
        _signal(confidence=65, is_worthwhile=False), "telegram"
    )


def test_message_displays_only_raw_rr():
    message = notifier._build_message(_signal(rr=2.25, rr_net=1.35), is_telegram=False)
    assert "ریسک به ریوارد: 2.25" in message
    assert "R:R خام:" not in message
    assert "R:R خالص:" not in message

    telegram_message = notifier._build_message(
        _signal(rr=2.25, rr_net=1.35), is_telegram=True
    )
    assert "ریسک به ریوارد: <b>2.25</b>" in telegram_message
    assert "R:R:" not in telegram_message


def test_cross_exchange_and_timeframe_duplicate_is_suppressed():
    notifier._last_sent["telegram"].clear()
    original = _signal()
    assert not notifier._is_recent_duplicate(original, "telegram")
    notifier._mark_signal_sent(original, "telegram")

    variant = _signal(
        ticker="BTC_USDT",
        source="bitpin",
        tf="۱۵ دقیقه",
    )
    assert notifier._is_recent_duplicate(variant, "telegram")


def test_opposite_direction_is_not_suppressed_by_asset_cooldown():
    notifier._last_sent["telegram"].clear()
    original = _signal()
    notifier._mark_signal_sent(original, "telegram")

    opposite = _signal(
        direction="short",
        signal="SHORT",
        sl=105.0,
        tp=90.0,
        rr=2.0,
        rr_net=1.5,
    )
    assert not notifier._is_recent_duplicate(opposite, "telegram")


def test_price_formatter_preserves_fractional_precision():
    assert notifier._format_price(93.327) == "93.327"
    assert notifier._format_price(1234.5678) == "1,234.5678"
