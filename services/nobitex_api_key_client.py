"""Restricted Nobitex API-key transport for read-only account access and manual wallet moves.

No spot/margin order endpoint is allowlisted. Wallet transfers require an explicit
user confirmation and the dedicated WALLET_TRANSFER permission; they are never retried.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import time
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


NOBITEX_BASE_URL = "https://apiv2.nobitex.ir"
ALLOWED_BASE_URLS = {NOBITEX_BASE_URL, "https://testnetapiv2.nobitex.ir"}
DEFAULT_TIMEOUT_SECONDS = 8

_READ_ALLOWLIST = {
    ("GET", "/users/profile"),
    ("POST", "/users/wallets/list"),
    ("POST", "/users/wallets/balance"),
    ("POST", "/v2/wallets"),
    ("GET", "/margin/v2/delegation-limit"),
    ("GET", "/positions/list"),
}
_WALLET_TRANSFER_ALLOWLIST = {
    ("POST", "/wallets/transfer"),
    ("POST", "/wallets/bulk-transfer"),
}
_CURRENCY_RE = re.compile(r"^[a-z0-9]{2,16}$")


class NobitexApiKeyError(RuntimeError):
    """Safe-to-display error code; never includes credentials or raw response."""


class NobitexTransferOutcomeUnknown(NobitexApiKeyError):
    """Transfer request timed out after dispatch; reconcile before any retry."""


def _decode_private_key(value: str) -> bytes:
    if not isinstance(value, str) or not value:
        raise NobitexApiKeyError("nobitex_private_key_missing")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, binascii.Error) as exc:
        raise NobitexApiKeyError("nobitex_private_key_invalid") from exc
    if len(raw) != 32:
        raise NobitexApiKeyError("nobitex_ed25519_private_key_must_be_32_bytes")
    return raw


def _decimal_amount(value: Any) -> str:
    if isinstance(value, bool):
        raise NobitexApiKeyError("invalid_transfer_amount")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise NobitexApiKeyError("invalid_transfer_amount") from exc
    if not amount.is_finite() or amount <= 0:
        raise NobitexApiKeyError("invalid_transfer_amount")
    return format(amount, "f")


class NobitexApiKeyClient:
    """Per-request Ed25519 signer with an explicit endpoint allowlist."""

    def __init__(
        self,
        public_key: str,
        private_key: str,
        *,
        session: requests.Session | Any | None = None,
        base_url: str = NOBITEX_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        clock=time.time,
        granted_permissions: set[str] | list[str] | tuple[str, ...] = ("READ",),
    ):
        if not isinstance(public_key, str) or not public_key.strip():
            raise NobitexApiKeyError("nobitex_public_key_missing")
        if base_url.rstrip("/") not in ALLOWED_BASE_URLS:
            raise NobitexApiKeyError("untrusted_nobitex_api_host")
        if timeout <= 0:
            raise NobitexApiKeyError("invalid_timeout")
        self.public_key = public_key.strip()
        self._signer = Ed25519PrivateKey.from_private_bytes(_decode_private_key(private_key))
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._clock = clock
        self._granted_permissions = frozenset(str(item).upper() for item in granted_permissions)

    def _headers(self, method: str, full_path: str, raw_body: str) -> dict[str, str]:
        timestamp = str(int(self._clock()))
        message = f"{timestamp}{method.upper()}{full_path}{raw_body}".encode("utf-8")
        signature = base64.urlsafe_b64encode(self._signer.sign(message)).decode("ascii")
        return {
            "Accept": "application/json",
            "Nobitex-Key": self.public_key,
            "Nobitex-Signature": signature,
            "Nobitex-Timestamp": timestamp,
            **({"Content-Type": "application/json"} if raw_body else {}),
        }

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        transfer: bool = False,
    ) -> dict[str, Any]:
        method = method.upper()
        raw_body = json.dumps(body, separators=(",", ":"), ensure_ascii=True) if body is not None else ""
        query = urlencode(sorted((params or {}).items()), doseq=True)
        full_path = path + (f"?{query}" if query else "")
        headers = self._headers(method, full_path, raw_body)
        try:
            response = self._session.request(
                method,
                self._base_url + full_path,
                data=raw_body if raw_body else None,
                headers=headers,
                timeout=self._timeout,
                allow_redirects=False,
            )
        except requests.Timeout as exc:
            if transfer:
                raise NobitexTransferOutcomeUnknown(
                    "transfer_outcome_unknown_reconcile_before_retry"
                ) from exc
            raise NobitexApiKeyError("nobitex_request_timeout") from exc
        except requests.RequestException as exc:
            raise NobitexApiKeyError("nobitex_network_error") from exc

        try:
            payload = response.json()
        except (ValueError, TypeError) as exc:
            raise NobitexApiKeyError("nobitex_invalid_json_response") from exc
        if not isinstance(payload, dict):
            raise NobitexApiKeyError("nobitex_invalid_response_shape")
        if response.status_code >= 400 or payload.get("status") != "ok":
            code = str(payload.get("code") or "nobitex_request_rejected")
            if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", code):
                code = "nobitex_request_rejected"
            raise NobitexApiKeyError(code)
        return payload

    def read(self, method: str, path: str, *, params=None, body=None) -> dict[str, Any]:
        """Call only documented READ endpoints; all other paths fail locally."""
        key = (str(method).upper(), str(path))
        if "READ" not in self._granted_permissions:
            raise NobitexApiKeyError("read_permission_required")
        if key not in _READ_ALLOWLIST:
            raise NobitexApiKeyError("endpoint_not_allowed_for_read_access")
        return self._send(key[0], key[1], params=params, body=body)

    def get_profile(self) -> dict[str, Any]:
        return self.read("GET", "/users/profile")

    def list_wallets(self, wallet_type: str | None = None) -> dict[str, Any]:
        body = {"includeDepositAddresses": False}
        if wallet_type:
            body["type"] = wallet_type
        if wallet_type and wallet_type not in {"spot", "margin"}:
            raise NobitexApiKeyError("invalid_wallet_type")
        return self.read("POST", "/users/wallets/list", body=body)

    def get_wallet_balance(self, currency: str) -> dict[str, Any]:
        normalized = str(currency or "").strip().lower()
        if not _CURRENCY_RE.fullmatch(normalized):
            raise NobitexApiKeyError("invalid_currency")
        return self.read("POST", "/users/wallets/balance", body={"currency": normalized})

    def get_delegation_limit(self, market: str) -> dict[str, Any]:
        normalized = str(market or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{5,24}", normalized):
            raise NobitexApiKeyError("invalid_market")
        return self.read(
            "GET", "/margin/v2/delegation-limit", params={"market": normalized}
        )

    def transfer_between_wallets(
        self,
        *,
        currency: str,
        amount: Any,
        source: str,
        destination: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        """Manually move funds between the same user's spot/margin wallets only."""
        if confirmed is not True:
            raise NobitexApiKeyError("explicit_transfer_confirmation_required")
        if "WALLET_TRANSFER" not in self._granted_permissions:
            raise NobitexApiKeyError("wallet_transfer_permission_required")
        normalized_currency = str(currency or "").strip().lower()
        if normalized_currency not in {"usdt", "rls"}:
            raise NobitexApiKeyError("unsupported_transfer_currency")
        if source not in {"spot", "margin"} or destination not in {"spot", "margin"}:
            raise NobitexApiKeyError("invalid_wallet_type")
        if source == destination:
            raise NobitexApiKeyError("same_wallet_transfer_not_allowed")
        normalized_amount = _decimal_amount(amount)
        requested = Decimal(normalized_amount)
        wallet_payload = self.list_wallets(wallet_type=source)
        wallets = wallet_payload.get("wallets")
        if not isinstance(wallets, list):
            raise NobitexApiKeyError("wallet_balance_unavailable")
        matching = [
            wallet for wallet in wallets
            if isinstance(wallet, dict)
            and str(wallet.get("currency", "")).strip().lower() == normalized_currency
        ]
        if len(matching) != 1:
            raise NobitexApiKeyError("source_wallet_not_found_or_ambiguous")
        active_balance = matching[0].get("activeBalance")
        try:
            available = Decimal(str(active_balance))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise NobitexApiKeyError("source_wallet_active_balance_unavailable") from exc
        if not available.is_finite() or available < 0:
            raise NobitexApiKeyError("source_wallet_active_balance_invalid")
        if requested > available:
            raise NobitexApiKeyError("insufficient_free_wallet_balance")
        if source == "margin":
            positions_payload = self.read(
                "GET", "/positions/list", params={"status": "active"}
            )
            positions = positions_payload.get("positions")
            if not isinstance(positions, list):
                raise NobitexApiKeyError("active_positions_unavailable")
            if positions:
                raise NobitexApiKeyError(
                    "margin_to_spot_transfer_blocked_while_positions_open"
                )
        payload = {
            "currency": normalized_currency,
            "amount": normalized_amount,
            "src": source,
            "dst": destination,
        }
        method, path = ("POST", "/wallets/transfer")
        if (method, path) not in _WALLET_TRANSFER_ALLOWLIST:
            raise NobitexApiKeyError("endpoint_not_allowed")
        # This is a non-idempotent money movement. Never retry automatically.
        return self._send(method, path, body=payload, transfer=True)
