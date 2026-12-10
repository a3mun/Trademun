from types import SimpleNamespace

from api import deps


def test_verified_admin_bypasses_regular_tool_rate_limits(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: True)

    def unexpected_rate_limit(*args, **kwargs):
        raise AssertionError("verified admin must bypass ordinary tool limits")

    monkeypatch.setattr(deps, "rate_limit", unexpected_rate_limit)
    deps.rate_limit_for(SimpleNamespace(headers={}, client=None), "scan_daily", limit=1, window_sec=86400)


def test_admin_bypass_does_not_disable_otp_or_login_protections(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: True)
    calls = []
    monkeypatch.setattr(
        deps,
        "rate_limit",
        lambda key, limit, window_sec: calls.append((key, limit, window_sec)),
    )

    deps.rate_limit_for(SimpleNamespace(headers={}, client=None), "otp_send_ip", limit=20, window_sec=600)
    deps.rate_limit_for(SimpleNamespace(headers={}, client=None), "login_ip", limit=30, window_sec=300)

    assert [call[1:] for call in calls] == [(20, 600), (30, 300)]
