import base64
import json
from decimal import Decimal

import pytest
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.deps import get_current_user_detached
from api.database import get_session
from api.models import User, Subscription, TradingBotMainSettings, TradingBotPaperFill, TradingBotPaperPosition, TradingBotPaperSession
from api.routers import trading_bot
from services.trading_bot_opportunity_preferences import DEFAULT_SYMBOLS


def build_test_client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(trading_bot, "engine", engine)
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    user = User(id=303, phone="09120000003", is_active=True, is_admin=True)
    session.add(user)
    session.commit()

    def override_session():
        yield session

    app = FastAPI()

    @app.exception_handler(RequestValidationError)
    async def redact_validation_input(request, exc):
        if request.url.path.startswith("/trading-bot/"):
            return JSONResponse(status_code=422, content={"detail": "درخواست نامعتبر است"})
        return JSONResponse(status_code=422, content={"detail": exc.errors()})

    app.include_router(trading_bot.router)
    app.dependency_overrides[get_current_user_detached] = lambda: user
    app.dependency_overrides[get_session] = override_session
    return TestClient(app), session, engine, user


@pytest.mark.parametrize(
    ("configured_value", "expected"),
    [("true", True), ("1", True), ("yes", True), ("on", True), ("false", False), ("0", False), ("off", False)],
)
def test_paper_auto_entry_worker_status_matches_scheduler_environment(monkeypatch, configured_value, expected):
    # The scheduler and API both read the parsed .env-backed Pydantic setting.
    # Patch that shared setting instead of os.environ, which is not re-read
    # after the Settings singleton has been initialized.
    monkeypatch.setattr(
        trading_bot.settings,
        "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED",
        expected,
    )
    assert trading_bot._paper_auto_entry_worker_configured() is expected


def test_paper_auto_entry_worker_status_defaults_like_scheduler(monkeypatch):
    monkeypatch.setattr(
        trading_bot.settings,
        "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED",
        True,
    )
    assert trading_bot._paper_auto_entry_worker_configured() is True


def mock_required_margin_markets(monkeypatch):
    monkeypatch.setattr(
        trading_bot,
        "_margin_market_catalog_for_user",
        lambda session, user_id: {
            "markets": [
                {"symbol": symbol, "market_active": True, "market_supported": True, "buy_enabled": True, "sell_enabled": True, "public_market_gate_passed": True}
                for symbol in DEFAULT_SYMBOLS
            ]
        },
    )


def test_bot_api_rejects_non_admin_without_bot_addon(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    user.is_admin = False
    session.add(user)
    session.commit()

    response = client.get("/trading-bot/connection")

    assert response.status_code == 403
    assert response.json()["detail"] == "trading_bot_addon_required"
    session.close()
    engine.dispose()


def test_bot_api_allows_non_admin_with_active_bot_addon(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    user.is_admin = False
    now = datetime.now(timezone.utc)
    session.add(user)
    session.add(Subscription(
        user_id=user.id,
        plan="1_month",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=29),
        status="active",
    ))
    session.add(Subscription(
        user_id=user.id,
        plan="trading_bot_1_month",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=29),
        status="active",
    ))
    session.commit()

    response = client.get("/trading-bot/connection")

    assert response.status_code == 200
    session.close()
    engine.dispose()


def test_bot_access_remains_active_after_base_subscription_expires(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    user.is_admin = False
    now = datetime.now(timezone.utc)
    session.add(user)
    session.add(Subscription(
        user_id=user.id,
        plan="1_month",
        start_date=now - timedelta(days=40),
        end_date=now - timedelta(days=10),
        status="expired",
    ))
    session.add(Subscription(
        user_id=user.id,
        plan="trading_bot_1_month",
        start_date=now - timedelta(days=5),
        end_date=now + timedelta(days=25),
        status="active",
    ))
    session.commit()

    response = client.get("/trading-bot/connection")

    assert response.status_code == 200
    session.close()
    engine.dispose()


def test_bot_addon_alone_does_not_count_as_base_subscription(monkeypatch):
    from services.subscription_service import get_current_paid_subscription

    client, session, engine, user = build_test_client(monkeypatch)
    user.is_admin = False
    now = datetime.now(timezone.utc)
    session.add(user)
    session.add(Subscription(
        user_id=user.id,
        plan="trading_bot_1_month",
        start_date=now - timedelta(days=1),
        end_date=now + timedelta(days=29),
        status="active",
    ))
    session.commit()

    assert get_current_paid_subscription(session, user.id, now) is None
    response = client.get("/trading-bot/connection")
    assert response.status_code == 200
    session.close()
    engine.dispose()


def test_connection_status_never_exposes_secret_or_ciphertext(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(
        trading_bot,
        "get_nobitex_credential",
        lambda db, user_id: type("Row", (), {
            "status": "active",
            "provider": "nobitex",
            "public_key": "public-key-9876",
            "key_fingerprint": "fingerprint",
            "permissions_json": '["READ"]',
            "last_verified_at": None,
            "created_at": None,
            "updated_at": None,
        })(),
    )
    response = client.get("/trading-bot/connection")
    assert response.status_code == 200
    body = response.json()
    assert body["connection"]["connected"] is True
    assert body["connection"]["public_key_masked"] == "…9876"
    assert "encrypted_private_key" not in str(body)
    assert "private_key" not in str(body)
    session.close()
    engine.dispose()


def test_connect_endpoint_uses_secretstr_and_does_not_echo_private_key(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    secret = base64.urlsafe_b64encode(b"z" * 32).decode("ascii").rstrip("=")
    monkeypatch.setattr(
        trading_bot,
        "register_nobitex_credential",
        lambda *args, **kwargs: {
            "connected": True,
            "provider": "nobitex",
            "status": "active",
            "public_key_masked": "…4321",
            "permissions": ["READ"],
        },
    )
    response = client.put(
        "/trading-bot/connection",
        json={
            "public_key": "public-key-4321",
            "private_key": secret,
            "permissions": ["READ"],
        },
    )
    assert response.status_code == 200
    assert secret not in response.text
    assert "encrypted_private_key" not in response.text
    session.close()
    engine.dispose()


def test_connect_endpoint_rejects_extra_fields(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    response = client.put(
        "/trading-bot/connection",
        json={
            "public_key": "public-key-4321",
            "private_key": "private-material",
            "permissions": ["READ"],
            "debug_secret": "must-not-be-accepted",
        },
    )
    assert response.status_code == 422
    assert "must-not-be-accepted" not in response.text
    session.close()
    engine.dispose()



def test_wallet_snapshot_reads_spot_and_margin_separately_without_secrets(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)

    class FakeReadClient:
        calls = []

        def list_wallets(self, wallet_type):
            self.calls.append(wallet_type)
            return {
                "status": "ok",
                "wallets": [{
                    "currency": "usdt",
                    "activeBalance": "12.50000000",
                    "blockedBalance": "1.25",
                    "balance": "13.75000000",
                }],
            }

    fake = FakeReadClient()
    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda db, user_id, provider="nobitex": fake,
    )
    monkeypatch.setattr(
        trading_bot, "mark_nobitex_verified",
        lambda db, user_id: None,
    )
    monkeypatch.setattr(
        trading_bot, "value_wallet_snapshot",
        lambda rows: (rows, {
            "spot": "13750000", "margin": "13750000", "total": "27500000",
            "spot_active": "12500000", "margin_active": "12500000", "total_active": "25000000",
            "spot_blocked": "1250000", "margin_blocked": "1250000", "total_blocked": "2500000",
            "spot_usdt": "12.5", "margin_usdt": "12.5", "total_usdt": "25",
            "spot_active_usdt": "12.5", "margin_active_usdt": "12.5", "total_active_usdt": "25",
            "spot_blocked_usdt": "1.25", "margin_blocked_usdt": "1.25", "total_blocked_usdt": "2.5",
            "spot_usdt_valuation_complete": "true",
            "margin_usdt_valuation_complete": "true",
            "usdt_valuation_complete": "true",
        }),
    )

    response = client.get("/trading-bot/account/wallets")
    assert response.status_code == 200
    assert fake.calls == ["spot", "margin"]
    payload = response.json()
    assert len(payload["wallets"]) == 2
    assert payload["wallet_totals"]["spot_active"] == "12500000"
    assert payload["wallet_totals"]["margin_blocked"] == "1250000"
    assert payload["wallet_totals"]["total"] == "27500000"
    assert payload["wallet_totals_usdt"]["total_active_usdt"] == "25"
    assert payload["wallet_totals_usdt"]["margin_active_usdt"] == "12.5"
    assert payload["wallet_totals_usdt"]["spot_active_usdt"] == "12.5"
    assert payload["wallet_totals_usdt"]["margin_blocked_usdt"] == "1.25"
    assert "private_key" not in response.text
    assert "encrypted_private_key" not in response.text
    session.close()
    engine.dispose()


def test_margin_market_capabilities_return_all_mapped_markets_without_per_market_account_calls(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        trading_bot,
        "_margin_market_catalog_for_user",
        lambda session, user_id: {
            "quote_currency": "USDT",
            "markets": [
                {"symbol": "BTCUSDT", "market_supported": True, "market_active": True,
                 "buy_enabled": True, "sell_enabled": True, "public_market_gate_passed": True},
                {"symbol": "ETHUSDT", "market_supported": True, "market_active": True,
                 "buy_enabled": True, "sell_enabled": True, "public_market_gate_passed": True},
                {"symbol": "BTCIRT", "market_supported": True, "market_active": True},
            ],
        },
    )
    monkeypatch.setattr(
        trading_bot,
        "available_nobitex_margin_symbols",
        lambda catalog: [
            {"symbol": "BTCUSDT", "ticker": "BTC-USD"},
            {"symbol": "ETHUSDT", "ticker": "ETH-USD"},
        ],
    )
    def unexpected_account_lookup(*args, **kwargs):
        raise AssertionError("market catalogue must not fan out account delegation requests")
    monkeypatch.setattr(trading_bot, "build_exchange_client_for_user", unexpected_account_lookup)

    response = client.get("/trading-bot/account/margin-markets")
    assert response.status_code == 200
    payload = response.json()
    assert [item["symbol"] for item in payload["markets"]] == ["BTCUSDT", "ETHUSDT"]
    btc = payload["markets"][0]
    eth = payload["markets"][1]
    assert btc["market_active"] is True
    assert btc["user_delegation_verified"] is False
    assert btc["user_tradeable"] is None
    assert btc["delegation_status"] == "not_required_for_paper"
    assert eth["market_active"] is True
    assert eth["buy_enabled"] is True and eth["sell_enabled"] is True
    assert payload["account_limits_checked_at_entry"] is False
    assert payload["execution_authorized"] is False
    assert all(item["execution_authorized"] is False for item in payload["markets"])
    session.close()
    engine.dispose()


def test_active_margin_positions_are_read_only_and_normalized(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)

    class FakeReadClient:
        def list_positions(self):
            return {
                "status": "ok",
                "hasNext": False,
                "positions": [{
                    "id": 77,
                    "srcCurrency": "xaut",
                    "dstCurrency": "usdt",
                    "side": "buy",
                    "status": "Open",
                    "collateral": "125.50",
                    "leverage": "2",
                    "entryPrice": "2350.25",
                    "unrealizedPNL": "-4.25",
                    "unrealizedPNLPercent": "-0.17",
                    "liquidationPrice": "1200",
                    "extensionFee": "0.035",
                    "expirationDate": "2027-01-15",
                    "privateField": "must-not-leak",
                }],
            }

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda db, user_id, provider="nobitex": FakeReadClient(),
    )
    monkeypatch.setattr(trading_bot, "mark_nobitex_verified", lambda db, user_id: None)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)

    response = client.get("/trading-bot/account/positions")
    assert response.status_code == 200
    payload = response.json()
    position = payload["positions"][0]
    assert position["srcCurrency"] == "XAUT"
    assert position["dstCurrency"] == "USDT"
    assert position["source"] == "nobitex_external"
    assert position["attributed_to_trademun"] is False
    assert position["collateral"] == "125.50"
    assert position["unrealizedPNL"] == "-4.25"
    assert position["unrealizedPNLPercent"] == "-0.17"
    assert position["extensionFee"] == "0.035"
    assert position["expirationDate"] == "2027-01-15"
    assert "privateField" not in response.text
    assert payload["execution_authorized"] is False
    session.close()
    engine.dispose()



def test_paper_report_is_scoped_to_authenticated_user_and_session(monkeypatch):
    from datetime import datetime, timezone

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    now = datetime.now(timezone.utc)
    own = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1009.8",
        realized_pnl="9.8",
        unrealized_pnl="0",
    )
    other_user = User(id=404, phone="09120000004", is_active=True)
    session.add(other_user)
    session.add(own)
    session.commit()
    session.refresh(own)
    other = TradingBotPaperSession(
        user_id=other_user.id,
        provider="nobitex",
        status="active",
        initial_equity="5000",
        current_equity="9000",
        realized_pnl="4000",
        unrealized_pnl="0",
    )
    session.add(other)
    session.commit()
    session.refresh(other)
    session.add(TradingBotPaperPosition(
        user_id=user.id,
        session_id=own.id,
        symbol="BTCUSDT",
        timeframe="5m",
        side="long",
        status="closed",
        state_json=json.dumps({"quantity": "1", "remaining_quantity": "0", "renewal_fees": "0"}),
        realized_pnl="9.8",
        unrealized_pnl="0",
        net_equity_pnl="9.8",
        opened_at=now,
        updated_at=now,
        closed_at=now,
    ))
    session.add(TradingBotPaperFill(
        user_id=user.id,
        session_id=own.id,
        position_id=1,
        event_key="paper-test-fill",
        reason="entry",
        price="100",
        quantity="1",
        fee="0.1",
        slippage="0.02",
        created_at=now,
    ))
    session.add(TradingBotPaperFill(
        user_id=user.id,
        session_id=own.id,
        position_id=1,
        event_key="paper-test-exit-fill",
        reason="manual_close",
        price="110",
        quantity="1",
        fee="0.1",
        slippage="0.02",
        created_at=now,
    ))
    session.commit()

    own_response = client.get(f"/trading-bot/paper/report?session_id={own.id}")
    assert own_response.status_code == 200
    report = own_response.json()["report"]
    assert report["closed_trades"] == 1
    assert report["net_closed_pnl"] == "9.8"
    assert report["simulated_fill_fees"] == "0.2"

    foreign_response = client.get(f"/trading-bot/paper/report?session_id={other.id}")
    assert foreign_response.status_code == 404
    assert "4000" not in foreign_response.text
    session.close()
    engine.dispose()


