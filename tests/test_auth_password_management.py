"""Tests for optional password credential management."""

import secrets

import httpx
import pytest
from sqlmodel import Session

from api.auth import create_access_token, get_password_hash
from api.database import engine
from api.main import app
from api.models import User


@pytest.mark.anyio
async def test_remove_password_requires_authentication():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.delete("/auth/password")
    assert response.status_code == 401


@pytest.mark.anyio
async def test_authenticated_user_can_remove_optional_password():
    phone = f"09{secrets.randbelow(1_000_000_000):09d}"
    user_id = None

    with Session(engine) as session:
        user = User(phone=phone, hashed_password=get_password_hash("old-password-123"))
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id

    token = create_access_token(phone)

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            response = await client.delete(
                "/auth/password",
                headers={"Authorization": f"Bearer {token}"},
            )

        assert response.status_code == 200
        assert response.json()["ok"] is True
        assert response.json()["has_password"] is False

        with Session(engine) as session:
            stored_user = session.get(User, user_id)
            assert stored_user is not None
            assert stored_user.hashed_password is None
    finally:
        with Session(engine) as session:
            stored_user = session.get(User, user_id)
            if stored_user is not None:
                session.delete(stored_user)
                session.commit()
