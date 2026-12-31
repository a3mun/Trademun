from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from api.database import get_session
from api.deps import require_admin
from api.models import (
    SiteTrafficDaily,
    SiteTrafficSourceDaily,
    SiteTrafficVisitorDaily,
    User,
)
from api.routers import admin as admin_router
from api.routers.analytics import build_daily_visitor_hash, classify_traffic_source


REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "referrer,expected",
    [
        (None, ("direct", "direct")),
        ("", ("direct", "direct")),
        ("www." + "google." + "com", ("google", "google." + "com")),
        ("google." + "ir", ("google", "google." + "ir")),
        ("www." + "bing." + "com", ("search", "bing." + "com")),
        ("t" + ".me", ("social", "t" + ".me")),
        ("www." + "instagram." + "com", ("social", "instagram." + "com")),
        ("example." + "org", ("referral", "example." + "org")),
    ],
)
def test_classify_traffic_source(referrer, expected):
    assert classify_traffic_source(referrer) == expected


def test_build_daily_visitor_hash_is_salted_and_hides_raw_values():
    h1 = build_daily_visitor_hash(
        visit_date_iso="2026-12-31",
        client_ip="203.0.113.10",
        user_agent="TestAgent",
        user_id=None,
    )
    h2 = build_daily_visitor_hash(
        visit_date_iso="2027-01-01",
        client_ip="203.0.113.10",
        user_agent="TestAgent",
        user_id=None,
    )
    assert len(h1) == 64
    assert h1 != h2
    assert "203.0.113.10" not in h1


def test_pct_delta_math_and_zero_baseline():
    assert admin_router._pct_delta(150, 100) == 50.0
    assert admin_router._pct_delta(75, 100) == -25.0
    assert admin_router._pct_delta(10, 0) is None


def test_admin_analytics_endpoint_aggregates_real_rows():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    tehran_today = datetime.now(ZoneInfo("Asia/Tehran")).date()
    tehran_prev = tehran_today - timedelta(days=8)

    with Session(engine) as session:
        admin_user = User(
            username="admin_test",
            phone="09120000001",
            email="admin@example.com",
            hashed_password="x",
            is_admin=True,
        )
        regular_user = User(
            username="member_test",
            phone="09120000002",
            email="member@example.com",
            hashed_password="x",
            is_admin=False,
        )
        session.add(admin_user)
        session.add(regular_user)
        session.add(SiteTrafficDaily(visit_date=tehran_today, page_views=20))
        session.add(SiteTrafficDaily(visit_date=tehran_prev, page_views=10))
        session.add(
            SiteTrafficVisitorDaily(
                visit_date=tehran_today, visitor_hash="a" * 64, is_member=True
            )
        )
        session.add(
            SiteTrafficVisitorDaily(
                visit_date=tehran_today, visitor_hash="b" * 64, is_member=False
            )
        )
        session.add(
            SiteTrafficSourceDaily(
                visit_date=tehran_today,
                source_category="google",
                source_host="google." + "com",
                visits=7,
            )
        )
        session.add(
            SiteTrafficSourceDaily(
                visit_date=tehran_today,
                source_category="direct",
                source_host="direct",
                visits=13,
            )
        )
        session.commit()

        app = FastAPI()
        app.include_router(admin_router.router)
        app.dependency_overrides[get_session] = lambda: session
        app.dependency_overrides[require_admin] = lambda: admin_user

        client = TestClient(app)
        resp = client.get("/admin/analytics?days=7")
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["has_visitor_tracking_data"] is True
        assert body["has_source_tracking_data"] is True
        assert body["summary"]["page_views_today"] == 20
        assert body["summary"]["unique_visitors_today"] == 2
        assert body["summary"]["member_visitors_today"] == 1
        assert body["summary"]["guest_visitors_today"] == 1
        assert body["summary"]["total_registered_users"] == 2
        assert body["current_period"]["page_views"] == 20
        assert body["previous_period"]["page_views"] == 10
        assert body["deltas"]["page_views_pct"] == 100.0
        assert body["source_totals"]["google"] == 7
        assert body["source_totals"]["direct"] == 13


def test_admin_analytics_frontend_tab_wiring():
    admin_page = (REPO_ROOT / "frontend" / "src" / "app" / "admin" / "page.tsx").read_text(
        encoding="utf-8"
    )
    panel = (
        REPO_ROOT / "frontend" / "src" / "components" / "admin" / "AdminAnalyticsPanel.tsx"
    ).read_text(encoding="utf-8")

    assert '"analytics"' in admin_page
    assert "AdminAnalyticsPanel" in admin_page
    assert "بازدید و وضعیت کاربران" not in admin_page
    assert "کاربران بازدیدکننده امروز" in panel
    assert "کاربران عضو بازدیدکننده" in panel
    assert "ورودی از لینک، سایت‌ها و گوگل" in panel
    assert "مقایسه کاربران ثبت‌نام‌کرده و غیرعضو" in panel
    assert "نمودار مقایسه دوره‌ای بازدید" in panel
