from types import SimpleNamespace

import pytest

from services.trading_bot_signal_analytics import (
    build_signal_report,
    load_recent_verified_signal_report,
)


def signal(**overrides):
    values = {
        "ticker": "BTCUSDT",
        "tf": "۱۵ دقیقه",
        "confidence": 75,
        "direction": "long",
        "strategy": "swing",
        "regime": "range",
        "risk_profile": "conservative",
        "result": "win",
        "expired": False,
        "expired_bias": None,
        "rr_net": 1.25,
        "price": 100.0,
        "sl": 95.0,
        "exit_price": 110.0,
        "fee_pct": 0.1,
        "timestamp": None,
        "result_time": None,
    }
    values.update(overrides)
    if "sl" not in overrides:
        values["sl"] = 105.0 if values["direction"] == "short" else 95.0
    if "exit_price" not in overrides:
        is_short = values["direction"] == "short"
        if values["result"] == "win":
            values["exit_price"] = 90.0 if is_short else 110.0
        else:
            values["exit_price"] = 105.0 if is_short else 95.0
    return SimpleNamespace(**values)


def test_report_groups_by_symbol_timeframe_and_confidence():
    rows = [
        signal(result="win"),
        signal(result="loss", confidence=72),
        signal(ticker="ETHUSDT", tf="۱ ساعت", confidence=82, direction="short"),
    ]

    report = build_signal_report(rows, min_group_samples=2)

    assert report["meta"]["sample_size"] == 3
    assert report["meta"]["return_metric_scope"] == "modeled_round_trip_cost_adjusted_signal_estimate_not_exchange_fills"
    assert report["overall"]["wins"] == 2
    assert report["overall"]["losses"] == 1
    assert report["overall"]["win_rate_pct"] == pytest.approx(66.67)
    assert report["overall"]["win_rate_scope"] == "target_or_stop_outcome_not_net_profit"
    assert report["overall"]["realized_net_r_sample"] == 3
    assert report["overall"]["net_expectancy_r"] > 0
    assert report["overall"]["profit_factor"] > 1
    assert report["overall"]["max_drawdown_r"] > 0
    assert report["by"]["symbol"]["BTCUSDT"]["signals"] == 2
    assert report["by"]["symbol_timeframe"]["BTCUSDT|۱۵ دقیقه"]["signals"] == 2
    assert report["by"]["confidence"]["70-79"]["signals"] == 2
    assert report["by"]["symbol"]["BTCUSDT"]["sample_sufficient"] is True
    assert report["by"]["symbol"]["BTCUSDT"]["live_trading_eligible"] is False


def test_expired_rows_are_not_counted_as_wins_or_losses():
    report = build_signal_report(
        [signal(result=None, expired=True, expired_bias="flat"), signal(result="win")],
        min_group_samples=1,
    )

    assert report["overall"]["wins"] == 1
    assert report["overall"]["losses"] == 0
    assert report["overall"]["expired"] == 1
    assert report["overall"]["decided"] == 1
    assert report["overall"]["win_rate_pct"] == 100.0
    assert report["overall"]["signal_success_rate_pct"] == 50.0
    assert report["overall"]["resolution_rate_pct"] == 50.0



def test_all_signal_success_rate_counts_neutral_expirations_in_denominator():
    rows = (
        [signal(result="win") for _ in range(80)]
        + [signal(result="loss") for _ in range(10)]
        + [signal(result=None, expired=True, expired_bias="flat") for _ in range(94)]
    )

    report = build_signal_report(rows, min_group_samples=20)
    overall = report["overall"]

    assert overall["signals"] == 184
    assert overall["wins"] == 80
    assert overall["losses"] == 10
    assert overall["expired"] == 94
    assert overall["win_rate_pct"] == pytest.approx(88.89)
    assert overall["signal_success_rate_pct"] == pytest.approx(43.48)
    assert overall["resolution_rate_pct"] == pytest.approx(48.91)



def test_planned_rr_is_not_reported_as_realized_pnl():
    report = build_signal_report([signal(rr_net=1.7)])

    assert report["overall"]["avg_planned_rr_net"] == 1.7
    assert "realized_pnl" not in report["overall"]
    assert "live_trading_eligible" in report["overall"]


