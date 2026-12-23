"""Explicit, user-confirmed semi-automatic paper entry pipeline.

This service re-analyzes and re-validates every candidate server-side. It only
writes to the isolated paper ledger; no live order or transfer API is imported.
"""
from __future__ import annotations

import json
import requests
from datetime import datetime, time, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo
from typing import Any, Callable

from sqlmodel import Session, select

from api.models import (
    TradingBotPaperEvent,
    TradingBotPaperPosition,
    TradingBotPaperSession,
    User,
)
from services.trading_bot_paper_daily_risk import (
    PaperDailyRiskError,
    ensure_daily_paper_baseline,
)
from services.trading_bot_profit_targets import (
    TP_FRACTIONS as _TP_FRACTIONS,
    weighted_net_rr,
)

from services.trading_bot_paper_engine import (
    PaperFill,
    PaperPosition,
    PaperUpdate,
    open_paper_position,
)
from services.trading_bot_paper_entry_guard import (
    PaperEntryGuardError,
    evaluate_paper_entry_guard,
)
from services.trading_bot_paper_orderbook import (
    PaperOrderBookError,
    fetch_nobitex_paper_orderbook,
    simulate_depth_fill,
)
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    persist_paper_update,
)
from services.trading_bot_paper_risk import (
    PaperRiskError,
    calculate_paper_position_size,
    validate_paper_risk_settings,
)
from services.subscription_service import get_current_bot_subscription
from services.nobitex_market_rules import (
    USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT,
    MARGIN_POSITION_CLOSE_AMOUNT_STEP,
    NobitexMarketRulesError,
    fetch_public_market_rules,
    round_quantity_down,
)
from services.nobitex_margin_market_catalog import (
    NobitexMarketDataError,
    evaluate_user_delegation,
    fetch_public_margin_market_catalog,
    validate_margin_leverage,
)
from services.trading_bot_credentials import (
    TradingBotCredentialError,
    build_nobitex_client_for_user,
    get_nobitex_credential,
)
from services.nobitex_api_key_client import NobitexApiKeyError
from services.trading_bot_signal_provider import analyze_bot_symbol
from services.trading_bot_paper_market_data import (
    PaperMarketDataError,
    get_latest_closed_nobitex_candle,
    normalize_paper_timeframe,
)
from services.trading_bot_market_calendar import is_traditional_market_closed
from core.contracts import TIMEFRAME_SPECS
from core.nobitex_fetcher import get_nobitex_symbols_map

_TEHRAN = ZoneInfo("Asia/Tehran")
# Reuse Trademun's canonical internal-symbol mapping. When a READ-only account
# key is connected, paper entries also validate that user's current margin caps.
_SYMBOLS = {
    market_symbol.upper(): ticker
    for ticker, market_symbol in get_nobitex_symbols_map().items()
    if isinstance(market_symbol, str) and market_symbol.upper().endswith("USDT")
}
_TIMEFRAMES = set(TIMEFRAME_SPECS)
_LEGACY_SYMBOLS = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "TONUSDT"}
_LEGACY_TIMEFRAMES = {"۱۵ دقیقه", "۱ ساعت"}
MAX_ENTRY_DRIFT_R = Decimal("0.25")


def validate_signal_entry_distance(
    *,
    direction: str,
    signal_reference_price: Any,
    execution_reference_price: Any,
    stop_loss: Any,
    first_take_profit: Any,
    max_drift_r: Any = MAX_ENTRY_DRIFT_R,
) -> dict[str, str]:
    """Reject entries whose live executable quote has materially drifted from the signal plan."""
    side = str(direction or "").strip().lower()
    if side not in {"long", "short"}:
        raise PaperEntryError("paper_candidate_direction_invalid")
    signal_price = _decimal(signal_reference_price, "signal_reference_price", positive=True)
    execution_price = _decimal(execution_reference_price, "execution_reference_price", positive=True)
    stop = _decimal(stop_loss, "stop_loss", positive=True)
    target = _decimal(first_take_profit, "first_take_profit", positive=True)
    limit = _decimal(max_drift_r, "max_entry_drift_r", positive=True)
    if not (stop < signal_price < target if side == "long" else target < signal_price < stop):
        raise PaperEntryError("paper_signal_reference_geometry_invalid")
    if not (stop < execution_price < target if side == "long" else target < execution_price < stop):
        raise PaperEntryError("paper_entry_price_outside_signal_range")
    risk_distance = abs(signal_price - stop)
    drift = abs(execution_price - signal_price)
    drift_r = drift / risk_distance
    if drift_r > limit:
        raise PaperEntryError("paper_entry_price_drift_exceeded")
    return {
        "signal_reference_price": str(signal_price),
        "execution_reference_price": str(execution_price),
        "entry_drift_r": str(drift_r),
        "entry_drift_pct": str(drift / signal_price * Decimal("100")),
        "max_entry_drift_r": str(limit),
    }


