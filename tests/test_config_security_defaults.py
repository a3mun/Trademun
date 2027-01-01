import pytest
from pydantic import ValidationError

from api.config import Settings


def test_debug_defaults_to_disabled_without_environment_file(monkeypatch):
    monkeypatch.delenv("DEBUG", raising=False)
    settings = Settings(
        _env_file=None,
        ZIBAL_MERCHANT="test-merchant",
        JWT_SECRET="a" * 64,
    )
    assert settings.DEBUG is False


def test_weak_jwt_secret_fails_closed_when_debug_is_disabled(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            ZIBAL_MERCHANT="test-merchant",
            DEBUG=False,
        )
