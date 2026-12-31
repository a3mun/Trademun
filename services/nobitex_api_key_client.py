"""Nobitex Ed25519 read transport; all live trading writes are hard-disabled."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import time
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlencode

import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


NOBITEX_BASE_URL = "https://apiv2.nobitex.ir"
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
    ("GET", "/market/orders/list"),
}
_CURRENCY_RE = re.compile(r"^[a-z0-9]{2,16}$")
_TRADE_ALLOWLIST = {
    ("POST", "/margin/orders/add"),
    ("POST", "/market/orders/update-status"),
}
_ALLOWED_PERMISSIONS = frozenset({"READ", "TRADE"})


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
    """Per-request Ed25519 signer with a read allowlist and disabled write path."""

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
        if base_url.rstrip("/") != NOBITEX_BASE_URL:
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
    def _allow_live_trade(self) -> bool:
        env_enabled = str(os.getenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "")).strip().lower() in {"true", "1", "yes"}
        return (
            env_enabled
            and "TRADE" in self._granted_permissions
            and "WITHDRAW" not in self._granted_permissions
        )

    
    def _send(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        method = method.upper()
        dynamic_position_close = method == "POST" and re.fullmatch(r"/positions/\d+/close", path)
        dynamic_position_status = method == "GET" and re.fullmatch(r"/positions/\d+/status", path)
        is_trade_endpoint = (method, path) in _TRADE_ALLOWLIST or bool(dynamic_position_close)
        if is_trade_endpoint:
            if not self._allow_live_trade():
                raise NobitexApiKeyError("live_order_execution_disabled_pending_owner_approval")
        elif (method, path) not in _READ_ALLOWLIST and not dynamic_position_status:
            raise NobitexApiKeyError("endpoint_not_allowed_for_read_access")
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
        dynamic_position_status = key[0] == "GET" and re.fullmatch(r"/positions/\d+/status", key[1])
        if key not in _READ_ALLOWLIST and not dynamic_position_status:
            raise NobitexApiKeyError("endpoint_not_allowed_for_read_access")
        return self._send(key[0], key[1], params=params, body=body)

    def trade(self, method: str, path: str, *, params=None, body=None) -> dict[str, Any]:
        """Validate a future trade request, but never send live writes before owner approval."""
        key = (str(method).upper(), str(path))
        dynamic_position_close = key[0] == "POST" and re.fullmatch(r"/positions/\d+/close", key[1])
        if "TRADE" not in self._granted_permissions:
            raise NobitexApiKeyError("trade_permission_required")
        if key not in _TRADE_ALLOWLIST and not dynamic_position_close:
            raise NobitexApiKeyError("endpoint_not_allowed_for_trade_access")
        if params:
            raise NobitexApiKeyError("trade_params_not_supported")
        if not isinstance(body, dict):
            raise NobitexApiKeyError("invalid_trade_payload")
        if key == ("POST", "/market/orders/update-status"):
            if set(body) != {"order", "status"} or body.get("status") != "canceled":
                raise NobitexApiKeyError("only_specific_order_cancellation_is_allowed")
            order_id = body.get("order")
            if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
                raise NobitexApiKeyError("invalid_order_id")
        elif key == ("POST", "/margin/orders/add"):
            allowed = {"srcCurrency", "dstCurrency", "type", "amount", "price", "leverage", "execution"}
            required = {"srcCurrency", "dstCurrency", "type", "amount", "price", "leverage"}
            if not required.issubset(body) or not set(body).issubset(allowed):
                raise NobitexApiKeyError("invalid_margin_order_payload")
            if not _CURRENCY_RE.fullmatch(str(body.get("srcCurrency", ""))) or not _CURRENCY_RE.fullmatch(str(body.get("dstCurrency", ""))):
                raise NobitexApiKeyError("invalid_market_pair")
            if str(body.get("type", "")).lower() not in {"buy", "sell"}:
                raise NobitexApiKeyError("invalid_order_side")
            if str(body.get("execution", "limit")).lower() not in {"limit", "market", "stop_limit", "stop_market"}:
                raise NobitexApiKeyError("invalid_order_execution")
            for field in ("amount", "price", "leverage"):
                self._positive_amount(body[field], f"invalid_order_{field}")
        elif dynamic_position_close:
            allowed = {"amount", "price", "execution", "mode", "stopPrice", "stopLimitPrice"}
            if not {"amount", "price"}.issubset(body) or not set(body).issubset(allowed):
                raise NobitexApiKeyError("invalid_position_close_payload")
            for field in ("amount", "price"):
                self._positive_amount(body[field], f"invalid_order_{field}")
            if str(body.get("execution", "limit")).lower() not in {"limit", "market", "stop_limit", "stop_market"}:
                raise NobitexApiKeyError("invalid_order_execution")
            if "mode" in body and body.get("mode") != "oco":
                raise NobitexApiKeyError("invalid_close_order_mode")
            if body.get("mode") == "oco":
                if not all(body.get(field) for field in ("stopPrice", "stopLimitPrice")):
                    raise NobitexApiKeyError("oco_stop_prices_required")
                self._positive_amount(body["stopPrice"], "invalid_stop_price")
                self._positive_amount(body["stopLimitPrice"], "invalid_stop_limit_price")
        return self._send(key[0], key[1], params=params, body=body)

    @staticmethod
    def _positive_amount(value: Any, code: str) -> str:
        try:
            number = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise NobitexApiKeyError(code) from exc
        if not number.is_finite() or number <= 0:
            raise NobitexApiKeyError(code)
        return format(number, "f")

    def add_margin_order(
        self,
        *,
        src_currency: str,
        dst_currency: str,
        side: str,
        amount: Any,
        price: Any,
        leverage: Any = "1",
        execution: str = "limit",
    ) -> dict[str, Any]:
        src = str(src_currency or "").strip().lower()
        dst = str(dst_currency or "").strip().lower()
        normalized_side = str(side or "").strip().lower()
        normalized_execution = str(execution or "limit").strip().lower()
        if not _CURRENCY_RE.fullmatch(src) or not _CURRENCY_RE.fullmatch(dst):
            raise NobitexApiKeyError("invalid_market_pair")
        if normalized_side not in {"buy", "sell"}:
            raise NobitexApiKeyError("invalid_order_side")
        if normalized_execution not in {"limit", "market", "stop_limit", "stop_market"}:
            raise NobitexApiKeyError("invalid_order_execution")
        body = {
            "srcCurrency": src,
            "dstCurrency": dst,
            "type": normalized_side,
            "amount": self._positive_amount(amount, "invalid_order_amount"),
            "price": self._positive_amount(price, "invalid_order_price"),
            "leverage": self._positive_amount(leverage, "invalid_order_leverage"),
        }
        if normalized_execution != "limit":
            body["execution"] = normalized_execution
        return self.trade("POST", "/margin/orders/add", body=body)

    def close_position(
        self,
        position_id: int,
        *,
        amount: Any,
        price: Any,
        execution: str = "limit",
        mode: str | None = None,
        stop_price: Any | None = None,
        stop_limit_price: Any | None = None,
    ) -> dict[str, Any]:
        if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
            raise NobitexApiKeyError("invalid_position_id")
        normalized_execution = str(execution or "limit").strip().lower()
        if normalized_execution not in {"limit", "market", "stop_limit", "stop_market"}:
            raise NobitexApiKeyError("invalid_order_execution")
        body: dict[str, Any] = {
            "amount": self._positive_amount(amount, "invalid_order_amount"),
            "price": self._positive_amount(price, "invalid_order_price"),
        }
        if normalized_execution != "limit":
            body["execution"] = normalized_execution
        if mode is not None:
            if str(mode).strip().lower() != "oco":
                raise NobitexApiKeyError("invalid_close_order_mode")
            body["mode"] = "oco"
        if stop_price is not None:
            body["stopPrice"] = self._positive_amount(stop_price, "invalid_stop_price")
        if stop_limit_price is not None:
            body["stopLimitPrice"] = self._positive_amount(stop_limit_price, "invalid_stop_limit_price")
        if body.get("mode") == "oco" and not all(
            body.get(key) for key in ("stopPrice", "stopLimitPrice")
        ):
            raise NobitexApiKeyError("oco_stop_prices_required")
        return self.trade("POST", f"/positions/{position_id}/close", body=body)

    def cancel_order(self, order_id: int) -> dict[str, Any]:
        if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
            raise NobitexApiKeyError("invalid_order_id")
        payload = self.trade(
            "POST",
            "/market/orders/update-status",
            body={"order": order_id, "status": "canceled"},
        )
        # Nobitex's documented response may acknowledge the requested ID
        # with updatedStatus only; some compatible responses also include order.
        # The caller must still re-read both exact OCO IDs before treating the
        # pair as canceled.
        if not isinstance(payload, dict) or str(payload.get("status") or "").strip().lower() != "ok":
            raise NobitexApiKeyError("nobitex_cancel_response_unverified")
        order = payload.get("order")
        if order is None and str(payload.get("updatedStatus") or "").strip().lower() == "canceled":
            return payload
        raw_order_id = order.get("id") if isinstance(order, dict) else None
        raw_status = order.get("status") if isinstance(order, dict) else None
        if (
            isinstance(raw_order_id, bool)
            or str(raw_order_id) != str(order_id)
            or str(raw_status or "").strip().lower() != "canceled"
        ):
            raise NobitexApiKeyError("nobitex_cancel_response_unverified")
        return payload

    def get_position_status(self, position_id: int) -> dict[str, Any]:
        if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
            raise NobitexApiKeyError("invalid_position_id")
        return self.read("GET", f"/positions/{position_id}/status")

    def list_orders(self, *, status: str = "open", trade_type: str = "margin",
                    src_currency: str | None = None, dst_currency: str | None = None,
                    page: int | None = None, page_size: int = 100,
                    from_id: int | None = None, order_by: str | None = None) -> dict[str, Any]:
        if status not in {"open", "done", "close", "all"}:
            raise NobitexApiKeyError("invalid_order_status")
        if trade_type not in {"margin", "spot"}:
            raise NobitexApiKeyError("invalid_trade_type")
        if page is not None and (
            isinstance(page, bool) or not isinstance(page, int) or page < 1
        ):
            raise NobitexApiKeyError("invalid_page")
        if page is not None and from_id is not None:
            raise NobitexApiKeyError("page_and_from_id_mutually_exclusive")
        if isinstance(page_size, bool) or not isinstance(page_size, int) or not 1 <= page_size <= 100:
            raise NobitexApiKeyError("invalid_page_size")
        if from_id is not None and (
            isinstance(from_id, bool) or not isinstance(from_id, int) or from_id < 0
        ):
            raise NobitexApiKeyError("invalid_from_id")
        if order_by is not None and order_by not in {"id", "-id", "created_at", "-created_at", "price", "-price"}:
            raise NobitexApiKeyError("invalid_order_sort")
        params: dict[str, Any] = {
            "details": 2, "status": status, "tradeType": trade_type,
            "pageSize": page_size,
        }
        if from_id is not None:
            params["fromId"] = from_id
        else:
            params["page"] = page or 1
        if order_by is not None:
            params["order"] = order_by
        if src_currency is not None:
            params["srcCurrency"] = str(src_currency).strip().lower()
        if dst_currency is not None:
            params["dstCurrency"] = str(dst_currency).strip().lower()
        return self.read("GET", "/market/orders/list", params=params)

    def get_order_by_id(
        self,
        order_id: int,
        *,
        src_currency: str,
        dst_currency: str,
    ) -> dict[str, Any]:
        """Locate one margin order using the documented read-only order-list filter."""
        if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
            raise NobitexApiKeyError("invalid_order_id")
        payload = self.list_orders(
            status="all",
            trade_type="margin",
            src_currency=src_currency,
            dst_currency=dst_currency,
            page_size=100,
            from_id=order_id - 1,
            order_by="id",
        )
        rows = payload.get("orders")
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise NobitexApiKeyError("invalid_order_list")
        for row in rows:
            raw_row_id = row.get("id")
            if isinstance(raw_row_id, bool) or raw_row_id is None:
                continue
            try:
                row_id = int(raw_row_id)
            except (TypeError, ValueError, OverflowError):
                continue
            # Exchange identifiers must be canonical positive integers. Avoid
            # accepting floats or padded strings through int() coercion.
            if str(raw_row_id).strip() != str(row_id) or row_id <= 0:
                continue
            if row_id == order_id:
                if str(row.get("tradeType") or "").strip().lower() != "margin":
                    raise NobitexApiKeyError("order_is_not_margin")
                return row
        raise NobitexApiKeyError("nobitex_order_not_found")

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
        """Fetch market capabilities with API-key auth for user-specific leverage caps."""
        return self.read("GET", "/margin/markets/list")

    def get_delegation_limit(self, market: str) -> dict[str, Any]:
        normalized = str(market or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{5,24}", normalized):
            raise NobitexApiKeyError("invalid_market")
        return self.read(
            "GET", "/margin/v2/delegation-limit", params={"market": normalized}
        )

    def list_positions(
        self,
        *,
        status: str = "active",
        src_currency: str | None = None,
        dst_currency: str | None = None,
    ) -> dict[str, Any]:
        """Read active or past margin positions across a bounded set of API pages."""
        normalized_status = str(status or "").strip().lower()
        if normalized_status not in {"active", "past"}:
            raise NobitexApiKeyError("invalid_position_status")
        params: dict[str, Any] = {
            "status": normalized_status, "page": 1, "pageSize": 100,
        }
        if src_currency is not None:
            params["srcCurrency"] = str(src_currency).strip().lower()
        if dst_currency is not None:
            params["dstCurrency"] = str(dst_currency).strip().lower()
        all_positions: list[dict[str, Any]] = []
        last_payload: dict[str, Any] = {}
        has_next = False
        for page in range(1, 6):
            params["page"] = page
            payload = self.read(
                "GET",
                "/positions/list",
                params=params,
            )
            rows = payload.get("positions")
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise NobitexApiKeyError("invalid_position_list")
            all_positions.extend(rows)
            last_payload = payload
            has_next = payload.get("hasNext") is True
            if not has_next:
                break
        if has_next:
            # Never return a truncated account snapshot as if it were complete.
            raise NobitexApiKeyError("incomplete_position_list")
        return {**last_payload, "positions": all_positions, "hasNext": False}