def test_historical_benchmark_endpoint_requires_admin_and_returns_aggregate_only(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot.settings, "ADMIN_API_KEY", "test-admin-key")

    aggregate = {
        "meta": {
            "sample_size": 500,
            "requested_sample_size": 500,
            "source": "signals_log",
            "scope": "latest_closed_signals",
        },
        "overall": {"signals": 500, "decided": 300, "win_rate_pct": 52.0},
        "by": {"timeframe": {"۱ ساعت": {"signals": 120, "decided": 80}}},
    }
    monkeypatch.setattr(
        "services.trading_bot_signal_analytics.load_recent_verified_signal_report",
        lambda *args, **kwargs: aggregate,
    )

    unauthorized = client.get("/trading-bot/paper/historical-benchmark")
    assert unauthorized.status_code == 401

    response = client.get(
        "/trading-bot/paper/historical-benchmark",
        headers={"X-API-Key": "test-admin-key"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["aggregate_only"] is True
    assert payload["report"]["overall"]["signals"] == 500
    assert "raw_signals" not in response.text
    assert "private_key" not in response.text
    assert response.headers["x-benchmark-scope"] == "aggregate-only"
    assert "max-age=300" in response.headers["cache-control"]
    assert payload["execution_authorized"] is False
    session.close()
    engine.dispose()




def test_paper_opportunities_uses_configured_production_aggregate_benchmark(monkeypatch):
    from unittest.mock import patch

    client, session, engine, user = build_test_client(monkeypatch)
    mock_required_margin_markets(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        trading_bot.settings,
        "TRADING_BOT_BENCHMARK_URL",
        "https://api.trademun.ir/trading-bot/paper/historical-benchmark",
    )
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="0",
        unrealized_pnl="0",
    )
    session.add(paper)
    session.commit()

    report = {
        "meta": {"sample_size": 500, "requested_sample_size": 500},
        "overall": {"signals": 500},
        "by": {},
    }
    with patch(
        "services.trading_bot_signal_provider.analyze_bot_symbol",
        return_value={"candidates": [], "rejected": [], "execution_authorized": False},
    ), patch(
        "services.trading_bot_signal_benchmark.load_opportunity_signal_report",
        return_value=(report, "production_server"),
    ):
        response = client.get("/trading-bot/paper/opportunities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["historical_sample_size"] == 500
    assert payload["historical_requested_sample_size"] == 500
    assert payload["historical_benchmark_source"] == "production_server"
    assert payload["execution_authorized"] is False
    session.close()
    engine.dispose()




def test_paper_session_dashboard_summary_includes_open_positions_and_worker_flags(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="0",
        unrealized_pnl="0",
    )
    session.add(paper)
    session.commit()

    response = client.get("/trading-bot/paper/session")

    assert response.status_code == 200
    payload = response.json()
    assert payload["session"]["id"] == paper.id
    assert payload["session"]["status"] == "active"
    assert payload["session"]["open_positions_count"] == 0
    assert isinstance(payload["session"]["paper_position_worker_enabled"], bool)
    assert isinstance(payload["session"]["paper_auto_entry_worker_enabled"], bool)
    assert payload["execution_authorized"] is False
    session.close()
    engine.dispose()


def test_paper_opportunities_keeps_signal_and_marks_disabled_exchange_side(monkeypatch):
    from unittest.mock import patch

    client, session, engine, user = build_test_client(monkeypatch)
    catalog = {
        "markets": [
            {
                "symbol": symbol,
                "market_active": True,
                "market_supported": True,
                "buy_enabled": symbol != "BTCUSDT",
                "sell_enabled": True,
                "public_market_gate_passed": True,
            }
            for symbol in DEFAULT_SYMBOLS
        ]
    }
    monkeypatch.setattr(
        trading_bot,
        "_margin_market_catalog_for_user",
        lambda session, user_id: catalog,
    )
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="0",
        unrealized_pnl="0",
        config_json=json.dumps({
            "mode": "paper",
            "selected_account_mode": "paper",
            "execution_authorized": False,
            "opportunity_preferences": {
                "symbols": list(DEFAULT_SYMBOLS),
                "timeframes": ["۳۰ دقیقه", "۱ ساعت", "روزانه"],
                "direction": "both",
                "analysis_risk_profile": "conservative",
            },
        }),
    )
    session.add(paper)
    session.commit()
    candidate = {
        "ticker": "BTC-USD",
        "market_symbol": "BTCUSDT",
        "source": "nobitex",
        "market_type": "futures",
        "execution_authorized": False,
        "direction": "long",
        "timeframe": "۳۰ دقیقه",
        "price": "100",
        "stop_loss": "95",
        "take_profit": "110",
        "rr_net": "2",
        "confidence": 80,
    }
    ranked_result = {
        "candidate_count": 1,
        "ranked_candidates": [candidate],
        "blocked_candidates": [],
        "blocked_count": 0,
    }
    def rank_with_candidate_annotations(candidates, signal_report, **kwargs):
        rows = list(candidates)
        return {
            **ranked_result,
            "ranked_candidates": rows,
            "candidate_count": len(rows),
        }

    with patch(
        "services.trading_bot_signal_provider.analyze_bot_symbol",
        return_value={"candidates": [candidate], "rejected": [], "execution_authorized": False},
    ) as analyzer_mock, patch(
        "services.trading_bot_signal_benchmark.load_opportunity_signal_report",
        return_value=({"meta": {"sample_size": 500, "requested_sample_size": 500}, "overall": {}, "by": {}}, "production_server"),
    ), patch(
        "services.trading_bot_opportunity_selector.rank_opportunity_candidates",
        side_effect=rank_with_candidate_annotations,
    ):
        response = client.get("/trading-bot/paper/opportunities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["candidate_count"] == 1
    assert payload["market_side_blocked_count"] == 1
    assert payload["ranked_candidates"][0]["market_side_enabled"] is False
    assert payload["ranked_candidates"][0]["market_side_reason"] == "market_side_disabled"
    assert payload["analysis_configuration"]["risk_profile"] == "conservative"
    assert analyzer_mock.call_args.kwargs["risk_profile"] == "conservative"
    assert payload["execution_authorized"] is False
    session.close()
    engine.dispose()


def test_paper_opportunities_reuses_recent_background_scan_without_reanalysis(monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import patch

    client, session, engine, user = build_test_client(monkeypatch)
    mock_required_margin_markets(monkeypatch)
    preferences = {
        "symbols": list(DEFAULT_SYMBOLS),
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "both",
    }
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="0",
        unrealized_pnl="0",
        config_json=json.dumps({
            "mode": "paper",
            "selected_account_mode": "paper",
            "execution_authorized": False,
            "opportunity_preferences": preferences,
        }),
    )
    session.add(paper)
    session.commit()
    now = datetime.now(timezone.utc)
    background_payload = {
        "scan_cache_version": 9,
        "scan_source": "background",
        "scan_at": now.isoformat(),
        "analysis_configuration": {
            "provider": "nobitex",
            "requested_source": "nobitex",
            "market_type": "futures",
            "risk_profile": "aggressive",
            "strategy": "swing",
            "symbols": list(DEFAULT_SYMBOLS),
            "analyzer_timeframes": preferences["timeframes"],
            "direction_filter": "both",
            "execution_mode": "paper_only",
        },
        "candidate_count": 1,
        "screenable_count": 1,
        "market_side_blocked_count": 0,
        "blocked_count": 0,
        "analysis_attempt_count": 12,
        "analysis_errors": [],
        "analysis_diagnostics": [],
        "historical_sample_size": 0,
        "historical_requested_sample_size": 500,
        "historical_benchmark_source": "local_database",
        "ranked_candidates": [{
            "ticker": "BTC-USD",
            "market_symbol": "BTCUSDT",
            "source": "nobitex",
            "market_type": "futures",
            "timeframe": "۱۵ دقیقه",
            "direction": "long",
            "price": "100",
            "stop_loss": "95",
            "take_profit": "110",
            "execution_authorized": False,
            "market_side_enabled": True,
            "market_side_reason": None,
        }],
        "blocked_candidates": [],
        "execution_authorized": False,
        "positions_created": 0,
        "exchange_orders_submitted": 0,
    }
    session.add(trading_bot.TradingBotPaperEvent(
        user_id=user.id,
        session_id=paper.id,
        event_type="opportunity_scan",
        event_key="background-cache-test",
        payload_json=json.dumps(background_payload),
        created_at=now,
    ))
    session.commit()
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: pytest.fail("background cache must not consume fresh scan quota"))
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: pytest.fail("background cache must not consume IP scan quota"))

    with patch("services.trading_bot_signal_provider.analyze_bot_symbol", side_effect=AssertionError("cached background scan must not reanalyze")):
        response = client.get("/trading-bot/paper/opportunities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["cached"] is True
    assert payload["scan_source"] == "background"
    assert payload["candidate_count"] == 1
    assert payload["screenable_count"] == 1
    assert payload["ranked_candidates"][0]["market_symbol"] == "BTCUSDT"
    session.close()
    engine.dispose()


def test_paper_opportunities_returns_per_symbol_timeframe_analysis_diagnostics(monkeypatch):
    from datetime import datetime, timezone
    from unittest.mock import patch

    client, session, engine, user = build_test_client(monkeypatch)
    mock_required_margin_markets(monkeypatch)
    rate_limit_calls = []
    def guarded_rate_limit(*args, **kwargs):
        rate_limit_calls.append(args[0] if args else "unknown")
        if len(rate_limit_calls) > 1:
            raise AssertionError("cached opportunity scans must not consume the fresh-scan rate limit")
    monkeypatch.setattr(trading_bot, "rate_limit_user", guarded_rate_limit)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="0",
        unrealized_pnl="0",
    )
    session.add(paper)
    session.commit()

    calls = []
    def fake_analyze(ticker, *, timeframes, risk_profile, strategy):
        calls.append((ticker, tuple(timeframes), risk_profile, strategy))
        return {
            "candidates": [],
            "rejected": [
                {"timeframe": timeframe, "reason": "no_directional_signal"}
                for timeframe in timeframes
            ],
            "execution_authorized": False,
        }

    with patch("services.trading_bot_signal_provider.analyze_bot_symbol", side_effect=fake_analyze), patch(
        "services.trading_bot_signal_analytics.load_recent_verified_signal_report",
        return_value={},
    ):
        response = client.get("/trading-bot/paper/opportunities?risk_profile=conservative")
        cached_response = client.get("/trading-bot/paper/opportunities")

    assert response.status_code == 200
    payload = response.json()
    assert payload["candidate_count"] == 0
    assert payload["analysis_attempt_count"] == 14
    assert payload["historical_sample_size"] == 0
    assert payload["historical_requested_sample_size"] == 500
    assert payload["analysis_configuration"]["requested_source"] == "nobitex"
    assert payload["analysis_configuration"]["market_type"] == "futures"
    assert payload["analysis_configuration"]["risk_profile"] == "aggressive"
    assert payload["analysis_configuration"]["strategy"] == "swing"
    assert payload["cached"] is False
    assert cached_response.status_code == 200
    assert cached_response.json()["cached"] is True
    assert cached_response.json()["analysis_diagnostics"] == payload["analysis_diagnostics"]
    assert len(calls) == 7  # one canonical engine call per default symbol; cached request adds no calls
    assert {call[2] for call in calls} == {"aggressive"}  # default analysis profile; execution query does not override it
    assert len(rate_limit_calls) == 1
    assert len(payload["analysis_diagnostics"]) == 14
    assert {row["timeframe"] for row in payload["analysis_diagnostics"]} == {"۱۵ دقیقه", "۱ ساعت"}
    assert {row["reason"] for row in payload["analysis_diagnostics"]} == {"no_directional_signal"}
    assert len(calls) == 7
    event = session.exec(
        select(trading_bot.TradingBotPaperEvent).where(
            trading_bot.TradingBotPaperEvent.event_type == "opportunity_scan"
        )
    ).one()
    assert len(__import__("json").loads(event.payload_json)["analysis_diagnostics"]) == 14
    assert payload["execution_authorized"] is False
    session.close()


