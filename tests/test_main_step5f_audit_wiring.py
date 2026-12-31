from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.deps import get_current_user_detached
from api.routers.trading_bot import require_bot_subscription, router as trading_bot_router
from services.nobitex_api_key_client import NobitexApiKeyError
from services.trading_bot_main_audit_log import build_main_audit_event
from services.trading_bot_main_orchestrator import (
    MainManualGatePolicy,
    recover_position_after_restart,
    run_manual_entry_cycle,
)


def _base_preflight_kwargs(now: datetime) -> dict:
    return {
        "market": {
            "symbol": "BTCUSDT",
            "market_active": True,
            "pool_status": "active",
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "5",
        },
        "direction": "long",
        "leverage": "2",
        "settings": {
            "symbols": ["BTCUSDT"],
            "direction": "both",
            "max_leverage": "3",
            "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "300",
            "max_concurrent_positions": 2,
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "fee_rate": "0.0013",
        },
        "margin_wallet_payload": {
            "status": "ok",
            "wallets": [{"currency": "usdt", "activeBalance": "500"}],
        },
        "positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "past_positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "delegation_payload": {
            "status": "ok",
            "limits": {"buy": [{"leverage": "2", "limit": "1000"}]},
        },
        "open_margin_orders": 0,
        "now": now,
    }


def _valid_order_book(now: datetime, **overrides) -> dict:
    data = {
        "observed_at": (now - timedelta(seconds=2)).isoformat(),
        "best_bid": "100",
        "best_ask": "100.1",
        "top_liquidity_usdt": "500",
    }
    data.update(overrides)
    return data


def _valid_risk_estimate(**overrides) -> dict:
    data = {
        "entry_price": "100",
        "stop_loss_price": "98",
        "notional_usdt": "200",
        "required_margin_usdt": "100",
        "fee_rate_per_side": "0.0013",
    }
    data.update(overrides)
    return data


def _valid_preflight_kwargs(now: datetime, **order_book_overrides) -> dict:
    kwargs = _base_preflight_kwargs(now)
    kwargs["order_book_snapshot"] = _valid_order_book(now, **order_book_overrides)
    kwargs["risk_estimate"] = _valid_risk_estimate()
    return kwargs


def _valid_oco_plan_kwargs(**overrides) -> dict:
    data = {
        "side": "long",
        "position_liability": "1.00000000",
        "current_price": "100",
        "stop_price": "95",
        "take_profit_prices": ["105", "110", "115"],
        "amount_step": "0.00000001",
        "price_step": "0.01",
        "min_notional": "0.5",
        "stop_limit_slippage_rate": "0.001",
    }
    data.update(overrides)
    return data


def _entry_order(now: datetime, **overrides) -> dict:
    return {
        "id": 7001,
        "tradeType": "Margin",
        "type": "buy",
        "side": "open",
        "status": "Done",
        "srcCurrency": "Bitcoin",
        "dstCurrency": "Tether",
        "amount": "0.01000000",
        "matchedAmount": "0.01000000",
        "leverage": "2.5",
        "created_at": (now + timedelta(milliseconds=100)).isoformat(),
        **overrides,
    }


def _entry_position(now: datetime, **overrides) -> dict:
    return {
        "id": 9901,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "status": "Open",
        "leverage": "2.5",
        "createdAt": (now + timedelta(milliseconds=200)).isoformat(),
        "openedAt": (now + timedelta(seconds=2)).isoformat(),
        "delegatedAmount": "0.01",
        "liability": "1",
        "liabilityInOrder": "0",
        "assetInOrder": "0",
        "totalAsset": "150",
        **overrides,
    }


def _persisted_oco_pairs() -> list[dict]:
    return [
        {"target": "TP1", "amount": "0.5", "take_profit_price": "102", "stop_limit_price": "97"},
        {"target": "TP2", "amount": "0.3", "take_profit_price": "104", "stop_limit_price": "97"},
        {"target": "TP3", "amount": "0.2", "take_profit_price": "106", "stop_limit_price": "97"},
    ]


def _position_snapshot(**overrides) -> dict:
    return {
        "id": 9901,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "status": "Open",
        "liability": "1",
        "liabilityInOrder": "1",
        "assetInOrder": "0",
        "totalAsset": "150",
        **overrides,
    }


def _allowed_test_policy(**overrides) -> MainManualGatePolicy:
    data = {
        "execution_authorized": True,
        "live_orders_enabled": True,
        "manual_approval_required": True,
        "withdrawals_enabled": False,
        "mode": "semi_auto",
        "allowed_user_ids": frozenset({"owner-1"}),
        "allowed_symbols": frozenset({"BTCUSDT"}),
        "max_margin_per_order": Decimal("250"),
    }
    data.update(overrides)
    return MainManualGatePolicy(**data)