class PaperEntryError(ValueError):
    """A paper entry failed one or more required checks."""


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperEntryError(f"invalid_{field}") from exc
    if not number.is_finite() or (positive and number <= 0):
        raise PaperEntryError(f"invalid_{field}")
    return number


def _tp_ladder(candidate: dict[str, Any]) -> tuple[tuple[Decimal, Decimal], ...]:
    levels = candidate.get("take_profit_levels")
    if not isinstance(levels, dict):
        raise PaperEntryError("paper_take_profit_ladder_unavailable")
    try:
        targets = tuple(
            _decimal(levels[key], f"{key}_price", positive=True)
            for key in ("tp1", "tp2", "tp3")
        )
    except (KeyError, PaperEntryError) as exc:
        raise PaperEntryError("paper_take_profit_ladder_unavailable") from exc
    return tuple(zip(targets, _TP_FRACTIONS))


def _open_position_totals(
    db: Session, *, user_id: int, session_id: int, now: datetime
) -> tuple[int, int, Decimal]:
    # Query open positions independently of historical closed trades. A bounded
    # history page must never hide an older position from risk accounting.
    open_rows = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.session_id == session_id,
            TradingBotPaperPosition.status == "open",
        )
    ).all()
    committed = Decimal("0")
    for row in open_rows:
        try:
            state = json.loads(row.state_json)
            margin = _decimal(state["margin_usdt"], "committed_margin")
            if margin <= 0:
                raise PaperEntryError("existing_position_margin_unknown")
            committed += margin
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            if isinstance(exc, PaperEntryError):
                raise
            raise PaperEntryError("existing_position_margin_unknown") from exc

    tehran_start = datetime.combine(now.astimezone(_TEHRAN).date(), time.min, tzinfo=_TEHRAN)
    utc_start = tehran_start.astimezone(timezone.utc)
    today_rows = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.session_id == session_id,
            TradingBotPaperPosition.opened_at >= utc_start,
        )
    ).all()
    trades_today = len(today_rows)
    return len(open_rows), trades_today, committed


# Public read-only helper for API previews; keep the private name for existing tests.
get_paper_open_position_totals = _open_position_totals