def test_new_paper_session_uses_user_default_risk_limits(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="0",
        unrealized_pnl="0",
        config_json='{"mode":"paper","execution_authorized":false}',
    )
    session.add(paper)
    session.commit()

    response = client.get("/trading-bot/paper/risk-settings")

    assert response.status_code == 200
    payload = response.json()["risk_settings"]
    assert payload["allocation_usdt"] == "1000"
    assert Decimal(payload["max_margin_per_trade_usdt"]) == Decimal("100")
    assert payload["risk_per_trade_pct"] == "1"
    assert payload["max_daily_loss_pct"] == "3"
    assert payload["max_concurrent_positions"] == 2
    assert payload["max_daily_trades"] == 20
    assert payload["max_leverage"] == 3
    assert payload["move_stop_to_breakeven_after_tp1"] is True
    assert payload["execution_authorized"] is False
    session.close()
    engine.dispose()

@pytest.mark.parametrize(("quote_age_seconds", "expected_status"), [(0, "fresh"), (16, "stale")])
def test_live_paper_pnl_requires_fresh_exchange_quote_and_uses_entry_cost_snapshot(
    monkeypatch, quote_age_seconds, expected_status,
):
    from core import nobitex_ws

    client, session, engine, user = build_test_client(monkeypatch)
    now = datetime.now(timezone.utc)
    paper = TradingBotPaperSession(
        user_id=user.id,
        provider="nobitex",
        status="active",
        initial_equity="1000",
        current_equity="1000",
        realized_pnl="2",
        unrealized_pnl="0",
        config_json=json.dumps({
            "mode": "paper",
            "execution_authorized": False,
            "paper_execution_costs": {
                "fee_rate": "0.02",
                "exit_slippage_rate": "0.02",
            },
        }),
    )
    session.add(paper)
    session.commit()
    session.refresh(paper)
    session.add(TradingBotPaperPosition(
        user_id=user.id,
        session_id=paper.id,
        symbol="BTCUSDT",
        timeframe="15m",
        side="long",
        status="open",
        state_json=json.dumps({
            "entry_price": "100",
            "quantity": "1",
            "remaining_quantity": "1",
            "entry_fee_remaining": "0.1",
            "margin_usdt": "50",
            "initial_margin_usdt": "50",
            "leverage": "2",
            "stop_loss": "90",
            "take_profits": [["120", "1"]],
            "cost_profile_snapshot": {
                "version": 1,
                "fee_rate": "0.0013",
                "exit_slippage_rate": "0.0005",
                "source": "confirmed_session_settings",
            },
        }),
        realized_pnl="2",
        unrealized_pnl="0",
        net_equity_pnl="1.9",
        opened_at=now,
        updated_at=now,
    ))
    session.commit()
    monkeypatch.setattr(
        nobitex_ws,
        "get_nobitex_price_snapshot",
        lambda ticker: {
            "price": "110",
            "observed_at": (now - timedelta(seconds=quote_age_seconds)).isoformat(),
            "timestamp_source": "exchange_last_update",
            "price_observed_at": (now - timedelta(seconds=quote_age_seconds)).isoformat(),
            "price_timestamp_source": "exchange_last_update",
        },
    )

    response = client.get(
        f"/trading-bot/paper/positions?session_id={paper.id}&status_filter=open"
    )

    assert response.status_code == 200
    position = response.json()["positions"][0]
    assert position["live_mark_status"] == expected_status
    if expected_status == "fresh":
        assert Decimal(position["live_unrealized_pnl_estimate"]) == Decimal("9.7020715")
        assert Decimal(position["live_net_equity_pnl_estimate"]) == Decimal("11.7020715")
        assert Decimal(position["live_mark_age_seconds"]) >= 0
    else:
        assert position["live_mark_price"] is None
        assert position["live_unrealized_pnl_estimate"] is None
        assert position["live_net_equity_pnl_estimate"] is None
        assert position["live_mark_age_seconds"] > 15
    assert position["paper_fee_rate"] == "0.0013"
    assert position["paper_exit_slippage_rate"] == "0.0005"
    session.close()
    engine.dispose()

