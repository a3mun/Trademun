import json
from datetime import datetime, timezone, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from api.models import User, Subscription, TradingBotPaperPosition, TradingBotPaperSession
from services.trading_bot_paper_persistence import create_paper_session
from services.trading_bot_paper_auto_worker import process_paper_auto_entries


@pytest.fixture
def auto_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=931, phone="09120000931", is_active=True, is_admin=True))
        db.add(User(id=932, phone="09120000932", is_active=True, is_admin=True))
        db.commit()
        yield db
    engine.dispose()


def _config(enabled):
    return {
        "mode": "paper",
        "execution_authorized": False,
        "paper_auto_entry_enabled": enabled,
        "paper_execution_costs": {
            "fee_rate": "0.0013",
            "exit_slippage_rate": "0.0005",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
        },
        "risk_settings": {
            "risk_profile": "conservative",
            "allocation_usdt": "700",
            "max_margin_per_trade_usdt": "100",
            "max_margin_per_trade_pct": "10",
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2,
            "max_daily_trades": 5,
            "max_leverage": 3,
            "move_stop_to_breakeven_after_tp1": True,
        },
        "opportunity_preferences": {
            "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT"],
            "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
            "direction": "both",
            "analysis_risk_profile": "aggressive",
        },
    }


def test_auto_worker_does_nothing_without_explicit_user_opt_in(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(False)
    )
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("analysis must not run when user has not opted in"),
    )
    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )
    assert stats["sessions_seen"] == 1
    assert stats["enabled"] == 0
    assert stats["created"] == 0


def test_auto_worker_pauses_when_main_workspace_is_selected(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    config = _config(True)
    config["selected_account_mode"] = "main"
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=config
    )
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("main mode must not run demo analysis"),
    )

    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )

    assert stats["sessions_seen"] == 1
    assert stats["enabled"] == 0
    assert stats["created"] == 0
    auto_db.refresh(paper)
    assert json.loads(paper.config_json)["paper_auto_entry_enabled"] is True


def test_auto_worker_rejects_locked_or_unsupported_timeframes(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    config = _config(True)
    config["opportunity_preferences"]["timeframes"] = ["۱ دقیقه"]
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=config
    )
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("locked timeframe must block before analysis"),
    )

    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )

    assert stats["sessions_seen"] == 1
    assert stats["enabled"] == 0
    assert stats["created"] == 0


def test_auto_worker_uses_shared_ranked_candidate_and_stable_idempotency(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    config = _config(True)
    config["opportunity_preferences"]["analysis_risk_profile"] = "conservative"
    config["opportunity_preferences"]["timeframes"] = ["۳۰ دقیقه", "۱ ساعت", "روزانه"]
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=config
    )
    candidate = {
        "ticker": "BTC-USD",
        "market_symbol": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "analysis_fingerprint": "fingerprint-abc",
    }
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: {"conservative": [candidate]},
    )
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(
        worker, "rank_opportunity_candidates",
        lambda candidates, evidence, **kwargs: {"ranked_candidates": candidates},
    )
    calls = []

    def fake_create(db, **kwargs):
        calls.append(kwargs)
        return {"created": True, "duplicate": False}

    monkeypatch.setattr(worker, "create_confirmed_paper_entry", fake_create)
    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    first = process_paper_auto_entries(auto_db, now=now)
    second = process_paper_auto_entries(auto_db, now=now)
    assert first["created"] == 1
    assert second["created"] == 1
    assert calls[0]["idempotency_key"] == calls[1]["idempotency_key"]
    assert calls[0]["market_symbol"] == "BTCUSDT"
    assert calls[0]["session_id"] == paper.id
    assert calls[0]["leverage"] == 3
    assert calls[0]["expected_direction"] == "long"
    assert calls[0]["analysis_risk_profile"] == "conservative"
    auto_db.refresh(paper)
    migrated_config = json.loads(paper.config_json)
    assert migrated_config["opportunity_preferences"]["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]


def test_auto_worker_respects_user_kill_switch_before_analysis(auto_db, monkeypatch):
    import json
    import services.trading_bot_paper_auto_worker as worker
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    config = json.loads(paper.config_json)
    config["paper_kill_switch_active"] = True
    paper.config_json = json.dumps(config)
    auto_db.add(paper)
    auto_db.commit()
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("kill switch must block before analysis"),
    )
    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )
    assert stats["enabled"] == 0
    assert stats["blocked"] == 1

