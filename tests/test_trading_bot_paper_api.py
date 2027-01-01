from decimal import Decimal
import json
from sqlmodel import select
import pytest

from api.models import TradingBotPaperPosition, TradingBotPaperSession, TradingBotPaperEvent, TradingBotPaperFill, User
from services.trading_bot_paper_persistence import create_paper_session
from tests.test_trading_bot_api import build_test_client


def allow_requests(monkeypatch):
    from api.routers import trading_bot
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)


def mock_default_margin_universe(monkeypatch):
    from api.routers import trading_bot
    symbols = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT")
    monkeypatch.setattr(
        trading_bot,
        "fetch_public_margin_market_catalog",
        lambda **kwargs: {
            "markets": [
                {
                    "symbol": symbol,
                    "market_active": True,
                    "public_market_gate_passed": True,
                }
                for symbol in symbols
            ]
        },
    )


def test_user_can_start_and_read_paper_session_without_live_execution(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)

    response = client.post(
        "/trading-bot/paper/session",
        json={"initial_equity": "250", "equity_currency": "USDT"},
    )
    assert response.status_code == 201
    payload = response.json()
    assert payload["session"]["initial_equity"] == "250"
    assert payload["session"]["equity_currency"] == "USDT"
    assert payload["session"]["status"] == "active"
    assert payload["session"]["paper_auto_entry_enabled"] is True
    assert payload["execution_authorized"] is False

    fetched = client.get("/trading-bot/paper/session")
    assert fetched.status_code == 200
    assert fetched.json()["session"]["id"] == payload["session"]["id"]
    assert "private_key" not in fetched.text

    from sqlmodel import select
    from api.models import TradingBotPaperEvent
    started = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.session_id == payload["session"]["id"],
            TradingBotPaperEvent.event_type == "paper_session_started",
        )
    ).one()
    assert json.loads(started.payload_json)["execution_authorized"] is False
    db.close()
    engine.dispose()


