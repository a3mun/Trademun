from datetime import datetime, timedelta, timezone

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select
from sqlalchemy.pool import StaticPool

from api.auth import get_current_user
from api.database import get_session
from api.models import PaymentRequest, PricingSettings, SiteSetting, Subscription, User
from api.routers import subscription
from api.routers.subscription import _ensure_bot_sales_enabled, _ensure_public_purchase_allowed, _get_server_price


def build_subscription_client(monkeypatch, *, base_active=True, bot_active=False, price=0):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    db = Session(engine)
    user = User(id=771, phone="09120000771", is_active=True, is_admin=False)
    db.add(user)
    now = datetime.now(timezone.utc)
    if base_active:
        db.add(Subscription(
            user_id=user.id,
            plan="1_month",
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=29),
            status="active",
        ))
    if bot_active:
        db.add(Subscription(
            user_id=user.id,
            plan="trading_bot_1_month",
            start_date=now - timedelta(days=1),
            end_date=now + timedelta(days=29),
            status="active",
        ))
    db.add(PricingSettings(
        plan_id="trading_bot_1_month",
        price=price,
        old_price=550000,
        discount=100 if price == 0 else 0,
    ))
    db.commit()

    def override_session():
        yield db

    app = FastAPI()
    app.include_router(subscription.router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_session] = override_session
    return TestClient(app), db, engine, user


def test_server_price_preserves_zero_for_bot_addon(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, price=0)
    assert _get_server_price(db, "trading_bot_1_month") == 0
    db.close()
    engine.dispose()


def test_zero_price_bot_addon_activates_without_payment_gateway(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=True, price=0)

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "trading_bot_1_month"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["free"] is True
    assert response.json()["plan"] == "trading_bot_1_month"
    bot = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).one()
    assert bot.status == "active"
    assert response.json()["bot_subscription_end"]
    payment = db.exec(
        select(PaymentRequest).where(
            PaymentRequest.user_id == user.id,
            PaymentRequest.plan == "trading_bot_1_month",
        )
    ).one()
    assert payment.amount == 0
    assert payment.payment_method == "free"
    assert payment.status == "approved"

    duplicate = client.post(
        "/subscription/activate-free",
        json={"plan": "trading_bot_1_month"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "bot_subscription_already_active"
    db.close()
    engine.dispose()


def test_temporary_bot_sales_pause_blocks_new_customers_but_allows_existing_bot_renewals(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=True, bot_active=False, price=0)
    db.add(SiteSetting(key="trading_bot_sales_enabled", value="false"))
    db.commit()
    with pytest.raises(HTTPException) as addon_error:
        _ensure_bot_sales_enabled(db, "trading_bot_1_month", user.id)
    assert addon_error.value.status_code == 403
    with pytest.raises(HTTPException):
        _ensure_bot_sales_enabled(db, "bundle_3_months_bot", user.id)
    _ensure_bot_sales_enabled(db, "3_months", user.id)
    now = datetime.now(timezone.utc)
    db.add(Subscription(user_id=user.id, plan="trading_bot_1_month", start_date=now - timedelta(days=40), end_date=now - timedelta(days=10), status="expired"))
    db.commit()
    _ensure_bot_sales_enabled(db, "trading_bot_1_month", user.id)
    db.close()
    engine.dispose()

def test_bundle_price_uses_current_server_prices(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=False, price=0)
    db.add(PricingSettings(plan_id="1_month", price=125000, old_price=590000, discount=79))
    db.commit()

    assert _get_server_price(db, "bundle_1_month_bot") == 125000
    db.close()
    engine.dispose()


def test_zero_price_bundle_activates_base_and_bot_together(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=False, price=0)
    db.add(PricingSettings(plan_id="1_month", price=0, old_price=590000, discount=100))
    db.commit()

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "bundle_1_month_bot"},
    )

    assert response.status_code == 200, response.text
    base = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "1_month",
        )
    ).one()
    bot = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).one()
    assert base.status == "active"
    assert bot.status == "active"
    payment = db.exec(
        select(PaymentRequest).where(
            PaymentRequest.user_id == user.id,
            PaymentRequest.plan == "bundle_1_month_bot",
        )
    ).one()
    assert payment.amount == 0
    assert payment.status == "approved"
    db.close()
    engine.dispose()


