from types import SimpleNamespace

from api.deps import _client_ip


def _request(headers=None, peer="127.0.0.1"):
    client = SimpleNamespace(host=peer) if peer is not None else None
    return SimpleNamespace(headers=headers or {}, client=client)


def test_client_ip_prefers_caddy_normalized_real_ip():
    request = _request(
        {
            "x-real-ip": "203.0.113.8",
            "x-forwarded-for": "198.51.100.99, 203.0.113.8",
        }
    )

    assert _client_ip(request) == "203.0.113.8"


def test_client_ip_ignores_raw_forwarded_for_without_real_ip():
    request = _request(
        {"x-forwarded-for": "198.51.100.99, 203.0.113.8"},
        peer="127.0.0.1",
    )

    assert _client_ip(request) == "127.0.0.1"


def test_client_ip_ignores_invalid_real_ip_and_uses_socket_peer():
    request = _request(
        {"x-real-ip": "not-an-ip", "x-forwarded-for": "198.51.100.99"},
        peer="172.18.0.4",
    )

    assert _client_ip(request) == "172.18.0.4"


def test_client_ip_supports_ipv6_from_trusted_proxy():
    request = _request({"x-real-ip": "2001:db8::25"}, peer="127.0.0.1")

    assert _client_ip(request) == "2001:db8::25"


def test_client_ip_returns_unknown_without_real_ip_or_socket_peer():
    request = _request({"x-forwarded-for": "198.51.100.99"}, peer=None)

    assert _client_ip(request) == "unknown"
