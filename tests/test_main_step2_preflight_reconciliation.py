from __future__ import annotations

from datetime import datetime, timedelta, timezone

from services.trading_bot_main_preflight import build_main_account_preflight
from services.trading_bot_main_reconciliation import reconcile_margin_entry_position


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


def test_reconcile_canceled_unfilled_is_terminal_without_oco() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    result = reconcile_margin_entry_position(
        exchange_order_id=101,
        order={
            "id": 101,
            "tradeType": "margin",
            "type": "buy",
            "side": "open",
            "status": "canceled",
            "amount": "1",
            "matchedAmount": "0",
            "leverage": "2",
            "created_at": now.isoformat(),
        },
        positions=[],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=now,
    )
    assert result["state"] == "entry_canceled_unfilled"
    assert result["terminal"] is True
    assert result["place_protective_oco"] is False
    assert result["position_id"] is None
    assert result["matched_amount"] == "0"


def test_reconcile_new_and_active_unfilled_stay_awaiting_fill() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    for status in ("new", "active"):
        result = reconcile_margin_entry_position(
            exchange_order_id=102,
            order={
                "id": 102,
                "tradeType": "margin",
                "type": "buy",
                "side": "open",
                "status": status,
                "amount": "1",
                "matchedAmount": "0",
                "leverage": "2",
                "created_at": now.isoformat(),
            },
            positions=[],
            market_symbol="BTCUSDT",
            direction="long",
            submitted_at=now,
        )
        assert result["state"] == "awaiting_fill"
        assert result["order_status"] == status


def test_preflight_defaults_fail_closed_when_order_book_or_risk_missing() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    res = build_main_account_preflight(**_base_preflight_kwargs(now))
    assert res["account_preflight_passed"] is True
    assert res["order_book_checked"] is False
    assert res["order_book_blocker"] == "order_book_snapshot_missing"
    assert res["final_risk_checked"] is False
    assert res["final_risk_blocker"] == "final_risk_estimate_missing"
    assert res["ready_for_manual_review"] is False
    assert res["execution_authorized"] is False
    assert res["live_orders_enabled"] is False
    assert res["live_order_submitted"] is False
    assert res["funds_reserved"] is False


def test_preflight_blocks_stale_crossed_shallow_and_excess_risk() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    stale = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(
            now, observed_at=(now - timedelta(seconds=60)).isoformat()
        ),
        risk_estimate=_valid_risk_estimate(),
    )
    assert stale["order_book_checked"] is False
    assert stale["order_book_blocker"] == "order_book_snapshot_stale"
    assert stale["ready_for_manual_review"] is False

    crossed = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(now, best_bid="101", best_ask="100"),
        risk_estimate=_valid_risk_estimate(),
    )
    assert crossed["order_book_blocker"] == "order_book_crossed_or_invalid"
    assert crossed["ready_for_manual_review"] is False

    shallow = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(now, top_liquidity_usdt="50"),
        risk_estimate=_valid_risk_estimate(),
    )
    assert shallow["order_book_blocker"] == "order_book_depth_insufficient"
    assert shallow["ready_for_manual_review"] is False

    high_risk = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(now),
        risk_estimate=_valid_risk_estimate(stop_loss_price="90"),
    )
    assert high_risk["final_risk_checked"] is False
    assert high_risk["final_risk_blocker"] == "final_risk_per_trade_exceeded"
    assert high_risk["ready_for_manual_review"] is False


def test_preflight_ready_for_manual_review_only_when_all_pass_locks_stay_false() -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    res = build_main_account_preflight(
        **_base_preflight_kwargs(now),
        order_book_snapshot=_valid_order_book(now),
        risk_estimate=_valid_risk_estimate(),
    )
    assert res["account_preflight_passed"] is True
    assert res["order_book_checked"] is True
    assert res["order_book_blocker"] is None
    assert res["final_risk_checked"] is True
    assert res["final_risk_blocker"] is None
    assert res["ready_for_manual_review"] is True
    # Hard locks must ALWAYS stay False
    assert res["execution_authorized"] is False
    assert res["live_orders_enabled"] is False
    assert res["live_order_submitted"] is False
    assert res["funds_reserved"] is False
