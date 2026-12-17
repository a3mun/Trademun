"""Restricted Nobitex Ed25519 API-key transport.

READ endpoints are allowlisted. The only write operation implemented here is a transfer between the same
user's spot and margin wallets; no order, conversion, withdrawal, or external
transfer is exposed.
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
    ("GET", "/users/wallets/list"),
    ("GET", "/v2/wallets"),
    ("POST", "/users/wallets/balance"),
    ("GET", "/margin/markets/list"),
    ("GET", "/margin/v2/delegation-limit"),
    ("GET", "/positions/list"),
    ("GET", "/market/orders/open-count"),
}
_TRANSFER_PATH = "/wallets/transfer"
_CURRENCY_RE = re.compile(r"^[a-z0-9]{2,16}$")
_ALLOWED_PERMISSIONS = frozenset({"READ", "TRADE", "WITHDRAW", "DEPOSIT", "ADDRESS_BOOK", "OTP", "VIP_CREDIT", "WALLET_TRANSFER"})


class NobitexApiKeyError(RuntimeError):
    """Safe-to-display error code; never includes credentials or raw response."""


class NobitexTransferOutcomeUnknown(NobitexApiKeyError):
    """Transfer dispatch response is ambiguous; reconcile before any retry."""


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
    """Per-request Ed25519 signer with narrow, server-side permission gates."""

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
        if "READ" not in permissions:
            raise NobitexApiKeyError("read_permission_required")
        if not permissions.issubset(_ALLOWED_PERMISSIONS):
            raise NobitexApiKeyError("unsupported_api_key_permission")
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

        if response.status_code >= 500:
            raise NobitexApiKeyError("nobitex_server_error")
        if response.status_code in {408, 429} or 300 <= response.status_code < 400:
            raise NobitexApiKeyError("nobitex_ambiguous_http_response")
        try:
            payload = response.json()
        except (ValueError, TypeError) as exc:
            raise NobitexApiKeyError("nobitex_invalid_json_response") from exc
        if not isinstance(payload, dict):
            raise NobitexApiKeyError("nobitex_invalid_response_shape")
        if response.status_code >= 400 or payload.get("status") != "ok":
            detail = str(payload.get("detail") or "").strip().lower()
            if response.status_code == 401 and detail == "permission denied.":
                code = "nobitex_api_key_permission_denied"
            elif response.status_code == 401 and detail == "user inactive or deleted.":
                code = "nobitex_user_inactive"
            elif response.status_code == 401:
                code = "nobitex_authentication_failed"
            else:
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
        # Prefer the documented full wallet list. Nobitex documents that this
        # endpoint can occasionally return an incomplete response under load;
        # use the selectable /v2/wallets endpoint as a read-only fallback.
        primary = self.read(
            "GET", "/users/wallets/list",
            params={"type": wallet_type},
        )
        rows = primary.get("wallets")
        has_numeric_balances = isinstance(rows, list) and any(
            isinstance(row, dict)
            and any(row.get(field) is not None for field in ("balance", "activeBalance", "blockedBalance"))
            for row in rows
        )
        if has_numeric_balances:
            return primary

        fallback = self.read(
            "GET", "/v2/wallets",
            params={"type": wallet_type},
        )
        mapped = fallback.get("wallets")
        if isinstance(mapped, dict) and mapped:
            normalized = []
            for currency, item in mapped.items():
                if not isinstance(item, dict):
                    continue
                balance = item.get("balance")
                blocked = item.get("blockedBalance", item.get("blocked"))
                active = item.get("activeBalance")
                if active is None and balance is not None and blocked is not None:
                    try:
                        active = str(Decimal(str(balance)) - Decimal(str(blocked)))
                    except (InvalidOperation, TypeError, ValueError):
                        active = None
                normalized.append({
                    "currency": str(currency).lower(),
                    "balance": balance,
                    "blockedBalance": blocked,
                    "activeBalance": active,
                })
            if normalized:
                return {"status": "ok", "wallets": normalized, "wallet_source": "v2_fallback"}
        return primary

    def get_wallet_balance(self, currency: str) -> dict[str, Any]:
        normalized = str(currency or "").strip().lower()
        if not _CURRENCY_RE.fullmatch(normalized):
            raise NobitexApiKeyError("invalid_currency")
        return self.read("POST", "/users/wallets/balance", body={"currency": normalized})

    def get_open_order_count(self, trade_type: str = "spot") -> int:
        """Return open order count for the selected own wallet."""
        normalized = str(trade_type or "").strip().lower()
        if normalized not in {"spot", "margin"}:
            raise NobitexApiKeyError("invalid_wallet_type")
        payload = self.read(
            "GET",
            "/market/orders/open-count",
            params={"tradeType": normalized},
        )
        count = payload.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise NobitexApiKeyError("invalid_open_order_count")
        return count

    def get_margin_markets(self) -> dict[str, Any]:
        """Fetch public margin-market capabilities without user-token auth."""
        try:
            response = self._session.request(
                "GET",
                self._base_url + "/margin/markets/list",
                headers={
                    "Accept": "application/json",
                    "User-Agent": "TraderBot/Trademun",
                },
                timeout=self._timeout,
                allow_redirects=False,
            )
        except requests.Timeout as exc:
            raise NobitexApiKeyError("nobitex_request_timeout") from exc
        except requests.RequestException as exc:
            raise NobitexApiKeyError("nobitex_network_error") from exc
        if response.status_code >= 500:
            raise NobitexApiKeyError("nobitex_server_error")
        if response.status_code in {408, 429} or 300 <= response.status_code < 400:
            raise NobitexApiKeyError("nobitex_ambiguous_http_response")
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

    def get_delegation_limit(self, market: str) -> dict[str, Any]:
        normalized = str(market or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{5,24}", normalized):
            raise NobitexApiKeyError("invalid_market")
        return self.read(
            "GET", "/margin/v2/delegation-limit", params={"market": normalized}
        )

    def list_positions(self) -> dict[str, Any]:
        """Read all active margin positions across a bounded set of API pages."""
        all_positions: list[dict[str, Any]] = []
        last_payload: dict[str, Any] = {}
        has_next = False
        for page in range(1, 6):
            payload = self.read(
                "GET",
                "/positions/list",
                params={"status": "active", "page": page, "pageSize": 100},
            )
            rows = payload.get("positions")
            if not isinstance(rows, list):
                raise NobitexApiKeyError("invalid_position_list")
            all_positions.extend(row for row in rows if isinstance(row, dict))
            last_payload = payload
            has_next = payload.get("hasNext") is True
            if not has_next:
                break
        return {**last_payload, "positions": all_positions, "hasNext": has_next}

    def transfer_between_wallets(
        self,
        *,
        currency: str,
        amount: str | Decimal,
        source: str,
        destination: str,
    ) -> dict[str, Any]:
        """Move funds between own spot/margin wallets after a fresh free-balance check."""
        # Nobitex is authoritative for endpoint-level permission checks.
        normalized_currency = str(currency or "").strip().lower()
        if not _CURRENCY_RE.fullmatch(normalized_currency):
            raise NobitexApiKeyError("invalid_currency")
        if normalized_currency not in {"usdt", "rls"}:
            raise NobitexApiKeyError("unsupported_internal_transfer_currency")
        if source not in {"spot", "margin"} or destination not in {"spot", "margin"}:
            raise NobitexApiKeyError("invalid_wallet_type")
        if source == destination:
            raise NobitexApiKeyError("same_wallet_transfer_not_allowed")
        try:
            normalized_amount = Decimal(str(amount))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise NobitexApiKeyError("invalid_transfer_amount") from exc
        if not normalized_amount.is_finite() or normalized_amount <= 0:
            raise NobitexApiKeyError("invalid_transfer_amount")
        if normalized_currency == "rls" and normalized_amount != normalized_amount.to_integral_value():
            raise NobitexApiKeyError("rial_transfer_amount_must_be_integer")

        # Fresh free-balance preflight; never trust a browser-provided balance.
        wallet_payload = self.list_wallets(source)
        wallets = wallet_payload.get("wallets")
        if not isinstance(wallets, list):
            raise NobitexApiKeyError("wallet_balance_unavailable")
        matching = [
            item for item in wallets
            if isinstance(item, dict)
            and str(item.get("currency") or "").strip().lower() == normalized_currency
        ]
        if len(matching) != 1:
            raise NobitexApiKeyError("source_wallet_unavailable")
        try:
            active_balance = Decimal(str(matching[0].get("activeBalance")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise NobitexApiKeyError("wallet_balance_unavailable") from exc
        if not active_balance.is_finite() or normalized_amount > active_balance:
            raise NobitexApiKeyError("insufficient_free_wallet_balance")

        try:
            return self._send(
                "POST",
                _TRANSFER_PATH,
                body={
                    "currency": normalized_currency,
                    "amount": str(normalized_amount),
                    "src": source,
                    "dst": destination,
                },
            )
        except NobitexApiKeyError as exc:
            if str(exc) in {
                "nobitex_request_timeout",
                "nobitex_network_error",
                "nobitex_invalid_json_response",
                "nobitex_invalid_response_shape",
                "nobitex_server_error",
                "nobitex_ambiguous_http_response",
            }:
                raise NobitexTransferOutcomeUnknown(
                    "transfer_outcome_unknown_reconcile_before_retry"
                ) from None
            raise
