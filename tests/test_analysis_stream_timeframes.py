from api.analysis_timeframes import prioritize_timeframes


def test_prioritize_timeframes_keeps_every_supported_timeframe():
    supported = ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"]

    result = prioritize_timeframes("۱۵ دقیقه", supported)

    assert result == ["۱۵ دقیقه", "۱ دقیقه", "۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"]
    assert set(result) == set(supported)
    assert len(result) == len(supported)


def test_prioritize_timeframes_deduplicates_without_dropping_other_frames():
    supported = ["۵ دقیقه", "۱۵ دقیقه", "۵ دقیقه", "روزانه"]

    assert prioritize_timeframes("روزانه", supported) == ["روزانه", "۵ دقیقه", "۱۵ دقیقه"]


def test_prioritize_timeframes_preserves_order_when_selection_is_unknown():
    supported = ["۵ دقیقه", "۱۵ دقیقه", "روزانه"]

    assert prioritize_timeframes("۴ ساعت", supported) == supported


def test_product_analysis_does_not_disable_exchange_specific_timeframes():
    from core.contracts import is_ohlcv_supported, is_source_analysis_tf_supported

    assert is_source_analysis_tf_supported("۵ دقیقه", "wallex") is True
    assert is_ohlcv_supported("۵ دقیقه", "wallex") is False
    assert is_source_analysis_tf_supported("۳۰ دقیقه", "tsetmc") is True
    assert is_ohlcv_supported("۳۰ دقیقه", "tsetmc") is False
    assert is_source_analysis_tf_supported("۵ دقیقه", "tabdeal") is False
