import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from api.models import TradingBotPaperSession, User
from services.trading_bot_paper_daily_risk import (
    PaperDailyRiskError,
    ensure_daily_paper_baseline,
    read_daily_paper_baseline,
)
from services.trading_bot_paper_persistence import create_paper_session


@pytest.fixture
def daily_risk_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=901, phone="09120000901", is_active=True))
        db.add(User(id=902, phone="09120000902", is_active=True))
        db.commit()
        yield db
    engine.dispose()


def test_daily_baseline_is_created_once_per_tehran_day_and_preserves_config(daily_risk_db):
    paper = create_paper_session(
        daily_risk_db, user_id=901, initial_equity="1000",
        config={"mode": "paper", "risk_settings": {"max_leverage": 3}},
    )
    first_time = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)
    first = ensure_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=first_time
    )
    paper.current_equity = "975"
    daily_risk_db.add(paper)
    daily_risk_db.commit()

    second = ensure_daily_paper_baseline(
        daily_risk_db,
        user_id=901,
        session_id=paper.id,
        captured_at=datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc),
    )
    assert first["daily_start_equity_usdt"] == "1000"
    assert second["daily_start_equity_usdt"] == "1000"
    assert second["daily_loss_pct"] == "2.5"

    saved = json.loads(paper.config_json)
    assert saved["risk_settings"]["max_leverage"] == 3
    assert len(saved["daily_equity_baselines"]) == 1


def test_daily_baseline_rolls_over_at_tehran_midnight(daily_risk_db):
    paper = create_paper_session(daily_risk_db, user_id=901, initial_equity="1000")
    ensure_daily_paper_baseline(
        daily_risk_db,
        user_id=901,
        session_id=paper.id,
        captured_at=datetime(2026, 12, 12, 20, 0, tzinfo=timezone.utc),
    )
    paper.current_equity = "950"
    daily_risk_db.add(paper)
    daily_risk_db.commit()

    next_day = ensure_daily_paper_baseline(
        daily_risk_db,
        user_id=901,
        session_id=paper.id,
        captured_at=datetime(2026, 12, 12, 21, 0, tzinfo=timezone.utc),
    )
    assert next_day["daily_start_equity_usdt"] == "950"
    assert next_day["daily_loss_pct"] == "0"


def test_read_daily_baseline_is_read_only_and_tenant_scoped(daily_risk_db):
    paper = create_paper_session(daily_risk_db, user_id=901, initial_equity="500")
    now = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)
    missing = read_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    assert missing["available"] is False
    assert json.loads(paper.config_json).get("daily_equity_baselines") is None

    ensure_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    with pytest.raises(PaperDailyRiskError, match="paper_session_not_found"):
        read_daily_paper_baseline(
            daily_risk_db, user_id=902, session_id=paper.id, captured_at=now
        )


def test_daily_baseline_rejects_naive_clock_and_nonpositive_equity(daily_risk_db):
    paper = create_paper_session(daily_risk_db, user_id=901, initial_equity="100")
    with pytest.raises(PaperDailyRiskError, match="timezone_aware_clock_required"):
        ensure_daily_paper_baseline(
            daily_risk_db,
            user_id=901,
            session_id=paper.id,
            captured_at=datetime(2026, 12, 12, 8, 0),
        )
    paper.current_equity = "0"
    daily_risk_db.add(paper)
    daily_risk_db.commit()
    with pytest.raises(PaperDailyRiskError, match="invalid_current_equity"):
        ensure_daily_paper_baseline(
            daily_risk_db,
            user_id=901,
            session_id=paper.id,
            captured_at=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )


def test_daily_risk_reports_zero_equity_as_full_loss(daily_risk_db):
    paper = create_paper_session(daily_risk_db, user_id=901, initial_equity="1000")
    now = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)
    ensure_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    paper.current_equity = "0"
    daily_risk_db.add(paper)
    daily_risk_db.commit()
    status = read_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    assert status["daily_loss_pct"] == "100"
    assert status["daily_change_usdt"] == "-1000"

def test_daily_baseline_reports_full_loss_when_equity_reaches_zero(daily_risk_db):
    from services.trading_bot_paper_daily_risk import ensure_daily_paper_baseline, read_daily_paper_baseline
    from api.models import TradingBotPaperSession
    from sqlmodel import select

    paper = create_paper_session(
        daily_risk_db, user_id=901, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False},
    )
    now = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    ensure_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    row = daily_risk_db.exec(
        select(TradingBotPaperSession).where(TradingBotPaperSession.id == paper.id)
    ).one()
    row.current_equity = "0"
    daily_risk_db.add(row)
    daily_risk_db.commit()

    ensured = ensure_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    read = read_daily_paper_baseline(
        daily_risk_db, user_id=901, session_id=paper.id, captured_at=now
    )
    assert ensured["daily_loss_pct"] == "100"
    assert read["daily_loss_pct"] == "100"
    assert read["daily_change_pct"] == "-100"
    assert read["current_equity_usdt"] == "0"
