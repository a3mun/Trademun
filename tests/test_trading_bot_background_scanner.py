import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.models import TradingBotPaperEvent, TradingBotPaperSession, User
from services.trading_bot_background_scanner import process_background_opportunity_scans


@pytest.fixture
def scanner_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            User(id=771, phone="09120000771", is_active=True),
            User(id=772, phone="09120000772", is_active=True),
        ])
        db.commit()
        yield db
    engine.dispose()


def _session(user_id: int, *, enabled: bool = True):
    now = datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    config = {
        "mode": "paper",
        "execution_authorized": False,
        "opportunity_background_scan_enabled": enabled,
        "opportunity_preferences": {
            "symbols": ["BTCUSDT"],
            "timeframes": ["۱۵ دقیقه"],
            "direction": "both",
        },
    }
    return TradingBotPaperSession(
        user_id=user_id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        config_json=json.dumps(config),
        started_at=now,
        updated_at=now,
    )


def _market_universe():
    return [{"symbol": "BTCUSDT", "ticker": "BTC-USD", "buy_enabled": True, "sell_enabled": True, "max_leverage": "5"}]


def _candidate():
    return {
        "ticker": "BTC-USD",
        "source": "nobitex",
        "market_type": "futures",
        "market_symbol": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "confidence": 80,
        "price": 100,
        "stop_loss": 95,
        "take_profit": 112,
        "rr_net": 2.0,
        "analysis_fingerprint": "stable-btc-15m-signal",
        "execution_authorized": False,
    }


def _mock_analysis(monkeypatch):
    import services.trading_bot_background_scanner as scanner
    monkeypatch.setattr(scanner, "fetch_public_margin_market_catalog", lambda **kwargs: {})
    monkeypatch.setattr(scanner, "available_nobitex_margin_symbols", lambda _: _market_universe())
    monkeypatch.setattr(scanner, "validate_opportunity_preferences", lambda prefs, **kwargs: prefs)
    monkeypatch.setattr(scanner, "default_opportunity_preferences", lambda markets: {
        "symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"], "direction": "both"
    })
    monkeypatch.setattr(scanner, "analyze_bot_symbol", lambda *args, **kwargs: {
        "candidates": [_candidate()], "rejected": [], "execution_authorized": False
    })
    monkeypatch.setattr(
        "services.trading_bot_signal_benchmark.load_opportunity_signal_report",
        lambda *args, **kwargs: ({}, "local_database"),
    )
    monkeypatch.setattr(
        "services.trading_bot_opportunity_selector.rank_opportunity_candidates",
        lambda candidates, evidence, **kwargs: {
            "candidate_count": len(candidates),
            "screenable_count": len(candidates),
            "blocked_count": 0,
            "ranked_candidates": candidates,
            "blocked_candidates": [],
        },
    )


def test_background_scanner_requires_explicit_session_opt_in(scanner_db, monkeypatch):
    import services.trading_bot_background_scanner as scanner
    scanner_db.add(_session(771, enabled=False))
    scanner_db.commit()
    monkeypatch.setattr(
        scanner, "fetch_public_margin_market_catalog",
        lambda **kwargs: pytest.fail("disabled scanner must not fetch markets"),
    )
    stats = process_background_opportunity_scans(
        scanner_db, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )
    assert stats["sessions_seen"] == 1
    assert stats["enabled"] == 0
    assert stats["scanned"] == 0


def test_background_scanner_pauses_when_main_workspace_is_selected(scanner_db, monkeypatch):
    import services.trading_bot_background_scanner as scanner

    row = _session(771)
    config = json.loads(row.config_json)
    config["selected_account_mode"] = "main"
    row.config_json = json.dumps(config)
    scanner_db.add(row)
    scanner_db.commit()
    monkeypatch.setattr(
        scanner, "fetch_public_margin_market_catalog",
        lambda **kwargs: pytest.fail("main mode must not run demo opportunity scans"),
    )

    stats = process_background_opportunity_scans(
        scanner_db, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )

    assert stats["sessions_seen"] == 1
    assert stats["enabled"] == 0
    assert stats["scanned"] == 0
    assert scanner_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type == "opportunity_scan",
            TradingBotPaperEvent.user_id == 771,
        )
    ).first() is None