def test_safe_wallet_value_normalizes_unicode_minus_for_negative_pnl():
    assert trading_bot._safe_wallet_value("−576435") == "-576435"
    assert trading_bot._safe_wallet_value("−0.09") == "-0.09"
    assert trading_bot._safe_wallet_value("not-a-number") is None




def test_main_settings_are_user_isolated_from_paper_session(monkeypatch):
    mock_required_margin_markets(monkeypatch)
    client, session, engine, user = build_test_client(monkeypatch)
    from api.models import TradingBotMainSettings

    paper = TradingBotPaperSession(
        user_id=user.id,
        status="active",
        initial_equity="1000",
        current_equity="1000",
        config_json=json.dumps({"mode": "paper", "risk_settings": {"risk_per_trade_pct": "1"}}),
    )
    session.add(paper)
    session.commit()

    defaults = client.get("/trading-bot/main/settings")
    assert defaults.status_code == 200
    assert defaults.json()["configured"] is False
    assert defaults.json()["settings"]["allocation_usdt"] == "1000"
    assert defaults.json()["settings"]["allocation_mode"] == "fixed"
    assert defaults.json()["settings"]["wallet_percentage"] is None
    assert defaults.json()["settings"]["max_margin_per_trade_usdt"] == "100"
    assert defaults.json()["settings"]["max_margin_per_trade_mode"] == "percentage"
    assert defaults.json()["settings"]["max_margin_per_trade_pct"] == "10"
    assert defaults.json()["settings"]["max_daily_trades"] == 10
    assert defaults.json()["settings"]["risk_profile"] == "conservative"
    assert defaults.json()["settings"]["analysis_risk_profile"] == "aggressive"
    assert defaults.json()["settings"]["risk_acknowledged"] is False
    assert defaults.json()["settings"]["manual_approval_required"] is True
    assert defaults.json()["settings"]["move_stop_to_breakeven_after_tp1"] is True
    assert defaults.json()["settings"]["execution_authorized"] is False

    payload = {
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "100",
        "risk_per_trade_pct": "1",
        "max_daily_loss_pct": "3",
        "max_concurrent_positions": 2,
        "max_daily_trades": 5,
        "max_leverage": 3,
        "risk_profile": "conservative",
        "risk_acknowledged": False,
        "fee_rate": "0.0013",
        "slippage_rate": "0.0005",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "both",
        "analysis_risk_profile": "conservative",
        "manual_approval_required": True,
    }
    saved = client.put("/trading-bot/main/settings", json=payload)
    assert saved.status_code == 200, saved.text
    result = saved.json()["settings"]
    assert result["analysis_risk_profile"] == "conservative"
    invalid_positions = {**payload, "max_concurrent_positions": 6}
    assert client.put("/trading-bot/main/settings", json=invalid_positions).status_code == 422
    invalid_daily_entries = {**payload, "max_daily_trades": 11}
    assert client.put("/trading-bot/main/settings", json=invalid_daily_entries).status_code == 422
    assert result["risk_profile"] == "conservative"
    assert result["risk_acknowledged"] is False
    assert result["max_margin_per_trade_mode"] == "fixed"
    assert result["live_orders_enabled"] is False
    assert result["withdrawals_enabled"] is False
    assert result["execution_authorized"] is False

    stored = session.exec(
        select(TradingBotMainSettings).where(TradingBotMainSettings.user_id == user.id)
    ).one()
    assert json.loads(stored.settings_json)["allocation_usdt"] == "1000"
    session.refresh(paper)
    assert json.loads(paper.config_json)["risk_settings"]["risk_per_trade_pct"] == "1"
    session.close()
    engine.dispose()


def test_main_settings_calculates_wallet_percentage_on_server(monkeypatch):
    mock_required_margin_markets(monkeypatch)
    client, session, engine, user = build_test_client(monkeypatch)

    class FakeReadClient:
        def list_wallets(self, wallet_type):
            assert wallet_type == "margin"
            return {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "800", "blockedBalance": "20", "balance": "820"}]}

    monkeypatch.setattr(trading_bot, "build_exchange_client_for_user", lambda db, user_id, provider="nobitex": FakeReadClient())
    monkeypatch.setattr(trading_bot, "value_wallet_snapshot", lambda rows: (rows, {
        "margin_active_usdt": "800",
        "margin_usdt_valuation_complete": "true",
    }))
    payload = {
        "allocation_mode": "wallet_pct",
        "wallet_percentage": "25",
        "max_margin_per_trade_usdt": "100",
        "max_margin_per_trade_mode": "percentage",
        "max_margin_per_trade_pct": "20",
        "risk_per_trade_pct": "1",
        "max_daily_loss_pct": "3",
        "max_concurrent_positions": 2,
        "max_daily_trades": 5,
        "max_leverage": 3,
        "fee_rate": "0.0013",
        "slippage_rate": "0.0005",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "both",
        "analysis_risk_profile": "conservative",
        "manual_approval_required": True,
    }
    response = client.put("/trading-bot/main/settings", json=payload)
    assert response.status_code == 200, response.text
    settings = response.json()["settings"]
    assert settings["allocation_mode"] == "wallet_pct"
    assert settings["wallet_percentage"] == "25"
    assert settings["wallet_active_balance_usdt"] == "800"
    assert settings["allocation_usdt"] == "200.0000"
    assert settings["max_margin_per_trade_mode"] == "percentage"
    assert settings["max_margin_per_trade_pct"] == "20"
    assert settings["max_margin_per_trade_usdt"] == "40.0000"
    assert settings["execution_authorized"] is False
    session.close()
    engine.dispose()