def test_account_mode_switch_preserves_paper_auto_entry_preference(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(
        db,
        user_id=user.id,
        initial_equity="100",
        config={"mode": "paper"},
    )

    switched = client.put("/trading-bot/paper/account-mode", json={"mode": "main"})
    assert switched.status_code == 200
    assert switched.json()["mode"] == "main"
    assert switched.json()["paper_auto_entry_enabled"] is False

    fetched = client.get("/trading-bot/paper/session")
    assert fetched.status_code == 200
    assert fetched.json()["session"]["selected_account_mode"] == "main"
    assert fetched.json()["session"]["paper_auto_entry_enabled"] is False

    blocked = client.put("/trading-bot/paper/auto-entry", json={"active": True})
    assert blocked.status_code == 409
    assert blocked.json()["detail"] == "paper_account_mode_inactive"

    back_to_demo = client.put("/trading-bot/paper/account-mode", json={"mode": "paper"})
    assert back_to_demo.status_code == 200
    assert back_to_demo.json()["mode"] == "paper"
    assert back_to_demo.json()["paper_auto_entry_enabled"] is True

    fetched_again = client.get("/trading-bot/paper/session")
    assert fetched_again.status_code == 200
    assert fetched_again.json()["session"]["selected_account_mode"] == "paper"
    assert fetched_again.json()["session"]["paper_auto_entry_enabled"] is True
    db.close()
    engine.dispose()


def test_main_account_mode_blocks_paper_opportunity_scan(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    mock_default_margin_universe(monkeypatch)
    create_paper_session(
        db,
        user_id=user.id,
        initial_equity="100",
        config={"mode": "paper", "selected_account_mode": "main"},
    )
    response = client.get("/trading-bot/paper/opportunities")
    assert response.status_code == 409
    assert response.json()["detail"] == "paper_account_mode_inactive"
    db.close()
    engine.dispose()


def test_user_cannot_create_second_active_paper_session(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    first = client.post(
        "/trading-bot/paper/session",
        json={"initial_equity": "100"},
    )
    second = client.post(
        "/trading-bot/paper/session",
        json={"initial_equity": "200"},
    )
    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["detail"] == "active_paper_session_exists"
    db.close()
    engine.dispose()


def test_paper_session_rejects_non_positive_or_non_finite_equity(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    for amount in ("0", "-1", "NaN", "Infinity", "1e3", "1,000", "100.1234567", "1234567890123"):
        response = client.post(
            "/trading-bot/paper/session",
            json={"initial_equity": amount},
        )
        assert response.status_code == 422
    db.close()
    engine.dispose()


def test_paper_session_and_positions_are_tenant_isolated(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    own = create_paper_session(db, user_id=user.id, initial_equity="100")
    db.add(User(id=404, phone="09120000404", is_active=True))
    db.commit()
    other = create_paper_session(db, user_id=404, initial_equity="500")

    response = client.get(
        "/trading-bot/paper/positions",
        params={"session_id": other.id},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "paper_session_not_found"
    db.close()
    engine.dispose()


def test_paper_session_stop_and_open_position_guard(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="100")
    blocked = client.post(f"/trading-bot/paper/session/{paper.id}/stop")
    assert blocked.status_code == 200
    assert blocked.json()["session"]["status"] == "stopped"

    from sqlmodel import select
    from api.models import TradingBotPaperEvent
    stopped_event = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_session_stopped",
        )
    ).one()
    assert json.loads(stopped_event.payload_json)["status"] == "stopped"

    another = create_paper_session(db, user_id=user.id, initial_equity="100")
    db.add(TradingBotPaperPosition(
        user_id=user.id,
        session_id=another.id,
        symbol="BTCUSDT",
        timeframe="5m",
        side="long",
        status="open",
        state_json="{}",
    ))
    db.commit()
    refused = client.post(f"/trading-bot/paper/session/{another.id}/stop")
    assert refused.status_code == 409
    assert refused.json()["detail"] == "paper_session_has_open_positions"
    db.close()
    engine.dispose()


def test_paper_positions_endpoint_rejects_unbounded_limit(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="100")
    response = client.get(
        "/trading-bot/paper/positions",
        params={"session_id": paper.id, "limit": 10000},
    )
    assert response.status_code == 422
    db.close()
    engine.dispose()




def test_paper_fill_reconciliation_excludes_modeled_renewal_fees(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    position = TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="closed",
        state_json=json.dumps({
            "entry_price": "100",
            "quantity": "2",
            "remaining_quantity": "0",
            "margin_usdt": "100",
            "initial_margin_usdt": "100",
            "leverage": "2",
            "renewal_fees": "0.5",
            "take_profits": [],
        }),
        realized_pnl="18.954",
        unrealized_pnl="0",
        net_equity_pnl="18.954",
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    db.add_all([
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="entry-fill", reason="entry", price="100", quantity="2",
            fee="0.260", slippage="0", 
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="exit-fill", reason="manual_close", price="110", quantity="2",
            fee="0.286", slippage="0.1",
        ),
    ])
    db.commit()

    response = client.get(
        "/trading-bot/paper/positions",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    item = response.json()["positions"][0]
    assert Decimal(item["gross_pnl_recomputed_from_fills"]) == Decimal("20")
    assert Decimal(item["net_pnl_recomputed_from_fills_excluding_renewal"]) == Decimal("19.454")
    assert Decimal(item["stored_realized_pnl_excluding_renewal"]) == Decimal("19.454")
    assert Decimal(item["reconciliation_delta_vs_stored_realized_pnl"]) == 0
    assert item["reconciliation_status"] == "matched"
    db.close()
    engine.dispose()


def test_paper_opportunities_returns_screening_only_candidates(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    mock_default_margin_universe(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")

    from services import trading_bot_signal_provider, trading_bot_signal_analytics

    calls = []

    def fake_analyze(symbol, **kwargs):
        calls.append((symbol, kwargs))
        if symbol != "BTC-USD":
            return {"candidates": [], "execution_authorized": False}
        return {
            "candidates": [{
                "ticker": "BTC-USD",
                "source": "nobitex",
                "market_type": "futures",
                "timeframe": "۱۵ دقیقه",
                "confidence": 85,
                "direction": "long",
                "regime": "range",
                "strategy": "swing",
                "risk_profile": "conservative",
                "price": 100,
                "stop_loss": 95,
                "take_profit": 112,
                "rr_net": 2.0,
                "execution_authorized": False,
            }],
            "execution_authorized": False,
        }

    monkeypatch.setattr(trading_bot_signal_provider, "analyze_bot_symbol", fake_analyze)
    monkeypatch.setattr(
        trading_bot_signal_analytics,
        "load_recent_verified_signal_report",
        lambda *args, **kwargs: {
            "by": {
                "symbol_timeframe_confidence_direction_regime_strategy_risk": {
                    "BTCUSDT|۱۵ دقیقه|80-100|long|range|swing|conservative": {
                        "signals": 25, "decided": 25, "wins": 15, "losses": 10,
                        "expired": 0, "win_rate_pct": 60.0,
                        "avg_planned_rr_net": 1.5,
                    "realized_net_r_sample": 25,
                    "net_expectancy_r": 0.2,
                    "profit_factor": 1.3,
                    "max_drawdown_r": 2.5,
                    }
                }
            }
        },
    )

    response = client.get("/trading-bot/paper/opportunities")
    assert response.status_code == 200
    payload = response.json()
    assert len(calls) == 7
    assert payload["candidate_count"] == 1
    assert payload["screenable_count"] == 1
    assert payload["ranked_candidates"][0]["ticker"] == "BTC-USD"
    assert payload["ranked_candidates"][0]["market_symbol"] == "BTCUSDT"
    assert payload["execution_authorized"] is False
    assert payload["ranked_candidates"][0]["execution_authorized"] is False
    from api.models import TradingBotPaperEvent
    import json
    event = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.session_id == payload["session_id"],
            TradingBotPaperEvent.event_type == "opportunity_scan",
        )
    ).one()
    audit = json.loads(event.payload_json)
    assert audit["candidate_count"] == 1
    assert audit["screenable_count"] == 1
    assert audit["ranked_candidates"][0]["market_symbol"] == "BTCUSDT"
    assert audit["execution_authorized"] is False
    timeline = client.get(
        "/trading-bot/paper/events",
        params={"session_id": payload["session_id"], "limit": 10},
    )
    assert timeline.status_code == 200
    assert timeline.json()["events"][0]["event_type"] == "opportunity_scan"
    db.close()
    engine.dispose()


def test_paper_opportunities_requires_active_session(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    response = client.get("/trading-bot/paper/opportunities")
    assert response.status_code == 409
    assert response.json()["detail"] == "active_paper_session_required"
    db.close()
    engine.dispose()



def test_paper_opportunity_preferences_are_persisted_and_execution_stays_disabled(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    from api.routers import trading_bot
    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED", False)
    mock_default_margin_universe(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")

    initial = client.get("/trading-bot/paper/opportunity-preferences")
    assert initial.status_code == 200
    assert initial.json()["preferences"]["mode"] == "paper"
    assert initial.json()["default_symbols"] == ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT"]
    assert initial.json()["maximum_custom_symbols"] == 10
    assert initial.json()["maximum_selected_symbols"] == 10
    assert initial.json()["background_scan_worker_enabled"] is False
    assert initial.json()["background_scan_last_scan_at"] is None
    assert initial.json()["background_scan_last_scan_status"] is None
    assert initial.json()["preferences"]["symbols"] == [
        "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT"
    ]
    assert initial.json()["preferences"]["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]

    # Existing accounts with the untouched legacy default are migrated to the
    # current Trademun scanner defaults; custom timeframe selections remain intact.
    db.refresh(paper)
    legacy_config = json.loads(paper.config_json)
    legacy_config["opportunity_preferences"] = {
        **initial.json()["preferences"],
        "timeframes": ["۳۰ دقیقه", "۱ ساعت", "روزانه"],
    }
    paper.config_json = json.dumps(legacy_config)
    db.add(paper)
    db.commit()
    migrated = client.get("/trading-bot/paper/opportunity-preferences")
    assert migrated.status_code == 200
    assert migrated.json()["preferences"]["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]
    db.refresh(paper)
    assert json.loads(paper.config_json)["opportunity_preferences"]["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]

    saved = client.put(
        "/trading-bot/paper/opportunity-preferences",
        json={
            "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT", "ADAUSDT", "AVAXUSDT"],
            "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
            "direction": "short",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["preferences"]["direction"] == "short"
    assert saved.json()["execution_authorized"] is False
    assert saved.json()["background_scan_worker_enabled"] is False
    assert saved.json()["background_scan_last_scan_status"] is None
    db.refresh(paper)
    config = json.loads(paper.config_json)
    assert config["opportunity_preferences"]["symbols"] == ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT", "ADAUSDT", "AVAXUSDT"]
    assert config["mode"] == "paper"
    assert config["execution_authorized"] is False

    invalid = client.put(
        "/trading-bot/paper/opportunity-preferences",
        json={
            "symbols": ["BTCUSDT", "TONUSDT"],
            "timeframes": ["۱۵ دقیقه"],
            "direction": "both",
        },
    )
    assert invalid.status_code == 422
    db.close()
    engine.dispose()


def test_paper_opportunities_isolates_per_symbol_analysis_errors(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    mock_default_margin_universe(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")

    from services import trading_bot_signal_provider

    def fail_analysis(symbol, **kwargs):
        raise RuntimeError("market data unavailable")

    monkeypatch.setattr(trading_bot_signal_provider, "analyze_bot_symbol", fail_analysis)
    response = client.get("/trading-bot/paper/opportunities")
    assert response.status_code == 200
    payload = response.json()
    assert payload["candidate_count"] == 0
    assert len(payload["analysis_errors"]) == 7
    assert {item["symbol"] for item in payload["analysis_errors"]} == {
        "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT"
    }
    assert payload["execution_authorized"] is False
    db.close()
    engine.dispose()


def test_daily_paper_risk_status_is_read_only_and_tenant_scoped(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")

    missing = client.get(
        "/trading-bot/paper/risk-status",
        params={"session_id": paper.id},
    )
    assert missing.status_code == 200
    assert missing.json()["daily_risk"]["available"] is False

    from services.trading_bot_paper_daily_risk import ensure_daily_paper_baseline
    ensure_daily_paper_baseline(
        db, user_id=user.id, session_id=paper.id,
    )
    ready = client.get(
        "/trading-bot/paper/risk-status",
        params={"session_id": paper.id},
    )
    assert ready.status_code == 200
    assert ready.json()["daily_risk"]["available"] is True
    assert ready.json()["execution_authorized"] is False

    foreign = client.get(
        "/trading-bot/paper/risk-status",
        params={"session_id": paper.id + 9999},
    )
    assert foreign.status_code == 404
    db.close()
    engine.dispose()


def test_paper_execution_cost_profile_is_tenant_scoped_and_explicit(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(
        db, user_id=user.id, initial_equity="1000",
        config={"mode": "paper", "risk_settings": {"max_leverage": 3}},
    )

    initial = client.get("/trading-bot/paper/execution-costs")
    assert initial.status_code == 200
    assert initial.json()["configured"] is False

    saved = client.put(
        "/trading-bot/paper/execution-costs",
        json={"fee_rate": "0.001", "exit_slippage_rate": "0.0005"},
    )
    assert saved.status_code == 200
    costs = saved.json()["execution_costs"]
    assert costs["cost_source"] == "user_estimate"
    assert costs["renewal_fee_per_candle"] == "0"
    assert saved.json()["execution_authorized"] is False

    db.refresh(paper)
    import json
    config = json.loads(paper.config_json)
    assert config["risk_settings"]["max_leverage"] == 3
    assert config["paper_execution_costs"]["fee_rate"] == "0.001"

    invalid = client.put(
        "/trading-bot/paper/execution-costs",
        json={"fee_rate": "NaN", "exit_slippage_rate": "0"},
    )
    assert invalid.status_code == 422
    db.close()
    engine.dispose()


def test_paper_execution_cost_profile_requires_active_session(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    response = client.put(
        "/trading-bot/paper/execution-costs",
        json={"fee_rate": "0.001", "exit_slippage_rate": "0"},
    )
    assert response.status_code == 409
    db.close()
    engine.dispose()


def test_paper_entry_endpoint_requires_explicit_request_and_returns_paper_only(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    import api.routers.trading_bot as trading_bot_router
    captured = {}

    def fake_create(db_arg, **kwargs):
        captured.update(kwargs)
        return {
            "created": True,
            "duplicate": False,
            "session_id": 77,
            "position_id": 88,
            "execution_authorized": False,
            "live_order_submitted": False,
        }

    monkeypatch.setattr(trading_bot_router, "create_confirmed_paper_entry", fake_create)
    response = client.post(
        "/trading-bot/paper/positions/open",
        json={
            "market_symbol": "BTCUSDT",
            "timeframe": "۱۵ دقیقه",
            "leverage": 2,
            "idempotency_key": "test-entry-request-0001",
        },
    )
    assert response.status_code == 200
    assert response.json()["live_order_submitted"] is False
    assert captured["user_id"] == user.id
    assert captured["market_symbol"] == "BTCUSDT"
    assert callable(captured["before_new_entry"])

    invalid = client.post(
        "/trading-bot/paper/positions/open",
        json={
            "market_symbol": "BTCUSDT",
            "timeframe": "۱۵ دقیقه",
            "leverage": 2,
            "idempotency_key": "test-entry-request-0002",
            "quantity": "999",
        },
    )
    assert invalid.status_code == 422
    db.close()
    engine.dispose()


def test_paper_entry_rate_limit_preserves_http_429(monkeypatch):
    from fastapi import HTTPException
    from api.routers import trading_bot

    client, db, engine, _user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)

    def reject_rate_limit(*args, **kwargs):
        raise HTTPException(status_code=429, detail="rate_limited")

    def invoke_admission_callback(db_arg, **kwargs):
        kwargs["before_new_entry"]()
        return {"created": False, "duplicate": True, "position_id": 1}

    monkeypatch.setattr(trading_bot, "rate_limit_user", reject_rate_limit)
    monkeypatch.setattr(trading_bot, "create_confirmed_paper_entry", invoke_admission_callback)

    response = client.post(
        "/trading-bot/paper/positions/open",
        json={
            "market_symbol": "BTCUSDT",
            "timeframe": "۱۵ دقیقه",
            "leverage": 2,
            "idempotency_key": "rate-limit-paper-entry-0001",
        },
    )
    assert response.status_code == 429
    assert response.json()["detail"] == "rate_limited"
    db.close()
    engine.dispose()


def test_paper_kill_switch_stops_new_entries_only(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(
        db, user_id=user.id, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False},
    )
    stopped = client.put(
        "/trading-bot/paper/kill-switch", json={"active": True}
    )
    assert stopped.status_code == 200
    assert stopped.json()["new_entries_stopped"] is True
    assert stopped.json()["existing_positions_managed"] is True

    status = client.get(
        "/trading-bot/paper/risk-status", params={"session_id": paper.id}
    )
    assert status.status_code == 200
    assert status.json()["daily_risk"]["paper_kill_switch_active"] is True

    resumed = client.put(
        "/trading-bot/paper/kill-switch", json={"active": False}
    )
    assert resumed.status_code == 200
    assert resumed.json()["new_entries_stopped"] is False
    db.close()
    engine.dispose()


def test_paper_kill_switch_requires_active_owned_session(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    response = client.put(
        "/trading-bot/paper/kill-switch", json={"active": True}
    )
    assert response.status_code == 409
    db.close()
    engine.dispose()

def test_paper_kill_switch_status_includes_flag_when_daily_baseline_exists(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(
        db, user_id=user.id, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False},
    )
    from services.trading_bot_paper_daily_risk import ensure_daily_paper_baseline
    ensure_daily_paper_baseline(db, user_id=user.id, session_id=paper.id)
    stopped = client.put("/trading-bot/paper/kill-switch", json={"active": True})
    assert stopped.status_code == 200
    status = client.get(
        "/trading-bot/paper/risk-status", params={"session_id": paper.id}
    )
    assert status.status_code == 200
    assert status.json()["daily_risk"]["available"] is True
    assert status.json()["daily_risk"]["paper_kill_switch_active"] is True
    db.close()
    engine.dispose()


def test_manual_paper_close_endpoint_is_authenticated_and_paper_only(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(
        db, user_id=user.id, initial_equity="100",
        config={"mode": "paper", "selected_account_mode": "paper"},
    )
    import api.routers.trading_bot as trading_bot_router
    captured = {}

    def fake_close(db_arg, **kwargs):
        captured.update(kwargs)
        return {
            "created": True,
            "closed": False,
            "filled_quantity": "0.5",
            "remaining_quantity": "0.5",
            "execution_authorized": False,
            "live_order_submitted": False,
        }

    monkeypatch.setattr(trading_bot_router, "close_paper_position_manually", fake_close)
    response = client.post(
        "/trading-bot/paper/positions/88/close",
        json={"idempotency_key": "manual-close-api-0001"},
    )
    assert response.status_code == 200
    assert response.json()["live_order_submitted"] is False
    assert response.json()["closed"] is False
    assert captured["user_id"] == user.id
    assert captured["position_id"] == 88

    invalid = client.post(
        "/trading-bot/paper/positions/88/close",
        json={"idempotency_key": "manual-close-api-0002", "quantity": "999"},
    )
    assert invalid.status_code == 422
    db.close()
    engine.dispose()


def test_auto_entry_requires_risk_and_costs_and_reports_worker_runtime(monkeypatch, tmp_path):
    # Explicitly isolate worker gates from developer/CI .env configuration.
    import api.routers.trading_bot as trading_bot
    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", False)
    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", False)

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(
        db, user_id=user.id, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False},
    )
    blocked = client.put("/trading-bot/paper/auto-entry", json={"active": True})
    assert blocked.status_code == 409

    import json
    from sqlmodel import select
    from api.models import TradingBotPaperSession
    row = db.exec(select(TradingBotPaperSession).where(TradingBotPaperSession.id == paper.id)).first()
    row.config_json = json.dumps({
        "mode": "paper",
        "execution_authorized": False,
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
            "risk_disclaimer_accepted": True,
            "move_stop_to_breakeven_after_tp1": True,
        },
        "paper_execution_costs": {
            "fee_rate": "0.001",
            "exit_slippage_rate": "0.0005",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
        },
    })
    db.add(row)
    db.commit()

    import api.routers.trading_bot as trading_bot
    mock_default_margin_universe(monkeypatch)
    worker_blocked = client.put("/trading-bot/paper/auto-entry", json={"active": True})
    assert worker_blocked.status_code == 503
    assert worker_blocked.json()["detail"] == "paper_position_worker_not_enabled"

    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED", True)
    # Paper-only entries use public market data; a private wallet credential is not required.
    row = db.exec(select(TradingBotPaperSession).where(TradingBotPaperSession.id == paper.id)).first()
    config = json.loads(row.config_json)
    config["paper_kill_switch_active"] = True
    row.config_json = json.dumps(config)
    db.add(row)
    db.commit()
    kill_blocked = client.put("/trading-bot/paper/auto-entry", json={"active": True})
    assert kill_blocked.status_code == 409
    assert kill_blocked.json()["detail"] == "paper_kill_switch_active"
    config.pop("paper_kill_switch_active", None)
    row.config_json = json.dumps(config)
    db.add(row)
    db.commit()

    enabled = client.put("/trading-bot/paper/auto-entry", json={"active": True})
    assert enabled.status_code == 200
    assert enabled.json()["paper_auto_entry_enabled"] is True
    assert enabled.json()["changed"] is True
    assert enabled.json()["scheduler_worker_must_be_enabled"] is True
    assert enabled.json()["position_worker_must_be_enabled"] is True

    db.refresh(row)
    enabled_updated_at = row.updated_at
    enabled_events = db.exec(select(TradingBotPaperEvent).where(TradingBotPaperEvent.user_id == user.id, TradingBotPaperEvent.session_id == paper.id, TradingBotPaperEvent.event_type == "paper_auto_entry_toggled")).all()
    repeated_enabled = client.put("/trading-bot/paper/auto-entry", json={"active": True})
    assert repeated_enabled.status_code == 200
    assert repeated_enabled.json()["changed"] is False
    db.refresh(row)
    assert row.updated_at == enabled_updated_at
    assert db.exec(select(TradingBotPaperEvent).where(TradingBotPaperEvent.user_id == user.id, TradingBotPaperEvent.session_id == paper.id, TradingBotPaperEvent.event_type == "paper_auto_entry_toggled")).all() == enabled_events

    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", False)
    status = client.get(
        "/trading-bot/paper/risk-status", params={"session_id": paper.id}
    )
    assert status.json()["daily_risk"]["paper_auto_entry_enabled"] is True
    assert status.json()["daily_risk"]["paper_position_worker_enabled"] is True
    assert status.json()["daily_risk"]["paper_auto_entry_worker_enabled"] is False

    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED", True)
    from datetime import datetime, timezone
    status_dir = tmp_path / "data"
    status_dir.mkdir()
    now = datetime.now(timezone.utc)
    (status_dir / "scheduler_status.json").write_text(json.dumps({
        "heartbeat_at": now.isoformat(),
        "jobs": [
            {"id": "trading_bot_paper_position_manager"},
            {"id": "trading_bot_paper_quote_exit_manager"},
            {"id": "trading_bot_paper_auto_entry"},
        ],
        "worker_jobs": {
            "trading_bot_paper_position_manager": {
                "enabled": True, "last_completed_at": now.isoformat(), "last_status": "success",
            },
            "trading_bot_paper_quote_exit_manager": {
                "enabled": True, "last_completed_at": now.isoformat(), "last_status": "success",
            },
            "trading_bot_paper_auto_entry": {
                "enabled": True, "last_completed_at": now.isoformat(), "last_status": "success",
            },
        },
    }), encoding="utf-8")
    monkeypatch.setattr(trading_bot, "BASE_DIR", tmp_path)
    enabled_worker_status = client.get(
        "/trading-bot/paper/risk-status", params={"session_id": paper.id}
    )
    enabled_daily_risk = enabled_worker_status.json()["daily_risk"]
    assert enabled_daily_risk["paper_auto_entry_worker_enabled"] is True
    assert enabled_daily_risk["paper_scheduler_runtime_status"] == "healthy"
    assert enabled_daily_risk["paper_position_worker_runtime_status"] == "healthy"
    assert enabled_daily_risk["paper_quote_exit_worker_runtime_status"] == "healthy"
    assert enabled_daily_risk["paper_auto_entry_worker_runtime_status"] == "healthy"
    assert enabled_daily_risk["paper_auto_entry_worker_last_completed_at"] == now.isoformat()

    disabled = client.put("/trading-bot/paper/auto-entry", json={"active": False})
    assert disabled.status_code == 200
    assert disabled.json()["paper_auto_entry_enabled"] is False
    assert disabled.json()["changed"] is True
    db.refresh(row)
    disabled_updated_at = row.updated_at
    disabled_events = db.exec(select(TradingBotPaperEvent).where(TradingBotPaperEvent.user_id == user.id, TradingBotPaperEvent.session_id == paper.id, TradingBotPaperEvent.event_type == "paper_auto_entry_toggled")).all()
    repeated_disabled = client.put("/trading-bot/paper/auto-entry", json={"active": False})
    assert repeated_disabled.status_code == 200
    assert repeated_disabled.json()["changed"] is False
    db.refresh(row)
    assert row.updated_at == disabled_updated_at
    assert db.exec(select(TradingBotPaperEvent).where(TradingBotPaperEvent.user_id == user.id, TradingBotPaperEvent.session_id == paper.id, TradingBotPaperEvent.event_type == "paper_auto_entry_toggled")).all() == disabled_events
    db.close()
    engine.dispose()


def test_paper_event_history_is_tenant_scoped_ordered_and_paginated(monkeypatch):
    from datetime import datetime, timedelta, timezone

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="100")
    base = datetime(2026, 12, 12, 10, tzinfo=timezone.utc)
    for index in range(3):
        db.add(TradingBotPaperEvent(
            user_id=user.id,
            session_id=paper.id,
            position_id=None,
            event_key=f"timeline-{index}",
            event_type="paper_test_event",
            payload_json='{"sequence": %d}' % index,
            created_at=base + timedelta(minutes=index),
        ))
    db.add(User(id=505, phone="09120000505", is_active=True))
    db.commit()
    foreign_session = create_paper_session(db, user_id=505, initial_equity="50")
    db.add(TradingBotPaperEvent(
        user_id=505,
        session_id=foreign_session.id,
        event_key="foreign-event",
        event_type="must_not_leak",
        payload_json='{"secret": "foreign"}',
        created_at=base + timedelta(minutes=5),
    ))
    db.commit()

    first = client.get(
        "/trading-bot/paper/events",
        params={"session_id": paper.id, "limit": 2},
    )
    assert first.status_code == 200
    payload = first.json()
    assert [item["payload"]["sequence"] for item in payload["events"]] == [2, 1]
    assert payload["has_more"] is True
    assert payload["next_before_id"] == payload["events"][-1]["id"]
    assert all(item["event_type"] == "paper_test_event" for item in payload["events"])

    second = client.get(
        "/trading-bot/paper/events",
        params={
            "session_id": paper.id,
            "limit": 2,
            "before_id": payload["next_before_id"],
        },
    )
    assert second.status_code == 200
    assert [item["payload"]["sequence"] for item in second.json()["events"]] == [0]
    assert second.json()["has_more"] is False
    assert "foreign" not in second.text

    missing = client.get(
        "/trading-bot/paper/events",
        params={"session_id": foreign_session.id},
    )
    assert missing.status_code == 404

    invalid_limit = client.get(
        "/trading-bot/paper/events",
        params={"session_id": paper.id, "limit": 101},
    )
    assert invalid_limit.status_code == 422
    invalid_cursor = client.get(
        "/trading-bot/paper/events",
        params={"session_id": paper.id, "before_id": 0},
    )
    assert invalid_cursor.status_code == 422
    db.close()
    engine.dispose()


def test_rejected_paper_entry_is_recorded_without_raw_exception_text(monkeypatch):
    import json
    from api.models import TradingBotPaperEvent
    from api.routers import trading_bot
    from services.trading_bot_paper_entry import PaperEntryError

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")

    def reject_entry(*args, **kwargs):
        raise PaperEntryError("paper_entry_blocked:kill_switch_active,daily_loss_limit")

    monkeypatch.setattr(trading_bot, "create_confirmed_paper_entry", reject_entry)
    response = client.post(
        "/trading-bot/paper/positions/open",
        json={
            "market_symbol": "BTCUSDT",
            "timeframe": "۱۵ دقیقه",
            "leverage": 2,
            "idempotency_key": "audit-rejected-entry-0001",
        },
    )
    assert response.status_code == 409
    event = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "paper_entry_rejected",
        )
    ).one()
    payload = json.loads(event.payload_json)
    assert payload["error_code"] == "paper_entry_blocked"
    assert payload["blocked_reasons"] == ["kill_switch_active", "daily_loss_limit"]
    assert payload["market_symbol"] == "BTCUSDT"
    assert response.json()["detail"].startswith("paper_entry_blocked:")
    db.close()
    engine.dispose()


def test_paper_cost_ledger_api_is_tenant_scoped_and_never_posts_pnl(monkeypatch):
    from datetime import datetime, timezone

    from api.models import TradingBotPaperCostEvent
    from services.trading_bot_paper_cost_ledger import append_paper_cost_event

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="100")
    observed = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
    append_paper_cost_event(
        db,
        user_id=user.id,
        session_id=paper.id,
        idempotency_key="api-cost-snapshot-001",
        event_kind="evidence_snapshot",
        cost_type="renewal_fee",
        source="nobitex_read_api",
        evidence={"extensionFee": "0.12", "currency": "USDT"},
        observed_at=observed,
    )
    db.add(User(id=606, phone="09120000606", is_active=True))
    db.commit()
    foreign = create_paper_session(db, user_id=606, initial_equity="50")
    append_paper_cost_event(
        db,
        user_id=606,
        session_id=foreign.id,
        idempotency_key="api-cost-foreign-001",
        event_kind="evidence_snapshot",
        cost_type="pool_share",
        source="nobitex_read_api",
        evidence={"pool": "active"},
        observed_at=observed,
    )

    response = client.get(
        "/trading-bot/paper/cost-events", params={"session_id": paper.id}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["summary"]["snapshot_count"] == 1
    assert payload["summary"]["charge_count"] == 0
    assert payload["pnl_posting_enabled"] is False
    assert payload["events"][0]["evidence"]["extensionFee"] == "0.12"
    assert "api-cost-foreign" not in response.text

    db.refresh(paper)
    assert paper.current_equity == "100"
    assert paper.realized_pnl == "0"

    forbidden = client.get(
        "/trading-bot/paper/cost-events", params={"session_id": foreign.id}
    )
    assert forbidden.status_code == 404
    invalid_limit = client.get(
        "/trading-bot/paper/cost-events",
        params={"session_id": paper.id, "limit": 101},
    )
    assert invalid_limit.status_code == 422
    db.close()
    engine.dispose()



def test_cost_ledger_summary_covers_events_older_than_returned_page(monkeypatch):
    from datetime import datetime, timedelta, timezone

    from services.trading_bot_paper_cost_ledger import append_paper_cost_event

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="100")
    base = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)

    append_paper_cost_event(
        db,
        user_id=user.id,
        session_id=paper.id,
        idempotency_key="old-verified-charge-001",
        event_kind="verified_charge",
        cost_type="renewal_fee",
        source="independent_statement",
        evidence={"statement_row": "renewal-001"},
        observed_at=base,
        occurred_at=base,
        amount="0.12",
        currency="USDT",
        verification_reference="statement-renewal-001",
    )
    for index in range(55):
        observed = base + timedelta(minutes=index + 1)
        append_paper_cost_event(
            db,
            user_id=user.id,
            session_id=paper.id,
            idempotency_key=f"newer-cost-snapshot-{index:03d}",
            event_kind="evidence_snapshot",
            cost_type="renewal_fee",
            source="nobitex_read_api",
            evidence={"snapshot_index": index},
            observed_at=observed,
        )

    response = client.get(
        "/trading-bot/paper/cost-events",
        params={"session_id": paper.id, "limit": 1},
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["events"]) == 1
    assert payload["summary"]["returned_count"] == 1
    assert payload["summary"]["snapshot_count"] == 55
    assert payload["summary"]["charge_count"] == 1
    assert payload["summary"]["has_verified_charge_records"] is True
    assert payload["summary"]["reconciliation_required"] is True
    assert payload["pnl_posting_enabled"] is False

    db.refresh(paper)
    assert paper.current_equity == "100"
    assert paper.realized_pnl == "0"
    db.close()
    engine.dispose()


def test_paper_cost_ledger_api_uses_stable_tenant_scoped_cursor(monkeypatch):
    from datetime import datetime, timedelta, timezone

    from services.trading_bot_paper_cost_ledger import append_paper_cost_event

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="100")
    base = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)

    for index in range(3):
        append_paper_cost_event(
            db,
            user_id=user.id,
            session_id=paper.id,
            idempotency_key=f"cost-page-{index}",
            event_kind="evidence_snapshot",
            cost_type="renewal_fee",
            source="nobitex_read_api",
            evidence={"index": index},
            observed_at=base + timedelta(minutes=index),
        )

    first = client.get(
        "/trading-bot/paper/cost-events",
        params={"session_id": paper.id, "limit": 2},
    )
    assert first.status_code == 200
    first_payload = first.json()
    assert [row["evidence"]["index"] for row in first_payload["events"]] == [2, 1]
    assert first_payload["summary"]["returned_count"] == 2
    assert first_payload["summary"]["total_count"] == 3
    assert first_payload["summary"]["snapshot_count"] == 3
    assert first_payload["has_more"] is True
    assert first_payload["next_before_id"] == first_payload["events"][-1]["id"]

    second = client.get(
        "/trading-bot/paper/cost-events",
        params={
            "session_id": paper.id,
            "limit": 2,
            "before_id": first_payload["next_before_id"],
        },
    )
    assert second.status_code == 200
    second_payload = second.json()
    assert [row["evidence"]["index"] for row in second_payload["events"]] == [0]
    assert second_payload["has_more"] is False
    assert second_payload["next_before_id"] is None

    invalid_cursor = client.get(
        "/trading-bot/paper/cost-events",
        params={"session_id": paper.id, "before_id": 0},
    )
    assert invalid_cursor.status_code == 422
    db.close()
    engine.dispose()


def test_user_can_enable_and_disable_observation_only_background_scans(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    from api.routers import trading_bot
    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED", False)
    paper = create_paper_session(
        db, user_id=user.id, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False},
    )

    enabled = client.put(
        "/trading-bot/paper/opportunity-background-scan",
        json={"active": True},
    )
    assert enabled.status_code == 200
    assert enabled.json()["background_scan_enabled"] is True
    assert enabled.json()["background_scan_worker_enabled"] is False
    assert enabled.json()["paper_auto_entry_enabled"] is False
    assert enabled.json()["execution_authorized"] is False

    db.refresh(paper)
    config = json.loads(paper.config_json)
    assert config["opportunity_background_scan_enabled"] is True
    assert config["execution_authorized"] is False
    assert config.get("paper_auto_entry_enabled") is not True

    event = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "opportunity_scan_toggled",
        )
    ).one()
    payload = json.loads(event.payload_json)
    assert payload["scan_only"] is True
    assert payload["positions_created"] == 0
    assert payload["exchange_orders_submitted"] == 0

    disabled = client.put(
        "/trading-bot/paper/opportunity-background-scan",
        json={"active": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["background_scan_enabled"] is False
    db.refresh(paper)
    assert json.loads(paper.config_json)["opportunity_background_scan_enabled"] is False
    assert db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == user.id,
            TradingBotPaperPosition.session_id == paper.id,
        )
    ).all() == []
    db.close()
    engine.dispose()



def test_wallet_percentage_paper_session_uses_fresh_active_usdt_valuation(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    from api.routers import trading_bot

    class FakeWalletClient:
        def list_wallets(self, wallet_type):
            return {"wallets": []}

    monkeypatch.setattr(trading_bot, "build_exchange_client_for_user", lambda *_args, **_kwargs: FakeWalletClient())
    monkeypatch.setattr(
        trading_bot,
        "value_wallet_snapshot",
        lambda _rows: ([], {
            "margin_usdt_valuation_complete": "true",
            "margin_active_usdt": "2000",
        }),
    )
    response = client.post(
        "/trading-bot/paper/session",
        json={"initial_equity_mode": "wallet_pct", "wallet_percentage": "50"},
    )
    assert response.status_code == 201
    payload = response.json()
    assert Decimal(payload["session"]["initial_equity"]) == Decimal("1000")
    assert payload["session"]["capital_source"]["mode"] == "wallet_pct"
    assert payload["session"]["capital_source"]["wallet_percentage"] == "50"
    assert payload["session"]["capital_source"]["margin_wallet_active_balance_usdt"] == "2000"
    assert payload["execution_authorized"] is False
    db.close()
    engine.dispose()


def test_wallet_percentage_paper_session_rejects_incomplete_valuation(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    from api.routers import trading_bot

    class FakeWalletClient:
        def list_wallets(self, wallet_type):
            return {"wallets": []}

    monkeypatch.setattr(trading_bot, "build_exchange_client_for_user", lambda *_args, **_kwargs: FakeWalletClient())
    monkeypatch.setattr(
        trading_bot,
        "value_wallet_snapshot",
        lambda _rows: ([], {
            "margin_usdt_valuation_complete": "false",
            "margin_active_usdt": "2000",
        }),
    )
    response = client.post(
        "/trading-bot/paper/session",
        json={"initial_equity_mode": "wallet_pct", "wallet_percentage": "50"},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "margin_wallet_usdt_valuation_incomplete"
    db.close()
    engine.dispose()



def test_paper_positions_endpoint_returns_risk_and_execution_details(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    db.add(TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        side="long",
        status="open",
        state_json=json.dumps({
            "entry_price": "100",
            "stop_loss": "95",
            "quantity": "3",
            "remaining_quantity": "2",
            "margin_usdt": "100",
            "leverage": "3",
            "take_profits": [["110", "1"], ["120", "2"]],
            "executed_take_profits": [],
            "take_profit_filled_quantities": ["1", "0"],
            "breakeven_activated": True,
        }),
    ))
    db.commit()
    response = client.get("/trading-bot/paper/positions", params={"session_id": paper.id})
    assert response.status_code == 200
    position = response.json()["positions"][0]
    assert position["timeframe"] == "۱۵ دقیقه"
    assert position["take_profit_progress"][0]["status"] == "partial"
    assert position["take_profit_progress"][0]["filled_quantity"] == "1"
    assert position["entry_price"] == "100"
    assert position["stop_loss"] == "95"
    assert position["remaining_quantity"] == "2"
    assert position["margin_usdt"] == "100"
    assert Decimal(position["initial_notional_usdt"]) == Decimal("300")
    assert Decimal(position["remaining_notional_usdt"]) == Decimal("200")
    assert position["leverage"] == "3"
    assert position["take_profits"] == ["110", "120"]
    assert position["breakeven_activated"] is True
    assert position["execution_authorized"] is False
    db.close()
    engine.dispose()


def test_background_scan_opt_in_is_saved_when_worker_is_disabled(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    from api.routers import trading_bot
    monkeypatch.setattr(trading_bot.settings, "TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED", False)
    create_paper_session(
        db,
        user_id=user.id,
        initial_equity="100",
        config={"mode": "paper", "execution_authorized": False},
    )

    response = client.put(
        "/trading-bot/paper/opportunity-background-scan",
        json={"active": True},
    )
    assert response.status_code == 200
    assert response.json()["background_scan_enabled"] is True
    assert response.json()["background_scan_worker_enabled"] is False
    assert response.json()["execution_authorized"] is False
    paper = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        )
    ).one()
    db.refresh(paper)
    assert json.loads(paper.config_json)["opportunity_background_scan_enabled"] is True
    db.close()
    engine.dispose()


def test_paper_fill_reconciliation_returns_insufficient_for_invalid_stored_pnl(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    position = TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="closed",
        state_json=json.dumps({
            "entry_price": "100",
            "quantity": "1",
            "remaining_quantity": "0",
            "margin_usdt": "100",
            "initial_margin_usdt": "100",
            "leverage": "1",
        }),
        realized_pnl="not-a-number",
        unrealized_pnl="0",
        net_equity_pnl="0",
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    db.add_all([
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="invalid-pnl-entry", reason="entry", price="100", quantity="1",
            fee="0.13", slippage="0",
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="invalid-pnl-exit", reason="manual_close", price="110", quantity="1",
            fee="0.143", slippage="0",
        ),
    ])
    db.commit()

    response = client.get(
        "/trading-bot/paper/positions",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    item = response.json()["positions"][0]
    assert item["net_pnl_recomputed_from_fills_excluding_renewal"] == "9.727"
    assert item["reconciliation_delta_vs_stored_realized_pnl"] is None
    assert item["reconciliation_status"] == "insufficient_fill_data"
    db.close()
    engine.dispose()


def test_paper_excel_export_does_not_present_mismatched_pnl_as_verified(monkeypatch):
    from io import BytesIO
    from openpyxl import load_workbook

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    position = TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="closed",
        state_json=json.dumps({
            "entry_price": "100",
            "quantity": "1",
            "remaining_quantity": "0",
            "margin_usdt": "100",
            "initial_margin_usdt": "100",
            "leverage": "1",
            "renewal_fees": "0",
        }),
        realized_pnl="25",
        unrealized_pnl="0",
        net_equity_pnl="25",
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    db.add_all([
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="export-mismatch-entry", reason="entry", price="100", quantity="1",
            fee="0.13", slippage="0",
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="export-mismatch-exit", reason="manual_close", price="110", quantity="1",
            fee="0.143", slippage="0",
        ),
    ])
    db.commit()

    response = client.get(
        "/trading-bot/paper/positions/export",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), data_only=True)
    sheet = workbook.active
    assert sheet.cell(row=2, column=12).value is None
    assert Decimal(str(sheet.cell(row=2, column=29).value)) == Decimal("9.727")
    assert sheet.max_column == 32
    assert sheet.cell(row=2, column=32).value == "مغایرت"
    assert all("اسمی" not in str(cell.value or "") for cell in sheet[1])
    db.close()
    engine.dispose()


def test_paper_fill_reconciliation_rejects_fill_volume_below_persisted_position_size(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    position = TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="closed",
        state_json=json.dumps({
            "entry_price": "100",
            "quantity": "2",
            "remaining_quantity": "0",
            "margin_usdt": "100",
            "initial_margin_usdt": "100",
            "leverage": "1",
            "renewal_fees": "0",
        }),
        realized_pnl="9.727",
        unrealized_pnl="0",
        net_equity_pnl="9.727",
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    db.add_all([
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="short-volume-entry", reason="entry", price="100", quantity="1",
            fee="0.13", slippage="0",
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="short-volume-exit", reason="manual_close", price="110", quantity="1",
            fee="0.143", slippage="0",
        ),
    ])
    db.commit()

    response = client.get(
        "/trading-bot/paper/positions",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    item = response.json()["positions"][0]
    assert item["net_pnl_recomputed_from_fills_excluding_renewal"] is None
    assert item["reconciliation_delta_vs_stored_realized_pnl"] is None
    assert item["reconciliation_status"] == "insufficient_fill_data"
    db.close()
    engine.dispose()


@pytest.mark.parametrize(
    ("side", "expected_mark", "expected_source", "last_trade", "timestamp_source"),
    [
        ("long", "99", "best_bid", 100, "exchange_last_update"),
        ("short", "101", "best_ask", 100, "exchange_last_update"),
        ("long", "99", "best_bid", None, "exchange_last_update"),
        ("short", "101", "best_ask", None, "exchange_last_update"),
        ("long", None, None, 100, "received_at"),
    ],
)
def test_live_paper_pnl_uses_executable_side_of_websocket_orderbook(
    monkeypatch, side, expected_mark, expected_source, last_trade, timestamp_source
):
    from datetime import datetime, timezone

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    position = TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side=side,
        status="open",
        state_json=json.dumps({
            "entry_price": "100",
            "quantity": "1",
            "remaining_quantity": "1",
            "entry_fee_remaining": "0.1",
            "margin_usdt": "100",
            "initial_margin_usdt": "100",
            "leverage": "1",
            "stop_loss": "90" if side == "long" else "110",
            "take_profits": (
                [["110", "0.5"], ["120", "0.3"], ["130", "0.2"]]
                if side == "long"
                else [["90", "0.5"], ["80", "0.3"], ["70", "0.2"]]
            ),
            "executed_take_profits": [],
            "cost_profile_snapshot": {
                "fee_rate": "0.0013",
                "exit_slippage_rate": "0.0005",
            },
        }),
        realized_pnl="0",
        unrealized_pnl="0",
        net_equity_pnl="0",
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    db.add(TradingBotPaperFill(
        user_id=user.id, session_id=paper.id, position_id=position.id,
        event_key=f"ws-mark-{side}-entry", reason="entry", price="100", quantity="1",
        fee="0.1", slippage="0",
    ))
    db.commit()

    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_price_snapshot",
        lambda ticker: {
            "price": last_trade,
            "best_bid": 99,
            "best_ask": 101,
            "mid": 100,
            "spread_pct": 2,
            "observed_at": now.isoformat(),
            "timestamp_source": timestamp_source,
        },
    )
    response = client.get(
        "/trading-bot/paper/positions",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    item = response.json()["positions"][0]
    assert item["live_mark_price"] == expected_mark
    assert item["live_mark_source"] == expected_source
    if expected_mark is None:
        assert item["live_mark_timestamp_source"] is None
        assert item["live_net_equity_pnl_estimate"] is None
        assert item["live_exit_fee_estimate"] is None
        assert item["live_exit_slippage_estimate"] is None
    else:
        assert item["live_mark_timestamp_source"] == timestamp_source
        assert item["live_last_trade_price"] == (str(last_trade) if last_trade is not None else None)
        assert Decimal(item["live_exit_fee_estimate"]) > 0
        assert Decimal(item["live_exit_slippage_estimate"]) > 0
        assert item["live_net_equity_pnl_estimate"] is not None
    estimates = item["level_estimates"]
    stop_estimate = next(level for level in estimates if level["kind"] == "stop_loss")
    tp1_estimate = next(level for level in estimates if level["kind"] == "take_profit" and level["index"] == 1)
    assert Decimal(stop_estimate["net_pnl"]) < 0
    assert Decimal(tp1_estimate["net_pnl"]) > 0
    assert Decimal(stop_estimate["pnl_pct"]) < 0
    assert Decimal(tp1_estimate["pnl_pct"]) > 0
    assert len([level for level in estimates if level["kind"] == "take_profit"]) == 3
    db.close()
    engine.dispose()


def test_paper_report_withholds_drawdown_when_open_position_predates_period(monkeypatch):
    from datetime import datetime, timedelta, timezone

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    paper.current_equity = "1012.227"
    db.add(paper)
    now = datetime.now(timezone.utc)
    closed = TradingBotPaperPosition(
        user_id=user.id, session_id=paper.id, symbol="BTCUSDT",
        timeframe="15m", side="long", status="closed",
        state_json=json.dumps({
            "quantity": "1", "remaining_quantity": "0", "renewal_fees": "0",
        }),
        realized_pnl="9.727", opened_at=now, closed_at=now,
    )
    old_open = TradingBotPaperPosition(
        user_id=user.id, session_id=paper.id, symbol="ETHUSDT",
        timeframe="15m", side="long", status="open",
        state_json=json.dumps({
            "quantity": "1", "remaining_quantity": "1", "renewal_fees": "0",
        }),
        realized_pnl="0", unrealized_pnl="2.5", net_equity_pnl="2.5",
        opened_at=now - timedelta(days=31),
    )
    db.add(closed)
    db.add(old_open)
    db.commit()
    db.refresh(closed)
    db.refresh(old_open)
    db.add_all([
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=closed.id,
            event_key="closed-entry", reason="entry", price="100",
            quantity="1", fee="0.13", slippage="0", created_at=now,
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=closed.id,
            event_key="closed-exit", reason="take_profit", price="110",
            quantity="1", fee="0.143", slippage="0", created_at=now,
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=old_open.id,
            event_key="old-entry", reason="entry", price="100",
            quantity="1", fee="0.13", slippage="0",
            created_at=now - timedelta(days=31),
        ),
    ])
    db.commit()

    response = client.get(
        "/trading-bot/paper/report",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    report = response.json()["report"]
    assert report["auditable_closed_trades"] == 1
    assert report["net_closed_pnl"] == "9.727"
    assert report["open_fill_data_complete"] is True
    assert report["open_equity_contribution"] is None
    assert report["net_open_equity_pnl"] is None
    assert report["drawdown_available"] is False
    assert report["max_drawdown_pct"] is None
    db.close()
    engine.dispose()



def test_paper_report_scopes_costs_to_window_and_withholds_cross_boundary_return(monkeypatch):
    from datetime import datetime, timedelta, timezone

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    now = datetime.now(timezone.utc)
    opened_at = now - timedelta(days=31)
    paper.current_equity = "1009.727"
    db.add(paper)
    position = TradingBotPaperPosition(
        user_id=user.id, session_id=paper.id, symbol="BTCUSDT",
        timeframe="15m", side="long", status="closed",
        state_json=json.dumps({
            "quantity": "1", "remaining_quantity": "0", "renewal_fees": "0",
        }),
        realized_pnl="9.727", opened_at=opened_at, closed_at=now,
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    db.add_all([
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="cross-window-entry", reason="entry", price="100",
            quantity="1", fee="0.13", slippage="0.1", created_at=opened_at,
        ),
        TradingBotPaperFill(
            user_id=user.id, session_id=paper.id, position_id=position.id,
            event_key="cross-window-exit", reason="take_profit", price="110",
            quantity="1", fee="0.143", slippage="0.2", created_at=now,
        ),
    ])
    db.commit()

    response = client.get(
        "/trading-bot/paper/report", params={"session_id": paper.id},
    )
    assert response.status_code == 200
    report = response.json()["report"]
    assert report["auditable_closed_trades"] == 1
    assert report["net_closed_pnl"] == "9.727"
    assert report["period_boundary_complete"] is False
    assert report["period_boundary_trade_count"] == 1
    assert report["period_start_equity"] is None
    assert report["drawdown_available"] is False
    assert report["simulated_fill_fees"] == "0.143"
    assert report["simulated_fill_slippage"] == "0.2"
    assert report["period_fill_count"] == 1
    db.close()
    engine.dispose()


def test_paper_report_keeps_unrealized_pnl_separate_from_open_equity_contribution(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    paper.current_equity = "1010.5"
    db.add(paper)
    position = TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="open",
        state_json=json.dumps({
            "quantity": "1",
            "remaining_quantity": "1",
            "renewal_fees": "0",
        }),
        realized_pnl="2.5",
        unrealized_pnl="8",
        net_equity_pnl="10.5",
    )
    db.add(position)
    db.commit()

    response = client.get(
        "/trading-bot/paper/report",
        params={"session_id": paper.id},
    )
    assert response.status_code == 200
    report = response.json()["report"]
    assert report["unrealized_pnl"] == "8"
    assert report["net_open_equity_pnl"] == "10.5"
    assert report["open_equity_contribution"] == "10.5"
    db.close()
    engine.dispose()
