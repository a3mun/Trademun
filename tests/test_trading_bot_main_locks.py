"""Unit tests verifying Main/Live fail-closed hard locks cannot be bypassed."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from services.trading_bot_main_settings import (
    ALLOWED_TIMEFRAMES,
    MainTradingSettingsError,
    normalize_main_trading_settings,
)


def _valid_timeframe() -> str:
    assert ALLOWED_TIMEFRAMES, "ALLOWED_TIMEFRAMES must not be empty"
    return sorted(ALLOWED_TIMEFRAMES)[0]


def _valid_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "allocation_usdt": "100",
        "max_margin_per_trade_mode": "fixed",
        "max_margin_per_trade_usdt": "20",
        "risk_per_trade_pct": "1",
        "max_daily_loss_pct": "3",
        "max_concurrent_positions": 2,
        "max_daily_trades": 5,
        "max_leverage": "2",
        "risk_profile": "conservative",
        "risk_acknowledged": True,
        "manual_approval_required": True,
        "symbols": ["BTCUSDT"],
        "timeframes": [_valid_timeframe()],
    }
    payload.update(overrides)
    return payload


def test_normalize_main_settings_forces_all_hard_locks_even_if_client_requests_live() -> None:
    payload = _valid_payload(
        mode="auto",
        live_orders_enabled=True,
        withdrawals_enabled=True,
        execution_authorized=True,
    )
    result = normalize_main_trading_settings(
        payload,
        is_admin=True,
        valid_timeframes=set(ALLOWED_TIMEFRAMES),
    )

    assert result["mode"] == "semi_auto"
    assert result["manual_approval_required"] is True
    assert result["live_orders_enabled"] is False
    assert result["withdrawals_enabled"] is False
    assert result["execution_authorized"] is False


@pytest.mark.parametrize("manual_approval", [False, None, "__MISSING__"])
def test_normalize_main_settings_rejects_manual_approval_disabled(manual_approval: Any) -> None:
    payload = _valid_payload()
    if manual_approval == "__MISSING__":
        payload.pop("manual_approval_required")
    else:
        payload["manual_approval_required"] = manual_approval

    with pytest.raises(MainTradingSettingsError, match="manual_order_approval_must_remain_enabled"):
        normalize_main_trading_settings(
            payload,
            is_admin=True,
            valid_timeframes=set(ALLOWED_TIMEFRAMES),
        )


def test_normalize_main_settings_rejects_non_dict_payload() -> None:
    with pytest.raises(MainTradingSettingsError, match="invalid_main_settings"):
        normalize_main_trading_settings(
            [],  # type: ignore[arg-type]
            is_admin=True,
            valid_timeframes=set(ALLOWED_TIMEFRAMES),
        )


def test_main_settings_and_preflight_source_hard_locks_present() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    preflight_src = (repo_root / "services" / "trading_bot_main_preflight.py").read_text(encoding="utf-8")

    assert '"execution_authorized": False' in preflight_src
    assert '"live_order_submitted": False' in preflight_src
    assert '"funds_reserved": False' in preflight_src