@pytest.mark.parametrize("sample_size", [0, 501, -1])
def test_sample_size_is_bounded(sample_size):
    with pytest.raises(ValueError):
        build_signal_report([], sample_size=sample_size)


def test_loader_uses_select_only_and_caps_sample():
    class FakeResult:
        def all(self):
            return [signal()]

    class FakeSession:
        def __init__(self):
            self.statement = None

        def exec(self, statement):
            self.statement = statement
            return FakeResult()

    session = FakeSession()
    report = load_recent_verified_signal_report(session, sample_size=25)

    assert report["meta"]["requested_sample_size"] == 25
    assert report["meta"]["sample_size"] == 1
    assert session.statement is not None
    assert "LIMIT" in str(session.statement).upper()



def test_report_groups_by_symbol_timeframe_and_confidence_together():
    rows = [
        signal(ticker="BTC-USD", confidence=82, result="win"),
        signal(confidence=75, result="loss"),
        signal(ticker="ETHUSDT", confidence=82, result="win"),
    ]

    report = build_signal_report(rows, min_group_samples=1)

    groups = report["by"]["symbol_timeframe_confidence"]
    assert groups["BTCUSDT|۱۵ دقیقه|80-100"]["signals"] == 1
    assert groups["BTCUSDT|۱۵ دقیقه|70-79"]["signals"] == 1
    assert groups["ETHUSDT|۱۵ دقیقه|80-100"]["signals"] == 1
    exact = report["by"]["symbol_timeframe_confidence_direction_regime"]
    assert exact["BTCUSDT|۱۵ دقیقه|80-100|long|range"]["signals"] == 1
    strategy_group = report["by"]["symbol_timeframe_confidence_direction_regime_strategy"]
    assert strategy_group["BTCUSDT|۱۵ دقیقه|80-100|long|range|swing"]["signals"] == 1
    strict = report["by"]["symbol_timeframe_confidence_direction_regime_strategy_risk"]
    assert strict["BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative"]["signals"] == 1
    assert report["by"]["regime"]["range"]["signals"] == 3
    assert report["by"]["symbol"]["BTCUSDT"]["signals"] == 2


def test_symbol_aliases_normalize_internal_usd_and_exchange_usdt_tickers():
    from services.trading_bot_signal_analytics import normalize_signal_symbol

    assert normalize_signal_symbol("BTC-USD") == "BTCUSDT"
    assert normalize_signal_symbol("BTC_USD") == "BTCUSDT"
    assert normalize_signal_symbol("BTCUSD") == "BTCUSDT"
    assert normalize_signal_symbol("BTC_USDT") == "BTCUSDT"
    assert normalize_signal_symbol("BTC-USDT") == "BTCUSDT"
    assert normalize_signal_symbol("BTCUSDT") == "BTCUSDT"
    assert normalize_signal_symbol("XAUT-USD") == "XAUTUSDT"
    assert normalize_signal_symbol("PAXGUSDT") == "PAXGUSDT"
    assert normalize_signal_symbol("UNKNOWN-USD") == "UNKNOWN-USD"
    assert normalize_signal_symbol("UNKNOWN_USDT") == "UNKNOWN_USDT"


def test_profit_factor_is_unavailable_when_sample_has_no_losses():
    report = build_signal_report(
        [signal(result="win", exit_price=110.0) for _ in range(3)],
        min_group_samples=1,
    )
    assert report["overall"]["profit_factor"] is None


def test_legacy_tsetmc_net_r_is_excluded_without_verified_analysis_entry_basis():
    rows = [
        signal(
            ticker="نماد",
            source="tsetmc",
            result="win",
            execution_cost_json=None,
        ),
        signal(
            ticker="نماد",
            source="tsetmc",
            result="win",
            execution_cost_json='{"entry_price_basis":"analysis_reference"}',
        ),
    ]
    report = build_signal_report(rows, min_group_samples=1)

    assert report["meta"]["legacy_entry_basis_unverified"] == 1
    assert report["overall"]["wins"] == 2
    assert report["overall"]["realized_net_r_sample"] == 1
