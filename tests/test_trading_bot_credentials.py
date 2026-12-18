import base64
import json

import pytest
from sqlalchemy import create_engine
from sqlmodel import Session, SQLModel

from api.models import TradingBotCredential, User
from services import trading_bot_credentials as credentials
from services.trading_bot_credentials import (
    TradingBotCredentialError,
    build_nobitex_client_for_user,
    credential_status,
    get_nobitex_credential,
    register_nobitex_credential,
    revoke_nobitex_credential,
)


class FakeNobitexClient:
    calls = []

    def __init__(self, public_key, private_key, *, granted_permissions, base_url="https://apiv2.nobitex.ir"):
        self.public_key = public_key
        self.private_key = private_key
        self.permissions = tuple(granted_permissions)
        self.base_url = base_url
        self.calls.append((public_key, private_key, self.permissions))

    def get_profile(self):
        return {"status": "ok", "profile": {"id": 1}}

    def list_wallets(self):
        return {"status": "ok", "wallets": []}


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(User(id=101, phone="09120000001", is_active=True))
        session.add(User(id=202, phone="09120000002", is_active=True))
        session.commit()
        yield session
    SQLModel.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def master_key(monkeypatch):
    value = base64.urlsafe_b64encode(b"m" * 32).decode("ascii").rstrip("=")
    from api.config import settings
    monkeypatch.setattr(settings, "TRADING_BOT_ENCRYPTION_KEY", value)
    FakeNobitexClient.calls.clear()
    return value


def test_registration_verifies_then_encrypts_and_returns_safe_status(
    db_session, master_key
):
    secret = base64.urlsafe_b64encode(b"s" * 32).decode("ascii").rstrip("=")
    result = register_nobitex_credential(
        db_session,
        user_id=101,
        public_key="nobitex-public-key-123",
        private_key=secret,
        permissions=["READ"],
        client_factory=FakeNobitexClient,
    )

    row = get_nobitex_credential(db_session, user_id=101)
    assert row is not None
    assert row.status == "active"
    assert row.encrypted_private_key != secret
    assert secret not in row.encrypted_private_key
    assert result["connected"] is True
    assert result["public_key_masked"] == "…-123"
    assert result["permissions"] == ["READ"]
    assert secret not in json.dumps(result)
    assert len(FakeNobitexClient.calls) == 1
    assert FakeNobitexClient.calls[0][1] == secret