def _event_types(result: dict) -> list[str]:
    return [e["event_type"] for e in result.get("audit_events", [])]


def test_dry_run_emits_gate_oco_and_preview_audit_events() -> None:
    now = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)
    result = run_manual_entry_cycle(
        policy=MainManualGatePolicy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=True,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
    )

    assert result["status"] == "dry_run_ready"
    assert result["order_submitted"] is False
    types = _event_types(result)
    assert types == ["gate_evaluated", "oco_plan_created", "dry_run_previewed"]
    oco_event = result["audit_events"][1]
    assert oco_event["metadata"]["leg_count"] == 3
    preview_event = result["audit_events"][2]
    assert preview_event["status"] == "dry_run_ready"
    assert preview_event["blocker"] == "execution_not_authorized"


def test_preflight_blocked_emits_audit_event() -> None:
    now = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)
    stale_ts = (now - timedelta(seconds=60)).isoformat()
    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now, observed_at=stale_ts),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
    )

    assert result["status"] == "preflight_blocked"
    assert result["order_submitted"] is False
    assert _event_types(result) == ["preflight_blocked"]
    ev = result["audit_events"][0]
    assert ev["status"] == "preflight_blocked"
    assert bool(ev["blocker"])


def test_canceled_unfilled_and_remainder_open_emit_audit_events() -> None:
    now = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)

    canceled = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda oid: _entry_order(
            now,
            id=oid,
            status="Canceled",
            matchedAmount="0",
        ),
        fetch_positions_fn=lambda: [],
        submitted_at=now,
    )
    assert canceled["status"] == "entry_canceled_unfilled"
    assert "entry_canceled_unfilled" in _event_types(canceled)

    remainder = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda oid: _entry_order(
            now,
            id=oid,
            status="Active",
            amount="0.02000000",
            matchedAmount="0.01000000",
        ),
        fetch_positions_fn=lambda: [_entry_position(now)],
        submitted_at=now,
    )
    assert remainder["status"] == "entry_order_remainder_open"
    assert "entry_remainder_open" in _event_types(remainder)


def test_ambiguous_entry_emits_audit_event_without_retry() -> None:
    now = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)
    calls = 0

    def _timeout_submit() -> dict:
        nonlocal calls
        calls += 1
        raise NobitexApiKeyError("nobitex_request_timeout")

    result = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=_timeout_submit,
        fetch_order_fn=lambda oid: _entry_order(now, id=oid),
        fetch_positions_fn=lambda: [_entry_position(now)],
        submitted_at=now,
    )

    assert calls == 1
    assert result["status"] == "ambiguous_entry_halted"
    assert "ambiguous_entry_halted" in _event_types(result)
    amb = [e for e in result["audit_events"] if e["event_type"] == "ambiguous_entry_halted"][0]
    assert amb["blocker"] == "nobitex_request_timeout"


def _oco_pair_response(leg: dict, index: int) -> dict:
    tp_id = 8200 + index * 2
    sl_id = tp_id + 1
    return {
        "status": "ok",
        "orders": [
            {"id": tp_id, "pairId": sl_id, "type": "sell", "execution": "Limit", "status": "Active", "amount": leg["amount"], "price": leg["price"]},
            {"id": sl_id, "pairId": tp_id, "type": "sell", "execution": "StopLimit", "status": "Active", "amount": leg["amount"], "price": leg["stopLimitPrice"], "param1": leg["stopPrice"]},
        ],
    }


