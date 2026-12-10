from __future__ import annotations

import asyncio
from types import SimpleNamespace

from api.routers import analytics


def test_page_view_is_recorded_as_daily_aggregate(monkeypatch):
    captured = {}

    class FakeSession:
        def execute(self, statement, params):
            captured["sql"] = str(statement)
            captured["params"] = params

        def commit(self):
            captured["committed"] = True

    monkeypatch.setattr(analytics, "rate_limit_for", lambda *args, **kwargs: None)

    result = asyncio.run(
        analytics.track_page_view(
            request=SimpleNamespace(),
            session=FakeSession(),
        )
    )

    assert result == {"ok": True}
    assert "ON CONFLICT (visit_date)" in captured["sql"]
    assert "page_views = site_traffic_daily.page_views + 1" in captured["sql"]
    assert captured["params"]["visit_date"].isoformat()
    assert captured["committed"] is True


def test_page_view_endpoint_has_no_personal_identifier_fields():
    from api.models import SiteTrafficDaily

    assert SiteTrafficDaily.__tablename__ == "site_traffic_daily"
    assert set(SiteTrafficDaily.__table__.columns.keys()) == {"visit_date", "page_views"}
