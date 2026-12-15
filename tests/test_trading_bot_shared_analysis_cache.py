from datetime import datetime, timedelta, timezone

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from api.models import TradingBotPaperEvent, TradingBotPaperSession, User
from services.trading_bot_shared_analysis_cache import (
    get_or_compute_shared_analysis,
    shared_analysis_cache_key,
)


def make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_shared_analysis_cache_is_reused_across_users_and_sessions():
    engine = make_db()
    with Session(engine) as db:
        first_user = User(phone="09120000001")
        second_user = User(phone="09120000002")
        db.add_all([first_user, second_user])
        db.commit()
        first_session = TradingBotPaperSession(
            user_id=first_user.id, initial_equity="100", current_equity="100"
        )
        second_session = TradingBotPaperSession(
            user_id=second_user.id, initial_equity="100", current_equity="100"
        )
        db.add_all([first_session, second_session])
        db.commit()

        key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=["BTCUSDT", "ETHUSDT"],
            timeframes=["۳۰ دقیقه", "۱ ساعت"],
            risk_profile="conservative",
            strategy="swing",
        )
        payload, cached = get_or_compute_shared_analysis(
            db,
            user_id=first_user.id,
            session_id=first_session.id,
            cache_key=key,
            compute=lambda: {"candidates": [{"market_symbol": "BTCUSDT"}]},
        )
        assert cached is False
        assert payload["candidates"][0]["market_symbol"] == "BTCUSDT"

        second_payload, second_cached = get_or_compute_shared_analysis(
            db,
            user_id=second_user.id,
            session_id=second_session.id,
            cache_key=key,
            compute=lambda: (_ for _ in ()).throw(AssertionError("cache should be shared")),
        )
        assert second_cached is True
        assert second_payload == payload

        # The shared cache record is a public market-analysis artifact, not a
        # user event or a user-specific position/permission record.
        cache_rows = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.event_type == "opportunity_shared_cache"
            )
        ).all()
        assert len(cache_rows) == 1


def test_shared_analysis_cache_key_is_order_independent_but_profile_scoped():
    base = {
        "provider": "nobitex",
        "market_type": "futures",
        "timeframes": ["۳۰ دقیقه", "۱ ساعت"],
        "risk_profile": "conservative",
        "strategy": "swing",
    }
    first = shared_analysis_cache_key(symbols=["BTCUSDT", "ETHUSDT"], **base)
    reordered = shared_analysis_cache_key(symbols=["ETHUSDT", "BTCUSDT"], **base)
    aggressive = shared_analysis_cache_key(
        symbols=["BTCUSDT", "ETHUSDT"],
        **{**base, "risk_profile": "aggressive"},
    )
    assert first == reordered
    assert first != aggressive


def test_shared_analysis_cache_recomputes_after_ttl_expiry():
    engine = make_db()
    with Session(engine) as db:
        user = User(phone="09120000003")
        db.add(user)
        db.commit()
        paper = TradingBotPaperSession(
            user_id=user.id, initial_equity="100", current_equity="100"
        )
        db.add(paper)
        db.commit()
        key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=["BTCUSDT"],
            timeframes=["۱ ساعت"],
            risk_profile="aggressive",
            strategy="swing",
        )
        get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: {"revision": 1},
            ttl_seconds=60,
        )
        row = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.event_type == "opportunity_shared_cache"
            )
        ).one()
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=61)
        db.add(row)
        db.commit()

        payload, cached = get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: {"revision": 2},
            ttl_seconds=60,
        )
        assert cached is False
        assert payload == {"revision": 2}
