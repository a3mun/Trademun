from sqlmodel import select

from api.models import TradingBotPaperPosition, TradingBotPaperSession, User
from services.trading_bot_paper_persistence import create_paper_session
from tests.test_trading_bot_api import build_test_client


def allow_requests(monkeypatch):
    from api.routers import trading_bot
    monkeypatch.setattr(trading_bot, "rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)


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
    assert payload["execution_authorized"] is False

    fetched = client.get("/trading-bot/paper/session")
    assert fetched.status_code == 200
    assert fetched.json()["session"]["id"] == payload["session"]["id"]
    assert "private_key" not in fetched.text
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
