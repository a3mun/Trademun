"""Mocked tests for stricter broadcast filters, 4h market status report, and scheduler wiring."""

import ast
import math
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

from services import notifier


def _signal(**overrides):
    signal = {
        "ticker": "BTC-USDT",
        "source": "nobitex",
        "tf": "۱۵ دقیقه",
        "strategy": "swing",
        "market_type": "futures",
        "risk_profile": "aggressive",
        "direction": "long",
        "signal": "LONG",
        "confidence": 65,
        "price": 100.0,
        "sl": 95.0,
        "tp": 110.0,
        "rr": 2.0,
        "rr_net": 1.2,
        "is_worthwhile": True,
    }
    signal.update(overrides)
    return signal


def test_stricter_min_confidence_thresholds_by_strategy():
    assert notifier._should_skip(_signal(strategy="scalp", confidence=49), "telegram")
    assert not notifier._should_skip(_signal(strategy="scalp", confidence=50), "telegram")

    assert notifier._should_skip(_signal(strategy="swing", confidence=59), "bale")
    assert not notifier._should_skip(_signal(strategy="swing", confidence=60), "bale")

    assert notifier._should_skip(_signal(strategy="position", confidence=67), "telegram")
    assert not notifier._should_skip(_signal(strategy="position", confidence=68), "telegram")


def test_min_raw_and_net_rr_gates_block_marginal_signals():
    assert notifier._should_skip(_signal(rr=1.19, rr_net=0.8), "telegram")
    assert notifier._should_skip(_signal(rr=2.0, rr_net=0.49), "bale")
    assert not notifier._should_skip(_signal(rr=1.2, rr_net=0.5), "telegram")


def test_weak_signal_text_and_high_risk_trap_gates():
    assert notifier._should_skip(
        _signal(signal="خرید ضعیف", confidence=64), "telegram"
    )
    assert not notifier._should_skip(
        _signal(signal="خرید ضعیف", confidence=65), "telegram"
    )
    assert notifier._should_skip(
        _signal(traps_summary={"has_high_risk": True}, confidence=84), "bale"
    )
    assert not notifier._should_skip(
        _signal(traps_summary={"has_high_risk": True}, confidence=85), "bale"
    )


def test_tighter_cooldown_constants_and_duplicate_suppression():
    assert notifier._TF_COOLDOWN_SEC["۱ دقیقه"] == 180
    assert notifier._TF_COOLDOWN_SEC["۵ دقیقه"] == 360
    assert notifier._TF_COOLDOWN_SEC["۱۵ دقیقه"] == 900
    assert notifier._TF_COOLDOWN_SEC["۳۰ دقیقه"] == 1800
    assert notifier._TF_COOLDOWN_SEC["۱ ساعت"] == 3600
    assert notifier._TF_COOLDOWN_SEC["روزانه"] == 14400
    assert notifier._CROSS_SOURCE_COOLDOWN_SEC == 900

    notifier._last_sent["bale"].clear()
    first = _signal()
    assert not notifier._is_recent_duplicate(first, "bale")
    notifier._mark_signal_sent(first, "bale")
    variant = _signal(ticker="BTC_USD", source="wallex", tf="۳۰ دقیقه")
    assert notifier._is_recent_duplicate(variant, "bale")


def test_build_market_status_message_formats_jalali_and_units():
    # 2027-01-01 12:00 UTC == 15:30 Asia/Tehran == 1405/10/11
    now = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
    payload = {
        "prices": {
            "dollar": "۹۲,۵۰۰",
            "brent": 74.35,
            "ons": 2915.4,
            "sekee": 62800000,
            "geram18": 6120000,
        }
    }
    msg = notifier.build_market_status_message(payload, now=now)
    assert msg is not None
    assert "وضعیت بازار: 11/10/1405   15:30" in msg
    assert "دلار آزاد: 92,500 تومان" in msg
    assert "نفت برنت: 74.35 دلار" in msg
    assert "انس طلا: 2,915.4 دلار" in msg
    assert "سکه امامی: 62,800,000 تومان" in msg
    assert "طلا 18 عیار: 6,120,000 تومان" in msg
    assert "🌠 تحلیل بازارهای مالی با تریدمون" in msg
    assert "trademun.ir - @trademun" in msg
    assert msg.splitlines()[-1] == notifier.MARKET_STATUS_HASHTAGS
    assert len(notifier.MARKET_STATUS_HASHTAGS.split()) == 5