def test_oco_leg_failed_and_position_protected_emit_audit_events() -> None:
    now = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)

    leg_calls = 0
    reserved_liability = Decimal("0")

    def _fetch_positions() -> list[dict]:
        return [_entry_position(now, liabilityInOrder=format(reserved_liability, "f"))]

    def _fail_second_leg(leg: dict) -> dict:
        nonlocal leg_calls, reserved_liability
        leg_calls += 1
        if leg_calls == 2:
            raise NobitexApiKeyError("nobitex_order_rejected")
        reserved_liability += Decimal(str(leg["amount"]))
        return _oco_pair_response(leg, 0)

    failed = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda oid: _entry_order(now, id=oid),
        fetch_positions_fn=_fetch_positions,
        submit_oco_leg_fn=_fail_second_leg,
        fetch_current_price_fn=lambda: "100",
        submitted_at=now,
    )
    assert failed["status"] == "oco_leg_submit_halted"
    assert "oco_leg_failed" in _event_types(failed)
    fail_ev = [e for e in failed["audit_events"] if e["event_type"] == "oco_leg_failed"][0]
    assert fail_ev["blocker"] == "nobitex_order_rejected"
    assert "target_index" in fail_ev["metadata"]

    protected_reserved = Decimal("0")

    def _protected_fetch_positions() -> list[dict]:
        return [_entry_position(now, liabilityInOrder=format(protected_reserved, "f"))]

    def _protected_submit(leg: dict) -> dict:
        nonlocal protected_reserved
        index = int(leg["target_index"]) - 1
        protected_reserved += Decimal(str(leg["amount"]))
        return _oco_pair_response(leg, index)

    protected = run_manual_entry_cycle(
        policy=_allowed_test_policy(),
        user_id="owner-1",
        manual_approval_confirmed=True,
        dry_run=False,
        order_margin_usdt="100",
        preflight_kwargs=_valid_preflight_kwargs(now),
        oco_plan_kwargs=_valid_oco_plan_kwargs(),
        submit_entry_fn=lambda: {"order_id": 7001},
        fetch_order_fn=lambda oid: _entry_order(now, id=oid),
        fetch_positions_fn=_protected_fetch_positions,
        submit_oco_leg_fn=_protected_submit,
        fetch_current_price_fn=lambda: "100",
        submitted_at=now,
    )
    assert protected["status"] == "position_protected"
    assert _event_types(protected) == [
        "gate_evaluated",
        "oco_plan_created",
        "oco_plan_revalidated",
        "position_protected",
    ]
    prot_ev = protected["audit_events"][-1]
    assert prot_ev["metadata"]["leg_count"] == 3


def test_restart_recovery_emits_ok_and_mismatch_audit_events() -> None:
    ok = recover_position_after_restart(
        position=_position_snapshot(),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_persisted_oco_pairs(),
        user_id="owner-1",
    )
    assert ok["status"] == "recovered_ok"
    assert len(ok["audit_events"]) == 1
    assert ok["audit_events"][0]["event_type"] == "restart_recovered_ok"
    assert ok["audit_events"][0]["status"] == "recovered_ok"

    mismatch = recover_position_after_restart(
        position=_position_snapshot(liability="2"),
        expected_position_id=9901,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_persisted_oco_pairs(),
        user_id="owner-1",
    )
    assert mismatch["status"] == "mismatch_halted"
    assert len(mismatch["audit_events"]) == 1
    assert mismatch["audit_events"][0]["event_type"] == "restart_mismatch_halted"
    assert mismatch["audit_events"][0]["status"] == "mismatch_halted"
    assert bool(mismatch["audit_events"][0]["blocker"])


def test_audit_events_never_leak_secrets_from_metadata() -> None:
    raw_api_key = "RAW_API_KEY_SECRET_12345"
    raw_signature = "RAW_HMAC_SIGNATURE_67890"
    raw_token = "RAW_BEARER_TOKEN_ABCDE"

    event = build_main_audit_event(
        event_type="dry_run_previewed",
        user_id="owner-1",
        symbol="BTCUSDT",
        status="dry_run_ready",
        metadata={
            "nested": {
                "api_key": raw_api_key,
                "signature": raw_signature,
                "token": raw_token,
            },
            "safe_note": "ok",
        },
    )
    serialized = json.dumps({"audit_events": [event]})
    assert raw_api_key not in serialized
    assert raw_signature not in serialized
    assert raw_token not in serialized
    assert event["metadata"]["safe_note"] == "ok"


def test_dry_run_preview_endpoint_returns_redacted_audit_events() -> None:
    app = FastAPI()
    app.include_router(trading_bot_router)
    fake_user = SimpleNamespace(id=1, is_admin=False)
    app.dependency_overrides[get_current_user_detached] = lambda: fake_user
    app.dependency_overrides[require_bot_subscription] = lambda: fake_user

    client = TestClient(app)
    payload = {
        "symbol": "BTCUSDT",
        "side": "long",
        "entry_price": 50000,
        "stop_loss": 49000,
        "leverage": 2,
        "margin_usdt": 100,
        "min_notional": 5,
        "order_book_snapshot": {
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "best_bid": "49995",
            "best_ask": "50005",
            "top_liquidity_usdt": "10000",
        },
        "account_snapshot": {"settings": {"allocation_usdt": "1000"}},
    }
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert isinstance(data["audit_events"], list)
    assert len(data["audit_events"]) > 0
    event_types = [e["event_type"] for e in data["audit_events"]]
    assert "dry_run_previewed" in event_types
    assert "gate_evaluated" in event_types
    assert data["order_submitted"] is False
    assert data["execution_authorized"] is False
    assert data["live_orders_enabled"] is False