def test_auto_worker_skips_existing_market_and_tries_next_ranked_candidate(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    auto_db.add(TradingBotPaperPosition(
        user_id=931,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        side="long",
        status="open",
        state_json="{}",
    ))
    auto_db.commit()
    candidates = [
        {"ticker": "BTC-USD", "market_symbol": "BTCUSDT", "timeframe": "۱۵ دقیقه", "direction": "long", "analysis_fingerprint": "btc-15m"},
        {"ticker": "BTC-USD", "market_symbol": "BTCUSDT", "timeframe": "۱ ساعت", "direction": "long", "analysis_fingerprint": "btc-1h"},
        {"ticker": "ETH-USD", "market_symbol": "ETHUSDT", "timeframe": "۱۵ دقیقه", "direction": "long", "analysis_fingerprint": "eth"},
    ]
    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", lambda profiles, *_args: {"aggressive": candidates})
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(worker, "rank_opportunity_candidates", lambda rows, evidence, **kwargs: {"ranked_candidates": rows})
    calls = []

    def fake_create(db, **kwargs):
        calls.append(kwargs["market_symbol"])
        return {"created": True, "duplicate": False}

    monkeypatch.setattr(worker, "create_confirmed_paper_entry", fake_create)
    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )
    assert calls == ["ETHUSDT"]
    assert stats["created"] == 1
    from api.models import TradingBotPaperEvent
    from sqlmodel import select
    event = auto_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_auto_entry_scan",
        )
    ).one()
    payload = json.loads(event.payload_json)
    assert payload["filter_counts"] == {
        "symbol_not_selected": 0,
        "timeframe_not_selected": 0,
        "direction_not_selected": 0,
        "market_already_open": 2,
        "eligible": 1,
    }


def test_auto_worker_respects_explicit_session_allowlist(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    from api.models import TradingBotPaperEvent
    from sqlmodel import select

    first = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    second = create_paper_session(
        auto_db, user_id=932, initial_equity="1000", config=_config(True)
    )
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: {profile: [] for profile in profiles},
    )
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(
        worker, "rank_opportunity_candidates",
        lambda candidates, evidence, **kwargs: {"ranked_candidates": candidates},
    )

    stats = process_paper_auto_entries(
        auto_db,
        session_ids={first.id},
        now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc),
    )

    assert stats["sessions_seen"] == 1
    assert stats["enabled"] == 1
    assert stats["created"] == 0
    events = auto_db.exec(select(TradingBotPaperEvent)).all()
    assert any(event.session_id == first.id for event in events)
    assert not any(event.session_id == second.id for event in events)


def test_auto_worker_rejects_empty_session_allowlist(auto_db):
    with pytest.raises(ValueError, match="invalid_auto_entry_session_scope"):
        process_paper_auto_entries(
            auto_db,
            session_ids=set(),
            now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc),
        )


def test_auto_worker_ignores_inactive_user(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    user = auto_db.get(User, 931)
    user.is_active = False
    auto_db.add(user)
    auto_db.commit()
    create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("inactive users must not trigger market analysis"),
    )
    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )
    assert stats["enabled"] == 0
    assert stats["created"] == 0