def test_build_market_status_message_handles_missing_and_invalid_values():
    now = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
    payload = {
        "prices": {
            "dollar": 92500,
            "brent": None,
            "ons": float("nan"),
            "sekee": -5,
            "geram18": "bad",
        }
    }
    msg = notifier.build_market_status_message(payload, now=now)
    assert msg is not None
    assert "None" not in msg
    assert "nan" not in msg.lower()
    assert "دلار آزاد: 92,500 تومان" in msg
    assert "نفت برنت: نامشخص" in msg
    assert "انس طلا: نامشخص" in msg
    assert "سکه امامی: نامشخص" in msg
    assert "طلا 18 عیار: نامشخص" in msg

    assert notifier.build_market_status_message({"prices": {}}, now=now) is None
    assert notifier.build_market_status_message(
        {"prices": {"dollar": None, "brent": float("inf")}}, now=now
    ) is None


def test_notify_market_status_respects_flags_and_isolates_channel_failures(monkeypatch):
    payload = {"prices": {"dollar": 92500, "brent": 74.0}}
    now = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
    calls = []

    def fake_post(url, json=None, timeout=15):
        calls.append((url, json))
        if "telegram" in url:
            raise RuntimeError("simulated telegram outage")
        resp = MagicMock()
        resp.status_code = 200
        return resp

    monkeypatch.setattr(notifier.requests, "post", fake_post)
    monkeypatch.setattr(notifier, "DISABLE_NOTIFY", False)
    monkeypatch.setattr(notifier.settings, "DISABLE_NOTIFICATIONS", "false")
    monkeypatch.setattr(notifier.settings, "MARKET_STATUS_NOTIFY_ENABLED", True)
    monkeypatch.setattr(notifier.settings, "TELEGRAM_BOT_TOKEN", "tg-test-token")
    monkeypatch.setattr(notifier.settings, "TELEGRAM_CHAT_ID", "@tg_test")
    monkeypatch.setattr(notifier.settings, "BALE_BOT_TOKEN", "bale-test-token")
    monkeypatch.setattr(notifier.settings, "BALE_CHAT_ID", "@bale_test")

    result = notifier.notify_market_status(payload=payload, now=now)
    assert result == {"skipped": None, "telegram": False, "bale": True}
    assert len(calls) == 2

    # Disabled market status flag -> zero HTTP calls
    calls.clear()
    monkeypatch.setattr(notifier.settings, "MARKET_STATUS_NOTIFY_ENABLED", False)
    assert notifier.notify_market_status(payload=payload, now=now) == {
        "skipped": "market_status_disabled",
        "telegram": False,
        "bale": False,
    }
    assert calls == []

    # Global DISABLE_NOTIFICATIONS -> zero HTTP calls
    monkeypatch.setattr(notifier.settings, "MARKET_STATUS_NOTIFY_ENABLED", True)
    monkeypatch.setattr(notifier.settings, "DISABLE_NOTIFICATIONS", "true")
    assert notifier.notify_market_status(payload=payload, now=now) == {
        "skipped": "notifications_disabled",
        "telegram": False,
        "bale": False,
    }
    assert calls == []


def test_notify_market_status_skips_unconfigured_channel_without_http(monkeypatch):
    payload = {"prices": {"dollar": 92500}}
    now = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
    calls = []

    def fake_post(url, json=None, timeout=15):
        calls.append(url)
        resp = MagicMock()
        resp.status_code = 200
        return resp

    monkeypatch.setattr(notifier.requests, "post", fake_post)
    monkeypatch.setattr(notifier, "DISABLE_NOTIFY", False)
    monkeypatch.setattr(notifier.settings, "DISABLE_NOTIFICATIONS", "false")
    monkeypatch.setattr(notifier.settings, "MARKET_STATUS_NOTIFY_ENABLED", True)
    monkeypatch.setattr(notifier.settings, "TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setattr(notifier.settings, "TELEGRAM_CHAT_ID", "")
    monkeypatch.setattr(notifier.settings, "BALE_BOT_TOKEN", "bale-test-token")
    monkeypatch.setattr(notifier.settings, "BALE_CHAT_ID", "@bale_test")

    result = notifier.notify_market_status(payload=payload, now=now)
    assert result == {"skipped": None, "telegram": False, "bale": True}
    assert len(calls) == 1
    assert "tapi.bale.ai" in calls[0]


def test_scheduler_registers_4h_market_status_report_job():
    source = Path("api/scheduler_worker.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert any(
        isinstance(node, ast.FunctionDef) and node.name == "run_market_status_report"
        for node in tree.body
    )
    assert 'id="market_status_report"' in source
    assert 'CronTrigger(minute="5", hour="*/4", timezone=ZoneInfo("Asia/Tehran"))' in source
    assert "max_instances=1" in source
    assert "coalesce=True" in source
