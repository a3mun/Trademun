import pytest

from services.trading_bot_provider_registry import (
    UnsupportedTradingBotProvider,
    build_exchange_client_for_user,
    supported_trading_bot_providers,
)


def test_nobitex_is_the_only_initially_enabled_provider():
    assert supported_trading_bot_providers() == ("nobitex",)


def test_provider_registry_delegates_nobitex_client_construction(monkeypatch):
    sentinel = object()

    def fake_builder(session, *, user_id):
        assert session == "session"
        assert user_id == 42
        return sentinel

    monkeypatch.setattr(
        "services.trading_bot_credentials.build_nobitex_client_for_user",
        fake_builder,
    )
    assert build_exchange_client_for_user(
        "session", user_id=42, provider="NOBITEX"
    ) is sentinel


def test_unregistered_provider_fails_closed():
    with pytest.raises(UnsupportedTradingBotProvider, match="trading_bot_provider_not_supported"):
        build_exchange_client_for_user("session", user_id=42, provider="wallex")
