import api.deps as deps


class _Request:
    headers = {}

    class client:
        host = "203.0.113.25"


def test_verified_admin_skips_feature_rate_limit(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: True)

    def unexpected_rate_limit(*args, **kwargs):
        raise AssertionError("verified admin should not consume tool rate-limit bucket")

    monkeypatch.setattr(deps, "rate_limit", unexpected_rate_limit)
    deps.rate_limit_for(_Request(), "analyze", limit=1, window_sec=60)


def test_verified_admin_still_has_otp_and_login_ip_limits(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: True)
    calls = []
    monkeypatch.setattr(deps, "rate_limit", lambda *args: calls.append(args))

    deps.rate_limit_for(_Request(), "otp_send_ip", limit=20, window_sec=600)
    deps.rate_limit_for(_Request(), "login_ip", limit=30, window_sec=300)

    assert len(calls) == 2
    assert calls[0][0] == "otp_send_ip:203.0.113.25"
    assert calls[1][0] == "login_ip:203.0.113.25"


def test_regular_user_keeps_feature_rate_limit(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: False)
    calls = []
    monkeypatch.setattr(deps, "rate_limit", lambda *args: calls.append(args))

    deps.rate_limit_for(_Request(), "analyze", limit=60, window_sec=60)

    assert calls == [("analyze:203.0.113.25", 60, 60)]

def test_verified_admin_skips_per_user_feature_limit(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: True)

    def unexpected_rate_limit(*args, **kwargs):
        raise AssertionError("verified admin must bypass per-user feature limits")

    monkeypatch.setattr(deps, "rate_limit", unexpected_rate_limit)
    deps.rate_limit_user(_Request(), "trading_bot_wallets_user", 123, limit=1, window_sec=60)


def test_regular_user_keeps_per_user_feature_limit(monkeypatch):
    monkeypatch.setattr(deps, "_is_verified_admin_request", lambda request: False)
    calls = []
    monkeypatch.setattr(deps, "rate_limit", lambda *args: calls.append(args))

    deps.rate_limit_user(_Request(), "trading_bot_wallets_user", 123, limit=4, window_sec=120)

    assert calls == [("trading_bot_wallets_user:123", 4, 120)]