def test_background_scanner_persists_scan_and_deduplicates_signal_events(scanner_db, monkeypatch):
    _mock_analysis(monkeypatch)
    scanner_db.add(_session(771))
    scanner_db.commit()
    first_time = datetime(2026, 12, 13, 8, tzinfo=timezone.utc)

    first = process_background_opportunity_scans(scanner_db, now=first_time)
    second = process_background_opportunity_scans(
        scanner_db, now=first_time + timedelta(minutes=10)
    )

    assert first["scanned"] == 1
    assert first["candidates"] == 1
    assert first["new_opportunities"] == 1
    session_row = scanner_db.exec(select(TradingBotPaperSession).where(TradingBotPaperSession.user_id == 771)).one()
    scan_config = json.loads(session_row.config_json)
    assert scan_config["opportunity_background_last_scan_status"] == "completed"
    assert scan_config["opportunity_background_last_scan_at"] == (first_time + timedelta(minutes=10)).isoformat()
    assert second["scanned"] == 1
    assert second["new_opportunities"] == 0
    events = scanner_db.exec(
        select(TradingBotPaperEvent).where(TradingBotPaperEvent.user_id == 771)
    ).all()
    assert sum(event.event_type == "opportunity_scan" for event in events) == 2
    latest_scan = max((event for event in events if event.event_type == "opportunity_scan"), key=lambda event: event.id or 0)
    latest_payload = json.loads(latest_scan.payload_json)
    assert latest_payload["scan_cache_version"] == 9
    assert latest_payload["scan_source"] == "background"
    assert latest_payload["scan_at"] == (first_time + timedelta(minutes=10)).isoformat()
    assert latest_payload["historical_sample_size"] == 0
    assert latest_payload["historical_requested_sample_size"] == 500
    assert latest_payload["ranked_direction_counts"] == {"long": 1, "short": 0, "other": 0}
    assert sum(event.event_type == "opportunity_detected" for event in events) == 1
    assert all(
        json.loads(event.payload_json).get("execution_authorized") is False
        for event in events
        if event.event_type == "opportunity_detected"
    )
    assert all(event.position_id is None for event in events)



def test_background_scanner_counts_long_and_short_candidates_separately(scanner_db, monkeypatch):
    _mock_analysis(monkeypatch)
    import services.trading_bot_background_scanner as scanner

    short_candidate = {**_candidate(), "direction": "short", "analysis_fingerprint": "stable-btc-15m-short"}
    monkeypatch.setattr(scanner, "available_nobitex_margin_symbols", lambda _: [{
        "symbol": "BTCUSDT", "ticker": "BTC-USD", "buy_enabled": False,
        "sell_enabled": True, "max_leverage": "5",
    }])
    monkeypatch.setattr(scanner, "analyze_bot_symbol", lambda *args, **kwargs: {
        "candidates": [_candidate(), short_candidate],
        "rejected": [],
        "execution_authorized": False,
    })
    scanner_db.add(_session(771))
    scanner_db.commit()

    stats = process_background_opportunity_scans(
        scanner_db, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )

    assert stats["candidates"] == 2
    scan = scanner_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == 771,
            TradingBotPaperEvent.event_type == "opportunity_scan",
        )
    ).one()
    payload = json.loads(scan.payload_json)
    assert payload["ranked_direction_counts"] == {"long": 1, "short": 1, "other": 0}
    assert payload["market_side_blocked_count"] == 1
    assert payload["market_side_blocked_direction_counts"] == {"long": 1, "short": 0}

