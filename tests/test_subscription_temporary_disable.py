"""Tests for temporary plan and payment method disable controls."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from api.auth import get_current_user, require_admin
from api.database import get_session
from api.models import PricingSettings, SiteSetting, Subscription, SubscriptionLog, PaymentRequest, User
from api.plans import BOT_ADDON_PLAN_ID, BOT_BUNDLE_PLAN_MAP, PLANS
from api.routers import admin as admin_router
from api.routers import subscription as subscription_router
from api.routers.subscription import _ensure_public_purchase_allowed


def _make_app_and_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(
        engine,
        tables=[
            User.__table__,
            Subscription.__table__,
            PaymentRequest.__table__,
            SubscriptionLog.__table__,
            PricingSettings.__table__,
            SiteSetting.__table__,
        ],
    )
    session = Session(engine)

    user = User(phone="09120000001", is_admin=False)
    admin_user = User(phone="09120000002", is_admin=True)
    session.add(user)
    session.add(admin_user)
    session.commit()
    session.refresh(user)
    session.refresh(admin_user)

    app = FastAPI()
    app.include_router(admin_router.router)
    app.include_router(subscription_router.router)

    def override_get_session():
        yield session

    def override_get_current_user():
        return user

    def override_require_admin():
        return admin_user

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_current_user] = override_get_current_user
    app.dependency_overrides[require_admin] = override_require_admin

    return app, session, user, admin_user


def _plan_payload(plan_id: str) -> dict:
    return {
        "plan": plan_id,
        "amount": 0,
        "receipt_note": "test receipt",
        "payment_time": "12:00",
        "full_name": "Test User",
    }


def _set_plan_disabled(client: TestClient, plan_id: str, disabled: bool = True) -> None:
    plan_meta = PLANS[plan_id]
    resp = client.post(
        "/admin/pricing/update",
        json=[
            {
                "plan_id": plan_id,
                "price": int(plan_meta.get("price", 0)),
                "old_price": int(plan_meta.get("old_price", 0)),
                "discount": int(plan_meta.get("discount", 0)),
                "popular": False,
                "temporarily_disabled": disabled,
            }
        ],
    )
    assert resp.status_code == 200, resp.text


@pytest.fixture()
def env():
    app, session, user, admin_user = _make_app_and_session()
    client = TestClient(app)
    try:
        yield client, session, user, admin_user
    finally:
        client.close()
        session.close()


def test_default_temporary_disable_flags_are_false(env):
    client, _session, _user, _admin = env

    admin_sales = client.get("/admin/subscription-sales")
    assert admin_sales.status_code == 200
    admin_sales_data = admin_sales.json()
    assert admin_sales_data["gateway_temporarily_disabled"] is False
    assert admin_sales_data["card_to_card_temporarily_disabled"] is False
    assert admin_sales_data["disabled_plan_ids"] == []

    public_sales = client.get("/subscription/sales-status")
    assert public_sales.status_code == 200
    public_sales_data = public_sales.json()
    assert public_sales_data["gateway_temporarily_disabled"] is False
    assert public_sales_data["card_to_card_temporarily_disabled"] is False
    assert public_sales_data["disabled_plan_ids"] == []

    pricing = client.get("/admin/pricing")
    assert pricing.status_code == 200
    pricing_data = pricing.json()
    assert pricing_data
    for plan_data in pricing_data.values():
        assert plan_data["temporarily_disabled"] is False


def test_admin_persists_payment_method_and_plan_disable_toggles(env):
    client, _session, _user, _admin = env

    r1 = client.post(
        "/admin/subscription-sales",
        json={"gateway_temporarily_disabled": True},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["gateway_temporarily_disabled"] is True
    assert d1["card_to_card_temporarily_disabled"] is False
    assert d1["new_customer_purchases_enabled"] is True
    assert d1["bot_addon_sales_enabled"] is True

    r2 = client.post(
        "/admin/subscription-sales",
        json={"card_to_card_temporarily_disabled": True},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["gateway_temporarily_disabled"] is True
    assert d2["card_to_card_temporarily_disabled"] is True
    assert d2["new_customer_purchases_enabled"] is True
    assert d2["bot_addon_sales_enabled"] is True

    target_plan = "1_month"
    _set_plan_disabled(client, target_plan, disabled=True)

    pricing_data = client.get("/admin/pricing").json()
    assert pricing_data[target_plan]["temporarily_disabled"] is True

    sales_data = client.get("/subscription/sales-status").json()
    assert target_plan in sales_data["disabled_plan_ids"]


def test_disabled_plan_blocked_on_checkout_endpoints(env):
    client, _session, _user, _admin = env
    target_plan = "1_month"
    _set_plan_disabled(client, target_plan, disabled=True)

    payload = _plan_payload(target_plan)
    for endpoint in (
        "/subscription/activate-free",
        "/subscription/pay/zibal",
        "/subscription/request",
    ):
        resp = client.post(endpoint, json=payload)
        assert resp.status_code == 403, f"{endpoint} returned {resp.status_code}: {resp.text}"
        assert "موقتاً غیرفعال" in resp.json()["detail"]


def test_disabled_bot_addon_blocks_bot_bundle(env):
    client, _session, _user, _admin = env
    _set_plan_disabled(client, BOT_ADDON_PLAN_ID, disabled=True)

    bundle_plan = next(iter(BOT_BUNDLE_PLAN_MAP))
    resp = client.post("/subscription/request", json=_plan_payload(bundle_plan))
    assert resp.status_code == 403, resp.text
    assert "موقتاً غیرفعال" in resp.json()["detail"]


def test_disabled_gateway_blocks_zibal_only(env):
    client, _session, _user, _admin = env
    update = client.post(
        "/admin/subscription-sales",
        json={
            "gateway_temporarily_disabled": True,
            "card_to_card_temporarily_disabled": False,
        },
    )
    assert update.status_code == 200

    payload = _plan_payload("1_month")
    zibal_resp = client.post("/subscription/pay/zibal", json=payload)
    assert zibal_resp.status_code == 403, zibal_resp.text
    assert "درگاه بانکی" in zibal_resp.json()["detail"]

    card_resp = client.post("/subscription/request", json=payload)
    assert card_resp.status_code != 403, card_resp.text


def test_disabled_card_to_card_blocks_request_only(env):
    client, session, user, _admin = env
    update = client.post(
        "/admin/subscription-sales",
        json={
            "gateway_temporarily_disabled": False,
            "card_to_card_temporarily_disabled": True,
        },
    )
    assert update.status_code == 200

    card_resp = client.post("/subscription/request", json=_plan_payload("1_month"))
    assert card_resp.status_code == 403, card_resp.text
    assert "کارت به کارت" in card_resp.json()["detail"]

    _ensure_public_purchase_allowed(session, user, "1_month", payment_method="zibal")


def test_admin_cannot_bypass_temporary_disable(env):
    client, session, _user, admin_user = env
    _set_plan_disabled(client, "1_month", disabled=True)

    with pytest.raises(HTTPException) as plan_exc:
        _ensure_public_purchase_allowed(session, admin_user, "1_month")
    assert plan_exc.value.status_code == 403
    assert "موقتاً غیرفعال" in str(plan_exc.value.detail)

    update = client.post(
        "/admin/subscription-sales",
        json={"gateway_temporarily_disabled": True},
    )
    assert update.status_code == 200

    with pytest.raises(HTTPException) as gw_exc:
        _ensure_public_purchase_allowed(
            session,
            admin_user,
            "3_month",
            payment_method="zibal",
        )
    assert gw_exc.value.status_code == 403
    assert "درگاه بانکی" in str(gw_exc.value.detail)
