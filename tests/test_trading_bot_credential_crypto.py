import base64

import pytest

from services.trading_bot_credential_crypto import (
    CredentialEncryptionError,
    decrypt_private_key,
    encrypt_private_key,
)


@pytest.fixture
def master_key():
    return base64.urlsafe_b64encode(b"t" * 32).decode("ascii").rstrip("=")


def test_encrypts_and_decrypts_for_same_owner(master_key):
    secret = "-----BEGIN PRIVATE KEY-----\nprivate-material\n-----END PRIVATE KEY-----"
    encrypted = encrypt_private_key(secret, user_id=42, master_key=master_key)

    assert encrypted.startswith("v1.")
    assert secret not in encrypted
    assert decrypt_private_key(encrypted, user_id=42, master_key=master_key) == secret


def test_ciphertext_is_randomized(master_key):
    first = encrypt_private_key("private", user_id=42, master_key=master_key)
    second = encrypt_private_key("private", user_id=42, master_key=master_key)
    assert first != second


@pytest.mark.parametrize(
    "kwargs",
    [
        {"user_id": 43},
        {"user_id": 42, "provider": "other-exchange"},
    ],
)
def test_ciphertext_cannot_be_moved_between_tenants_or_providers(master_key, kwargs):
    encrypted = encrypt_private_key("private", user_id=42, master_key=master_key)
    with pytest.raises(CredentialEncryptionError):
        decrypt_private_key(encrypted, master_key=master_key, **kwargs)


def test_wrong_master_key_and_tampering_fail_closed(master_key):
    encrypted = encrypt_private_key("private", user_id=42, master_key=master_key)
    wrong_key = base64.urlsafe_b64encode(b"x" * 32).decode("ascii").rstrip("=")

    with pytest.raises(CredentialEncryptionError):
        decrypt_private_key(encrypted, user_id=42, master_key=wrong_key)

    token = encrypted[3:]
    raw = bytearray(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    raw[-1] ^= 0x01  # Flip an authenticated ciphertext/tag bit, not unused Base64 padding bits.
    replacement = "v1." + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    with pytest.raises(CredentialEncryptionError):
        decrypt_private_key(replacement, user_id=42, master_key=master_key)


def test_missing_or_invalid_master_key_fails_closed():
    with pytest.raises(CredentialEncryptionError):
        encrypt_private_key("private", user_id=42, master_key="")
    with pytest.raises(CredentialEncryptionError):
        encrypt_private_key("private", user_id=42, master_key="not-a-valid-32-byte-key")


def test_empty_secret_and_invalid_owner_are_rejected(master_key):
    with pytest.raises(CredentialEncryptionError):
        encrypt_private_key("", user_id=42, master_key=master_key)
    with pytest.raises(CredentialEncryptionError):
        encrypt_private_key("private", user_id=0, master_key=master_key)