def test_main_settings_rejects_invalid_wallet_percentage_before_wallet_read(monkeypatch):
    mock_required_margin_markets(monkeypatch)
    client, session, engine, user = build_test_client(monkeypatch)
    payload = {
        "allocation_mode": "wallet_pct",
        "wallet_percentage": "100.1",
        "max_margin_per_trade_usdt": "100",
        "symbols": ["BTCUSDT"],
        "timeframes": ["۱۵ دقیقه"],
        "manual_approval_required": True,
    }
    response = client.put("/trading-bot/main/settings", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"] == "wallet_percentage_out_of_range"
    session.close()
    engine.dispose()


def test_main_settings_reject_manual_approval_disabled(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    payload = {
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "100",
        "symbols": ["BTCUSDT"],
        "timeframes": ["۱۵ دقیقه"],
        "manual_approval_required": False,
    }
    response = client.put("/trading-bot/main/settings", json=payload)
    assert response.status_code == 422
    session.close()
    engine.dispose()


def test_main_settings_reject_symbols_outside_active_nobitex_margin_universe(monkeypatch):
    mock_required_margin_markets(monkeypatch)
    client, session, engine, user = build_test_client(monkeypatch)
    payload = {
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "100",
        "symbols": ["NOTREALUSDT"],
        "timeframes": ["۱۵ دقیقه"],
        "manual_approval_required": True,
    }
    response = client.put("/trading-bot/main/settings", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"] == "main_symbol_not_available"
    session.close()
    engine.dispose()


def test_main_settings_reject_direction_disabled_by_nobitex(monkeypatch):
    monkeypatch.setattr(
        trading_bot,
        "_margin_market_catalog_for_user",
        lambda session, user_id: {
            "markets": [{
                "symbol": "BTCUSDT",
                "market_active": True,
                "market_supported": True,
                "buy_enabled": True,
                "sell_enabled": False,
            }]
        },
    )
    client, session, engine, user = build_test_client(monkeypatch)
    payload = {
        "allocation_usdt": "1000",
        "max_margin_per_trade_usdt": "100",
        "symbols": ["BTCUSDT"],
        "timeframes": ["۱۵ دقیقه"],
        "direction": "short",
        "manual_approval_required": True,
    }
    response = client.put("/trading-bot/main/settings", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"] == "main_symbol_sell_unavailable"
    session.close()
    engine.dispose()

def test_main_opportunities_scan_is_independent_of_paper_session(monkeypatch):
    from unittest.mock import patch

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(
        trading_bot,
        "_main_margin_market_catalog_for_user",
        lambda session, user_id: {"markets": [{
            "symbol": "BTCUSDT",
            "market_active": True,
            "market_supported": True,
            "buy_enabled": True,
            "sell_enabled": True,
            "public_market_gate_passed": True,
        }]},
    )
    monkeypatch.setattr(
        trading_bot,
        "available_nobitex_margin_symbols",
        lambda catalog: [{
            "symbol": "BTCUSDT",
            "ticker": "BTC-USD",
            "market_active": True,
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "10",
            "market_active": True,
        }],
    )
    candidate = {
        "ticker": "BTC-USD",
        "source": "nobitex",
        "market_type": "futures",
        "execution_authorized": False,
        "direction": "long",
        "timeframe": "۱۵ دقیقه",
        "price": "100",
        "stop_loss": "95",
        "take_profit": "110",
        "rr_net": "2",
        "confidence": 80,
        "regime": "trend",
        "strategy": "swing",
        "risk_profile": "aggressive",
    }

    def rank_candidates(rows, report, **kwargs):
        ranked = list(rows)
        return {
            "ranked_candidates": ranked,
            "blocked_candidates": [],
            "candidate_count": len(ranked),
            "screenable_count": len(ranked),
            "blocked_count": 0,
            "execution_authorized": False,
        }

    mismatched_candidate = {**candidate, "risk_profile": "conservative"}
    with patch(
        "services.trading_bot_signal_provider.analyze_bot_symbol",
        return_value={"candidates": [candidate, mismatched_candidate], "rejected": []},
    ) as analyzer_mock, patch(
        "services.trading_bot_signal_benchmark.load_opportunity_signal_report",
        return_value=({"meta": {}, "overall": {}, "by": {}}, "test"),
    ), patch(
        "services.trading_bot_opportunity_selector.rank_opportunity_candidates",
        side_effect=rank_candidates,
    ):
        response = client.get("/trading-bot/main/opportunities")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["screenable_count"] == 1
    assert payload["ranked_candidates"][0]["market_symbol"] == "BTCUSDT"
    assert payload["ranked_candidates"][0]["account_preflight_required"] is True
    assert payload["ranked_candidates"][0]["market_max_leverage"] == "10"
    assert payload["analysis_configuration"]["max_leverage"] == 3
    assert payload["analysis_configuration"]["risk_profile"] == "aggressive"
    assert payload["analysis_configuration"]["analyzer_timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]
    assert payload["execution_authorized"] is False
    assert analyzer_mock.call_args.kwargs["risk_profile"] == "aggressive"
    assert analyzer_mock.call_args.kwargs["strategy"] == "swing"
    assert session.exec(select(TradingBotPaperSession)).first() is None
    session.close()
    engine.dispose()



def test_main_account_preflight_accepts_10x_when_market_and_delegation_allow_it(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        trading_bot,
        "_fresh_main_margin_market_catalog",
        lambda session, user_id: {"markets": [{"symbol": "BTCUSDT"}]},
    )
    monkeypatch.setattr(
        trading_bot,
        "available_nobitex_margin_symbols",
        lambda catalog: [{
            "symbol": "BTCUSDT",
            "ticker": "BTC-USD",
            "market_active": True,
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "10",
        }],
    )
    session.add(TradingBotMainSettings(
        user_id=user.id,
        settings_json=json.dumps({
            "mode": "semi_auto",
            "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "100",
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2,
            "max_daily_trades": 5,
            "max_leverage": 10,
            "risk_profile": "high_leverage",
            "risk_acknowledged": True,
            "fee_rate": "0.0013",
            "slippage_rate": "0.0005",
            "symbols": ["BTCUSDT"],
            "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
            "direction": "both",
            "analysis_risk_profile": "conservative",
            "move_stop_to_breakeven_after_tp1": True,
            "manual_approval_required": True,
        }),
    ))
    session.commit()

    class ReadOnlyPreflightClient:
        def list_wallets(self, wallet_type):
            assert wallet_type == "margin"
            return {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "250"}]}

        def list_positions(self, *, status="active", src_currency=None, dst_currency=None):
            if status == "past":
                return {"status": "ok", "positions": [], "hasNext": False}
            return {"status": "ok", "positions": [{"collateral": "50", "status": "Open"}], "hasNext": False}

        def get_delegation_limit(self, market):
            assert market == "BTCUSDT"
            return {"status": "ok", "limits": {"buy": [{"leverage": "10", "limit": "500"}], "sell": []}}

        def get_open_order_count(self, trade_type):
            assert trade_type == "margin"
            return 0

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda *args, **kwargs: ReadOnlyPreflightClient(),
    )
    monkeypatch.setattr(trading_bot, "mark_nobitex_verified", lambda *args, **kwargs: None)

    response = client.post(
        "/trading-bot/main/preflight",
        json={"market_symbol": "BTCUSDT", "direction": "long", "leverage": 10},
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["preflight"]["account_preflight_passed"] is True
    assert payload["preflight"]["ready_for_manual_review"] is False
    assert payload["preflight"]["requested_leverage"] == "10"
    assert payload["preflight"]["market_max_leverage"] == "10"
    assert payload["preflight"]["delegation_limit"] == "500"
    assert payload["preflight"]["free_margin_usdt"] == "250"
    assert payload["preflight"]["max_margin_for_next_trade_usdt"] == "100"
    assert payload["execution_authorized"] is False
    assert payload["live_order_submitted"] is False
    assert session.exec(select(TradingBotPaperSession)).first() is None
    session.close()
    engine.dispose()


def test_main_account_preflight_fails_closed_when_delegation_limit_is_exhausted(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        trading_bot,
        "_fresh_main_margin_market_catalog",
        lambda session, user_id: {"markets": [{"symbol": "BTCUSDT"}]},
    )
    monkeypatch.setattr(
        trading_bot,
        "available_nobitex_margin_symbols",
        lambda catalog: [{
            "symbol": "BTCUSDT", "ticker": "BTC-USD",
            "market_active": True,
            "buy_enabled": True, "sell_enabled": True, "max_leverage": "3",
        }],
    )
    session.add(TradingBotMainSettings(
        user_id=user.id,
        settings_json=json.dumps({
            "mode": "semi_auto", "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "100", "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3", "max_concurrent_positions": 2,
            "max_daily_trades": 5, "max_leverage": 3,
            "fee_rate": "0.0013", "slippage_rate": "0.0005",
            "symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"],
            "direction": "both", "analysis_risk_profile": "conservative",
            "move_stop_to_breakeven_after_tp1": True,
            "manual_approval_required": True,
        }),
    ))
    session.commit()

    class ExhaustedDelegationClient:
        def list_wallets(self, wallet_type):
            return {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "250"}]}

        def list_positions(self, *, status="active", src_currency=None, dst_currency=None):
            return {"status": "ok", "positions": [], "hasNext": False}

        def get_delegation_limit(self, market):
            return {"status": "ok", "limits": {"buy": [{"leverage": "2", "limit": "0"}], "sell": []}}

        def get_open_order_count(self, trade_type):
            return 0

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda *args, **kwargs: ExhaustedDelegationClient(),
    )
    response = client.post(
        "/trading-bot/main/preflight",
        json={"market_symbol": "BTCUSDT", "direction": "long", "leverage": 2},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "main_delegation_limit_exhausted"
    session.close()
    engine.dispose()


@pytest.mark.parametrize(
    "direction,stop_loss,targets,expected_entry_side,expected_exit_side,exit_depth_complete,book_age_seconds",
    [
        ("long", 98.0, [103.0, 106.0, 110.0], "buy", "sell", True, 0),
        ("short", 102.0, [97.0, 95.0, 90.0], "sell", "buy", True, 0),
        ("long", 98.0, [103.0, 106.0, 110.0], "buy", "sell", False, 0),
        ("long", 98.0, [103.0, 106.0, 110.0], "buy", "sell", True, 9),
    ],
)
def test_main_risk_preview_checks_entry_and_stop_exit_depth_for_both_directions(
    monkeypatch, direction, stop_loss, targets,
    expected_entry_side, expected_exit_side, exit_depth_complete, book_age_seconds,
):
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal
    from types import SimpleNamespace
    from services import trading_bot_signal_provider, trading_bot_paper_orderbook, trading_bot_paper_market_data

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        trading_bot_paper_market_data,
        "get_latest_closed_nobitex_candle",
        lambda *args, **kwargs: {"close": 100.0},
    )
    monkeypatch.setattr(
        trading_bot,
        "_fresh_main_margin_market_catalog",
        lambda session, user_id: {"markets": [{"symbol": "BTCUSDT"}]},
    )
    market = {
        "symbol": "BTCUSDT", "ticker": "BTC-USD", "base_currency": "BTC",
        "market_active": True, "buy_enabled": True, "sell_enabled": True,
        "pool_status": "active", "max_leverage": "3",
        "daily_position_fee_rate": "0.0002",
    }
    monkeypatch.setattr(trading_bot, "available_nobitex_margin_symbols", lambda catalog: [market])
    session.add(TradingBotMainSettings(
        user_id=user.id,
        settings_json=json.dumps({
            "mode": "semi_auto", "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "100", "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3", "max_concurrent_positions": 2,
            "max_daily_trades": 5, "max_leverage": 3,
            "fee_rate": "0.0013", "slippage_rate": "0.0005",
            "symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"],
            "direction": "both", "analysis_risk_profile": "conservative",
            "move_stop_to_breakeven_after_tp1": True,
            "manual_approval_required": True,
        }),
    ))
    session.commit()

    monkeypatch.setattr(
        trading_bot,
        "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(
            amount_step=Decimal("0.001"), price_step=Decimal("0.1")
        ),
    )
    fake_book = SimpleNamespace(
        mid=Decimal("100"), best_bid=Decimal("99.9"), best_ask=Decimal("100.1"),
        bids=((Decimal("99.9"), Decimal("10")),),
        asks=((Decimal("100.1"), Decimal("10")),),
        spread_pct=Decimal("0.2"), observed_at=datetime.now(timezone.utc) - timedelta(seconds=book_age_seconds),
    )
    monkeypatch.setattr(
        trading_bot_paper_orderbook, "fetch_nobitex_paper_orderbook",
        lambda ticker, depth=20: fake_book,
    )
    depth_calls = []

    def fake_depth_fill(snapshot, *, side, quantity, limit_price=None):
        depth_calls.append((side, limit_price))
        complete = not (side == expected_exit_side and not exit_depth_complete)
        return SimpleNamespace(
            complete=complete,
            filled_quantity=Decimal(str(quantity)) if complete else Decimal("0"),
            average_price=(
                Decimal("100.1") if side == "buy" else Decimal("99.9")
            ) if complete else None,
            slippage_pct_vs_mid=Decimal("0.1") if complete else None,
            levels_consumed=1 if complete else 0,
        )

    monkeypatch.setattr(trading_bot_paper_orderbook, "simulate_depth_fill", fake_depth_fill)
    take_profit_levels = [
        {"label": f"TP{index}", "price": price}
        for index, price in enumerate(targets, start=1)
    ]
    monkeypatch.setattr(
        trading_bot_signal_provider,
        "analyze_bot_symbol",
        lambda *args, **kwargs: {
            "candidates": [{
                "ticker": "BTC-USD", "source": "nobitex", "market_type": "futures",
                "timeframe": "۱۵ دقیقه", "direction": direction,
                "risk_profile": "conservative", "strategy": "swing",
                "is_worthwhile": True, "timeframe_viable": True,
                "price": 100.0, "stop_loss": stop_loss,
                "take_profit": targets[0], "take_profit_levels": take_profit_levels,
                "execution_authorized": False,
            }],
        },
    )

    class ReadOnlyRiskClient:
        def list_wallets(self, wallet_type):
            return {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "250"}]}

        def list_positions(self, *, status="active", src_currency=None, dst_currency=None):
            if status == "past":
                return {"status": "ok", "positions": [], "hasNext": False}
            return {"status": "ok", "positions": [{"collateral": "50", "status": "Open"}], "hasNext": False}

        def get_delegation_limit(self, symbol):
            return {"status": "ok", "limits": {
                "buy": [{"leverage": "2", "limit": "500"}],
                "sell": [{"leverage": "2", "limit": "500"}],
            }}

        def get_open_order_count(self, trade_type):
            return 0

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda *args, **kwargs: ReadOnlyRiskClient(),
    )
    monkeypatch.setattr(trading_bot, "mark_nobitex_verified", lambda *args, **kwargs: None)

    response = client.post(
        "/trading-bot/main/risk-preview",
        json={
            "market_symbol": "BTCUSDT", "timeframe": "۱۵ دقیقه",
            "direction": direction, "leverage": 2,
        },
    )

    if book_age_seconds > 8:
        assert response.status_code == 409
        assert response.json()["detail"] == "main_orderbook_stale"
    elif not exit_depth_complete:
        assert response.status_code == 409
        assert response.json()["detail"] == "main_exit_orderbook_depth_insufficient"
    else:
        assert response.status_code == 200, response.text
        payload = response.json()
        risk = payload["risk_preview"]
        assert risk["risk_budget_usdt"] == "2.5"
        assert risk["quantity_currency"] == "BTC"
        assert Decimal(risk["quantity"]) % Decimal("0.001") == 0
        assert risk["exchange_quantity_precision_checked"] is True
        assert risk["exchange_price_precision_checked"] is True
        assert risk["exchange_amount_step"] == "0.001"
        assert risk["exchange_price_step"] == "0.1"
        assert risk["order_minimum_passed"] is True
        assert [row["label"] for row in risk["take_profit_estimates"]] == ["TP1", "TP2", "TP3"]
        assert risk["daily_loss_guard_checked"] is True
        assert risk["daily_realized_loss_usdt"] == "0"
        assert risk["daily_loss_limit_usdt"] == "30"
        assert risk["order_book_checked"] is True
        assert risk["entry_depth_checked"] is True
        assert risk["exit_depth_checked"] is True
        assert risk["entry_average_fill_price"] == (
            "100.1" if expected_entry_side == "buy" else "99.9"
        )
        assert risk["exit_average_fill_price"] == (
            "99.9" if expected_exit_side == "sell" else "100.1"
        )
        assert risk["entry_slippage_rate"] == "0.001"
        assert risk["entry_slippage_exceeds_setting"] is True
        assert risk["observed_exit_slippage_rate"] == "0"
        assert risk["orderbook_age_ms"] <= 8000
        assert risk["exit_slippage_rate"] == "0.0005"
        assert Decimal(risk["exit_depth_limit_price"]) == (
            Decimal(str(stop_loss)) * (
                Decimal("0.9995") if direction == "long" else Decimal("1.0005")
            )
        )
        assert risk["execution_authorized"] is False
        assert risk["final_risk_checked"] is True
        assert risk["ready_for_manual_review"] is True
        assert all(risk["final_risk_checks"].values())
        assert Decimal(risk["actual_max_depth_utilization_pct"]) <= Decimal("20")
        assert payload["market_daily_position_fee_rate"] == "0.0002"
        assert payload["live_order_submitted"] is False
        assert payload["funds_reserved"] is False
        exit_depth_calls = [
            limit for side, limit in depth_calls
            if side == expected_exit_side and limit is not None
        ]
        assert exit_depth_calls
    session.close()
    engine.dispose()
