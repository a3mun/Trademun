import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from api.models import (
    User,
    TradingBotPaperSession,
    TradingBotPaperPosition,
    TradingBotPaperEvent,
    TradingBotPaperFill,
)
import api.routers.admin as admin_router
from api.routers.admin import get_trading_bot_diagnostics


def test_admin_diagnostics_are_aggregated_bounded_and_secret_redacted(monkeypatch, tmp_path):
    monkeypatch.setattr(admin_router, "BASE_DIR", tmp_path)
    status_dir = tmp_path / "data"
    status_dir.mkdir()
    status_now = datetime.now(timezone.utc)
    (status_dir / "scheduler_status.json").write_text(json.dumps({"heartbeat_at": status_now.isoformat(), "jobs": [{"id": "trading_bot_paper_position_manager", "next_run_time": None}, {"id": "trading_bot_paper_quote_exit_manager", "next_run_time": None}], "worker_jobs": {"trading_bot_paper_position_manager": {"enabled": True, "interval_seconds": 60, "last_completed_at": status_now.isoformat(), "last_status": "success"}, "trading_bot_paper_quote_exit_manager": {"enabled": True, "interval_seconds": 2, "last_completed_at": (status_now - timedelta(seconds=60)).isoformat(), "last_status": "success"}}}), encoding="utf-8")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    db = Session(engine)
    now = datetime.now(timezone.utc)
    admin = User(id=991, phone="09120000991", is_admin=True)
    db.add(admin)
    db.commit()

    paper = TradingBotPaperSession(
        user_id=admin.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="995",
        realized_pnl="-2",
        unrealized_pnl="-3",
        config_json=json.dumps({
            "risk_settings": {"max_concurrent_positions": 5, "max_daily_trades": 10},
            "api_key": "must-not-appear",
            "private_key": "must-not-appear",
        }),
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)
    position = TradingBotPaperPosition(
        user_id=admin.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="open",
        state_json=json.dumps({
            "entry_price": "50000",
            "stop_loss": "49000",
            "take_profits": [["52000", "1"]],
            "leverage": "3",
            "cost_profile_snapshot": {"fee_rate": "0.0013", "exit_slippage_rate": "0.0005"},
            "realized_gross_pnl": "0",
            "private_key": "must-not-appear",
        }),
        realized_pnl="0",
        unrealized_pnl="-3",
        net_equity_pnl="-3",
    )
    db.add(position)
    db.commit()
    db.refresh(position)
    closed = TradingBotPaperPosition(
        user_id=admin.id,
        session_id=paper.id,
        symbol="ETHUSDT",
        timeframe="1h",
        side="short",
        status="closed",
        state_json=json.dumps({"realized_gross_pnl": "4.2"}),
        realized_pnl="4",
        unrealized_pnl="0",
        net_equity_pnl="4",
        opened_at=now,
        closed_at=now,
    )
    db.add(closed)
    db.commit()
    db.refresh(closed)
    db.add(TradingBotPaperFill(
        user_id=admin.id,
        session_id=paper.id,
        position_id=closed.id,
        event_key="closed-fill-1",
        reason="tp1",
        price="2000",
        quantity="0.1",
        fee="0.2",
        slippage="0.1",
        created_at=now,
    ))
    db.add(TradingBotPaperEvent(
        user_id=admin.id,
        session_id=paper.id,
        position_id=None,
        event_key="test-opportunity-scan",
        event_type="opportunity_scan",
        payload_json=json.dumps({
            "candidate_count": 2,
            "screenable_count": 1,
            "blocked_count": 1,
            "analysis_error_count": 0,
            "analysis_configuration": {"symbols": ["BTCUSDT"], "analyzer_timeframes": ["15m", "1h"]},
        }),
        created_at=now - timedelta(minutes=1),
    ))
    db.add(TradingBotPaperEvent(
        user_id=admin.id,
        session_id=paper.id,
        position_id=position.id,
        event_key="test-worker-error",
        event_type="worker_error",
        payload_json=json.dumps({
            "stage": "position_update",
            "error_code": "market_candle_unavailable",
            "api_key": "must-not-appear",
            "symbol": "BTCUSDT",
            "timeframe": "15m",
        }),
        created_at=now,
    ))
    db.commit()

    report = get_trading_bot_diagnostics(
        hours=24,
        limit=200,
        _admin=admin,
        session=db,
    )

    assert report["ok"] is True
    assert report["diagnostic_schema_version"] == 1
    assert report["worker_status"]["scheduler"]["status"] == "healthy"
    assert report["worker_status"]["workers"]["trading_bot_paper_position_manager"]["status"] == "healthy"
    assert report["worker_status"]["workers"]["trading_bot_paper_quote_exit_manager"]["status"] == "stale"
    assert report["worker_status"]["workers"]["trading_bot_paper_auto_entry"]["status"] == "disabled"
    assert report["summary"]["active_sessions"] == 1
    assert report["summary"]["open_positions"] == 1
    assert report["summary"]["closed_positions_in_window"] == 1
    assert report["summary"]["fills_in_window"] == 1
    assert report["summary"]["worker_errors"] == 1
    assert report["summary"]["opportunity_scans"] == 1
    assert report["summary"]["gross_realized_pnl_usdt"] == "4.2"
    assert report["summary"]["net_realized_pnl_usdt"] == "4"
    assert report["summary"]["session_realized_pnl_usdt"] == "-2"
    assert report["summary"]["simulated_fill_fees_usdt"] == "0.2"
    assert report["summary"]["simulated_fill_slippage_usdt"] == "0.1"
    assert report["user_summaries"][0]["opportunity_scans"] == 1
    assert report["user_summaries"][0]["worker_errors"] == 1
    assert report["user_summaries"][0]["open_positions"] == 1
    assert report["user_summaries"][0]["closed_positions"] == 1
    assert report["user_summaries"][0]["fills"] == 1
    assert report["user_summaries"][0]["realized_pnl_usdt"] == "-2"
    assert report["user_summaries"][0]["gross_realized_pnl_usdt"] == "4.2"
    assert report["user_summaries"][0]["net_realized_pnl_usdt"] == "4"
    assert report["user_summaries"][0]["user_number"] == "09120000991"
    assert report["events"][0]["user_number"] == "09120000991"
    assert report["security"]["personal_contact_data_included"] is True
    assert report["security"]["user_numbers_included"] is True
    assert report["security"]["internal_user_ids_exposed"] is False
    assert '"user_id":' not in json.dumps(report)
    assert report["user_summaries"][0]["simulated_fill_fees_usdt"] == "0.2"
    assert report["user_summaries"][0]["simulated_fill_slippage_usdt"] == "0.1"
    assert report["user_summaries"][0]["unrealized_pnl_usdt"] == "-3"
    assert report["summary"]["session_realized_pnl_usdt"] == "-2"
    assert report["summary"]["session_unrealized_pnl_usdt"] == "-3"
    assert report["recent_closed_positions"][0]["symbol"] == "ETHUSDT"
    assert report["open_positions"][0]["state"]["entry_price"] == "50000"
    assert report["open_positions"][0]["state"]["cost_profile_snapshot"]["fee_rate"] == "0.0013"
    assert "private_key" not in report["open_positions"][0]["state"]
    assert report["fills"][0]["reason"] == "tp1"
    assert report["sessions"][0]["config"]["risk_settings"]["max_daily_trades"] == 10
    assert report["events"][0]["payload"]["error_code"] == "market_candle_unavailable"
    assert "api_key" not in report["events"][0]["payload"]
    assert report["security"]["credentials_included"] is False
    assert "must-not-appear" not in json.dumps(report)

    db.close()
    engine.dispose()

