from decimal import Decimal
from services.trading_bot_paper_persistence import create_paper_session as _create_paper_session
from tests.test_trading_bot_api import build_test_client


def create_paper_session(db, **kwargs):
    config = dict(kwargs.pop("config", {}) or {})
    config["paper_execution_costs"] = {
        "cost_source": "user_estimate",
        "user_confirmed": True,
        "fee_rate": "0.0013",
        "exit_slippage_rate": "0.0005",
    }
    return _create_paper_session(db, config=config, **kwargs)


def allow_requests(monkeypatch):
    from api.routers import trading_bot
    monkeypatch.setattr(trading_bot, "rate_limit", lambda *args, **kwargs: None)
    monkeypatch.setattr(trading_bot, "rate_limit_for", lambda *args, **kwargs: None)
    # These tests cover role-specific risk policy, not the separate add-on entitlement gate.
    monkeypatch.setattr(trading_bot, "get_current_bot_subscription", lambda *args, **kwargs: object())


def settings_payload(**updates):
    return {
        "risk_profile": "conservative",
        "allocation_usdt": "700",
        "max_margin_per_trade_usdt": "100",
        "risk_per_trade_pct": "1",
        "max_daily_loss_pct": "3",
        "max_concurrent_positions": 2,
        "max_daily_trades": 10,
        "max_leverage": 3,
        "risk_disclaimer_accepted": True,
        **updates,
    }


def test_risk_settings_defaults_are_safe_and_tenant_scoped(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    paper = create_paper_session(db, user_id=user.id, initial_equity="1000")
    response = client.get("/trading-bot/paper/risk-settings")
    assert response.status_code == 200
    payload = response.json()
    assert payload["session_id"] == paper.id
    assert payload["risk_settings"]["max_leverage"] == 3
    assert payload["risk_settings"]["risk_per_trade_pct"] == "1"
    assert payload["risk_settings"]["max_concurrent_positions"] == 2
    assert payload["risk_settings"]["max_daily_trades"] == 20
    assert payload["max_allowed_concurrent_positions"] == 10
    assert payload["max_allowed_daily_trades"] == 20
    assert payload["risk_settings"]["enabled"] is False
    assert payload["persisted"] is False
    assert payload["automation_enabled"] is False
    assert payload["execution_authorized"] is False
    db.close()
    engine.dispose()


def test_user_can_save_and_read_paper_risk_settings(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    saved = client.put("/trading-bot/paper/risk-settings", json=settings_payload())
    assert saved.status_code == 200, saved.text
    assert saved.json()["risk_settings"]["allocation_usdt"] == "700"
    assert saved.json()["execution_authorized"] is False
    assert saved.json()["automation_enabled"] is False
    fetched = client.get("/trading-bot/paper/risk-settings")
    assert fetched.status_code == 200
    assert Decimal(fetched.json()["risk_settings"]["max_margin_per_trade_usdt"]) == Decimal("100")
    assert fetched.json()["persisted"] is True

    import json
    from sqlmodel import select
    from api.models import TradingBotPaperEvent

    audit = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.event_type == "risk_settings_updated",
        )
    ).one()
    audit_payload = json.loads(audit.payload_json)
    assert audit_payload["risk_settings"]["max_concurrent_positions"] == 2
    assert audit_payload["execution_authorized"] is False
    db.close()
    engine.dispose()


def test_risk_settings_reject_excess_capital_and_unsupported_leverage(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    too_much = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(allocation_usdt="1001"),
    )
    assert too_much.status_code == 422
    too_high = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(max_leverage=4),
    )
    assert too_high.status_code == 422
    db.close()
    engine.dispose()


