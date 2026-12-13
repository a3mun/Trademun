from types import SimpleNamespace

from services import trading_bot_signal_benchmark as benchmark


def valid_report():
    return {
        "meta": {
            "sample_size": 500,
            "requested_sample_size": 500,
            "source": "signals_log",
            "scope": "latest_closed_signals",
        },
        "overall": {"signals": 500, "decided": 300, "win_rate_pct": 52.0},
        "by": {"timeframe": {"۱ ساعت": {"signals": 120, "decided": 80}}},
    }


def test_remote_aggregate_benchmark_is_used_without_raw_signal_rows(monkeypatch):
    payload = {"ok": True, "report": valid_report(), "aggregate_only": True}
    requests = []
    def fake_get(*args, **kwargs):
        requests.append((args, kwargs))
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)
    monkeypatch.setattr(benchmark.httpx, "get", fake_get)
    monkeypatch.setattr(
        benchmark,
        "load_recent_verified_signal_report",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("local fallback not expected")),
    )

    report, source = benchmark.load_opportunity_signal_report(
        object(),
        remote_url="https://api.trademun.ir/trading-bot/paper/historical-benchmark",
        api_key="test-admin-key",
    )

    assert requests[0][1]["headers"]["X-API-Key"] == "test-admin-key"
    assert source == "production_server"
    assert report["meta"]["origin"] == "production_server"
    assert report["overall"]["signals"] == 500


def test_remote_benchmark_rejects_non_https_and_falls_back_to_local(monkeypatch):
    local = valid_report()
    monkeypatch.setattr(
        benchmark.httpx,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("HTTP must not be called")),
    )
    monkeypatch.setattr(
        benchmark,
        "load_recent_verified_signal_report",
        lambda *args, **kwargs: local,
    )

    report, source = benchmark.load_opportunity_signal_report(
        object(),
        remote_url="http://api.trademun.ir/trading-bot/paper/historical-benchmark",
        api_key="test-admin-key",
    )

    assert report is local
    assert source == "local_fallback"


def test_invalid_remote_aggregate_falls_back_to_local(monkeypatch):
    local = valid_report()
    monkeypatch.setattr(
        benchmark.httpx,
        "get",
        lambda *args, **kwargs: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"ok": True, "report": {"raw_signals": [{"id": 1}]}},
        ),
    )
    monkeypatch.setattr(
        benchmark,
        "load_recent_verified_signal_report",
        lambda *args, **kwargs: local,
    )

    report, source = benchmark.load_opportunity_signal_report(
        object(),
        remote_url="https://api.trademun.ir/trading-bot/paper/historical-benchmark",
        api_key="test-admin-key",
    )

    assert report is local
    assert source == "local_fallback"