def test_admin_worker_diagnostics_include_last_position_scan_counters(monkeypatch, tmp_path):
    status_dir = tmp_path / "data"
    status_dir.mkdir()
    now = datetime.now(timezone.utc)
    (status_dir / "scheduler_status.json").write_text(json.dumps({
        "heartbeat_at": now.isoformat(),
        "jobs": [{"id": "trading_bot_paper_position_manager", "next_run_time": None}],
        "worker_jobs": {
            "trading_bot_paper_position_manager": {
                "enabled": True,
                "interval_seconds": 60,
                "last_completed_at": now.isoformat(),
                "last_status": "success",
                "last_cycle_at": now.isoformat(),
                "last_cycle_status": "success",
                "last_cycle_stats": {
                    "sessions_seen": 2,
                    "positions_seen": 5,
                    "processed": 3,
                    "skip_no_new_closed_candles": 2,
                    "positions_closed": 1,
                    "errors": 0,
                },
            }
        },
    }), encoding="utf-8")
    monkeypatch.setattr(admin_router, "BASE_DIR", tmp_path)

    result = admin_router._paper_worker_runtime_status(now)
    worker = result["workers"]["trading_bot_paper_position_manager"]
    assert worker["last_cycle_status"] == "success"
    assert worker["last_cycle_stats"]["positions_seen"] == 5
    assert worker["last_cycle_stats"]["processed"] == 3
    assert worker["last_cycle_stats"]["positions_closed"] == 1


def test_admin_quote_worker_diagnostics_expose_bounded_cycle_counters(monkeypatch, tmp_path):
    status_dir = tmp_path / "data"
    status_dir.mkdir()
    now = datetime.now(timezone.utc)
    (status_dir / "scheduler_status.json").write_text(json.dumps({
        "heartbeat_at": now.isoformat(),
        "jobs": [{"id": "trading_bot_paper_quote_exit_manager", "next_run_time": None}],
        "worker_jobs": {
            "trading_bot_paper_quote_exit_manager": {
                "enabled": True,
                "interval_seconds": 2,
                "last_completed_at": now.isoformat(),
                "last_status": "success",
                "last_cycle_at": now.isoformat(),
                "last_cycle_status": "success",
                "last_cycle_stats": {
                    "sessions_seen": 2,
                    "positions_seen": 9,
                    "fills": 1,
                    "partial_stops": 2,
                    "stale_quotes": 3,
                    "blocked_depth": 4,
                    "subscribed_symbols": 12,
                    "symbol_universe_overflow": 0,
                    "private_key": "must-not-appear",
                },
            }
        },
    }), encoding="utf-8")
    monkeypatch.setattr(admin_router, "BASE_DIR", tmp_path)

    result = admin_router._paper_worker_runtime_status(now)
    worker = result["workers"]["trading_bot_paper_quote_exit_manager"]
    assert worker["last_cycle_status"] == "success"
    assert worker["last_cycle_stats"]["positions_seen"] == 9
    assert worker["last_cycle_stats"]["fills"] == 1
    assert worker["last_cycle_stats"]["partial_stops"] == 2
    assert worker["last_cycle_stats"]["stale_quotes"] == 3
    assert worker["last_cycle_stats"]["blocked_depth"] == 4
    assert worker["last_cycle_stats"]["subscribed_symbols"] == 12
    assert "private_key" not in json.dumps(worker)