def test_background_scanner_is_tenant_scoped_and_batch_bounded(scanner_db, monkeypatch):
    _mock_analysis(monkeypatch)
    for user_id in (771, 772):
        scanner_db.add(_session(user_id))
    scanner_db.commit()
    calls = []
    import services.trading_bot_background_scanner as scanner
    original = scanner.analyze_bot_symbol

    def counted(*args, **kwargs):
        calls.append(args[0])
        return original(*args, **kwargs)

    monkeypatch.setattr(scanner, "analyze_bot_symbol", counted)
    stats = process_background_opportunity_scans(
        scanner_db, max_sessions=1, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )
    assert stats["scanned"] == 1
    assert len(calls) == 1
    events = scanner_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type != "opportunity_shared_cache"
        )
    ).all()
    assert len(events) == 2
    assert {event.user_id for event in events} == {771}
    assert all(event.position_id is None for event in events)



def test_background_scanner_reports_market_metadata_failure_separately(scanner_db, monkeypatch):
    import services.trading_bot_background_scanner as scanner

    scanner_db.add(_session(771))
    scanner_db.commit()
    monkeypatch.setattr(
        scanner,
        "fetch_public_margin_market_catalog",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("market catalog unavailable")),
    )

    stats = process_background_opportunity_scans(
        scanner_db, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )

    assert stats["errors"] == 1
    row = scanner_db.exec(
        select(TradingBotPaperSession).where(TradingBotPaperSession.user_id == 771)
    ).one()
    config = json.loads(row.config_json)
    assert config["opportunity_background_last_scan_status"] == "market_unavailable"
    assert config["opportunity_background_last_error"] == "market_universe_unavailable"


def test_background_scanner_keeps_analyzer_signal_when_exchange_side_is_disabled(scanner_db, monkeypatch):
    _mock_analysis(monkeypatch)
    import services.trading_bot_background_scanner as scanner

    monkeypatch.setattr(
        scanner,
        "available_nobitex_margin_symbols",
        lambda _: [{
            "symbol": "BTCUSDT",
            "ticker": "BTC-USD",
            "buy_enabled": False,
            "sell_enabled": True,
            "max_leverage": "5",
        }],
    )
    scanner_db.add(_session(771))
    scanner_db.commit()

    stats = process_background_opportunity_scans(
        scanner_db, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )

    assert stats["scanned"] == 1
    assert stats["candidates"] == 1
    assert stats["new_opportunities"] == 1
    scan = scanner_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type == "opportunity_scan",
            TradingBotPaperEvent.user_id == 771,
        )
    ).one()
    payload = json.loads(scan.payload_json)
    assert payload["candidate_count"] == 1
    assert payload["ranked_candidates"][0]["execution_authorized"] is False
    assert payload["ranked_candidates"][0]["market_side_enabled"] is False
    assert payload["market_side_blocked_count"] == 1
    assert payload["positions_created"] == 0
    assert payload["exchange_orders_submitted"] == 0


def test_background_scanner_analyzes_requested_15m_and_1h_timeframes(scanner_db, monkeypatch):
    _mock_analysis(monkeypatch)
    row = _session(771)
    config = json.loads(row.config_json)
    config["opportunity_preferences"]["timeframes"] = ["۱۵ دقیقه", "۱ ساعت"]
    row.config_json = json.dumps(config)
    scanner_db.add(row)
    scanner_db.commit()

    calls = []
    import services.trading_bot_background_scanner as scanner
    original = scanner.analyze_bot_symbol

    def counted(ticker, **kwargs):
        calls.append(tuple(kwargs["timeframes"]))
        return original(ticker, **kwargs)

    monkeypatch.setattr(scanner, "analyze_bot_symbol", counted)
    stats = process_background_opportunity_scans(
        scanner_db, now=datetime(2026, 12, 13, 8, tzinfo=timezone.utc)
    )

    assert stats["scanned"] == 1
    assert calls == [("۱۵ دقیقه", "۱ ساعت")]
    scan = scanner_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type == "opportunity_scan",
            TradingBotPaperEvent.user_id == 771,
        )
    ).one()
    payload = json.loads(scan.payload_json)
    assert payload["analysis_configuration"]["analyzer_timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]
    assert payload["analysis_attempt_count"] == 2

