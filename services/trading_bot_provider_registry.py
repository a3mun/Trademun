"""Provider-neutral exchange client registry for the trading bot.

The trading engine depends on this small adapter contract rather than a
specific exchange SDK. Nobitex is the only registered provider today; adding
Bitpin or Wallex later should require an adapter, not changes to the engine.
"""
from __future__ import annotations

from typing import Any, Protocol

from sqlmodel import Session


class UnsupportedTradingBotProvider(ValueError):
    """Raised when a provider has not been implemented or enabled."""


class TradingBotProviderAdapter(Protocol):
    provider_id: str

    def build_client(self, session: Session, *, user_id: int) -> Any:
        """Build a user-scoped client without exposing credential material."""


class NobitexProviderAdapter:
    provider_id = "nobitex"

    def build_client(self, session: Session, *, user_id: int) -> Any:
        # Lazy import avoids coupling the provider registry to credential setup.
        from services.trading_bot_credentials import build_nobitex_client_for_user

        return build_nobitex_client_for_user(session, user_id=user_id)


_PROVIDER_ADAPTERS: dict[str, TradingBotProviderAdapter] = {
    "nobitex": NobitexProviderAdapter(),
}


def register_trading_bot_provider(adapter: TradingBotProviderAdapter) -> None:
    """Register a provider adapter; replacing an existing provider is forbidden."""
    provider_id = str(getattr(adapter, "provider_id", "")).strip().lower()
    if not provider_id or not provider_id.replace("_", "").isalnum():
        raise ValueError("invalid_trading_bot_provider")
    if provider_id in _PROVIDER_ADAPTERS:
        raise ValueError("trading_bot_provider_already_registered")
    if not callable(getattr(adapter, "build_client", None)):
        raise ValueError("invalid_trading_bot_provider_adapter")
    _PROVIDER_ADAPTERS[provider_id] = adapter


def supported_trading_bot_providers() -> tuple[str, ...]:
    """Return stable provider identifiers; no credentials or account data."""
    return tuple(sorted(_PROVIDER_ADAPTERS))


def build_exchange_client_for_user(
    session: Session, *, user_id: int, provider: str = "nobitex"
) -> Any:
    """Resolve a provider adapter and construct its isolated user client."""
    provider_id = str(provider or "").strip().lower()
    adapter = _PROVIDER_ADAPTERS.get(provider_id)
    if adapter is None:
        raise UnsupportedTradingBotProvider("trading_bot_provider_not_supported")
    return adapter.build_client(session, user_id=user_id)
