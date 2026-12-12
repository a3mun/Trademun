from decimal import Decimal

import pytest

from services.trading_bot_paper_costs import (
    PaperExecutionCostError,
    validate_paper_execution_costs,
)


def test_paper_execution_costs_are_normalized_as_user_estimates_only():
    result = validate_paper_execution_costs(
        fee_rate="0.001", exit_slippage_rate="0.0005"
    )
    assert result["fee_rate"] == "0.001"
    assert result["exit_slippage_rate"] == "0.0005"
    assert result["renewal_fee_per_candle"] == "0"
    assert result["cost_source"] == "user_estimate"
    assert result["execution_authorized"] is False


@pytest.mark.parametrize(
    ("fee", "slippage"),
    [
        ("NaN", "0"),
        ("Infinity", "0"),
        ("-0.1", "0"),
        ("0.1001", "0"),
        ("0.001", "0.0501"),
        ("0", "-0.001"),
    ],
)
def test_invalid_paper_execution_cost_assumptions_are_rejected(fee, slippage):
    with pytest.raises(PaperExecutionCostError):
        validate_paper_execution_costs(
            fee_rate=fee, exit_slippage_rate=slippage
        )

def test_paper_execution_costs_accept_documented_ui_upper_bounds():
    costs = validate_paper_execution_costs(
        fee_rate="0.1",
        exit_slippage_rate="0.05",
    )
    assert costs["fee_rate"] == "0.1"
    assert costs["exit_slippage_rate"] == "0.05"


from datetime import datetime, timezone

from services.trading_bot_paper_costs import (
    NobitexRenewalEvidenceError,
    build_nobitex_renewal_fee_evidence,
)


def _nobitex_market():
    return {
        "symbol": "BTCUSDT",
        "quote_currency": "USDT",
        "buy_enabled": True,
        "sell_enabled": True,
        "daily_position_fee_rate": "0.001",
    }


def _nobitex_position(**overrides):
    position = {
        "id": 128,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "sell",
        "status": "Open",
        "extensionFee": "0.25",
    }
    position.update(overrides)
    return position


def test_nobitex_renewal_snapshot_is_validated_as_non_chargeable_evidence():
    evidence = build_nobitex_renewal_fee_evidence(
        symbol="BTCUSDT",
        side="sell",
        observed_at=datetime(2026, 12, 12, 12, tzinfo=timezone.utc),
        market=_nobitex_market(),
        pool_status="exhausted",
        position=_nobitex_position(),
    )

    assert evidence.daily_position_fee_rate == Decimal("0.001")
    assert evidence.exchange_reported_extension_fee == Decimal("0.25")
    assert evidence.extension_fee_currency == "USDT"
    assert evidence.evidence_status == "complete"
    # An observed amount is not proof of an incremental 8-hour debit.
    assert evidence.chargeable is False


def test_nobitex_daily_rate_is_never_relabelled_as_an_eight_hour_rate():
    evidence = build_nobitex_renewal_fee_evidence(
        symbol="BTCUSDT",
        side="buy",
        observed_at=datetime(2026, 12, 12, 12, tzinfo=timezone.utc),
        market=_nobitex_market(),
        pool_status="active",
    )

    assert evidence.daily_position_fee_rate == Decimal("0.001")
    assert evidence.exchange_reported_extension_fee is None
    assert evidence.evidence_status == "partial"
    assert evidence.chargeable is False


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"symbol": "ETHUSDT"}, "market_identity_mismatch"),
        ({"side": "short"}, "invalid_market_identity"),
        ({"pool_status": "depleted-ish"}, "invalid_pool_status"),
    ],
)
def test_nobitex_renewal_evidence_rejects_mismatched_or_unknown_metadata(kwargs, error):
    args = {
        "symbol": "BTCUSDT",
        "side": "sell",
        "observed_at": datetime(2026, 12, 12, 12, tzinfo=timezone.utc),
        "market": _nobitex_market(),
        "pool_status": "unknown",
        "position": None,
    }
    args.update(kwargs)
    with pytest.raises(NobitexRenewalEvidenceError, match=error):
        build_nobitex_renewal_fee_evidence(**args)


def test_nobitex_renewal_evidence_rejects_wrong_position_side_and_fee_currency():
    common = {
        "symbol": "BTCUSDT",
        "side": "sell",
        "observed_at": datetime(2026, 12, 12, 12, tzinfo=timezone.utc),
        "market": _nobitex_market(),
        "pool_status": "exhausted",
    }
    with pytest.raises(NobitexRenewalEvidenceError, match="position_side_mismatch"):
        build_nobitex_renewal_fee_evidence(
            **common, position=_nobitex_position(side="buy")
        )
    with pytest.raises(NobitexRenewalEvidenceError, match="position_market_mismatch"):
        build_nobitex_renewal_fee_evidence(
            **common, position=_nobitex_position(dstCurrency="irt")
        )


def test_nobitex_renewal_evidence_requires_timezone_aware_observation():
    with pytest.raises(NobitexRenewalEvidenceError, match="timezone_aware_observation_required"):
        build_nobitex_renewal_fee_evidence(
            symbol="BTCUSDT",
            side="sell",
            observed_at=datetime(2026, 12, 12, 12),
            market=_nobitex_market(),
            pool_status="unknown",
        )