def test_position_size_preview_never_creates_position_or_authorizes_execution(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    saved = client.put("/trading-bot/paper/risk-settings", json=settings_payload())
    assert saved.status_code == 200
    preview = client.post(
        "/trading-bot/paper/risk-preview",
        json={"side": "long", "entry_price": "100", "stop_loss": "95", "leverage": 3},
    )
    assert preview.status_code == 200, preview.text
    result = preview.json()["preview"]
    assert result["position_created"] is False
    assert result["execution_ready"] is False
    assert result["execution_authorized"] is False
    assert float(result["margin_required_usdt"]) <= 100
    assert Decimal(result["estimated_total_cost_usdt"]) > 0
    assert Decimal(result["estimated_stop_loss_usdt"]) <= Decimal(result["risk_budget_usdt"])
    assert Decimal(result["risk_budget_utilization_pct"]) <= Decimal("100")
    db.close()
    engine.dispose()


def test_position_size_preview_accepts_scientific_notation_prices(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    client.put("/trading-bot/paper/risk-settings", json=settings_payload())
    response = client.post(
        "/trading-bot/paper/risk-preview",
        json={"side": "long", "entry_price": "1e-8", "stop_loss": "9e-9", "leverage": 3},
    )
    assert response.status_code == 200, response.text
    assert response.json()["preview"]["position_created"] is False
    db.close()
    engine.dispose()


def test_position_size_preview_rejects_invalid_stop_geometry(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    client.put("/trading-bot/paper/risk-settings", json=settings_payload())
    response = client.post(
        "/trading-bot/paper/risk-preview",
        json={"side": "long", "entry_price": "100", "stop_loss": "105", "leverage": 3},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "stop_loss_geometry_invalid"
    db.close()
    engine.dispose()


def test_position_preview_rejects_leverage_above_saved_policy(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    client.put("/trading-bot/paper/risk-settings", json=settings_payload())
    response = client.post(
        "/trading-bot/paper/risk-preview",
        json={"side": "long", "entry_price": "100", "stop_loss": "95", "leverage": 4},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "requested_leverage_exceeds_user_limit"
    db.close()
    engine.dispose()


def test_risk_settings_require_active_session(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    response = client.get("/trading-bot/paper/risk-settings")
    assert response.status_code == 409
    assert response.json()["detail"] == "active_paper_session_required"
    db.close()
    engine.dispose()


def test_auto_entry_and_kill_switch_changes_are_audited(monkeypatch):
    import json
    from sqlmodel import select
    from api.models import TradingBotPaperEvent

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")

    auto_entry = client.put(
        "/trading-bot/paper/auto-entry",
        json={"active": False},
    )
    assert auto_entry.status_code == 200
    kill_switch = client.put(
        "/trading-bot/paper/kill-switch",
        json={"active": True},
    )
    assert kill_switch.status_code == 200

    events = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.event_type.in_([
                "paper_auto_entry_toggled",
                "paper_kill_switch_toggled",
            ]),
        )
    ).all()
    payloads = {event.event_type: json.loads(event.payload_json) for event in events}
    assert payloads["paper_auto_entry_toggled"]["active"] is False
    assert payloads["paper_kill_switch_toggled"]["active"] is True
    assert payloads["paper_kill_switch_toggled"]["execution_authorized"] is False
    db.close()
    engine.dispose()



def test_api_persists_margin_percentage_and_enforces_five_position_cap(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    user.is_admin = False
    db.add(user)
    db.commit()
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    saved = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(
            allocation_usdt="700",
            max_margin_per_trade_pct="10",
            max_concurrent_positions=2,
        ),
    )
    assert saved.status_code == 200, saved.text
    settings = saved.json()["risk_settings"]
    assert settings["max_margin_per_trade_pct"] == "10"
    assert Decimal(settings["max_margin_per_trade_usdt"]) == Decimal("70")

    accepted = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(max_concurrent_positions=5, risk_per_trade_pct="0.5"),
    )
    assert accepted.status_code == 200, accepted.text
    rejected = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(max_concurrent_positions=6),
    )
    assert rejected.status_code == 422
    db.close()
    engine.dispose()

def test_admin_can_configure_ten_concurrent_positions_and_twenty_daily_entries(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    saved = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(
            max_concurrent_positions=10,
            max_daily_trades=20,
            risk_per_trade_pct="0.3",
        ),
    )
    assert saved.status_code == 200, saved.text
    payload = saved.json()
    assert payload["risk_settings"]["max_concurrent_positions"] == 10
    assert payload["risk_settings"]["max_daily_trades"] == 20
    assert payload["max_allowed_concurrent_positions"] == 10
    assert payload["max_allowed_daily_trades"] == 20
    db.close()
    engine.dispose()


def test_regular_user_is_limited_to_ten_daily_entries(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    user.is_admin = False
    db.add(user)
    db.commit()
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    accepted = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(max_daily_trades=10),
    )
    assert accepted.status_code == 200, accepted.text
    rejected = client.put(
        "/trading-bot/paper/risk-settings",
        json=settings_payload(max_daily_trades=11),
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"] == "daily_trade_limit_out_of_range"
    db.close()
    engine.dispose()

def test_regular_user_defaults_to_ten_daily_entries_and_five_position_cap(monkeypatch):
    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    user.is_admin = False
    db.add(user)
    db.commit()
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    response = client.get("/trading-bot/paper/risk-settings")
    assert response.status_code == 200
    payload = response.json()
    assert payload["risk_settings"]["max_daily_trades"] == 10
    assert payload["max_allowed_concurrent_positions"] == 5
    assert payload["max_allowed_daily_trades"] == 10
    db.close()
    engine.dispose()




def test_position_size_preview_uses_market_specific_leverage_cap(monkeypatch):
    from api.routers import trading_bot

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    high = settings_payload(
        risk_profile="high_leverage",
        max_leverage=10,
        risk_acknowledged=True,
    )
    saved = client.put("/trading-bot/paper/risk-settings", json=high)
    assert saved.status_code == 200, saved.text
    monkeypatch.setattr(
        trading_bot, "_margin_market_catalog_for_user",
        lambda *args, **kwargs: {"markets": [{
            "symbol": "BTCUSDT",
            "market_active": True,
            "max_leverage": "5",
            "buy_enabled": True,
            "sell_enabled": True,
        }]},
    )
    from types import SimpleNamespace
    monkeypatch.setattr(
        trading_bot, "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(min_notional=Decimal("11")),
    )
    preview = client.post(
        "/trading-bot/paper/risk-preview",
        json={
            "market_symbol": "BTCUSDT",
            "side": "long",
            "entry_price": "100",
            "stop_loss": "95",
            "leverage": 10,
        },
    )
    assert preview.status_code == 200, preview.text
    result = preview.json()["preview"]
    assert result["requested_leverage"] == 10
    assert result["effective_leverage"] == 5
    assert result["market_max_leverage"] == "5"
    assert result["personal_limits_checked"] is False
    assert Decimal(result["margin_required_usdt"]) <= Decimal("100")
    db.close()
    engine.dispose()


def test_position_size_preview_uses_read_account_delegation_leverage(monkeypatch):
    from types import SimpleNamespace
    from api.routers import trading_bot

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    high = settings_payload(
        risk_profile="high_leverage",
        max_leverage=10,
        risk_acknowledged=True,
    )
    client.put("/trading-bot/paper/risk-settings", json=high)
    monkeypatch.setattr(
        trading_bot, "_margin_market_catalog_for_user",
        lambda *args, **kwargs: {"markets": [{
            "symbol": "BTCUSDT",
            "market_active": True,
            "max_leverage": "10",
            "buy_enabled": True,
            "sell_enabled": True,
        }]},
    )
    monkeypatch.setattr(
        trading_bot, "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(min_notional=Decimal("11")),
    )
    monkeypatch.setattr(
        trading_bot, "get_nobitex_credential",
        lambda *args, **kwargs: SimpleNamespace(status="active"),
    )
    class ReadClient:
        def get_delegation_limit(self, symbol):
            assert symbol == "BTCUSDT"
            return {"status": "ok", "limits": {
                "buy": [{"leverage": "5", "limit": "10000"}],
                "sell": [{"leverage": "5", "limit": "10"}],
            }}
    monkeypatch.setattr(trading_bot, "build_exchange_client_for_user", lambda *args, **kwargs: ReadClient())
    preview = client.post(
        "/trading-bot/paper/risk-preview",
        json={
            "market_symbol": "BTCUSDT",
            "side": "long",
            "entry_price": "100",
            "stop_loss": "95",
            "leverage": 10,
        },
    )
    assert preview.status_code == 200, preview.text
    result = preview.json()["preview"]
    assert result["effective_leverage"] == 5
    assert result["personal_limits_checked"] is True
    assert result["delegation_limit"] == "10000"
    db.close()
    engine.dispose()


def test_position_size_preview_uses_observed_margin_minimum_not_generic_spot_reference(monkeypatch):
    from types import SimpleNamespace
    from api.routers import trading_bot

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(db, user_id=user.id, initial_equity="1000")
    small = settings_payload(
        risk_profile="high_leverage",
        allocation_usdt="1",
        max_margin_per_trade_usdt="1",
        max_leverage=10,
        risk_acknowledged=True,
    )
    saved = client.put("/trading-bot/paper/risk-settings", json=small)
    assert saved.status_code == 200, saved.text
    monkeypatch.setattr(
        trading_bot, "_margin_market_catalog_for_user",
        lambda *args, **kwargs: {"markets": [{
            "symbol": "BTCUSDT", "market_active": True,
            "max_leverage": "10", "buy_enabled": True, "sell_enabled": True,
        }]},
    )
    monkeypatch.setattr(
        trading_bot, "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(min_notional=Decimal("11")),
    )
    response = client.post(
        "/trading-bot/paper/risk-preview",
        json={
            "market_symbol": "BTCUSDT", "side": "long",
            "entry_price": "100", "stop_loss": "95", "leverage": 10,
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()["preview"]
    assert Decimal(result["margin_required_usdt"]) == Decimal("1")
    assert Decimal(result["notional_usdt"]) == Decimal("10")
    assert result["market_rules_checked"] is True
    assert result["options_min_order_reference_usdt"] == "11"
    assert result["market_minimum_enforced"] is True
    assert result["market_minimum_status"] == "user_observed_ui_rule"
    assert result["margin_min_notional_usdt"] == "0.5"
    assert result["min_order_notional_usdt"] == "0.5"
    assert result["order_minimum_passed"] is True
    assert Decimal(result["minimum_shortfall_usdt"]) == Decimal("0")
    db.close()
    engine.dispose()


def test_risk_preview_uses_half_usdt_notional_minimum_independent_of_leverage(monkeypatch):
    from types import SimpleNamespace
    from api.routers import trading_bot

    client, db, engine, user = build_test_client(monkeypatch)
    allow_requests(monkeypatch)
    create_paper_session(
        db, user_id=user.id, initial_equity="1000",
        config={"risk_settings": settings_payload(
            allocation_usdt="1", max_margin_per_trade_usdt="0.25", max_leverage=2,
        )},
    )
    monkeypatch.setattr(
        trading_bot, "_margin_market_catalog_for_user",
        lambda *args, **kwargs: {"markets": [{
            "symbol": "BTCUSDT", "market_active": True,
            "max_leverage": "5", "buy_enabled": True, "sell_enabled": True,
        }]},
    )
    monkeypatch.setattr(
        trading_bot, "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(min_notional=Decimal("11")),
    )
    response = client.post(
        "/trading-bot/paper/risk-preview",
        json={
            "market_symbol": "BTCUSDT", "side": "long",
            "entry_price": "100", "stop_loss": "95", "leverage": 2,
        },
    )
    assert response.status_code == 200, response.text
    preview = response.json()["preview"]
    assert Decimal(preview["notional_usdt"]) == Decimal("0.5")
    assert Decimal(preview["margin_required_usdt"]) == Decimal("0.25")
    assert preview["margin_min_notional_usdt"] == "0.5"
    assert preview["order_minimum_passed"] is True
    assert preview["options_min_order_reference_usdt"] == "11"
    assert preview["margin_calculation"] == "notional_divided_by_effective_leverage"
    assert preview["margin_includes_entry_fee"] is False

    one_x_settings = settings_payload(
        allocation_usdt="1", max_margin_per_trade_usdt="0.5", max_leverage=2,
    )
    saved = client.put("/trading-bot/paper/risk-settings", json=one_x_settings)
    assert saved.status_code == 200, saved.text
    one_x_response = client.post(
        "/trading-bot/paper/risk-preview",
        json={
            "market_symbol": "BTCUSDT", "side": "long",
            "entry_price": "100", "stop_loss": "95", "leverage": 1,
        },
    )
    assert one_x_response.status_code == 200, one_x_response.text
    one_x = one_x_response.json()["preview"]
    assert Decimal(one_x["notional_usdt"]) == Decimal("0.5")
    assert Decimal(one_x["margin_required_usdt"]) == Decimal("0.5")
    assert one_x["order_minimum_passed"] is True

    below_floor_settings = settings_payload(
        allocation_usdt="1", max_margin_per_trade_usdt="0.2", max_leverage=2,
    )
    saved = client.put("/trading-bot/paper/risk-settings", json=below_floor_settings)
    assert saved.status_code == 200, saved.text
    below_response = client.post(
        "/trading-bot/paper/risk-preview",
        json={
            "market_symbol": "BTCUSDT", "side": "long",
            "entry_price": "100", "stop_loss": "95", "leverage": 2,
        },
    )
    assert below_response.status_code == 200, below_response.text
    below = below_response.json()["preview"]
    assert Decimal(below["notional_usdt"]) == Decimal("0.4")
    assert Decimal(below["margin_required_usdt"]) == Decimal("0.2")
    assert below["order_minimum_passed"] is False
    assert Decimal(below["minimum_shortfall_usdt"]) == Decimal("0.1")
    db.close()
    engine.dispose()