def test_credential_is_tenant_scoped(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"a" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session, user_id=101, public_key="public-key-user-101",
        private_key=secret, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    assert get_nobitex_credential(db_session, user_id=202) is None
    with pytest.raises(TradingBotCredentialError, match="nobitex_not_connected"):
        build_nobitex_client_for_user(
            db_session, user_id=202, client_factory=FakeNobitexClient
        )


def test_failed_remote_verification_never_persists_credential(db_session, master_key):
    class RejectedClient(FakeNobitexClient):
        def get_profile(self):
            raise RuntimeError("do not leak private material")

    secret = base64.urlsafe_b64encode(b"b" * 32).decode("ascii").rstrip("=")
    with pytest.raises(TradingBotCredentialError, match="verification_failed"):
        register_nobitex_credential(
            db_session, user_id=101, public_key="public-key-rejected",
            private_key=secret, permissions=["READ"],
            client_factory=RejectedClient,
        )
    assert get_nobitex_credential(db_session, user_id=101) is None


def test_user_credential_client_uses_configured_nobitex_testnet_base_url(db_session, master_key, monkeypatch):
    import services.trading_bot_credentials as credentials

    monkeypatch.setattr(
        credentials.settings,
        "NOBITEX_API_BASE_URL",
        "https://testnetapiv2.nobitex.ir",
    )
    secret = base64.urlsafe_b64encode(b"t" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session,
        user_id=101,
        public_key="testnet-public-key",
        private_key=secret,
        permissions=["READ", "TRADE"],
        client_factory=FakeNobitexClient,
    )
    client = build_nobitex_client_for_user(
        db_session, user_id=101, client_factory=FakeNobitexClient
    )
    assert client.base_url == "https://testnetapiv2.nobitex.ir"


def test_registration_rejects_withdrawal_and_unrelated_scopes(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"w" * 32).decode("ascii").rstrip("=")
    for forbidden in ("WITHDRAW", "DEPOSIT", "ADDRESS_BOOK", "OTP", "VIP_CREDIT"):
        with pytest.raises(TradingBotCredentialError, match="unsupported_permission_requested"):
            register_nobitex_credential(
                db_session,
                user_id=101,
                public_key=f"forbidden-{forbidden.lower()}",
                private_key=secret,
                permissions=["READ", forbidden],
                client_factory=FakeNobitexClient,
            )


@pytest.mark.parametrize(
    "permissions",
    [
        ["READ"],
        ["READ", "TRADE"],
    ],
)
def test_registration_preserves_nobitex_granted_permission_scopes(
    db_session, master_key, permissions
):
    secret = base64.urlsafe_b64encode(b"c" * 32).decode("ascii").rstrip("=")
    result = register_nobitex_credential(
        db_session, user_id=101, public_key="public-key-valid",
        private_key=secret, permissions=permissions,
        client_factory=FakeNobitexClient,
    )
    assert result["permissions"] == sorted(permissions)
    client = build_nobitex_client_for_user(
        db_session, user_id=101, client_factory=FakeNobitexClient
    )
    assert client.permissions == tuple(sorted(permissions))


def test_legacy_unknown_scope_is_ignored_for_existing_read_credentials(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"l" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session, user_id=101, public_key="public-key-legacy",
        private_key=secret, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    row = get_nobitex_credential(db_session, user_id=101)
    row.permissions_json = json.dumps(["READ", "LEGACY_UNUSED_SCOPE"])
    db_session.add(row)
    db_session.commit()

    client = build_nobitex_client_for_user(
        db_session, user_id=101, client_factory=FakeNobitexClient
    )

    assert client.permissions == ("READ",)
    assert credential_status(row)["permissions"] == ["READ"]


def test_registration_requires_read_scope(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"c" * 32).decode("ascii").rstrip("=")
    with pytest.raises(TradingBotCredentialError, match="read_permission_required"):
        register_nobitex_credential(
            db_session, user_id=101, public_key="public-key-valid",
            private_key=secret, permissions=["TRADE"],
            client_factory=FakeNobitexClient,
        )
    assert get_nobitex_credential(db_session, user_id=101) is None


def test_replacement_updates_same_user_provider_record(db_session, master_key):
    first = base64.urlsafe_b64encode(b"d" * 32).decode("ascii").rstrip("=")
    second = base64.urlsafe_b64encode(b"e" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session, user_id=101, public_key="first-public-key",
        private_key=first, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    first_row = get_nobitex_credential(db_session, user_id=101)
    first_id = first_row.id
    first_ciphertext = first_row.encrypted_private_key

    register_nobitex_credential(
        db_session, user_id=101, public_key="second-public-key",
        private_key=second, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    second_row = get_nobitex_credential(db_session, user_id=101)
    assert second_row.id == first_id
    assert second_row.public_key == "second-public-key"
    assert second_row.encrypted_private_key != first_ciphertext
    assert second_row.permissions_json == '["READ"]'


def test_client_factory_decrypts_only_for_active_credential(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"f" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session, user_id=101, public_key="client-public-key",
        private_key=secret, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    client = build_nobitex_client_for_user(
        db_session, user_id=101, client_factory=FakeNobitexClient
    )
    assert isinstance(client, FakeNobitexClient)
    assert client.private_key == secret
    assert client.permissions == ("READ",)


def test_revoke_clears_operational_key_material(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"g" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session, user_id=101, public_key="revoke-public-key",
        private_key=secret, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    result = revoke_nobitex_credential(db_session, user_id=101)
    row = get_nobitex_credential(db_session, user_id=101)
    assert result["connected"] is False
    assert result["status"] == "revoked"
    assert row.public_key == ""
    assert row.encrypted_private_key == ""
    assert row.permissions_json == "[]"
    with pytest.raises(TradingBotCredentialError, match="nobitex_not_connected"):
        build_nobitex_client_for_user(
            db_session, user_id=101, client_factory=FakeNobitexClient
        )


def test_status_projection_never_returns_ciphertext_or_private_key(db_session, master_key):
    secret = base64.urlsafe_b64encode(b"h" * 32).decode("ascii").rstrip("=")
    register_nobitex_credential(
        db_session, user_id=101, public_key="status-public-key",
        private_key=secret, permissions=["READ"],
        client_factory=FakeNobitexClient,
    )
    row = get_nobitex_credential(db_session, user_id=101)
    result = credential_status(row)
    serialized = json.dumps(result)
    assert secret not in serialized
    assert row.encrypted_private_key not in serialized
    assert "private_key" not in result
    assert "encrypted_private_key" not in result
