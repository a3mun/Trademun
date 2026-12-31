"""Manual Main/Live execution orchestrator and owner-gated activation policy.

All defaults are strictly fail-closed: no live execution is authorized, no
withdrawals are permitted, and manual approval is mandatory. Real exchange
calls are strictly dependency-injected so sandbox/mock flows can be verified
end-to-end before any owner-approved activation.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Mapping

from services.trading_bot_main_audit_log import build_main_audit_event
from services.trading_bot_main_execution import (
    MainExecutionPlanError,
    build_main_tp_oco_plan,
)
from services.trading_bot_main_oco import (
    MainOcoPlanningError,
    validate_next_position_oco_leg,
    verify_main_oco_position_snapshot,
)
from services.trading_bot_main_preflight import build_main_account_preflight
from services.trading_bot_main_reconciliation import reconcile_margin_entry_position

logger = logging.getLogger(__name__)

AMBIGUOUS_ERROR_CODES = frozenset(
    {
        "nobitex_ambiguous_http_response",
        "nobitex_request_timeout",
        "nobitex_network_error",
        "nobitex_server_error",
    }
)
LIVE_SEMI_AUTO_ENV_VAR = "TRADEMUN_LIVE_SEMI_AUTO_ENABLED"


@dataclass(frozen=True)
class MainManualGatePolicy:
    """Owner-gated activation policy for semi-automatic Main/Live trading."""

    execution_authorized: bool = False
    live_orders_enabled: bool = False
    manual_approval_required: bool = True
    withdrawals_enabled: bool = False
    mode: str = "semi_auto"
    allowed_user_ids: frozenset[str] = field(default_factory=frozenset)
    allowed_symbols: frozenset[str] = field(default_factory=frozenset)
    max_margin_per_order: Decimal | None = None
    allow_all_subscribers: bool = False
    allow_all_settings_symbols: bool = False
    


def is_live_semi_auto_env_enabled(environ: Mapping[str, str] | None = None) -> bool:
    source = os.environ if environ is None else environ
    raw = str(source.get(LIVE_SEMI_AUTO_ENV_VAR, "")).strip().lower()
    return raw in {"true", "1", "yes"}


def load_main_manual_gate_policy_from_env(
    environ: Mapping[str, str] | None = None,
) -> MainManualGatePolicy:
    """Load runtime semi-auto policy; strictly fail-closed unless env flag is enabled."""
    if not is_live_semi_auto_env_enabled(environ):
        return MainManualGatePolicy()
    return MainManualGatePolicy(
        execution_authorized=True,
        live_orders_enabled=True,
        manual_approval_required=True,
        withdrawals_enabled=False,
        mode="semi_auto",
        allow_all_subscribers=True,
        allow_all_settings_symbols=True,
        max_margin_per_order=None,
    )


def _to_decimal(value: Any) -> Decimal | None:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not dec.is_finite():
        return None
    return dec


def evaluate_manual_gate(
    policy: MainManualGatePolicy,
    *,
    user_id: str,
    symbol: str,
    order_margin_usdt: Any,
    manual_approval_confirmed: bool,
) -> dict[str, Any]:
    """Fail-closed evaluation of whether a single manual order may proceed."""
    if policy.withdrawals_enabled:
        return {"allowed": False, "blocker": "withdrawals_must_remain_disabled"}
    if policy.mode != "semi_auto":
        return {"allowed": False, "blocker": "mode_must_be_semi_auto"}
    if not policy.manual_approval_required:
        return {"allowed": False, "blocker": "manual_order_approval_must_remain_enabled"}
    if not manual_approval_confirmed:
        return {"allowed": False, "blocker": "manual_approval_not_confirmed"}
    if not policy.execution_authorized:
        return {"allowed": False, "blocker": "execution_not_authorized"}
    if not policy.live_orders_enabled:
        return {"allowed": False, "blocker": "live_orders_disabled"}

    normalized_user = str(user_id or "").strip()
    if not normalized_user or (not policy.allow_all_subscribers and normalized_user not in policy.allowed_user_ids):
        return {"allowed": False, "blocker": "user_not_in_allowlist"}

    normalized_symbol = str(symbol or "").strip().upper()
    allowed_upper = {s.strip().upper() for s in policy.allowed_symbols if s and s.strip()}
    if not normalized_symbol or(not policy.allow_all_settings_symbols and  normalized_symbol not in allowed_upper):
        return {"allowed": False, "blocker": "symbol_not_in_allowlist"}

    margin = _to_decimal(order_margin_usdt)
    if margin is None or margin <= Decimal("0"):
        return {"allowed": False, "blocker": "invalid_order_margin"}

    if policy.max_margin_per_order is not None:
        max_margin = _to_decimal(policy.max_margin_per_order)
        if max_margin is None or max_margin <= Decimal("0"):
            return {"allowed": False, "blocker": "invalid_policy_max_margin"}
        if margin > max_margin:
            return {"allowed": False, "blocker": "order_margin_exceeds_policy_cap"}

    return {"allowed": True, "blocker": None}


def _extract_error_code(exc: BaseException) -> str:
    text = str(exc).strip().lower()
    if re.fullmatch(r"[a-z0-9_]{1,96}", text):
        return text
    return exc.__class__.__name__.lower()[:96]


def _validate_oco_pair_response(
    response: dict[str, Any],
    *,
    leg: dict[str, Any],
    direction: str,
) -> None:
    """Require both exact, mutually linked exchange orders before proceeding to the next leg."""
    if not isinstance(response, dict) or response.get("status") != "ok":
        raise MainOcoPlanningError("oco_exchange_response_unconfirmed")
    raw_orders = response.get("orders")
    if not isinstance(raw_orders, list) or len(raw_orders) != 2:
        raise MainOcoPlanningError("oco_exchange_pair_incomplete")

    parsed: list[dict[str, Any]] = []
    for raw in raw_orders:
        if not isinstance(raw, dict):
            raise MainOcoPlanningError("oco_exchange_pair_invalid")
        raw_order_id = raw.get("id")
        raw_pair_id = raw.get("pairId")
        if isinstance(raw_order_id, bool) or isinstance(raw_pair_id, bool):
            raise MainOcoPlanningError("oco_exchange_pair_ids_invalid")
        try:
            order_id = int(str(raw_order_id))
            pair_id = int(str(raw_pair_id))
        except (TypeError, ValueError):
            raise MainOcoPlanningError("oco_exchange_pair_ids_invalid") from None
        if (
            order_id <= 0
            or pair_id <= 0
            or str(order_id) != str(raw_order_id)
            or str(pair_id) != str(raw_pair_id)
        ):
            raise MainOcoPlanningError("oco_exchange_pair_ids_invalid")
        try:
            amount = Decimal(str(raw.get("amount")))
            price = Decimal(str(raw.get("price")))
            param1 = Decimal(str(raw.get("param1"))) if raw.get("param1") is not None else None
        except (InvalidOperation, TypeError, ValueError):
            raise MainOcoPlanningError("oco_exchange_pair_values_invalid") from None
        if (
            not amount.is_finite() or not price.is_finite()
            or (param1 is not None and not param1.is_finite())
        ):
            raise MainOcoPlanningError("oco_exchange_pair_values_invalid")
        parsed.append({
            "id": order_id,
            "pair_id": pair_id,
            "type": str(raw.get("type") or "").strip().lower(),
            "execution": str(raw.get("execution") or "").strip().lower(),
            "status": str(raw.get("status") or "").strip().lower(),
            "amount": amount,
            "price": price,
            "param1": param1,
        })

    if parsed[0]["id"] == parsed[1]["id"]:
        raise MainOcoPlanningError("oco_exchange_pair_ids_invalid")
    limit_orders = [item for item in parsed if item["execution"] == "limit"]
    stop_orders = [item for item in parsed if item["execution"] == "stoplimit"]
    if len(limit_orders) != 1 or len(stop_orders) != 1:
        raise MainOcoPlanningError("oco_exchange_pair_execution_invalid")
    tp, sl = limit_orders[0], stop_orders[0]
    expected_side = "sell" if direction == "long" else "buy"
    try:
        expected_amount = Decimal(str(leg.get("amount")))
        expected_tp = Decimal(str(leg.get("price")))
        expected_stop = Decimal(str(leg.get("stopPrice")))
        expected_stop_limit = Decimal(str(leg.get("stopLimitPrice")))
    except (InvalidOperation, TypeError, ValueError):
        raise MainOcoPlanningError("oco_plan_values_invalid") from None
    open_statuses = {"active", "inactive", "new"}
    if not (
        tp["pair_id"] == sl["id"]
        and sl["pair_id"] == tp["id"]
        and tp["type"] == expected_side
        and sl["type"] == expected_side
        and tp["amount"] == expected_amount
        and sl["amount"] == expected_amount
        and tp["price"] == expected_tp
        and sl["price"] == expected_stop_limit
        and sl["param1"] == expected_stop
        and tp["status"] in open_statuses
        and sl["status"] in open_statuses
        and (tp["status"] in {"active", "new"} or sl["status"] in {"active", "new"})
    ):
        raise MainOcoPlanningError("oco_exchange_pair_mismatch")


def run_manual_entry_cycle(
    *,
    policy: MainManualGatePolicy,
    user_id: str,
    manual_approval_confirmed: bool,
    dry_run: bool,
    order_margin_usdt: Any,
    preflight_kwargs: dict[str, Any],
    oco_plan_kwargs: dict[str, Any],
    submit_entry_fn: Callable[[], dict[str, Any]] | None = None,
    fetch_order_fn: Callable[[int], dict[str, Any]] | None = None,
    fetch_positions_fn: Callable[[], list[dict[str, Any]]] | None = None,
    submit_oco_leg_fn: Callable[[dict[str, str]], dict[str, Any]] | None = None,
    fetch_current_price_fn: Callable[[], Any] | None = None,
    submitted_at: datetime | None = None,
    max_created_at_delta_seconds: int = 2,
) -> dict[str, Any]:
    """Coordinate a single manual entry lifecycle with fail-closed gates."""
    audit_events: list[dict[str, Any]] = []
    preflight = build_main_account_preflight(**preflight_kwargs)
    symbol = str(preflight.get("market_symbol") or "").strip().upper()
    direction = str(preflight.get("direction") or "").strip().lower()

    def record(
        event_type: str,
        *,
        status: str | None = None,
        blocker: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        audit_events.append(
            build_main_audit_event(
                event_type=event_type,
                user_id=user_id,
                symbol=symbol or None,
                status=status,
                blocker=blocker,
                metadata=metadata,
            )
        )

    if not preflight.get("ready_for_manual_review"):
        record(
            "preflight_blocked",
            status="preflight_blocked",
            blocker=preflight.get("order_book_blocker")
            or preflight.get("final_risk_blocker"),
        )
        return {
            "status": "preflight_blocked",
            "order_submitted": False,
            "place_protective_oco": False,
            "preflight": preflight,
            "oco_plan": [],
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    gate = evaluate_manual_gate(
        policy,
        user_id=user_id,
        symbol=symbol,
        order_margin_usdt=order_margin_usdt,
        manual_approval_confirmed=manual_approval_confirmed,
    )
    record(
        "gate_evaluated",
        status="allowed" if gate["allowed"] else "blocked",
        blocker=gate.get("blocker"),
    )

    try:
        planned_oco = build_main_tp_oco_plan(**oco_plan_kwargs)
    except MainExecutionPlanError as exc:
        return {
            "status": "oco_plan_blocked",
            "blocker": _extract_error_code(exc),
            "order_submitted": False,
            "place_protective_oco": False,
            "preflight": preflight,
            "gate": gate,
            "oco_plan": [],
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    record(
        "oco_plan_created",
        status="planned",
        metadata={"leg_count": len(planned_oco)},
    )

    if dry_run or not gate["allowed"]:
        gate_blocker = None if dry_run and gate["allowed"] else gate["blocker"]
        record(
            "dry_run_previewed",
            status="dry_run_ready",
            blocker=gate_blocker,
        )
        return {
            "status": "dry_run_ready",
            "gate_blocker": gate_blocker,
            "order_submitted": False,
            "place_protective_oco": False,
            "preflight": preflight,
            "gate": gate,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    if submit_entry_fn is None or fetch_order_fn is None or fetch_positions_fn is None:
        return {
            "status": "missing_execution_callbacks",
            "order_submitted": False,
            "place_protective_oco": False,
            "preflight": preflight,
            "gate": gate,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    try:
        entry_result = submit_entry_fn()
    except Exception as exc:
        code = _extract_error_code(exc)
        is_ambiguous = isinstance(exc, TimeoutError) or code in AMBIGUOUS_ERROR_CODES
        if is_ambiguous:
            record(
                "ambiguous_entry_halted",
                status="ambiguous_entry_halted",
                blocker=code,
            )
        return {
            "status": "ambiguous_entry_halted" if is_ambiguous else "entry_submit_failed",
            "blocker": code,
            "requires_manual_reconciliation": is_ambiguous,
            "order_submitted": is_ambiguous,
            "place_protective_oco": False,
            "preflight": preflight,
            "gate": gate,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    exchange_order_id = int(entry_result["order_id"])
    ref_submitted_at = submitted_at or preflight_kwargs.get("now")
    order_payload = fetch_order_fn(exchange_order_id)
    positions_payload = fetch_positions_fn()

    reconciliation = reconcile_margin_entry_position(
        exchange_order_id=exchange_order_id,
        order=order_payload,
        positions=positions_payload,
        market_symbol=symbol,
        direction=direction,
        submitted_at=ref_submitted_at,
        max_created_at_delta_seconds=max_created_at_delta_seconds,
    )
    rec_state = reconciliation.get("state")

    if rec_state == "awaiting_fill":
        return {
            "status": "awaiting_fill",
            "order_submitted": True,
            "exchange_order_id": exchange_order_id,
            "place_protective_oco": False,
            "reconciliation": reconciliation,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    if rec_state == "entry_canceled_unfilled":
        record(
            "entry_canceled_unfilled",
            status="entry_canceled_unfilled",
        )
        return {
            "status": "entry_canceled_unfilled",
            "order_submitted": True,
            "exchange_order_id": exchange_order_id,
            "terminal": True,
            "place_protective_oco": False,
            "reconciliation": reconciliation,
            "oco_plan": [],
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    if rec_state == "entry_order_remainder_open":
        record(
            "entry_remainder_open",
            status="entry_order_remainder_open",
        )
        return {
            "status": "entry_order_remainder_open",
            "order_submitted": True,
            "exchange_order_id": exchange_order_id,
            "place_protective_oco": False,
            "reconciliation": reconciliation,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    if rec_state != "position_open_unprotected":
        return {
            "status": rec_state or "reconciliation_halted",
            "order_submitted": True,
            "exchange_order_id": exchange_order_id,
            "place_protective_oco": False,
            "reconciliation": reconciliation,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    try:
        if fetch_current_price_fn is None:
            raise MainOcoPlanningError("oco_live_price_revalidation_unavailable")
        current_positions = fetch_positions_fn()
        if not isinstance(current_positions, list):
            raise MainOcoPlanningError("oco_position_snapshot_unavailable")
        matched_position_rows = [
            item for item in current_positions
            if isinstance(item, dict)
            and not isinstance(item.get("id"), bool)
            and str(item.get("id")) == str(reconciliation.get("position_id"))
        ]
        if len(matched_position_rows) != 1:
            raise MainOcoPlanningError("oco_position_snapshot_not_unique")
        actual_position = matched_position_rows[0]
        expected_side = "buy" if direction == "long" else "sell"
        if (
            str(actual_position.get("side") or "").strip().lower() != expected_side
            or str(actual_position.get("status") or "").strip().lower() != "open"
        ):
            raise MainOcoPlanningError("oco_position_identity_mismatch")
        actual_liability = Decimal(str(actual_position.get("liability")))
        actual_reserved = Decimal(str(actual_position.get("liabilityInOrder", "0")))
        if (
            not actual_liability.is_finite()
            or actual_liability <= 0
            or not actual_reserved.is_finite()
            or actual_reserved < 0
        ):
            raise MainOcoPlanningError("oco_position_liability_invalid")
        refreshed_oco_kwargs = dict(oco_plan_kwargs)
        refreshed_oco_kwargs["position_liability"] = format(actual_liability, "f")
        refreshed_oco_kwargs["liability_in_order"] = format(actual_reserved, "f")
        refreshed_oco_kwargs["current_price"] = fetch_current_price_fn()
        planned_oco = build_main_tp_oco_plan(**refreshed_oco_kwargs)
        record(
            "oco_plan_revalidated",
            status="planned",
            metadata={
                "position_id": reconciliation.get("position_id"),
                "position_liability": format(actual_liability, "f"),
                "leg_count": len(planned_oco),
            },
        )
    except Exception as exc:
        logger.exception("Main OCO plan revalidation failed")
        code = _extract_error_code(exc)
        record(
            "oco_plan_revalidation_halted",
            status="oco_leg_submit_halted",
            blocker=code,
            metadata={"target_index": "1"},
        )
        return {
            "status": "oco_leg_submit_halted",
            "blocker": code,
            "failed_target_index": "1",
            "requires_manual_reconciliation": True,
            "order_submitted": True,
            "exchange_order_id": exchange_order_id,
            "place_protective_oco": True,
            "reconciliation": reconciliation,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    if submit_oco_leg_fn is None:
        return {
            "status": "oco_plan_ready",
            "order_submitted": True,
            "exchange_order_id": exchange_order_id,
            "place_protective_oco": True,
            "reconciliation": reconciliation,
            "oco_plan": planned_oco,
            "submitted_oco_legs": [],
            "audit_events": audit_events,
        }

    submitted_legs: list[dict[str, Any]] = []
    expected_reserved_liability = Decimal("0")
    expected_position_id = reconciliation.get("position_id")
    for leg in planned_oco:
        try:
            if fetch_current_price_fn is None:
                raise MainOcoPlanningError("oco_live_price_revalidation_unavailable")
            fresh_positions = fetch_positions_fn()
            if not isinstance(fresh_positions, list):
                raise MainOcoPlanningError("oco_position_snapshot_unavailable")
            matched_positions = [
                item for item in fresh_positions
                if isinstance(item, dict)
                and not isinstance(item.get("id"), bool)
                and str(item.get("id")) == str(expected_position_id)
            ]
            if len(matched_positions) != 1:
                raise MainOcoPlanningError("oco_position_snapshot_not_unique")
            fresh_position = matched_positions[0]
            expected_side = "buy" if direction == "long" else "sell"
            if str(fresh_position.get("side") or "").strip().lower() != expected_side:
                raise MainOcoPlanningError("oco_position_side_mismatch")
            if str(fresh_position.get("status") or "").strip().lower() != "open":
                raise MainOcoPlanningError("oco_position_not_open")
            try:
                observed_reserved_liability = Decimal(str(fresh_position.get("liabilityInOrder", "0")))
            except (InvalidOperation, TypeError, ValueError):
                raise MainOcoPlanningError("oco_position_reservation_invalid") from None
            if (
                not observed_reserved_liability.is_finite()
                or observed_reserved_liability != expected_reserved_liability
            ):
                raise MainOcoPlanningError("oco_position_reservation_not_refreshed")
            fresh_price = fetch_current_price_fn()
            validation = validate_next_position_oco_leg(
                position=fresh_position,
                amount=leg.get("amount"),
                current_price=fresh_price,
                take_profit_price=leg.get("price"),
                stop_price=leg.get("stopPrice"),
                stop_limit_price=leg.get("stopLimitPrice"),
                price_tick_size=oco_plan_kwargs.get("price_step"),
                minimum_order_value_usdt=oco_plan_kwargs.get("min_notional"),
            )
            if validation.get("position_id") != expected_position_id:
                raise MainOcoPlanningError("oco_position_id_mismatch")
            leg_to_submit = dict(leg)
            leg_to_submit["position_id"] = validation["position_id"]
            leg_response = submit_oco_leg_fn(leg_to_submit)
            _validate_oco_pair_response(
                leg_response,
                leg=leg,
                direction=direction,
            )
            expected_reserved_liability += Decimal(str(leg.get("amount")))
        except Exception as exc:
            logger.exception(
                "Main OCO leg submission failed (target_index=%s)",
                leg.get("target_index"),
            )
            code = _extract_error_code(exc)
            record(
                "oco_leg_failed",
                status="oco_leg_submit_halted",
                blocker=code,
                metadata={"target_index": leg.get("target_index")},
            )
            return {
                "status": "oco_leg_submit_halted",
                "blocker": code,
                "failed_target_index": leg.get("target_index"),
                "requires_manual_reconciliation": True,
                "order_submitted": True,
                "exchange_order_id": exchange_order_id,
                "place_protective_oco": True,
                "reconciliation": reconciliation,
                "oco_plan": planned_oco,
                "submitted_oco_legs": submitted_legs,
                "audit_events": audit_events,
            }
        submitted_legs.append(leg_response)

    record(
        "position_protected",
        status="position_protected",
        metadata={"leg_count": len(submitted_legs)},
    )
    return {
        "status": "position_protected",
        "order_submitted": True,
        "exchange_order_id": exchange_order_id,
        "place_protective_oco": True,
        "reconciliation": reconciliation,
        "oco_plan": planned_oco,
        "submitted_oco_legs": submitted_legs,
        "audit_events": audit_events,
    }


def recover_position_after_restart(
    *,
    position: dict[str, Any],
    expected_position_id: int,
    market_symbol: str,
    direction: str,
    oco_pairs: list[dict[str, Any]],
    user_id: str = "system",
) -> dict[str, Any]:
    """Verify exchange snapshot after process restart and fail closed on mismatch."""
    try:
        snapshot = verify_main_oco_position_snapshot(
            position=position,
            expected_position_id=expected_position_id,
            market_symbol=market_symbol,
            direction=direction,
            oco_pairs=oco_pairs,
        )
    except MainOcoPlanningError as exc:
        code = _extract_error_code(exc)
        return {
            "status": "mismatch_halted",
            "blocker": code,
            "snapshot": None,
            "audit_events": [
                build_main_audit_event(
                    event_type="restart_mismatch_halted",
                    user_id=user_id,
                    symbol=market_symbol,
                    status="mismatch_halted",
                    blocker=code,
                )
            ],
        }
    return {
        "status": "recovered_ok",
        "blocker": None,
        "snapshot": snapshot,
        "audit_events": [
            build_main_audit_event(
                event_type="restart_recovered_ok",
                user_id=user_id,
                symbol=market_symbol,
                status="recovered_ok",
            )
        ],
    }