def test_auto_worker_round_robins_sessions_when_first_has_no_candidate(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    first = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    create_paper_session(
        auto_db, user_id=932, initial_equity="1000", config=_config(True)
    )
    auto_db.add(TradingBotPaperPosition(
        user_id=931,
        session_id=first.id,
        symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        side="long",
        status="open",
        state_json="{}",
    ))
    auto_db.commit()
    candidate = {
        "ticker": "BTC-USD",
        "market_symbol": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "analysis_fingerprint": "round-robin",
    }
    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", lambda profiles, *_args: {"aggressive": [candidate]})
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(worker, "rank_opportunity_candidates", lambda rows, evidence, **kwargs: {"ranked_candidates": rows})
    calls = []

    def fake_create(db, **kwargs):
        calls.append(kwargs["user_id"])
        return {"created": True, "duplicate": False}

    monkeypatch.setattr(worker, "create_confirmed_paper_entry", fake_create)
    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    first_stats = process_paper_auto_entries(auto_db, max_sessions=1, now=now)
    second_stats = process_paper_auto_entries(auto_db, max_sessions=1, now=now)
    assert first_stats["blocked"] == 1
    assert second_stats["created"] == 1
    assert calls == [932]


def test_auto_worker_rotates_past_first_500_disabled_sessions(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    disabled_users = [
        User(id=10000 + index, phone=f"09{index:09d}", is_active=True)
        for index in range(500)
    ]
    auto_db.add_all(disabled_users)
    auto_db.commit()
    disabled_sessions = [
        TradingBotPaperSession(
            user_id=user.id,
            provider="nobitex",
            status="active",
            initial_equity="1000",
            current_equity="1000",
            config_json=json.dumps(_config(False)),
            started_at=now - timedelta(days=2),
            updated_at=now - timedelta(days=2),
        )
        for user in disabled_users
    ]
    eligible_user = User(id=20000, phone="09200000000", is_active=True, is_admin=True)
    auto_db.add(eligible_user)
    auto_db.commit()
    eligible_session = TradingBotPaperSession(
        user_id=eligible_user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        config_json=json.dumps(_config(True)),
        started_at=now - timedelta(days=1),
        updated_at=now - timedelta(days=1),
    )
    auto_db.add_all([*disabled_sessions, eligible_session])
    auto_db.commit()

    candidate = {
        "ticker": "BTC-USD",
        "market_symbol": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "analysis_fingerprint": "after-500-disabled",
    }
    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", lambda profiles, *_args: {"aggressive": [candidate]})
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(worker, "rank_opportunity_candidates", lambda rows, evidence, **kwargs: {"ranked_candidates": rows})
    calls = []
    monkeypatch.setattr(
        worker,
        "create_confirmed_paper_entry",
        lambda db, **kwargs: calls.append(kwargs["user_id"]) or {"created": True, "duplicate": False},
    )

    first = process_paper_auto_entries(auto_db, now=now)
    second = process_paper_auto_entries(auto_db, now=now)

    assert first["sessions_seen"] == 500
    assert first["enabled"] == 0
    assert second["enabled"] == 1
    assert second["created"] == 1
    assert calls == [eligible_user.id]



def test_auto_worker_rotates_past_first_500_blocked_enabled_sessions(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    blocked_users = [
        User(id=30000 + index, phone=f"093{index:08d}", is_active=True)
        for index in range(500)
    ]
    auto_db.add_all(blocked_users)
    auto_db.commit()
    blocked_sessions = []
    for user in blocked_users:
        config = _config(True)
        config["paper_kill_switch_active"] = True
        blocked_sessions.append(
            TradingBotPaperSession(
                user_id=user.id,
                provider="nobitex",
                status="active",
                initial_equity="1000",
                current_equity="1000",
                config_json=json.dumps(config),
                started_at=now - timedelta(days=2),
                updated_at=now - timedelta(days=2),
            )
        )
    eligible_user = User(id=40000, phone="09400000000", is_active=True, is_admin=True)
    auto_db.add(eligible_user)
    auto_db.commit()
    eligible_session = TradingBotPaperSession(
        user_id=eligible_user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        config_json=json.dumps(_config(True)),
        started_at=now - timedelta(days=1),
        updated_at=now - timedelta(days=1),
    )
    auto_db.add_all([*blocked_sessions, eligible_session])
    auto_db.commit()

    candidate = {
        "ticker": "BTC-USD",
        "market_symbol": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "analysis_fingerprint": "after-500-blocked",
    }
    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", lambda profiles, *_args: {"aggressive": [candidate]})
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(worker, "rank_opportunity_candidates", lambda rows, evidence, **kwargs: {"ranked_candidates": rows})
    calls = []
    monkeypatch.setattr(
        worker,
        "create_confirmed_paper_entry",
        lambda db, **kwargs: calls.append(kwargs["user_id"]) or {"created": True, "duplicate": False},
    )

    first = process_paper_auto_entries(auto_db, now=now)
    second = process_paper_auto_entries(auto_db, now=now)

    assert first["sessions_seen"] == 500
    assert first["enabled"] == 0
    assert first["blocked"] == 500
    assert second["enabled"] == 1
    assert second["created"] == 1
    assert calls == [eligible_user.id]


def test_auto_worker_ignores_non_nobitex_paper_sessions(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    paper.provider = "other"
    auto_db.add(paper)
    auto_db.commit()
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("non-Nobitex sessions must not trigger analysis"),
    )

    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )

    assert stats["sessions_seen"] == 0
    assert stats["enabled"] == 0
    assert stats["created"] == 0


def test_auto_worker_filters_to_saved_symbols_timeframes_and_direction(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    config = json.loads(paper.config_json)
    config["opportunity_preferences"] = {
        "symbols": ["ETHUSDT"],
        "timeframes": ["۱ ساعت"],
        "direction": "short",
    }
    paper.config_json = json.dumps(config)
    auto_db.add(paper)
    auto_db.commit()
    candidates = [
        {"ticker": "BTC-USD", "market_symbol": "BTCUSDT", "timeframe": "۱ ساعت", "direction": "short", "analysis_fingerprint": "btc"},
        {"ticker": "ETH-USD", "market_symbol": "ETHUSDT", "timeframe": "۱۵ دقیقه", "direction": "short", "analysis_fingerprint": "eth-15m"},
        {"ticker": "ETH-USD", "market_symbol": "ETHUSDT", "timeframe": "۱ ساعت", "direction": "long", "analysis_fingerprint": "eth-long"},
        {"ticker": "ETH-USD", "market_symbol": "ETHUSDT", "timeframe": "۱ ساعت", "direction": "short", "analysis_fingerprint": "eth-valid"},
    ]
    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", lambda profiles, *_args: {"aggressive": candidates})
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(worker, "rank_opportunity_candidates", lambda rows, evidence, **kwargs: {"ranked_candidates": rows})
    calls = []
    monkeypatch.setattr(worker, "create_confirmed_paper_entry", lambda db, **kwargs: calls.append(kwargs) or {"created": True, "duplicate": False})
    stats = process_paper_auto_entries(auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc))
    assert stats["created"] == 1
    assert len(calls) == 1
    assert calls[0]["market_symbol"] == "ETHUSDT"
    assert calls[0]["timeframe"] == "۱ ساعت"
    from api.models import TradingBotPaperEvent
    from sqlmodel import select
    event = auto_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_auto_entry_scan",
        )
    ).first()
    assert event is not None
    payload = json.loads(event.payload_json)
    assert payload["candidate_count"] == 1
    assert payload["screenable_count"] == 4
    assert payload["created"] is True
    assert payload["execution_authorized"] is False


