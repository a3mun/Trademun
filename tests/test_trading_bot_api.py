import base64

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from api.auth import get_current_user
from api.database import get_session
from api.models import User
from api.routers import trading_bot


def build_test_client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    user = User(id=303, phone="09120000003", is_active=True)
    session.add(user)
    session.commit()

    def override_session():
        yield session

    app = FastAPI()

    @app.exception_handler(RequestValidationError)
    async def redact_validation_input(request, exc):
        if request.url.path.startswith("/trading-bot/"):
            return JSONResponse(status_code=422, content={"detail": "درخواست نامعتبر است"})
        return JSONResponse(status_code=422, content={"detail": exc.errors()})

    app.include_router(trading_bot.router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_session] = override_session
    return TestClient(app), session, engine, user


def test_connection_status_never_exposes_secret_or_ciphertext(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(
        trading_bot,
        "get_nobitex_credential",
        lambda db, user_id: type("Row", (), {
            "status": "active",
            "provider": "nobitex",
            "public_key": "public-key-9876",
            "key_fingerprint": "fingerprint",
            "permissions_json": '["READ"]',
            "last_verified_at": None,
            "created_at": None,
            "updated_at": None,
        })(),
    )
    response = client.get("/trading-bot/connection")
    assert response.status_code == 200
    body = response.json()
    assert body["connection"]["connected"] is True
    assert body["connection"]["public_key_masked"] == "…9876"
    assert "encrypted_private_key" not in str(body)
    assert "private_key" not in str(body)
    session.close()
    engine.dispose()


def test_connect_endpoint_uses_secretstr_and_does_not_echo_private_key(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    secret = base64.urlsafe_b64encode(b"z" * 32).decode("ascii").rstrip("=")
    monkeypatch.setattr(
        trading_bot,
        "register_nobitex_credential",
        lambda *args, **kwargs: {
            "connected": True,
            "provider": "nobitex",
            "status": "active",
            "public_key_masked": "…4321",
            "permissions": ["READ"],
        },
    )
    response = client.put(
        "/trading-bot/connection",
        json={
            "public_key": "public-key-4321",
            "private_key": secret,
            "permissions": ["READ"],
        },
    )
    assert response.status_code == 200
    assert secret not in response.text
    assert "encrypted_private_key" not in response.text
    session.close()
    engine.dispose()


def test_connect_endpoint_rejects_extra_fields(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    response = client.put(
        "/trading-bot/connection",
        json={
            "public_key": "public-key-4321",
            "private_key": "private-material",
            "permissions": ["READ"],
            "debug_secret": "must-not-be-accepted",
        },
    )
    assert response.status_code == 422
    assert "must-not-be-accepted" not in response.text
    session.close()
    engine.dispose()



def test_wallet_snapshot_reads_spot_and_margin_separately_without_secrets(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)

    class FakeReadClient:
        calls = []

        def list_wallets(self, wallet_type):
            self.calls.append(wallet_type)
            return {
                "status": "ok",
                "wallets": [{
                    "currency": "usdt",
                    "activeBalance": "12.50000000",
                    "blockedBalance": "1.25",
                    "balance": "13.75000000",
                }],
            }

    fake = FakeReadClient()
    monkeypatch.setattr(
        trading_bot, "build_nobitex_client_for_user",
        lambda db, user_id: fake,
    )
    monkeypatch.setattr(
        trading_bot, "mark_nobitex_verified",
        lambda db, user_id: None,
    )

    response = client.get("/trading-bot/account/wallets")
    assert response.status_code == 200
    assert fake.calls == ["spot", "margin"]
    wallets = response.json()["wallets"]
    assert [item["type"] for item in wallets] == ["spot", "margin"]
    assert wallets[0]["active_balance"] == "12.50000000"
    assert "private_key" not in response.text
    assert "encrypted_private_key" not in response.text
    session.close()
    engine.dispose()
