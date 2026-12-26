"""Explicit user-estimated execution costs for paper-only simulations."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal
MAX_PAPER_FEE_RATE = Decimal("0.1")
MAX_PAPER_SLIPPAGE_RATE = Decimal("0.05")


class PaperExecutionCostError(ValueError):
    """Invalid or missing paper execution-cost assumptions."""


def _rate(value: Any, field: str, *, maximum: Decimal, error_cls: type[ValueError] = PaperExecutionCostError) -> Decimal:
    try:
        rate = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise error_cls(f"invalid_{field}") from exc
    if not rate.is_finite() or rate < 0 or rate > maximum:
        raise error_cls(f"invalid_{field}")
    return rate


def validate_paper_execution_costs(
    *, fee_rate: Any, exit_slippage_rate: Any
) -> dict[str, str | bool]:
    """Normalize user-entered assumptions; renewal costs remain unsupported."""
    fee = _rate(fee_rate, "fee_rate", maximum=MAX_PAPER_FEE_RATE)
    slippage = _rate(
        exit_slippage_rate, "exit_slippage_rate", maximum=MAX_PAPER_SLIPPAGE_RATE
    )
    return {
        "fee_rate": format(fee, "f"),
        "exit_slippage_rate": format(slippage, "f"),
        "renewal_fee_per_candle": "0",
        "cost_source": "user_estimate",
        "user_confirmed": True,
        "execution_authorized": False,
    }


class NobitexRenewalEvidenceError(ValueError):
    """Malformed exchange evidence; never a charge instruction."""


@dataclass(frozen=True)
class NobitexRenewalFeeEvidence:
    """Validated read-only evidence about Nobitex renewal costs.

    This deliberately is not a fee quote or ledger event. The public daily
    rate, pool snapshot and position extensionFee do not establish an
    incremental per-renewal debit or its exact amount basis.
    """

    source: Literal["nobitex_margin_read_api"]
    observed_at: datetime
    symbol: str
    side: Literal["buy", "sell"]
    quote_currency: str
    daily_position_fee_rate: Decimal | None
    pool_status: Literal[
        "active", "active_capacity_unknown", "exhausted", "inactive", "unknown"
    ]
    position_id: int | None
    position_status: Literal["Open"] | None
    exchange_reported_extension_fee: Decimal | None
    extension_fee_currency: str | None
    evidence_status: Literal["partial", "complete"]
    chargeable: Literal[False] = False


def build_nobitex_renewal_fee_evidence(
    *,
    symbol: str,
    side: str,
    observed_at: datetime,
    market: dict[str, Any],
    pool_status: str,
    position: dict[str, Any] | None = None,
) -> NobitexRenewalFeeEvidence:
    """Validate a read-only fee snapshot without turning it into a debit.

    positionFeeRate is retained as a *daily* rate. extensionFee is retained
    as the exchange-reported position amount in dstCurrency. Neither field
    is converted into an 8-hour charge. Position evidence is accepted only
    for the documented Open state; terminal positions cannot seed renewal
    accounting.
    """
    if (
        not isinstance(observed_at, datetime)
        or observed_at.tzinfo is None
        or observed_at.utcoffset() is None
    ):
        raise NobitexRenewalEvidenceError("timezone_aware_observation_required")

    normalized_symbol = str(symbol or "").strip().upper()
    normalized_side = str(side or "").strip().lower()
    if not normalized_symbol or normalized_side not in {"buy", "sell"}:
        raise NobitexRenewalEvidenceError("invalid_market_identity")
    if (
        not isinstance(market, dict)
        or str(market.get("symbol", "")).strip().upper() != normalized_symbol
    ):
        raise NobitexRenewalEvidenceError("market_identity_mismatch")
    if market.get(f"{normalized_side}_enabled") is not True:
        raise NobitexRenewalEvidenceError("market_side_not_verified")
    if pool_status not in {
        "active", "active_capacity_unknown", "exhausted", "inactive", "unknown"
    }:
        raise NobitexRenewalEvidenceError("invalid_pool_status")

    quote_currency = str(market.get("quote_currency") or "").strip().upper()
    if not quote_currency:
        raise NobitexRenewalEvidenceError("quote_currency_missing")

    daily_rate = (
        _rate(
            market.get("daily_position_fee_rate"),
            "daily_position_fee_rate",
            maximum=Decimal("1"), error_cls=NobitexRenewalEvidenceError,
        )
        if market.get("daily_position_fee_rate") is not None
        else None
    )

    position_id = None
    position_status = None
    reported_fee = None
    fee_currency = None
    if position is not None:
        if not isinstance(position, dict):
            raise NobitexRenewalEvidenceError("invalid_position_snapshot")
        if (
            str(position.get("srcCurrency", "")).strip().upper()
            + str(position.get("dstCurrency", "")).strip().upper()
        ) != normalized_symbol:
            raise NobitexRenewalEvidenceError("position_market_mismatch")
        if str(position.get("side", "")).strip().lower() != normalized_side:
            raise NobitexRenewalEvidenceError("position_side_mismatch")
        raw_status = str(position.get("status", "")).strip()
        if raw_status != "Open":
            raise NobitexRenewalEvidenceError("position_not_open")
        raw_id = position.get("id")
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or raw_id <= 0:
            raise NobitexRenewalEvidenceError("position_id_missing")
        position_id = raw_id
        position_status = "Open"
        raw_fee = position.get("extensionFee")
        if raw_fee is not None:
            reported_fee = _rate(raw_fee, "extension_fee", maximum=Decimal("1e30"), error_cls=NobitexRenewalEvidenceError)
            fee_currency = str(position.get("dstCurrency") or "").strip().upper()
            if fee_currency != quote_currency:
                raise NobitexRenewalEvidenceError("extension_fee_currency_mismatch")

    complete = (
        daily_rate is not None
        and position_id is not None
        and position_status == "Open"
        and reported_fee is not None
    )
    return NobitexRenewalFeeEvidence(
        source="nobitex_margin_read_api",
        observed_at=observed_at,
        symbol=normalized_symbol,
        side=normalized_side,
        quote_currency=quote_currency,
        daily_position_fee_rate=daily_rate,
        pool_status=pool_status,
        position_id=position_id,
        position_status=position_status,
        exchange_reported_extension_fee=reported_fee,
        extension_fee_currency=fee_currency,
        evidence_status="complete" if complete else "partial",
        chargeable=False,
    )