def test_candidate_cache_uses_supported_mapping_and_selected_analysis_profile(monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    monkeypatch.setattr(worker, "get_nobitex_symbols_map", lambda: {
        "BTC-USD": "BTCUSDT", "BNB-USD": "BNBUSDT", "PAXG-USD": "PAXGUSDT"
    })
    calls = []
    def fake_analyze(ticker, **kwargs):
        calls.append((ticker, kwargs))
        valid = {
            "ticker": ticker, "source": "nobitex", "market_type": "futures",
            "timeframe": "۱۵ دقیقه", "risk_profile": kwargs["risk_profile"],
            "strategy": kwargs["strategy"], "direction": "long",
            "execution_authorized": False,
        }
        mismatched = {**valid, "risk_profile": "conservative" if kwargs["risk_profile"] == "aggressive" else "aggressive"}
        return {"candidates": [valid, mismatched]}
    monkeypatch.setattr(worker, "analyze_bot_symbol", fake_analyze)
    result = worker._candidate_cache_for_profiles(
        {"aggressive"},
        {"aggressive": {"BTCUSDT", "BNBUSDT", "PAXGUSDT"}},
        {"aggressive": {"۱۵ دقیقه"}},
    )
    assert [ticker for ticker, _ in calls] == ["BNB-USD", "BTC-USD"]
    assert all(kwargs["risk_profile"] == "aggressive" for _, kwargs in calls)
    assert all(kwargs["strategy"] == "swing" for _, kwargs in calls)
    assert {row["market_symbol"] for row in result["aggressive"]} == {"BTCUSDT", "BNBUSDT"}


def test_auto_worker_blocks_inactive_subscription_without_disabling_demo_preference(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    from api.models import TradingBotPaperEvent
    from sqlmodel import select
    auto_db.add(User(id=933, phone="09120000933", is_active=True, is_admin=False))
    auto_db.commit()
    paper = create_paper_session(
        auto_db, user_id=933, initial_equity="1000", config=_config(True)
    )
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: pytest.fail("expired entitlement must block before analysis"),
    )
    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )
    auto_db.refresh(paper)
    assert stats["blocked"] == 1
    assert json.loads(paper.config_json)["paper_auto_entry_enabled"] is True
    event = auto_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_auto_entry_blocked",
        )
    ).first()
    assert event is not None
    assert json.loads(event.payload_json)["reason"] == "bot_subscription_inactive"


