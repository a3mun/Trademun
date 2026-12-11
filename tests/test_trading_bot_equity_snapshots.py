from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.models import User, TradingBotEquitySnapshot
from services.trading_bot_equity_snapshots import record_wallet_equity_snapshot


def _session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    session.add(User(id=901, phone="09120000901", is_active=True))
    session.add(User(id=902, phone="09120000902", is_active=True))
    session.commit()
    return engine, session


def _totals(total: str):
    return {
        "spot": total,
        "margin": "0",
        "total": total,
        "valuation_complete": "true",
    }


def test_daily_account_value_change_uses_persistent_user_scoped_snapshots():
    engine, session = _session()
    try:
        first_at = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
        first = record_wallet_equity_snapshot(
            session, user_id=901, totals=_totals("1000000"), captured_at=first_at
        )
        assert first["available"] is False
        assert first["reason"] == "daily_baseline_pending"

        # A second read inside the five-minute interval is intentionally coalesced.
        coalesced = record_wallet_equity_snapshot(
            session,
            user_id=901,
            totals=_totals("1100000"),
            captured_at=first_at + timedelta(minutes=2),
        )
        assert coalesced["available"] is False
        assert len(session.exec(select(TradingBotEquitySnapshot).where(TradingBotEquitySnapshot.user_id == 901)).all()) == 1

        second = record_wallet_equity_snapshot(
            session,
            user_id=901,
            totals=_totals("1125000"),
            captured_at=first_at + timedelta(minutes=6),
        )
        assert second["available"] is True
        assert second["daily_change_toman"] == "125000"
        assert second["daily_change_percent"] == "12.5"
        assert second["is_profit"] is False

        other_user = record_wallet_equity_snapshot(
            session,
            user_id=902,
            totals=_totals("500000"),
            captured_at=first_at + timedelta(minutes=7),
        )
        assert other_user["available"] is False
        assert len(session.exec(select(TradingBotEquitySnapshot).where(TradingBotEquitySnapshot.user_id == 902)).all()) == 1
    finally:
        session.close()
        engine.dispose()


def test_incomplete_valuation_never_creates_a_snapshot_or_daily_change():
    engine, session = _session()
    try:
        result = record_wallet_equity_snapshot(
            session,
            user_id=901,
            totals={
                "spot": "100",
                "margin": "0",
                "total": "100",
                "valuation_complete": "false",
            },
            captured_at=datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc),
        )
        assert result["available"] is False
        assert result["reason"] == "valuation_incomplete"
        assert len(session.exec(select(TradingBotEquitySnapshot)).all()) == 0
    finally:
        session.close()
        engine.dispose()