def test_main_risk_preview_rejects_candidate_that_disappeared(monkeypatch):
    from datetime import datetime, timezone
    from decimal import Decimal
    from types import SimpleNamespace
    from services import trading_bot_signal_provider, trading_bot_paper_orderbook, trading_bot_paper_market_data

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    # Keep this contract test independent of live Nobitex candle availability.
    monkeypatch.setattr(trading_bot_paper_market_data, "get_latest_closed_nobitex_candle", lambda *args, **kwargs: {"close": 100.0})
    monkeypatch.setattr(
        trading_bot, "_fresh_main_margin_market_catalog",
        lambda session, user_id: {"markets": [{"symbol": "BTCUSDT"}]},
    )
    monkeypatch.setattr(trading_bot, "available_nobitex_margin_symbols", lambda catalog: [{
        "symbol": "BTCUSDT", "ticker": "BTC-USD", "market_active": True,
        "buy_enabled": True, "sell_enabled": True, "max_leverage": "3",
    }])
    fresh_book = SimpleNamespace(
        mid=Decimal("100"), best_bid=Decimal("99.9"), best_ask=Decimal("100.1"),
        bids=((Decimal("99.9"), Decimal("10")),),
        asks=((Decimal("100.1"), Decimal("10")),),
        spread_pct=Decimal("0.2"), observed_at=datetime.now(timezone.utc),
    )
    monkeypatch.setattr(
        trading_bot_paper_orderbook, "fetch_nobitex_paper_orderbook",
        lambda ticker, depth=20: fresh_book,
    )
    session.add(TradingBotMainSettings(
        user_id=user.id,
        settings_json=json.dumps({
            "allocation_usdt": "1000", "max_margin_per_trade_usdt": "100",
            "risk_per_trade_pct": "1", "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2, "max_daily_trades": 5,
            "max_leverage": 3, "fee_rate": "0.0013", "slippage_rate": "0.0005",
            "symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"],
            "direction": "both", "analysis_risk_profile": "conservative",
            "manual_approval_required": True,
        }),
    ))
    session.commit()
    monkeypatch.setattr(trading_bot_signal_provider, "analyze_bot_symbol", lambda *args, **kwargs: {"candidates": []})

    response = client.post(
        "/trading-bot/main/risk-preview",
        json={"market_symbol": "BTCUSDT", "timeframe": "۱۵ دقیقه", "direction": "long", "leverage": 2},
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "main_candidate_no_longer_valid"
    session.close()
    engine.dispose()


def test_leverage_request_schemas_accept_half_steps_and_reject_quarter_steps():
    from pydantic import ValidationError

    assert trading_bot.MainAccountPreflightRequest(
        market_symbol="BTCUSDT", direction="long", leverage=2.5
    ).leverage == Decimal("2.5")
    assert trading_bot.MainRiskPreviewRequest(
        market_symbol="BTCUSDT", timeframe="۱۵ دقیقه", direction="long", leverage=2.5
    ).leverage == Decimal("2.5")
    assert trading_bot.PaperEntryRequest(
        market_symbol="BTCUSDT", timeframe="۱۵ دقیقه", leverage=2.5,
        idempotency_key="api-half-step-0001",
    ).leverage == Decimal("2.5")
    assert trading_bot.PaperRiskPreviewRequest(
        side="long", entry_price="100", stop_loss="95", leverage=2.5
    ).leverage == Decimal("2.5")

    with pytest.raises(ValidationError):
        trading_bot.PaperEntryRequest(
            market_symbol="BTCUSDT", timeframe="۱۵ دقیقه", leverage=2.25,
            idempotency_key="api-quarter-step-01",
        )

def test_main_settings_schema_accepts_half_step_leverage():
    from pydantic import ValidationError

    base = {
        "symbols": ["BTCUSDT"],
        "timeframes": ["۱۵ دقیقه"],
        "max_leverage": 2.5,
    }
    assert trading_bot.MainTradingSettingsRequest(**base).max_leverage == Decimal("2.5")
    with pytest.raises(ValidationError):
        trading_bot.MainTradingSettingsRequest(**{**base, "max_leverage": 2.25})



def test_main_order_prepare_returns_non_executable_review_draft(monkeypatch):
    from api.models import TradingBotMainOrder, TradingBotMainOrderEvent

    client, session, engine, user = build_test_client(monkeypatch)
    preview = {
        "candidate": {
            "price": "90000",
            "stop_loss": "88000",
            "take_profit_levels": [{"price": "92000"}],
            "timeframe": "15m",
            "direction": "long",
            "strategy": "swing",
            "risk_profile": "aggressive",
        },
        "account_preflight": {"account_preflight_passed": True},
        "risk_preview": {
            "quantity": "0.001",
            "quantity_currency": "BTC",
            "entry_average_fill_price": "90010",
            "entry_depth_checked": True,
            "exit_depth_checked": True,
            "final_risk_checked": True,
            "ready_for_manual_review": True,
            "execution_authorized": False,
            "live_order_submitted": False,
            "funds_reserved": False,
        },
    }
    monkeypatch.setattr(
        trading_bot, "preview_main_account_risk",
        lambda body, request, user, session: preview,
    )

    response = client.post(
        "/trading-bot/main/orders/prepare",
        headers={"Idempotency-Key": "api-review-key-0001"},
        json={
            "market_symbol": "BTCUSDT",
            "timeframe": "15m",
            "direction": "long",
            "leverage": "2.5",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "review_required"
    assert body["confirmation_available"] is False
    assert "confirmation_token" not in body
    assert body["execution_authorized"] is False
    assert body["live_order_submitted"] is False
    order = session.get(TradingBotMainOrder, body["order_id"])
    assert order is not None
    assert order.confirmation_hash is None
    assert order.confirmation_expires_at is None
    assert order.state == "review_required"
    event = session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).one()
    assert event.event_type == "risk_review_prepared"

    read_response = client.get(f"/trading-bot/main/orders/{order.id}")
    assert read_response.status_code == 200
    assert read_response.json()["state"] == "review_required"
    assert read_response.json()["confirmation_available"] is False
    assert "confirmation_hash" not in read_response.text

    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    confirm_response = client.post(
        f"/trading-bot/main/orders/{order.id}/confirm",
        json={"confirmation_token": "x" * 48},
    )
    assert confirm_response.status_code == 409
    assert confirm_response.json()["detail"] == "main_order_not_confirmable"
    session.refresh(order)
    assert order.state == "review_required"
    assert order.confirmation_hash is None
    assert session.query(TradingBotMainOrderEvent).filter_by(
        order_id=order.id, event_type="user_confirmation_received",
    ).count() == 0
    session.close()
    engine.dispose()



def test_main_order_reconcile_route_reads_exchange_and_persists_unique_position(monkeypatch):
    from api.models import TradingBotMainOrder

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    submitted_at = datetime.now(timezone.utc)
    session.add(TradingBotMainOrder(
        user_id=user.id,
        idempotency_key="api-recon-key-0001",
        client_reference="api-recon-ref-0001",
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="2.5",
        state="submitted",
        request_json="{}",
        entry_order_id=77,
        submitted_at=submitted_at,
    ))
    session.commit()
    order = session.exec(select(TradingBotMainOrder).where(
        TradingBotMainOrder.user_id == user.id,
        TradingBotMainOrder.entry_order_id == 77,
    )).one()
    created_at = submitted_at.isoformat()

    class FakeReadClient:
        def __init__(self):
            self.calls = []

        def get_order_by_id(self, order_id, *, src_currency, dst_currency):
            self.calls.append(("order", order_id))
            return {
                "id": order_id,
                "tradeType": "Margin",
                "type": "buy",
                "side": "open",
                "status": "Done",
                "amount": "0.01",
                "matchedAmount": "0.01",
                "leverage": "2.5",
                "created_at": created_at,
            }
        def list_positions(self, *, status, src_currency, dst_currency):
            self.calls.append((status, src_currency, dst_currency))
            if status == "active":
                return {"status": "ok", "positions": [{
                    "id": 501,
                    "srcCurrency": "btc",
                    "dstCurrency": "usdt",
                    "side": "buy",
                    "status": "Open",
                    "leverage": "2.5",
                    "createdAt": created_at,
                    "openedAt": created_at,
                }], "hasNext": False}
            return {"status": "ok", "positions": [], "hasNext": False}

    fake = FakeReadClient()
    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda session, user_id: fake,
    )

    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile")
    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "position_open_unprotected"
    assert payload["position_id"] == 501
    assert payload["execution_authorized"] is False
    assert payload["live_order_submitted"] is False
    assert payload["exit_protection_installed"] is False
    assert fake.calls == [
        ("order", 77),
        ("active", "btc", "usdt"),
        ("past", "btc", "usdt"),
    ]
    persisted = session.exec(select(TradingBotMainOrder).where(TradingBotMainOrder.id == order.id)).one()
    assert persisted.position_id == 501
    assert persisted.state == "position_open_unprotected"
    session.close()
    engine.dispose()


def test_main_order_reconcile_route_keeps_open_partial_entry_unassociated(monkeypatch):
    from api.models import TradingBotMainOrder

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    submitted_at = datetime.now(timezone.utc)
    session.add(TradingBotMainOrder(
        user_id=user.id,
        idempotency_key="api-recon-key-0003",
        client_reference="api-recon-ref-0003",
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="2.5",
        state="submitted",
        request_json="{}",
        entry_order_id=79,
        submitted_at=submitted_at,
    ))
    session.commit()
    order = session.exec(select(TradingBotMainOrder).where(
        TradingBotMainOrder.user_id == user.id,
        TradingBotMainOrder.entry_order_id == 79,
    )).one()
    created_at = submitted_at.isoformat()

    class FakeReadClient:
        def get_order_by_id(self, order_id, *, src_currency, dst_currency):
            return {
                "id": order_id, "tradeType": "Margin", "type": "buy", "side": "open",
                "status": "Active", "amount": "0.01", "matchedAmount": "0.004",
                "leverage": "2.5", "created_at": created_at,
            }
        def list_positions(self, *, status, src_currency, dst_currency):
            rows = [{
                "id": 701, "srcCurrency": "btc", "dstCurrency": "usdt", "side": "buy",
                "status": "Open", "leverage": "2.5", "createdAt": created_at,
            }] if status == "active" else []
            return {"status": "ok", "positions": rows, "hasNext": False}

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda session, user_id: FakeReadClient(),
    )
    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile")
    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "entry_order_remainder_open"
    assert payload["position_id"] is None
    assert payload["last_error_code"] == "entry_order_remainder_open"
    persisted = session.exec(select(TradingBotMainOrder).where(TradingBotMainOrder.id == order.id)).one()
    assert persisted.position_id is None
    assert persisted.state == "entry_order_remainder_open"
    session.close()
    engine.dispose()