def test_auto_worker_accepts_non_admin_with_active_bot_entitlement(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    user = User(id=934, phone="09120000934", is_active=True, is_admin=False)
    auto_db.add(user)
    auto_db.add_all([
        Subscription(
            user_id=user.id,
            plan="1_month",
            start_date=now - timedelta(days=2),
            end_date=now + timedelta(days=28),
            status="active",
        ),
        Subscription(
            user_id=user.id,
            plan="trading_bot_1_month",
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=29),
            status="active",
        ),
    ])
    auto_db.commit()
    create_paper_session(
        auto_db, user_id=user.id, initial_equity="1000", config=_config(True)
    )
    candidate = {
        "ticker": "BTC-USD",
        "market_symbol": "BTCUSDT",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "analysis_fingerprint": "entitled-user",
    }
    monkeypatch.setattr(
        worker, "_candidate_cache_for_profiles",
        lambda profiles, *_args: {"aggressive": [candidate]},
    )
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(
        worker, "rank_opportunity_candidates",
        lambda rows, evidence, **kwargs: {"ranked_candidates": rows},
    )
    calls = []
    monkeypatch.setattr(
        worker, "create_confirmed_paper_entry",
        lambda db, **kwargs: calls.append(kwargs["user_id"]) or {"created": True, "duplicate": False},
    )

    stats = process_paper_auto_entries(auto_db, now=now)

    assert stats["enabled"] == 1
    assert stats["created"] == 1
    assert calls == [user.id]


def test_auto_worker_audits_transient_analyzer_failures(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    from api.models import TradingBotPaperEvent
    from sqlmodel import select

    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )

    def failed_analysis(profiles, symbols_by_profile, timeframes_by_profile, errors_by_profile=None, diagnostics_by_profile=None):
        for profile in profiles:
            if errors_by_profile is not None:
                errors_by_profile[profile] = [
                    {"symbol": "BTCUSDT", "reason": "analysis_unavailable"}
                ]
        return {profile: [] for profile in profiles}

    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", failed_analysis)
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(
        worker, "rank_opportunity_candidates",
        lambda candidates, evidence, **kwargs: {"ranked_candidates": []},
    )

    stats = process_paper_auto_entries(
        auto_db, now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    )
    event = auto_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_auto_entry_scan",
        )
    ).one()
    payload = json.loads(event.payload_json)

    assert stats["errors"] == 1
    assert payload["error_code"] == "paper_auto_entry_analysis_unavailable"
    assert payload["analysis_error_count"] == 1
    assert payload["analysis_errors"][0]["reason"] == "analysis_unavailable"
    assert payload["execution_authorized"] is False