def test_queued_bot_renewal_activates_at_its_start_date(monkeypatch):
    from services.subscription_service import sync_subscription_status

    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=True, bot_active=True, price=0
    )
    now = datetime.now(timezone.utc)
    current_bot = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).one()
    current_bot.end_date = now - timedelta(minutes=2)
    queued_bot = Subscription(
        user_id=user.id,
        plan="trading_bot_1_month",
        start_date=now - timedelta(minutes=1),
        end_date=now + timedelta(days=29),
        status="reserved",
    )
    db.add(queued_bot)
    db.commit()

    assert sync_subscription_status(db, user.id, now=now) is True
    db.commit()
    db.refresh(current_bot)
    db.refresh(queued_bot)
    assert current_bot.status == "expired"
    assert queued_bot.status == "active"
    db.close()
    engine.dispose()


def test_bot_addon_cannot_be_activated_without_active_base_subscription(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=False, price=0)

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "trading_bot_1_month"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "base_subscription_required"
    assert db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).first() is None
    db.close()
    engine.dispose()


def test_zero_price_plan_never_redirects_to_zibal(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=True, price=0)

    def unexpected_gateway_call(*args, **kwargs):
        raise AssertionError("zero-price plans must not call the payment gateway")

    monkeypatch.setattr(subscription, "zibal_create_request", unexpected_gateway_call)
    response = client.post(
        "/subscription/pay/zibal",
        json={"plan": "trading_bot_1_month"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "free_plan_use_activation_endpoint"
    db.close()
    engine.dispose()


def test_bot_addon_price_above_zero_requires_payment(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, base_active=True, price=550000)

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "trading_bot_1_month"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "plan_requires_payment"
    db.close()
    engine.dispose()

def test_my_subscription_exposes_a_future_reserved_bot_renewal(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=True, bot_active=False, price=0
    )
    now = datetime.now(timezone.utc)
    reserved = Subscription(
        user_id=user.id,
        plan="trading_bot_1_month",
        start_date=now + timedelta(days=2),
        end_date=now + timedelta(days=32),
        status="reserved",
    )
    db.add(reserved)
    db.commit()

    response = client.get("/subscription/my")

    assert response.status_code == 200, response.text
    bot = response.json()["trading_bot_subscription"]
    assert bot["status"] == "reserved"
    assert bot["active"] is False
    assert bot["start_date"] is not None
    assert bot["end_date"] is not None
    db.close()
    engine.dispose()

def test_admin_base_subscription_summary_ignores_bot_addon_rows():
    from api.routers.admin import _representative_subscription_from_rows

    now = datetime.now(timezone.utc)
    bot = Subscription(
        user_id=771,
        plan="trading_bot_1_month",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=29),
        status="active",
    )
    base = Subscription(
        user_id=771,
        plan="1_month",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=29),
        status="active",
    )

    assert _representative_subscription_from_rows([bot], now=now) is None
    assert _representative_subscription_from_rows([bot, base], now=now).plan == "1_month"

def test_admin_receives_unlimited_bot_entitlement_in_subscription_payload(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=False, bot_active=False, price=0
    )
    user.is_admin = True
    db.add(user)
    db.commit()

    response = client.get("/subscription/my")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["is_admin"] is True
    assert payload["trading_bot_subscription"]["active"] is True
    assert payload["trading_bot_subscription"]["unlimited"] is True
    assert payload["trading_bot_subscription"]["status"] == "admin"
    db.close()
    engine.dispose()


def test_bundle_bot_entitlement_is_always_30_days(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=False, price=0
    )
    db.add(PricingSettings(
        plan_id="3_months",
        price=0,
        old_price=1770000,
        discount=100,
    ))
    db.commit()

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "bundle_3_months_bot"},
    )

    assert response.status_code == 200, response.text
    base = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "3_months",
        )
    ).one()
    bot = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).one()
    assert (base.end_date - base.start_date).days >= 89
    assert 29 <= (bot.end_date - bot.start_date).days <= 30
    assert bot.end_date < base.end_date
    db.close()
    engine.dispose()


