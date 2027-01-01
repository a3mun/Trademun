import base64
import json
from urllib.parse import urlparse

import pytest
import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from services.nobitex_api_key_client import (
    NobitexApiKeyClient,
    NobitexApiKeyError,
)


class Response:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, response=None, error=None):
        self.responses = response if isinstance(response, list) else None
        self.response = response or Response({"status": "ok"})
        self.error = error
        self.calls = []

    def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.responses:
            item = self.responses.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item
        if self.error:
            raise self.error
        return self.response


@pytest.fixture
def key_material():
    raw = bytes(range(32))
    private = Ed25519PrivateKey.from_private_bytes(raw)
    public = private.public_key()
    public_bytes = public.public_bytes_raw()
    return (
        base64.urlsafe_b64encode(raw).decode().rstrip("="),
        public,
        public_bytes,
    )


def make_client(key_material, session, clock=lambda: 1_800_000_000, permissions=("READ",)):
    private_key, _, _ = key_material
    return NobitexApiKeyClient(
        "public-test-key",
        private_key,
        session=session,
        clock=clock,
        granted_permissions=permissions,
    )


def test_client_rejects_non_production_nobitex_hosts(key_material):
    private_key, _, _ = key_material
    with pytest.raises(NobitexApiKeyError, match="untrusted_nobitex_api_host"):
        NobitexApiKeyClient(
            "public-test-key",
            private_key,
            session=FakeSession(),
            base_url="https://testnetapiv2.nobitex.ir",
        )


def test_read_request_is_signed_over_exact_method_path_and_body(key_material):
    session = FakeSession(Response({"status": "ok", "profile": {"id": 7}}))
    client = make_client(key_material, session)
    result = client.get_wallet_balance("USDT")

    args, kwargs = session.calls[0]
    method, url = args
    path = urlparse(url).path
    raw_body = kwargs["data"]
    timestamp = kwargs["headers"]["Nobitex-Timestamp"]
    signed = f"{timestamp}{method}{path}{raw_body}".encode()
    signature = base64.urlsafe_b64decode(kwargs["headers"]["Nobitex-Signature"])
    key_material[1].verify(signature, signed)

    assert result["status"] == "ok"
    assert json.loads(raw_body) == {"currency": "usdt"}
    assert kwargs["headers"]["Nobitex-Key"] == "public-test-key"


def test_read_client_fetches_personalized_margin_market_metadata_with_key_signature(key_material):
    session = FakeSession(Response({"status": "ok", "markets": {"BTCUSDT": {"buyEnabled": True, "maxLeverage": "10"}}}))
    client = make_client(key_material, session)

    payload = client.get_margin_markets()

    assert payload["markets"]["BTCUSDT"]["buyEnabled"] is True
    assert payload["markets"]["BTCUSDT"]["maxLeverage"] == "10"
    args, kwargs = session.calls[0]
    assert args[0] == "GET"
    assert urlparse(args[1]).path == "/margin/markets/list"
    assert kwargs["headers"]["Nobitex-Key"] == "public-test-key"
    assert kwargs["headers"]["Nobitex-Signature"]
    assert kwargs["headers"]["Nobitex-Timestamp"]


def test_api_key_permission_denied_has_actionable_error_code(key_material):
    session = FakeSession(Response({"detail": "Permission denied."}, status_code=401))
    client = make_client(key_material, session)

    with pytest.raises(NobitexApiKeyError, match="nobitex_api_key_permission_denied"):
        client.get_profile()

def test_read_client_rejects_write_paths_locally(key_material):
    client = make_client(key_material, FakeSession())
    with pytest.raises(NobitexApiKeyError, match="endpoint_not_allowed"):
        client.read("POST", "/margin/orders/add")
    with pytest.raises(NobitexApiKeyError, match="endpoint_not_allowed"):
        client.read("POST", "/users/wallets/withdraw")


def test_list_wallets_uses_official_get_endpoint_and_wallet_type_query(key_material):
    from urllib.parse import parse_qs

    session = FakeSession(Response({
        "status": "ok",
        "wallets": [{
            "currency": "usdt",
            "balance": "25",
            "blockedBalance": "2",
            "activeBalance": "23",
        }],
    }))
    client = make_client(key_material, session)
    result = client.list_wallets("margin")

    args, kwargs = session.calls[0]
    method, url = args
    parsed = urlparse(url)
    assert method == "GET"
    assert parsed.path == "/users/wallets/list"
    assert parse_qs(parsed.query) == {"type": ["margin"]}
    assert result["wallets"][0]["activeBalance"] == "23"
    assert kwargs["allow_redirects"] is False