def test_auto_worker_caps_aggregate_analysis_workload_per_cycle(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    users = [
        User(id=940 + index, phone=f"0912000094{index}", is_active=True, is_admin=True)
        for index in range(7)
    ]
    auto_db.add_all(users)
    auto_db.commit()
    for index, user in enumerate(users):
        config = _config(True)
        config["opportunity_preferences"] = {
            "symbols": [f"TEST{index}_{symbol}USDT" for symbol in range(10)],
            "timeframes": ["۳۰ دقیقه", "۱ ساعت", "روزانه"],
            "direction": "both",
        }
        create_paper_session(
            auto_db,
            user_id=user.id,
            initial_equity="1000",
            config=config,
        )

    analyzed = []

    def fake_analysis(profiles, symbols_by_profile, timeframes_by_profile, errors_by_profile=None, diagnostics_by_profile=None):
        analyzed.append(
            sum(
                len(symbols_by_profile[profile]) * len(timeframes_by_profile[profile])
                for profile in profiles
            )
        )
        return {profile: [] for profile in profiles}

    monkeypatch.setattr(worker, "_candidate_cache_for_profiles", fake_analysis)
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(
        worker, "rank_opportunity_candidates",
        lambda candidates, evidence, **kwargs: {"ranked_candidates": []},
    )

    stats = process_paper_auto_entries(auto_db, now=now)

    assert analyzed
    assert max(analyzed) <= worker._MAX_ANALYSIS_ATTEMPTS_PER_CYCLE
    assert stats["deferred"] >= 1



def test_auto_worker_continues_after_candidate_specific_block(auto_db, monkeypatch):
    import services.trading_bot_paper_auto_worker as worker
    from services.trading_bot_paper_entry import PaperEntryError
    from api.models import TradingBotPaperEvent
    from sqlmodel import select

    paper = create_paper_session(
        auto_db, user_id=931, initial_equity="1000", config=_config(True)
    )
    candidates = [
        {
            "ticker": "BTC-USD",
            "market_symbol": "BTCUSDT",
            "timeframe": "۱۵ دقیقه",
            "direction": "long",
            "analysis_fingerprint": "first-direction-changed",
        },
        {
            "ticker": "ETH-USD",
            "market_symbol": "ETHUSDT",
            "timeframe": "۱۵ دقیقه",
            "direction": "short",
            "analysis_fingerprint": "second-candidate-valid",
        },
    ]
    monkeypatch.setattr(
        worker,
        "_candidate_cache_for_profiles",
        lambda profiles, *_args: {"aggressive": candidates},
    )
    monkeypatch.setattr(worker, "load_opportunity_signal_report", lambda *args, **kwargs: ({}, "local_database"))
    monkeypatch.setattr(
        worker,
        "rank_opportunity_candidates",
        lambda rows, evidence, **kwargs: {"ranked_candidates": rows},
    )
    calls = []

    def fake_create(db, **kwargs):
        calls.append(kwargs)
        if kwargs["market_symbol"] == "BTCUSDT":
            raise PaperEntryError("market_side_not_verified")
        return {"created": True, "duplicate": False}

    monkeypatch.setattr(worker, "create_confirmed_paper_entry", fake_create)
    stats = process_paper_auto_entries(
        auto_db,
        now=datetime(2026, 12, 12, 8, tzinfo=timezone.utc),
    )

    assert stats["created"] == 1
    assert stats["blocked"] == 1
    assert [call["market_symbol"] for call in calls] == ["BTCUSDT", "ETHUSDT"]
    event = auto_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_auto_entry_scan",
        )
    ).one()
    payload = json.loads(event.payload_json)
    assert payload["error_code"] == ""
    assert payload["blocked_reasons"] == [
        "market_side_not_verified"
    ]
    assert payload["analysis_profile"] == "aggressive"
    assert payload["ranked_direction_counts"] == {
        "long": 1,
        "short": 1,
        "other": 0,
    }
    assert payload["candidate_direction_counts"] == {
        "long": 1,
        "short": 1,
        "other": 0,
    }
    assert payload["attempted_candidates"] == [
        {
            "market_symbol": "BTCUSDT",
            "timeframe": "۱۵ دقیقه",
            "direction": "long",
            "analysis_profile": "aggressive",
            "outcome": "blocked",
            "reason": "market_side_not_verified",
        },
        {
            "market_symbol": "ETHUSDT",
            "timeframe": "۱۵ دقیقه",
            "direction": "short",
            "analysis_profile": "aggressive",
            "outcome": "created",
        },
    ]



def test_candidate_cache_records_analyzer_rejections_and_unmapped_symbols(monkeypatch):
    import services.trading_bot_paper_auto_worker as worker

    monkeypatch.setattr(
        worker,
        "get_nobitex_symbols_map",
        lambda: {"BTC-USD": "BTCUSDT"},
    )
    calls = []

    def fake_analyze(ticker, **kwargs):
        calls.append((ticker, kwargs["timeframes"]))
        return {
            "candidates": [],
            "rejected": [
                {"timeframe": "۱۵ دقیقه", "reason": "no_directional_signal"},
                {"timeframe": "۱ ساعت", "reason": "fallback_data"},
            ],
        }

    monkeypatch.setattr(worker, "analyze_bot_symbol", fake_analyze)
    diagnostics = {}
    errors = {}
    candidates = worker._candidate_cache_for_profiles(
        {"aggressive"},
        {"aggressive": {"BTCUSDT", "UNMAPPEDUSDT"}},
        {"aggressive": {"۱۵ دقیقه", "۱ ساعت"}},
        errors,
        diagnostics,
    )

    assert candidates == {"aggressive": []}
    assert calls == [("BTC-USD", ["۱ ساعت", "۱۵ دقیقه"])]
    assert errors == {}
    assert diagnostics["aggressive"] == {
        "requested_symbol_count": 2,
        "mapped_symbol_count": 1,
        "analysis_attempt_count": 1,
        "timeframe_attempt_count": 2,
        "unmapped_symbol_count": 1,
        "unmapped_symbols": ["UNMAPPEDUSDT"],
        "engine_candidate_count": 0,
        "accepted_candidate_count": 0,
        "analysis_exception_count": 0,
        "rejected_by_reason": {
            "no_directional_signal": 1,
            "fallback_data": 1,
        },
        "rejected_preview": [
            {
                "symbol": "BTCUSDT",
                "timeframe": "۱۵ دقیقه",
                "reason": "no_directional_signal",
            },
            {
                "symbol": "BTCUSDT",
                "timeframe": "۱ ساعت",
                "reason": "fallback_data",
            },
        ],
    }