def create_confirmed_paper_entry(
    db: Session,
    *,
    user_id: int,
    market_symbol: str,
    timeframe: str,
    leverage: Any,
    idempotency_key: str,
    session_id: int | None = None,
    auto_entry: bool = False,
    expected_direction: str | None = None,
    analysis_risk_profile: str | None = None,
    now: datetime | None = None,
    before_new_entry: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Create one paper position after fresh analysis, account and depth checks."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperEntryError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)

    symbol = str(market_symbol or "").strip().upper()
    if symbol not in _SYMBOLS or symbol == "PAXGUSDT":
        raise PaperEntryError("unsupported_paper_market")
    if is_traditional_market_closed(symbol, now=current):
        raise PaperEntryError("paper_market_closed_reference")
    if timeframe not in _TIMEFRAMES:
        raise PaperEntryError("unsupported_paper_timeframe")
    try:
        requested_leverage = Decimal(str(leverage))
    except (InvalidOperation, TypeError, ValueError):
        raise PaperEntryError("invalid_requested_leverage") from None
    if (not requested_leverage.is_finite() or not Decimal("1") <= requested_leverage <= Decimal("10")
            or requested_leverage * Decimal("2") != (requested_leverage * Decimal("2")).to_integral_value()):
        raise PaperEntryError("invalid_requested_leverage")
    key = str(idempotency_key or "").strip()
    if not 16 <= len(key) <= 64 or not all(ch.isalnum() or ch in "._:-" for ch in key):
        raise PaperEntryError("invalid_idempotency_key")
    if expected_direction is not None:
        expected_direction = str(expected_direction).strip().lower()
        if expected_direction not in {"long", "short"}:
            raise PaperEntryError("paper_candidate_direction_invalid")
    if auto_entry and expected_direction is None:
        raise PaperEntryError("paper_expected_direction_required")

    # Capture the day baseline before taking the short entry-state lock.
    # The lock snapshots risk inputs only; it is released before exchange work
    # and reacquired for final revalidation and persistence.
    active_user = db.exec(
        select(User).where(User.id == user_id, User.is_active.is_(True))
    ).first()
    if active_user is None:
        raise PaperEntryError("paper_user_not_active")

    active_session = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
            *(
                [TradingBotPaperSession.id == session_id]
                if session_id is not None else []
            ),
        ).limit(1)
    ).first()
    if active_session is None:
        raise PaperEntryError("active_paper_session_required")
    try:
        baseline = ensure_daily_paper_baseline(
            db, user_id=user_id, session_id=active_session.id, captured_at=current
        )
    except PaperDailyRiskError as exc:
        raise PaperEntryError("paper_daily_risk_baseline_unavailable") from exc
    paper_session = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == active_session.id,
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        ).with_for_update()
    ).first()
    if paper_session is None:
        raise PaperEntryError("active_paper_session_required")

    paper_session_id = paper_session.id
    allocation_equity = paper_session.initial_equity
    session_config_json = paper_session.config_json or "{}"
    user_is_admin = bool(active_user.is_admin)
    event_key = f"paper-entry:{paper_session_id}:{key}"
    duplicate = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user_id,
            TradingBotPaperEvent.event_key == event_key,
        )
    ).first()
    if duplicate is not None:
        return {
            "created": False,
            "duplicate": True,
            "position_id": duplicate.position_id,
            "session_id": paper_session_id,
            "execution_authorized": False,
        }

    # Entry admission is charged only after the final locked revalidation.
    try:
        config = json.loads(paper_session.config_json or "{}")
        if not isinstance(config, dict) or config.get("mode") != "paper" or config.get("execution_authorized") is not False:
            raise PaperEntryError("paper_session_mode_not_safe")
        if config.get("selected_account_mode", "paper") != "paper":
            raise PaperEntryError("paper_account_mode_inactive")
        if auto_entry and config.get("paper_auto_entry_enabled") is not True:
            raise PaperEntryError("paper_auto_entry_disabled")
        if auto_entry and not user_is_admin and get_current_bot_subscription(db, user_id, current) is None:
            raise PaperEntryError("paper_bot_subscription_inactive")
        if not auto_entry and config.get("paper_auto_entry_enabled") is True:
            raise PaperEntryError("paper_auto_entry_active_manual_entry_blocked")
        opportunity_preferences = config.get("opportunity_preferences")
        if isinstance(opportunity_preferences, dict):
            selected_symbols = opportunity_preferences.get("symbols")
            selected_timeframes = opportunity_preferences.get("timeframes")
            if not isinstance(selected_symbols, list) or symbol not in selected_symbols:
                raise PaperEntryError("paper_symbol_not_selected")
            if not isinstance(selected_timeframes, list) or timeframe not in selected_timeframes:
                raise PaperEntryError("paper_timeframe_not_selected")
            configured_analysis_profile = str(
                opportunity_preferences.get("analysis_risk_profile", "aggressive")
            ).strip().lower()
            if configured_analysis_profile not in {"aggressive", "conservative"}:
                raise PaperEntryError("paper_analysis_profile_invalid")
        else:
            if symbol not in _LEGACY_SYMBOLS or timeframe not in _LEGACY_TIMEFRAMES:
                raise PaperEntryError("paper_candidate_not_available")
            configured_analysis_profile = "aggressive"
        if analysis_risk_profile is not None:
            requested_profile = str(analysis_risk_profile).strip().lower()
            if requested_profile != configured_analysis_profile:
                raise PaperEntryError("paper_analysis_profile_mismatch")
        analysis_risk_profile = configured_analysis_profile
        risk_settings = config.get("risk_settings")
        costs = config.get("paper_execution_costs")
        if not isinstance(risk_settings, dict):
            raise PaperEntryError("paper_risk_settings_required")
        if (
            not isinstance(costs, dict)
            or costs.get("cost_source") != "user_estimate"
            or costs.get("user_confirmed") is not True
        ):
            raise PaperEntryError("paper_execution_cost_profile_required")
        if config.get("paper_kill_switch_active") is True:
            raise PaperEntryError("paper_entry_kill_switch_active")
        fee_rate = _decimal(costs.get("fee_rate"), "fee_rate")
        exit_slippage_rate = _decimal(costs.get("exit_slippage_rate"), "exit_slippage_rate")
        if not 0 <= fee_rate <= Decimal("0.1") or not 0 <= exit_slippage_rate <= Decimal("0.05"):
            raise PaperEntryError("paper_execution_cost_profile_invalid")
        max_concurrent_positions = 10 if user_is_admin else 5
        max_daily_trades = 20 if user_is_admin else 10
        policy = validate_paper_risk_settings(
            risk_settings,
            initial_equity=allocation_equity,
            max_allowed_concurrent_positions=max_concurrent_positions,
            max_allowed_daily_trades=max_daily_trades,
        )
    except PaperRiskError as exc:
        raise PaperEntryError(str(exc)) from exc
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        if isinstance(exc, PaperEntryError):
            raise
        raise PaperEntryError("paper_session_config_invalid") from exc

    db.refresh(paper_session)
    current_equity = _decimal(paper_session.current_equity, "current_equity", positive=True)
    daily_start = _decimal(baseline["daily_start_equity_usdt"], "daily_start_equity", positive=True)
    # Reserve the already committed margin before calculating another entry.
    # The session row is locked, so concurrent entries see the latest totals.
    open_positions, trades_today, committed_margin = get_paper_open_position_totals(
        db, user_id=user_id, session_id=paper_session_id, now=current
    )

    # Release the session row lock before candle analysis, market metadata,
    # delegation, and order-book network requests. State is revalidated under
    # the same row lock immediately before persistence.
    db.commit()

    # Re-run the same analyzer profile used by the scanner; never trust
    # client-provided prices, levels, or direction.
    try:
        # A fresh analyzer result is not sufficient if its underlying closed candle
        # is stale after a global reference-market holiday or session gap.
        get_latest_closed_nobitex_candle(
            symbol,
            timeframe,
            now=current,
            max_stale_intervals=2,
        )
    except PaperMarketDataError as exc:
        raise PaperEntryError("paper_market_data_stale_or_unavailable") from exc

    analysis = analyze_bot_symbol(
        _SYMBOLS[symbol],
        timeframes=[timeframe],
        risk_profile=analysis_risk_profile,
        strategy="swing",
    )
    candidate = next(
        (
            item for item in analysis.get("candidates", [])
            if isinstance(item, dict)
            and item.get("timeframe") == timeframe
            and item.get("source") == "nobitex"
            and item.get("market_type") == "futures"
            and item.get("execution_authorized") is False
        ),
        None,
    )
    if candidate is None:
        raise PaperEntryError("paper_candidate_not_available")

    direction = str(candidate.get("direction") or "").lower()
    side = "buy" if direction == "long" else "sell" if direction == "short" else ""
    if not side:
        raise PaperEntryError("paper_candidate_direction_invalid")
    if expected_direction is not None and direction != expected_direction:
        raise PaperEntryError(
            "paper_candidate_direction_changed:"
            f"expected={expected_direction}:actual={direction}"
        )
    if isinstance(opportunity_preferences, dict):
        selected_direction = opportunity_preferences.get("direction", "both")
        if selected_direction not in {"long", "short", "both"}:
            raise PaperEntryError("paper_direction_preference_invalid")
        if selected_direction != "both" and direction != selected_direction:
            raise PaperEntryError("paper_direction_not_selected")

    # Paper mode never needs TRADE permission. If the user has connected a
    # READ-scoped key, use authenticated margin metadata and current delegation
    # limits so simulated leverage/capacity match that account. Without a key,
    # retain public market-only simulation and label that limitation explicitly.
    account_market_constraints = None
    account_delegation_check = None
    credential = get_nobitex_credential(db, user_id=user_id)
    api_client = None
    if credential is not None and credential.status == "active":
        try:
            stored_permissions = json.loads(credential.permissions_json or "[]")
            if not isinstance(stored_permissions, list) or "READ" not in stored_permissions:
                raise TradingBotCredentialError("read_permission_required")
            api_client = build_nobitex_client_for_user(db, user_id=user_id)
        except (TradingBotCredentialError, NobitexApiKeyError, TypeError, ValueError) as exc:
            raise PaperEntryError("paper_account_read_constraints_unavailable") from exc

    # Credential lookup/client construction are local DB work; do not retain
    # their transaction while the following exchange requests are in flight.
    db.commit()
    try:
        with requests.Session() as public_session:
            catalog = fetch_public_margin_market_catalog(
                api_client=api_client,
                session=public_session,
                cache_key=f"user-market-catalog:{user_id}" if api_client is not None else "public",
            )
            market_rules = fetch_public_market_rules(
                session=public_session,
                symbol=symbol,
            )
            if api_client is not None:
                delegation_payload = api_client.get_delegation_limit(symbol)
    except (NobitexMarketRulesError, NobitexMarketDataError, NobitexApiKeyError) as exc:
        raise PaperEntryError("paper_exchange_constraints_unavailable") from exc
    markets = catalog.get("markets") if isinstance(catalog, dict) else None
    market = next(
        (item for item in markets or [] if isinstance(item, dict) and item.get("symbol") == symbol),
        None,
    )
    if api_client is not None and market is not None:
        account_market_constraints = evaluate_user_delegation(market, delegation_payload)
        market = account_market_constraints
    if market is None:
        raise PaperEntryError("paper_market_not_listed")
    if market.get("market_active") is False:
        raise PaperEntryError("paper_market_inactive")
    if market.get("market_active") is not True:
        raise PaperEntryError("paper_market_status_unknown")
    # Exchange side flags are authoritative. Missing/unknown is not permission.
    if market.get(f"{side}_enabled") is not True:
        raise PaperEntryError("market_side_not_verified")
    if requested_leverage > Decimal(str(policy["max_leverage"])):
        raise PaperEntryError("requested_leverage_exceeds_user_limit")
    if market.get("max_leverage") is None:
        raise PaperEntryError("paper_market_leverage_unknown")
    market_max_leverage = _decimal(
        market.get("max_leverage"),
        "market_max_leverage",
        positive=True,
    )
    # Never silently downgrade the selected leverage. The exact requested
    # value must be supported by this market and, when connected, the user's
    # side-specific delegation row.
    if requested_leverage > market_max_leverage:
        raise PaperEntryError("requested_leverage_exceeds_market_limit")
    leverage = requested_leverage
    if account_market_constraints is not None:
        account_delegation_check = validate_margin_leverage(
            account_market_constraints,
            side=side,
            leverage=requested_leverage,
            risk_profile=policy["risk_profile"],
            allow_below_profile_min=True,
        )
        if account_delegation_check.get("valid") is not True:
            raise PaperEntryError("paper_account_margin_constraint:leverage_or_delegation_capacity_unavailable")

    snapshot = fetch_nobitex_paper_orderbook(_SYMBOLS[symbol], depth=10)
    observed_age = (datetime.now(timezone.utc) - snapshot.observed_at).total_seconds()
    if observed_age < 0 or observed_age > 8:
        raise PaperEntryError("paper_orderbook_snapshot_stale")

    stop_loss = _decimal(candidate.get("stop_loss"), "stop_loss", positive=True)
    tp_ladder = _tp_ladder(candidate)
    mid = snapshot.mid
    entry_distance = validate_signal_entry_distance(
        direction=direction,
        signal_reference_price=candidate.get("price"),
        execution_reference_price=mid,
        stop_loss=stop_loss,
        first_take_profit=tp_ladder[0][0],
    )
    try:
        preview = calculate_paper_position_size(
            policy,
            initial_equity=current_equity,
            allocation_equity=allocation_equity,
            committed_margin=committed_margin,
            entry_price=mid,
            stop_loss=stop_loss,
            side=direction,
            leverage=leverage,
            max_allowed_concurrent_positions=max_concurrent_positions,
            fee_rate=fee_rate,
            entry_slippage_rate=exit_slippage_rate,
            exit_slippage_rate=exit_slippage_rate,
            min_notional=USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT,
        )
    except PaperRiskError as exc:
        if str(exc) == "position_below_exchange_minimum":
            raise PaperEntryError("paper_order_below_exchange_minimum") from exc
        raise
    quantity = _decimal(preview["quantity"], "quantity", positive=True)
    depth_fill = simulate_depth_fill(snapshot, side=side, quantity=quantity)
    if not depth_fill.complete or depth_fill.average_price is None:
        raise PaperEntryError("insufficient_orderbook_depth")

    # Re-check size at the depth-weighted fill. If the risk-limited size shrinks,
    # use the smaller quantity and keep the original (worse) fill estimate.
    try:
        final_preview = calculate_paper_position_size(
            policy,
            initial_equity=current_equity,
            allocation_equity=allocation_equity,
            committed_margin=committed_margin,
            entry_price=depth_fill.average_price,
            stop_loss=stop_loss,
            side=direction,
            leverage=leverage,
            max_allowed_concurrent_positions=max_concurrent_positions,
            max_allowed_daily_trades=max_daily_trades,
            fee_rate=fee_rate,
            # The depth-weighted fill is already the actual entry price here;
            # do not apply entry slippage a second time during the re-check.
            entry_slippage_rate="0",
            exit_slippage_rate=exit_slippage_rate,
            min_notional=USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT,
        )
    except PaperRiskError as exc:
        if str(exc) == "position_below_exchange_minimum":
            raise PaperEntryError("paper_order_below_exchange_minimum") from exc
        raise
    final_quantity = min(quantity, _decimal(final_preview["quantity"], "quantity", positive=True))
    if final_quantity <= 0:
        raise PaperEntryError("paper_position_size_too_small")
    try:
        final_quantity = round_quantity_down(final_quantity, market_rules.amount_step)
    except NobitexMarketRulesError as exc:
        raise PaperEntryError(str(exc)) from exc

    # Re-walk the same immutable snapshot at the exchange-valid rounded size.
    # This gives the exact VWAP for the quantity that is persisted.
    final_depth_fill = simulate_depth_fill(snapshot, side=side, quantity=final_quantity)
    if not final_depth_fill.complete or final_depth_fill.average_price is None:
        raise PaperEntryError("insufficient_orderbook_depth_after_precision")
    depth_fill = final_depth_fill
    # Re-check the actual depth-weighted execution price, not only the midpoint.
    entry_distance = validate_signal_entry_distance(
        direction=direction,
        signal_reference_price=candidate.get("price"),
        execution_reference_price=depth_fill.average_price,
        stop_loss=stop_loss,
        first_take_profit=tp_ladder[0][0],
    )
    # Use the actual depth-weighted entry fill and the user's confirmed fee/
    # slippage profile. Reject only when the complete weighted TP ladder cannot
    # cover its own modeled costs; no arbitrary profitability threshold is added.
    cost_adjusted_ladder_rr = weighted_net_rr(
        entry_price=depth_fill.average_price,
        stop_loss=stop_loss,
        direction=direction,
        take_profit_levels=tp_ladder,
        fee_rate=fee_rate,
        entry_slippage_rate="0",
        exit_slippage_rate=exit_slippage_rate,
    )
    if cost_adjusted_ladder_rr is None or cost_adjusted_ladder_rr <= 0:
        raise PaperEntryError("paper_tp_ladder_net_reward_not_positive")
    actual_notional = final_quantity * depth_fill.average_price
    # The user verified the live Nobitex margin UI: total position notional
    # below 0.5 USDT is rejected, while 0.5 USDT is accepted. This observed
    # margin rule is independent of leverage; collateral is not the threshold.
    # Keep the generic /v2/options spot minimum as audit-only metadata.
    if actual_notional < USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT:
        raise PaperEntryError("paper_order_below_exchange_minimum")
    if account_delegation_check is not None:
        account_limit = _decimal(
            account_delegation_check.get("delegation_limit"),
            "account_delegation_limit",
            positive=True,
        )
        required_capacity = actual_notional if side == "buy" else final_quantity
        if required_capacity > account_limit:
            raise PaperEntryError("paper_user_delegation_capacity_exceeded")
    actual_margin = actual_notional / Decimal(leverage)
    # Reacquire the session lock only after all exchange/network work. Reject
    # stale sizing inputs instead of persisting against changed equity, risk
    # settings, daily limits, or concurrently opened positions.
    final_user = db.exec(
        select(User).where(
            User.id == user_id, User.is_active.is_(True)
        ).with_for_update()
    ).first()
    if final_user is None or bool(final_user.is_admin) != user_is_admin:
        raise PaperEntryError("paper_entry_state_changed_retry")
    final_session = db.exec(
        select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == paper_session_id,
            TradingBotPaperSession.user_id == user_id,
            TradingBotPaperSession.status == "active",
        ).with_for_update()
    ).first()
    if final_session is None:
        raise PaperEntryError("active_paper_session_required")
    duplicate = db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == user_id,
            TradingBotPaperEvent.event_key == event_key,
        )
    ).first()
    if duplicate is not None:
        return {
            "created": False,
            "duplicate": True,
            "position_id": duplicate.position_id,
            "session_id": paper_session_id,
            "execution_authorized": False,
        }
    if (final_session.config_json or "{}") != session_config_json:
        raise PaperEntryError("paper_entry_state_changed_retry")
    final_equity = _decimal(final_session.current_equity, "current_equity", positive=True)
    final_allocation_equity = _decimal(
        final_session.initial_equity, "initial_equity", positive=True
    )
    if final_equity != current_equity or final_allocation_equity != _decimal(
        allocation_equity, "allocation_equity", positive=True
    ):
        raise PaperEntryError("paper_entry_state_changed_retry")
    final_open_positions, final_trades_today, final_committed_margin = (
        get_paper_open_position_totals(
            db, user_id=user_id, session_id=paper_session_id, now=current
        )
    )
    if (
        final_open_positions != open_positions
        or final_trades_today != trades_today
        or final_committed_margin != committed_margin
    ):
        raise PaperEntryError("paper_entry_state_changed_retry")
    duplicate_open = db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == user_id,
            TradingBotPaperPosition.session_id == paper_session_id,
            TradingBotPaperPosition.symbol == symbol,
            TradingBotPaperPosition.status == "open",
        ).limit(1)
    ).first()
    if duplicate_open is not None:
        raise PaperEntryError("paper_position_already_open")
    if auto_entry and not user_is_admin and get_current_bot_subscription(db, user_id, current) is None:
        raise PaperEntryError("paper_bot_subscription_inactive")
    if before_new_entry is not None:
        before_new_entry()

    guard = evaluate_paper_entry_guard(
        policy,
        initial_equity=allocation_equity,
        current_equity=current_equity,
        daily_start_equity=daily_start,
        committed_margin=committed_margin,
        requested_margin=actual_margin,
        requested_leverage=leverage,
        open_positions=open_positions,
        trades_today=trades_today,
        has_stop_loss=True,
        market_data_fresh=True,
        market_enabled=market.get("market_active") is True and market.get(f"{side}_enabled") is True,
        kill_switch_active=config.get("paper_kill_switch_active") is True,
        max_allowed_concurrent_positions=max_concurrent_positions,
        max_allowed_daily_trades=max_daily_trades,
    )
    if guard.get("paper_entry_gate_passed") is not True:
        raise PaperEntryError("paper_entry_blocked:" + ",".join(guard["blocked_reasons"]))

    adverse_entry_slippage = abs(depth_fill.average_price - mid) / mid
    position, entry_fill = open_paper_position(
        side=direction,
        entry_price=mid,
        quantity=final_quantity,
        stop_loss=stop_loss,
        take_profits=tp_ladder,
        fee_rate=fee_rate,
        entry_slippage_rate=adverse_entry_slippage,
        margin_usdt=actual_margin,
        leverage=leverage,
        risk_profile=policy["risk_profile"],
        move_stop_to_breakeven_after_tp1=policy["move_stop_to_breakeven_after_tp1"],
    )
    if abs(position.entry_price - depth_fill.average_price) > Decimal("0.00000001"):
        raise PaperEntryError("paper_depth_fill_reconciliation_failed")

    zero = Decimal("0")
    update = PaperUpdate(
        position=position,
        fills=(),
        unrealized_gross_pnl=zero,
        unrealized_exit_fee=zero,
        net_realized_pnl=zero,
        net_equity_pnl=-entry_fill.fee,
    )
    saved = persist_paper_update(
        db,
        user_id=user_id,
        session_id=paper_session_id,
        symbol=symbol,
        timeframe=normalize_paper_timeframe(timeframe),
        position=position,
        update=update,
        event_key=event_key,
        candle_timestamp=current,
        entry_fill=entry_fill,
        entry_mode="automatic" if auto_entry else "manual",
        cost_profile_snapshot={
            "version": 1,
            "fee_rate": str(fee_rate),
            "exit_slippage_rate": str(exit_slippage_rate),
            "renewal_fee_model": "not_modeled_time_based",
            "captured_at": current.isoformat(),
            "source": "confirmed_session_settings",
            "entry_distance": entry_distance,
            "tp_ladder_weighted_net_rr": str(cost_adjusted_ladder_rr),
            "tp_ladder_weighted_net_rr_basis": "actual_depth_vwap_and_confirmed_session_costs",
            "market_rules": {
                "source": "/v2/options",
                "captured_at": current.isoformat(),
                "options_min_order_reference_usdt": (
                    str(market_rules.min_notional) if market_rules.min_notional is not None else None
                ),
                "margin_min_notional_usdt": str(USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT),
                "margin_min_notional_enforced": True,
                "margin_min_notional_status": "user_observed_ui_rule",
                "margin_min_notional_source": "user_verified_nobitex_ui_2026-12-18",
                "amount_step": str(market_rules.amount_step),
                "close_amount_step": str(MARGIN_POSITION_CLOSE_AMOUNT_STEP),
                "price_step": (
                    str(market_rules.price_step)
                    if market_rules.price_step is not None else None
                ),
            },
            "margin_constraints": {
                "source": "authenticated_read_api" if account_delegation_check is not None else "public_market_metadata",
                "collateral_model": "notional_divided_by_effective_leverage",
                "collateral_includes_entry_fee": False,
                "personal_limits_checked": account_delegation_check is not None,
                "market_max_leverage": str(market.get("max_leverage")),
                "requested_leverage": str(requested_leverage),
                "effective_leverage": str(leverage),
                "side": side,
                "delegation_limit": (
                    str(account_delegation_check["delegation_limit"])
                    if account_delegation_check is not None else None
                ),
                "delegation_limit_unit": (
                    account_delegation_check["limit_unit"]
                    if account_delegation_check is not None else None
                ),
            },
        },
    )
    return {
        "created": bool(saved["processed"]),
        "duplicate": not bool(saved["processed"]),
        "session_id": paper_session_id,
        "position_id": saved["position_id"],
        "symbol": symbol,
        "timeframe": normalize_paper_timeframe(timeframe),
        "side": direction,
        "entry_price": str(position.entry_price),
        "signal_reference_price": entry_distance["signal_reference_price"],
        "entry_drift_r": entry_distance["entry_drift_r"],
        "entry_drift_pct": entry_distance["entry_drift_pct"],
        "quantity": str(position.quantity),
        "notional_usdt": str(actual_notional),
        "margin_usdt": str(position.margin_usdt),
        "margin_calculation": "notional_divided_by_effective_leverage",
        "margin_includes_entry_fee": False,
        "min_order_notional_usdt": str(USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT),
        "options_min_order_reference_usdt": (
            str(market_rules.min_notional) if market_rules.min_notional is not None else None
        ),
        "margin_min_notional_usdt": str(USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT),
        "margin_min_notional_enforced": True,
        "margin_min_notional_status": "user_observed_ui_rule",
        "leverage": str(position.leverage),
        "requested_leverage": str(requested_leverage),
        "stop_loss": str(position.stop_loss),
        "take_profits": [{"price": str(price), "fraction": str(fraction)} for price, fraction in position.take_profits],
        "tp_ladder_weighted_net_rr": str(cost_adjusted_ladder_rr),
        "entry_fee_usdt": str(entry_fill.fee),
        "entry_slippage_usdt": str(entry_fill.slippage),
        "market_constraints_source": (
            "authenticated_read_api" if account_delegation_check is not None else "public_market_metadata"
        ),
        "personal_limits_checked": account_delegation_check is not None,
        "personal_delegation_limit": (
            account_delegation_check["delegation_limit"]
            if account_delegation_check is not None else None
        ),
        "risk_checks": guard["checks"],
        "execution_authorized": False,
        "live_order_submitted": False,
    }