def test_query_string_is_included_in_ed25519_signature(key_material):
    session = FakeSession(Response({"status": "ok", "wallets": []}))
    client = make_client(key_material, session)
    client.list_wallets("margin")

    args, kwargs = session.calls[0]
    method, url = args
    parsed = urlparse(url)
    full_path = parsed.path + "?" + parsed.query
    timestamp = kwargs["headers"]["Nobitex-Timestamp"]
    signed = f"{timestamp}{method}{full_path}".encode()
    signature = base64.urlsafe_b64decode(kwargs["headers"]["Nobitex-Signature"])
    key_material[1].verify(signature, signed)


def test_wallet_list_falls_back_to_selectable_v2_when_primary_has_no_balances(key_material):
    session = FakeSession([
        Response({"status": "ok", "wallets": [{"currency": "xaut"}]}),
        Response({"status": "ok", "wallets": {
            "XAUT": {"balance": "1.25", "blocked": "0.25"},
            "USDT": {"balance": "0", "blocked": "0"},
        }}),
    ])
    client = make_client(key_material, session)
    result = client.list_wallets("margin")
    assert result["wallet_source"] == "v2_fallback"
    assert result["wallets"][0] == {
        "currency": "xaut", "balance": "1.25", "blockedBalance": "0.25", "activeBalance": "1.00"
    }
    assert len(session.calls) == 2
    assert urlparse(session.calls[1][0][1]).path == "/v2/wallets"


def test_open_order_count_uses_documented_read_only_endpoint(key_material):
    session = FakeSession(Response({"status": "ok", "count": 3}))
    client = make_client(key_material, session)
    assert client.get_open_order_count("margin") == 3
    method, url = session.calls[0][0]
    assert method == "GET"
    assert urlparse(url).path == "/market/orders/open-count"
    assert "tradeType=margin" in url

def test_list_positions_paginates_all_active_positions_with_bounded_page_size(key_material):
    from urllib.parse import parse_qs

    session = FakeSession([
        Response({"status": "ok", "positions": [{"id": 1}], "hasNext": True}),
        Response({"status": "ok", "positions": [{"id": 2}], "hasNext": True}),
        Response({"status": "ok", "positions": [{"id": 3}], "hasNext": False}),
    ])
    client = make_client(key_material, session)

    payload = client.list_positions()

    assert [row["id"] for row in payload["positions"]] == [1, 2, 3]
    assert payload["hasNext"] is False
    assert len(session.calls) == 3
    for page, (args, kwargs) in enumerate(session.calls, start=1):
        assert args[0] == "GET"
        assert urlparse(args[1]).path == "/positions/list"
        assert parse_qs(urlparse(args[1]).query) == {
            "status": ["active"],
            "page": [str(page)],
            "pageSize": ["100"],
        }


def test_list_positions_fails_closed_when_more_than_five_pages_exist(key_material):
    from services.nobitex_api_key_client import NobitexApiKeyError

    session = FakeSession([
        Response({"status": "ok", "positions": [{"id": page}], "hasNext": True})
        for page in range(1, 6)
    ])
    client = make_client(key_material, session)

    with pytest.raises(NobitexApiKeyError, match="incomplete_position_list"):
        client.list_positions()

    assert len(session.calls) == 5


def test_list_positions_rejects_malformed_rows(key_material):
    from services.nobitex_api_key_client import NobitexApiKeyError

    session = FakeSession([
        Response({"status": "ok", "positions": [{"id": 1}, None], "hasNext": False})
    ])
    client = make_client(key_material, session)

    with pytest.raises(NobitexApiKeyError, match="invalid_position_list"):
        client.list_positions()




def test_trade_permission_is_required_before_any_write_request(key_material):
    session = FakeSession()
    client = make_client(key_material, session, permissions=("READ",))
    with pytest.raises(NobitexApiKeyError, match="trade_permission_required"):
        client.add_margin_order(
            src_currency="btc", dst_currency="usdt", side="buy",
            amount="0.01", price="50000", leverage="2",
        )
    assert session.calls == []


