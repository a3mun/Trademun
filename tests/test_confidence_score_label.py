from services.notifier import _build_message, _confidence_label


def test_confidence_label_describes_an_analysis_score_not_certainty():
    for score in (30, 50, 70, 85, 95):
        _, label = _confidence_label(score, "swing")
        assert "امتیاز تحلیلی" in label
        assert "اطمینان" not in label
        assert "احتمال" not in label


def test_shared_signal_caption_does_not_present_score_as_probability():
    message = _build_message(
        {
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
        },
        is_telegram=False,
    )

    assert "امتیاز تحلیلی بسیار بالا (85/100)" in message
    assert "(85%)" not in message
