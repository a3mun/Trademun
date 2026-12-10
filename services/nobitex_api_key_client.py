"""Restricted Nobitex Ed25519 API-key transport.

Only documented READ-scoped endpoints are enabled. No order, conversion,
withdrawal, or internal wallet-transfer request is exposed by this client.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import time
from typing import Any
from urllib.parse import urlencode

import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


NOBITEX_BASE_URL = "https://apiv2.nobitex.ir"
ALLOWED_BASE_URLS = {NOBITEX_BASE_URL, "https://testnetapiv2.nobitex.ir"}
DEFAULT_TIMEOUT_SECONDS = 8

_READ_ALLOWLIST = {
    ("GET", "/users/profile"),
    ("GET", "/users/wallets/list"),
    ("GET", "/v2/wallets"),
    ("POST", "/users/wallets/balance"),
    ("GET", "/margin/v2/delegation-limit"),
    ("GET", "/positions/list"),
}
_CURRENCY_RE = re.compile(r"^[a-z0-9]{2,16}$")


class NobitexApiKeyError(RuntimeError):
    """Safe-to-display error code; never includes credentials or raw response."""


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


class NobitexApiKeyClient:
    """Per-request Ed25519 signer restricted to the API Key READ permission."""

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
        permissions = frozenset(str(item).strip().upper() for item in granted_permissions)
        if permissions != {"READ"}:
            raise NobitexApiKeyError("only_read_permission_supported")
        self.public_key = public_key.strip()
        self._signer = Ed25519PrivateKey.from_private_bytes(_decode_private_key(private_key))
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._clock = clock
        self._granted_permissions = permissions

    def _headers(self, method: str, full_path: str, raw_body: str) -> dict[str, str]:
        timestamp = str(int(self._clock()))
        message = f"{timestamp}{method.upper()}{full_path}{raw_body}".encode("utf-8")
        signature = base64.urlsafe_b64encode(self._signer.sign(message)).decode("ascii")
        return {
            "Accept": "application/json",
            "User-Agent": "TraderBot/Trademun",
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
        key = (str(method).upper(), str(path))
        if "READ" not in self._granted_permissions:
            raise NobitexApiKeyError("read_permission_required")
        if key not in _READ_ALLOWLIST:
            raise NobitexApiKeyError("endpoint_not_allowed_for_read_access")
        return self._send(key[0], key[1], params=params, body=body)

    def get_profile(self) -> dict[str, Any]:
        return self.read("GET", "/users/profile")

    def list_wallets(self, wallet_type: str = "spot") -> dict[str, Any]:
        if wallet_type not in {"spot", "margin"}:
            raise NobitexApiKeyError("invalid_wallet_type")
        return self.read("GET", "/v2/wallets", params={"type": wallet_type})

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

    def list_positions(self) -> dict[str, Any]:
        return self.read("GET", "/positions/list", params={"status": "active"})