def test_margin_order_write_is_blocked_before_network_pending_owner_approval(key_material):
    session = FakeSession(Response({"status": "ok", "order": {"id": 17}}))
    client = make_client(key_material, session, permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.add_margin_order(
            src_currency="BTC", dst_currency="USDT", side="buy",
            amount="0.01000000", price="50000.00", leverage="2.5", execution="market",
        )
    assert session.calls == []

def test_close_position_write_is_blocked_before_network_pending_owner_approval(key_material):
    session = FakeSession(Response({"status": "ok", "orders": [{"id": 21}, {"id": 22}]}))
    client = make_client(key_material, session, permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.close_position(
            123, amount="0.00500000", price="52000.00",
            mode="oco", stop_price="48000.00", stop_limit_price="47950.00",
        )
    assert session.calls == []

def test_trade_allowlist_does_not_allow_withdrawal_or_transfer(key_material):
    session = FakeSession()
    client = make_client(key_material, session, permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="endpoint_not_allowed_for_trade_access"):
        client.trade("POST", "/users/wallets/withdraw", body={"amount": "1"})
    with pytest.raises(NobitexApiKeyError, match="endpoint_not_allowed_for_trade_access"):
        client.trade("POST", "/users/wallets/transfer", body={"amount": "1"})
    assert session.calls == []


def test_oco_requires_both_stop_prices(key_material):
    client = make_client(key_material, FakeSession(), permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="oco_stop_prices_required"):
        client.close_position(123, amount="0.01", price="50000", mode="oco")


def test_position_status_and_order_list_are_read_only(key_material):
    session = FakeSession([
        Response({"status": "ok", "position": {"id": 123}}),
        Response({"status": "ok", "orders": []}),
    ])
    client = make_client(key_material, session, permissions=("READ",))
    assert client.get_position_status(123)["position"]["id"] == 123
    assert client.list_orders(src_currency="btc", dst_currency="usdt")["orders"] == []
    assert urlparse(session.calls[0][0][1]).path == "/positions/123/status"
    assert urlparse(session.calls[1][0][1]).path == "/market/orders/list"
    from urllib.parse import parse_qs
    assert parse_qs(urlparse(session.calls[1][0][1]).query) == {
        "details": ["2"], "status": ["open"], "tradeType": ["margin"],
        "page": ["1"], "pageSize": ["100"], "srcCurrency": ["btc"],
        "dstCurrency": ["usdt"],
    }


def test_trade_writes_never_reach_network_pending_owner_approval(key_material):
    session = FakeSession(Response({"status": "failed", "code": "DuplicateOrder"}, status_code=400))
    client = make_client(key_material, session, permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.add_margin_order(
            src_currency="btc", dst_currency="usdt", side="buy",
            amount="0.01", price="50000", leverage="1",
        )
    assert session.calls == []

def test_order_list_rejects_obsolete_active_status(key_material):
    client = make_client(key_material, FakeSession(), permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="invalid_order_status"):
        client.list_orders(status="active")


def test_trade_client_validates_cancellation_but_never_sends_it(key_material):
    session = FakeSession()
    client = make_client(key_material, session, permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="only_specific_order_cancellation_is_allowed"):
        client.trade("POST", "/market/orders/update-status", body={"order": 12, "status": "active"})
    with pytest.raises(NobitexApiKeyError, match="invalid_margin_order_payload"):
        client.trade("POST", "/margin/orders/add", body={"withdraw": "1"})
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client.cancel_order(12)
    assert session.calls == []



def test_get_order_by_id_uses_signed_read_only_order_list_filter(key_material):
    from urllib.parse import parse_qs

    session = FakeSession(Response({
        "status": "ok",
        "orders": [{
            "id": 73, "tradeType": "Margin", "status": "Done",
            "matchedAmount": "0.01", "type": "buy",
        }],
    }))
    client = make_client(key_material, session)
    payload = client.get_order_by_id(73, src_currency="BTC", dst_currency="USDT")

    args, kwargs = session.calls[0]
    method, url = args
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    full_path = parsed.path + "?" + parsed.query
    timestamp = kwargs["headers"]["Nobitex-Timestamp"]
    signature = base64.urlsafe_b64decode(kwargs["headers"]["Nobitex-Signature"])
    key_material[1].verify(signature, f"{timestamp}{method}{full_path}".encode())
    assert method == "GET"
    assert parsed.path == "/market/orders/list"
    assert query == {
        "details": ["2"], "fromId": ["72"], "order": ["id"],
        "pageSize": ["100"], "srcCurrency": ["btc"],
        "dstCurrency": ["usdt"], "status": ["all"], "tradeType": ["margin"],
    }
    assert payload["id"] == 73


def test_list_orders_rejects_page_and_from_id_together(key_material):
    session = FakeSession()
    client = make_client(key_material, session)
    with pytest.raises(NobitexApiKeyError, match="page_and_from_id_mutually_exclusive"):
        client.list_orders(page=1, from_id=72)
    assert session.calls == []


def test_get_order_by_id_rejects_invalid_ids_without_network_call(key_material):
    session = FakeSession()
    client = make_client(key_material, session)
    with pytest.raises(NobitexApiKeyError, match="invalid_order_id"):
        client.get_order_by_id(True, src_currency="btc", dst_currency="usdt")
    with pytest.raises(NobitexApiKeyError, match="invalid_order_id"):
        client.get_order_by_id(0, src_currency="btc", dst_currency="usdt")
    assert session.calls == []


@pytest.mark.parametrize("malformed_id", [True, 73.5, "073", 0, -73])
def test_get_order_by_id_ignores_noncanonical_exchange_identifiers(key_material, malformed_id):
    session = FakeSession(Response({
        "status": "ok",
        "orders": [{"id": malformed_id, "tradeType": "Margin"}],
    }))
    client = make_client(key_material, session)
    with pytest.raises(NobitexApiKeyError, match="nobitex_order_not_found"):
        client.get_order_by_id(73, src_currency="btc", dst_currency="usdt")
    assert len(session.calls) == 1


def test_get_order_by_id_fails_closed_when_exchange_list_omits_target(key_material):
    session = FakeSession(Response({"status": "ok", "orders": [{"id": 74, "tradeType": "Margin"}]}))
    client = make_client(key_material, session)
    with pytest.raises(NobitexApiKeyError, match="nobitex_order_not_found"):
        client.get_order_by_id(73, src_currency="btc", dst_currency="usdt")


def test_list_past_positions_uses_documented_past_filter_and_currency_scope(key_material):
    from urllib.parse import parse_qs

    session = FakeSession(Response({
        "status": "ok",
        "positions": [{"id": 92, "status": "Closed"}],
        "hasNext": False,
    }))
    client = make_client(key_material, session)
    payload = client.list_positions(status="past", src_currency="BTC", dst_currency="USDT")

    args, _ = session.calls[0]
    assert parse_qs(urlparse(args[1]).query) == {
        "dstCurrency": ["usdt"],
        "page": ["1"],
        "pageSize": ["100"],
        "srcCurrency": ["btc"],
        "status": ["past"],
    }
    assert payload["positions"][0]["status"] == "Closed"


def test_list_positions_rejects_unsupported_status_without_network_call(key_material):
    session = FakeSession()
    client = make_client(key_material, session)
    with pytest.raises(NobitexApiKeyError, match="invalid_position_status"):
        client.list_positions(status="closed")
    assert session.calls == []


def test_internal_send_cannot_bypass_read_allowlist_for_withdraw_or_transfer(key_material):
    session = FakeSession()
    client = make_client(key_material, session, permissions=("READ", "TRADE"))
    for path in ("/users/wallets/withdraw", "/users/wallets/transfer"):
        with pytest.raises(NobitexApiKeyError, match="endpoint_not_allowed_for_read_access"):
            client._send("POST", path, body={"amount": "1"})
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        client._send("POST", "/margin/orders/add", body={"amount": "1"})
    assert session.calls == []


def test_cancel_order_accepts_documented_acknowledgement_and_exact_order_response(key_material):
    client = make_client(key_material, FakeSession(), permissions=("READ", "TRADE"))
    documented_ack = {"status": "ok", "updatedStatus": "Canceled"}
    client.trade = lambda *args, **kwargs: documented_ack
    assert client.cancel_order(12) == documented_ack

    exact_order = {"status": "ok", "order": {"id": 12, "status": "Canceled"}}
    client.trade = lambda *args, **kwargs: exact_order
    assert client.cancel_order(12) == exact_order


@pytest.mark.parametrize("response", [
    {"status": "ok", "updatedStatus": "Active"},
    {"status": "ok", "order": {"id": 13, "status": "Canceled"}},
    {"status": "ok", "order": {"id": 12, "status": "Active"}},
    {"status": "ok", "order": {"id": "012", "status": "Canceled"}},
    {"status": "ok", "order": None},
])
def test_cancel_order_rejects_unverified_exchange_response(key_material, response):
    client = make_client(key_material, FakeSession(), permissions=("READ", "TRADE"))
    client.trade = lambda *args, **kwargs: response

    with pytest.raises(NobitexApiKeyError, match="nobitex_cancel_response_unverified"):
        client.cancel_order(12)
