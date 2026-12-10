"""Regression tests for OTP SMS abuse limits (number and source IP)."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api.deps import reset_rate_limits
from api.routers import auth as auth_router
from api.schemas import SendOTPRequest


@pytest.fixture(autouse=True)
def _reset_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture
def no_real_sms(monkeypatch):
    sent = []
    monkeypatch.setattr(auth_router, "generate_otp", lambda: "12345")
    monkeypatch.setattr(auth_router, "save_otp", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        auth_router,
        "send_otp_sms",
        lambda phone, code: sent.append((phone, code)) or True,
    )
    return sent


def _send(phone: str, ip: str):
    request = SimpleNamespace(
        headers={},
        client=SimpleNamespace(host=ip),
    )
    return asyncio.run(
        auth_router.send_otp(
            req=SendOTPRequest(phone=phone),
            request=request,
            session=object(),
        )
    )


def test_otp_allows_at_most_three_sends_per_phone_in_five_minutes(no_real_sms):
    for _ in range(3):
        _send("09120000000", "203.0.113.10")

    with pytest.raises(HTTPException) as exc:
        _send("09120000000", "203.0.113.10")

    assert exc.value.status_code == 429
    assert len(no_real_sms) == 3


def test_otp_blocks_phone_rotation_after_twenty_sends_per_ip(no_real_sms):
    ip = "203.0.113.20"
    for index in range(20):
        phone = f"09{120000000 + index:09d}"
        _send(phone, ip)

    with pytest.raises(HTTPException) as exc:
        _send("09129999999", ip)

    assert exc.value.status_code == 429
    assert len(no_real_sms) == 20
