from services.notifier import _build_message


def _signal():
    return {
        "ticker": "BTC-USD",
        "name": "Bitcoin",
        "source": "nobitex",
        "tf": "۵ دقیقه",
        "signal": "LONG",
        "direction": "long",
        "confidence": 85,
        "strategy": "swing",
        "market_type": "spot",
        "risk_profile": "conservative",
        "price": 50000,
        "sl": 49000,
        "tp": 52000,
        "rr": 2.0,
        "tp_levels": {},
        "traps": {},
    }


def test_shared_signal_caption_uses_analysis_score_not_probability():
    for is_telegram in (False, True):
        message = _build_message(_signal(), is_telegram=is_telegram)
        assert "امتیاز تحلیل: 85 از 100" in message
        assert "اطمینان" not in message
        assert "احتمال" not in message
        assert "(85%)" not in message