def test_main_order_reconcile_route_records_ambiguous_position_without_guessing(monkeypatch):
    from api.models import TradingBotMainOrder

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    submitted_at = datetime.now(timezone.utc)
    session.add(TradingBotMainOrder(
        user_id=user.id,
        idempotency_key="api-recon-key-0002",
        client_reference="api-recon-ref-0002",
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="2.5",
        state="submitted",
        request_json="{}",
        entry_order_id=78,
        submitted_at=submitted_at,
    ))
    session.commit()
    order = session.exec(select(TradingBotMainOrder).where(
        TradingBotMainOrder.user_id == user.id,
        TradingBotMainOrder.entry_order_id == 78,
    )).one()
    created_at = submitted_at.isoformat()

    class FakeReadClient:
        def get_order_by_id(self, order_id, *, src_currency, dst_currency):
            return {
                "id": order_id, "tradeType": "Margin", "type": "buy", "side": "open",
                "status": "Done", "amount": "0.01", "matchedAmount": "0.01",
                "leverage": "2.5", "created_at": created_at,
            }
        def list_positions(self, *, status, src_currency, dst_currency):
            if status == "active":
                rows = [{
                    "id": 601, "srcCurrency": "btc", "dstCurrency": "usdt", "side": "buy",
                    "status": "Open", "leverage": "2.5", "createdAt": created_at,
                }]
            else:
                rows = [{
                    "id": 602, "srcCurrency": "btc", "dstCurrency": "usdt", "side": "buy",
                    "status": "Closed", "leverage": "2.5", "createdAt": created_at,
                }]
            return {"status": "ok", "positions": rows, "hasNext": False}

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda session, user_id: FakeReadClient(),
    )
    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile")
    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "reconciliation_required"
    assert payload["position_id"] is None
    assert payload["last_error_code"] == "position_match_ambiguous"
    persisted = session.exec(select(TradingBotMainOrder).where(TradingBotMainOrder.id == order.id)).one()
    assert persisted.position_id is None
    session.close()
    engine.dispose()

