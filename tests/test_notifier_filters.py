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
    assert "امتیاز تحلیل: 60 از 100" in message
    assert "R:R خام:" not in message
    assert "R:R خالص:" not in message

    telegram_message = notifier._build_message(
        _signal(rr=2.25, rr_net=1.35), is_telegram=True
    )
    assert "ریسک به ریوارد: <b>2.25</b>" in telegram_message
    assert "امتیاز تحلیل: 60 از 100" in telegram_message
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


def test_price_formatter_uses_market_appropriate_precision():
    assert notifier._format_price(16100000000.0, "BTC-IRT") == "16,100,000,000"
    assert notifier._format_price(15670256832.694828, "BTC-IRT") == "15,670,256,833"
    assert notifier._format_price(96250.357, "BTC-USDT") == "96,250.36"
    assert notifier._format_price(0.055, "DOGE-USDT") == "0.055"
    assert notifier._format_price(0.00001234, "SHIB-USDT") == "0.00001234"


def test_message_formats_entry_targets_and_tp_ladder_consistently():
    signal = _signal(
        ticker="BTC-IRT",
        price=16100000000,
        tp=15670256832.694828,
        sl=16400820217.11362,
        tp_levels={
            "tp1": 15958184754.789293,
            "tp2": 15816369509.578587,
            "tp3": 15670256832.694828,
        },
    )
    message = notifier._build_message(signal, is_telegram=False)
    assert "ورود: 16,100,000,000" in message
    assert "حد سود: 15,670,256,833" in message
    assert "حد ضرر: 16,400,820,217" in message
    assert "TP1: 15,958,184,755" in message
    assert "TP2: 15,816,369,510" in message


def test_subunit_signal_prices_are_rounded_consistently_with_tp_ladder():
    cases = [
        ("XRP-USD", 0.84707, 0.965427, 0.6704177984073988, 0.788775, 0.73048, 0.670418, "0.670418"),
        ("DOGE-USD", 0.0552, 0.06118110656576233, 0.04390235426467115, 0.051472, 0.047744, 0.043902, "0.043902"),
    ]
    for ticker, entry, sl, tp, tp1, tp2, tp3, expected_tp in cases:
        signal = _signal(
            ticker=ticker,
            direction="short",
            price=entry,
            sl=sl,
            tp=tp,
            rr=1.5,
            rr_net=1.2,
            tp_levels={"tp1": tp1, "tp2": tp2, "tp3": tp3},
        )
        bale_message = notifier._build_message(signal, is_telegram=False)
        telegram_message = notifier._build_message(signal, is_telegram=True)
        assert f"حد سود: {expected_tp}" in bale_message
        assert f"TP3: {expected_tp}" in bale_message
        assert f"حد سود: <code>{expected_tp}</code>" in telegram_message
        assert f"TP3: <code>{expected_tp}</code>" in telegram_message


def test_micro_price_precision_is_preserved():
    assert notifier._format_price(0.00001234, "SHIB-USDT") == "0.00001234"