def test_bundle_price_adds_only_one_month_of_bot_access(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=False, price=100000
    )
    db.add(PricingSettings(
        plan_id="3_months",
        price=500000,
        old_price=1770000,
        discount=72,
    ))
    db.commit()

    assert _get_server_price(db, "bundle_3_months_bot") == 600000
    db.close()
    engine.dispose()


def test_bundle_checkout_is_rejected_when_base_subscription_is_already_active(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=True, bot_active=False, price=0
    )

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "bundle_3_months_bot"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "bundle_requires_new_base_subscription"
    assert db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).first() is None
    db.close()
    engine.dispose()

def test_zero_price_checkout_returns_localized_365_day_limit(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=True, price=0
    )
    current = db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "1_month",
            Subscription.status == "active",
        )
    ).one()
    now = datetime.now(timezone.utc)
    current.end_date = now + timedelta(days=340)
    db.add(current)
    db.add(PricingSettings(
        plan_id="1_month",
        price=0,
        old_price=390000,
        discount=100,
    ))
    db.commit()

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "1_month"},
    )

    assert response.status_code == 409
    assert "۳۶۵ روز" in response.json()["detail"]
    assert response.json()["detail"] != "365_limit"
    db.close()
    engine.dispose()


def test_free_plan_second_purchase_reports_existing_reserved_subscription(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=False, price=0
    )
    db.add(PricingSettings(
        plan_id="1_month",
        price=0,
        old_price=390000,
        discount=100,
    ))
    now = datetime.now(timezone.utc)
    db.add(Subscription(
        user_id=user.id,
        plan="1_month",
        start_date=now + timedelta(days=10),
        end_date=now + timedelta(days=40),
        status="reserved",
    ))
    db.commit()

    response = client.post(
        "/subscription/activate-free",
        json={"plan": "1_month"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "شما یک اشتراک رزرو دارید. ابتدا آن را مصرف کنید یا با پشتیبانی تماس بگیرید."
    db.close()
    engine.dispose()


def test_public_sales_status_defaults_to_enabled(monkeypatch):
    client, db, engine, user = build_subscription_client(monkeypatch, price=0)
    response = client.get("/subscription/sales-status")
    assert response.status_code == 200
    assert response.json()["new_customer_purchases_enabled"] is True
    assert response.json()["bot_addon_sales_enabled"] is True
    db.close()
    engine.dispose()


def test_pausing_new_customers_blocks_first_purchase_but_allows_paid_customer_renewal(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=False, price=1000
    )
    db.add(SiteSetting(key="new_customer_purchases_enabled", value="false"))
    db.commit()
    with pytest.raises(HTTPException) as paused:
        _ensure_public_purchase_allowed(db, user, "1_month")
    assert paused.value.status_code == 403
    assert paused.value.detail == "new_customer_purchases_paused"

    db.add(Subscription(
        user_id=user.id,
        plan="1_month",
        start_date=datetime.now(timezone.utc) - timedelta(days=40),
        end_date=datetime.now(timezone.utc) - timedelta(days=10),
        status="expired",
    ))
    db.commit()
    _ensure_public_purchase_allowed(db, user, "1_month")
    db.close()
    engine.dispose()


def test_pausing_bot_addon_sales_blocks_zero_price_activation(monkeypatch):
    client, db, engine, user = build_subscription_client(
        monkeypatch, base_active=True, price=0
    )
    db.add(SiteSetting(key="bot_addon_sales_enabled", value="false"))
    db.commit()
    response = client.post(
        "/subscription/activate-free",
        json={"plan": "trading_bot_1_month"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "bot_addon_sales_paused"
    assert db.exec(
        select(Subscription).where(
            Subscription.user_id == user.id,
            Subscription.plan == "trading_bot_1_month",
        )
    ).first() is None
    db.close()
    engine.dispose()