def _create_main_oco_reconciliation_order(session, user_id):
    from api.models import TradingBotMainOrder

    pairs = [
        {
            "target": "TP1", "amount": "0.5", "take_profit_price": "102",
            "stop_price": "98", "stop_limit_price": "97", "close_side": "sell",
            "state": "active", "exchange_order_ids": [9101, 9102],
        },
        {
            "target": "TP2", "amount": "0.3", "take_profit_price": "104",
            "stop_price": "98", "stop_limit_price": "97", "close_side": "sell",
            "state": "active", "exchange_order_ids": [9201, 9202],
        },
        {
            "target": "TP3", "amount": "0.2", "take_profit_price": "106",
            "stop_price": "98", "stop_limit_price": "97", "close_side": "sell",
            "state": "active", "exchange_order_ids": [9301, 9302],
        },
    ]
    order = TradingBotMainOrder(
        user_id=user_id,
        idempotency_key="api-oco-recon-key-0001",
        client_reference="api-oco-recon-ref-0001",
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="2.5",
        state="protection_installing",
        request_json="{}",
        position_id=501,
        exit_orders_json=json.dumps(pairs),
    )
    session.add(order)
    session.commit()
    session.refresh(order)
    return order


def _main_oco_order_snapshots():
    return {
        9101: {"id": 9101, "tradeType": "Margin", "pairId": 9102, "type": "sell", "execution": "Limit", "status": "Active", "amount": "0.5", "price": "102"},
        9102: {"id": 9102, "tradeType": "Margin", "pairId": 9101, "type": "sell", "execution": "StopLimit", "status": "Inactive", "amount": "0.5", "price": "97", "param1": "98"},
        9201: {"id": 9201, "tradeType": "Margin", "pairId": 9202, "type": "sell", "execution": "Limit", "status": "Active", "amount": "0.3", "price": "104"},
        9202: {"id": 9202, "tradeType": "Margin", "pairId": 9201, "type": "sell", "execution": "StopLimit", "status": "Inactive", "amount": "0.3", "price": "97", "param1": "98"},
        9301: {"id": 9301, "tradeType": "Margin", "pairId": 9302, "type": "sell", "execution": "Limit", "status": "Active", "amount": "0.2", "price": "106"},
        9302: {"id": 9302, "tradeType": "Margin", "pairId": 9301, "type": "sell", "execution": "StopLimit", "status": "Inactive", "amount": "0.2", "price": "97", "param1": "98"},
    }


def test_main_oco_reconcile_route_reads_all_six_orders_and_verifies_position(monkeypatch):
    from api.models import TradingBotMainOrder

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    order = _create_main_oco_reconciliation_order(session, user.id)

    class FakeReadClient:
        def __init__(self):
            self.calls = []
            self.snapshots = _main_oco_order_snapshots()

        def get_order_by_id(self, order_id, *, src_currency, dst_currency):
            self.calls.append(("order", order_id, src_currency, dst_currency))
            assert src_currency == "btc" and dst_currency == "usdt"
            return self.snapshots[order_id]

        def get_position_status(self, position_id):
            self.calls.append(("position", position_id))
            return {
                "status": "ok",
                "position": {
                    "id": position_id,
                    "srcCurrency": "btc",
                    "dstCurrency": "usdt",
                    "side": "buy",
                    "status": "Open",
                    "liability": "1",
                    "liabilityInOrder": "1",
                    "assetInOrder": "0",
                    "totalAsset": "150",
                },
            }

    fake = FakeReadClient()
    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda db, user_id: fake,
    )

    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile-oco")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["state"] == "protection_active"
    assert payload["pair_outcomes"] == {"TP1": "active", "TP2": "active", "TP3": "active"}
    assert payload["position_verification"]["verified"] is True
    assert payload["position_verification"]["details"]["remaining_liability"] == "0"
    assert payload["execution_authorized"] is False
    assert payload["live_order_submitted"] is False
    assert payload["orders_submitted"] is False
    assert len([call for call in fake.calls if call[0] == "order"]) == 6
    assert fake.calls[-1] == ("position", 501)

    persisted = session.exec(select(TradingBotMainOrder).where(
        TradingBotMainOrder.id == order.id,
    )).one()
    assert persisted.state == "protection_active"
    session.close()
    engine.dispose()


def test_main_oco_reconcile_route_keeps_parent_unresolved_when_position_reservation_disagrees(monkeypatch):
    from api.models import TradingBotMainOrder

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    order = _create_main_oco_reconciliation_order(session, user.id)

    class FakeReadClient:
        def get_order_by_id(self, order_id, *, src_currency, dst_currency):
            return _main_oco_order_snapshots()[order_id]

        def get_position_status(self, position_id):
            return {
                "status": "ok",
                "position": {
                    "id": position_id,
                    "srcCurrency": "btc",
                    "dstCurrency": "usdt",
                    "side": "buy",
                    "status": "Open",
                    "liability": "1",
                    "liabilityInOrder": "0.9",
                    "assetInOrder": "0",
                    "totalAsset": "150",
                },
            }

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda db, user_id: FakeReadClient(),
    )

    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile-oco")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["state"] == "reconciliation_required"
    assert payload["position_verification"]["verified"] is False
    assert payload["position_verification"]["error_code"] == "oco_position_liability_reservation_mismatch"
    assert payload["execution_authorized"] is False

    persisted = session.exec(select(TradingBotMainOrder).where(
        TradingBotMainOrder.id == order.id,
    )).one()
    assert persisted.state == "reconciliation_required"
    assert persisted.last_error_code == "oco_position_liability_reservation_mismatch"
    session.close()
    engine.dispose()

def test_main_oco_reconcile_route_rejects_incomplete_ids_before_exchange_access(monkeypatch):
    from api.models import TradingBotMainOrder

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    order = _create_main_oco_reconciliation_order(session, user.id)
    pairs = json.loads(order.exit_orders_json)
    pairs[1]["exchange_order_ids"] = [9201]
    order.exit_orders_json = json.dumps(pairs)
    session.add(order)
    session.commit()

    def unexpected_exchange_access(*args, **kwargs):
        raise AssertionError("incomplete persisted OCO IDs must fail before any exchange request")

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        unexpected_exchange_access,
    )

    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile-oco")
    assert response.status_code == 409
    assert response.json()["detail"] == "oco_pair_ids_unavailable"
    session.close()
    engine.dispose()




def test_main_oco_reconcile_route_fails_closed_on_read_error_without_partial_persistence(monkeypatch):
    from api.models import TradingBotMainOrder, TradingBotMainOrderEvent
    from services.nobitex_api_key_client import NobitexApiKeyError

    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    order = _create_main_oco_reconciliation_order(session, user.id)
    before_events = session.exec(
        select(TradingBotMainOrderEvent).where(TradingBotMainOrderEvent.order_id == order.id)
    ).all()

    class FailingReadClient:
        def __init__(self):
            self.read_ids = []

        def get_order_by_id(self, order_id, *, src_currency, dst_currency):
            self.read_ids.append(order_id)
            if order_id == 9202:
                raise NobitexApiKeyError("nobitex_read_timeout")
            return _main_oco_order_snapshots()[order_id]

        def get_position_status(self, position_id):
            raise AssertionError("position lookup must not follow a failed order read")

    fake = FailingReadClient()
    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        lambda db, user_id: fake,
    )

    response = client.post(f"/trading-bot/main/orders/{order.id}/reconcile-oco")
    assert response.status_code == 502
    assert response.json()["detail"] == "nobitex_read_timeout"
    assert fake.read_ids == [9101, 9102, 9201, 9202]

    persisted = session.exec(
        select(TradingBotMainOrder).where(TradingBotMainOrder.id == order.id)
    ).one()
    after_events = session.exec(
        select(TradingBotMainOrderEvent).where(TradingBotMainOrderEvent.order_id == order.id)
    ).all()
    assert persisted.state == "protection_installing"
    assert len(after_events) == len(before_events)
    session.close()
    engine.dispose()


def test_main_oco_reconcile_route_isolated_from_other_users_orders(monkeypatch):
    client, session, engine, user = build_test_client(monkeypatch)
    monkeypatch.setattr(trading_bot, "rate_limit_user", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    other_user = User(id=404, phone="09120000004", is_active=True, is_admin=False)
    session.add(other_user)
    session.commit()
    foreign_order = _create_main_oco_reconciliation_order(session, other_user.id)

    def unexpected_exchange_access(*args, **kwargs):
        raise AssertionError("cross-user order lookup must stop before exchange access")

    monkeypatch.setattr(
        trading_bot, "build_exchange_client_for_user",
        unexpected_exchange_access,
    )
    response = client.post(f"/trading-bot/main/orders/{foreign_order.id}/reconcile-oco")
    assert response.status_code == 404
    assert response.json()["detail"] == "main_order_not_found"
    session.close()
    engine.dispose()
