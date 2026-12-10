"""Authenticated encryption for per-user trading-bot credentials.

The master key is supplied out-of-band through TRADING_BOT_ENCRYPTION_KEY.
Plaintext credentials are never logged or persisted by this module.
"""
from __future__ import annotations

import base64
import binascii
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class CredentialEncryptionError(RuntimeError):
    """Raised when credential encryption cannot be performed safely."""


_ENVELOPE_PREFIX = "v1."
_NONCE_BYTES = 12
_KEY_BYTES = 32


def _decode_master_key(value: str | None) -> bytes:
    if not isinstance(value, str) or not value.strip():
        raise CredentialEncryptionError("trading_bot_encryption_key_not_configured")
    try:
        key = base64.urlsafe_b64decode(value.strip() + "=" * (-len(value.strip()) % 4))
    except (ValueError, binascii.Error) as exc:
        raise CredentialEncryptionError("invalid_trading_bot_encryption_key") from exc
    if len(key) != _KEY_BYTES:
        raise CredentialEncryptionError("trading_bot_encryption_key_must_be_32_bytes")
    return key


def _associated_data(user_id: int, provider: str) -> bytes:
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise CredentialEncryptionError("invalid_credential_owner")
    normalized_provider = str(provider or "").strip().lower()
    if not normalized_provider or len(normalized_provider) > 32:
        raise CredentialEncryptionError("invalid_credential_provider")
    return f"trademun:trading-bot:credential:v1:{user_id}:{normalized_provider}".encode()


def encrypt_private_key(
    private_key: str,
    *,
    user_id: int,
    provider: str = "nobitex",
    master_key: str | None = None,
) -> str:
    """Encrypt a private key and bind its ciphertext to its owner/provider."""
    if not isinstance(private_key, str) or not private_key:
        raise CredentialEncryptionError("private_key_required")
    if master_key is None:
        from api.config import settings
        master_key = settings.TRADING_BOT_ENCRYPTION_KEY
    key = _decode_master_key(master_key)
    nonce = os.urandom(_NONCE_BYTES)
    ciphertext = AESGCM(key).encrypt(
        nonce, private_key.encode("utf-8"), _associated_data(user_id, provider)
    )
    token = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii").rstrip("=")
    return _ENVELOPE_PREFIX + token


def decrypt_private_key(
    encrypted_value: str,
    *,
    user_id: int,
    provider: str = "nobitex",
    master_key: str | None = None,
) -> str:
    """Decrypt only for the exact owner/provider used during encryption."""
    if not isinstance(encrypted_value, str) or not encrypted_value.startswith(_ENVELOPE_PREFIX):
        raise CredentialEncryptionError("unsupported_credential_ciphertext_version")
    if master_key is None:
        from api.config import settings
        master_key = settings.TRADING_BOT_ENCRYPTION_KEY
    key = _decode_master_key(master_key)
    token = encrypted_value[len(_ENVELOPE_PREFIX):]
    try:
        raw = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        if len(raw) <= _NONCE_BYTES:
            raise ValueError("ciphertext_too_short")
        plaintext = AESGCM(key).decrypt(
            raw[:_NONCE_BYTES],
            raw[_NONCE_BYTES:],
            _associated_data(user_id, provider),
        )
        return plaintext.decode("utf-8")
    except Exception as exc:
        # Deliberately avoid including input, key material, or library details.
        raise CredentialEncryptionError("credential_decryption_failed") from exc
