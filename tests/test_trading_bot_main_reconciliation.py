from datetime import datetime, timezone

import pytest

from services.trading_bot_main_reconciliation import (
    MainOrderReconciliationError,
    reconcile_margin_entry_position,
)


SUBMITTED_AT = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)


def entry_order(**overrides):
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
        "created_at": "2026-12-27T10:00:00.100000+00:00",
        **overrides,
    }


def position(**overrides):
    return {
        "id": 9901,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "status": "Open",
        "leverage": "2.5",
        "createdAt": "2026-12-27T10:00:00.200000+00:00",
        "openedAt": "2026-12-27T10:00:02+00:00",
        "delegatedAmount": "0.01",
        **overrides,
    }


def reconcile(order=None, positions=None, **kwargs):
    return reconcile_margin_entry_position(
        exchange_order_id=7001,
        order=order or entry_order(),
        positions=positions if positions is not None else [position()],
        market_symbol="BTCUSDT",
        direction="long",
        submitted_at=SUBMITTED_AT,
        **kwargs,
    )


def test_uniquely_matches_margin_order_to_position_using_exchange_request_timestamp():
    result = reconcile()
    assert result["state"] == "position_open_unprotected"
    assert result["position_id"] == 9901
    assert result["matched_amount"] == "0.01000000"


def test_partial_fill_on_canceled_entry_still_requires_position_protection():
    result = reconcile(
        order=entry_order(status="Canceled", matchedAmount="0.004"),
        positions=[position(delegatedAmount="0.004")],
    )
    assert result["state"] == "position_open_unprotected"
    assert result["position_id"] == 9901
    assert result["order_status"] == "canceled"


def test_zero_fill_does_not_associate_a_position():
    result = reconcile(order=entry_order(status="Active", matchedAmount="0"))
    assert result["state"] == "awaiting_fill"
    assert result["position_id"] is None


def test_partial_fill_with_open_entry_remainder_is_not_associated_or_protected():
    result = reconcile(
        order=entry_order(status="Active", matchedAmount="0.004"),
        positions=[position(delegatedAmount="0.004")],
    )
    assert result["state"] == "entry_order_remainder_open"
    assert result["position_id"] is None
    assert result["matched_amount"] == "0.004"
    assert result["remaining_amount"] == "0.00600000"


def test_duplicate_matching_positions_are_ambiguous_and_never_guessed():
    result = reconcile(positions=[position(), position(id=9902)])
    assert result["state"] == "position_match_ambiguous"
    assert result["position_id"] is None
    assert result["candidate_count"] == 2


def test_position_not_yet_visible_remains_unassociated():
    result = reconcile(positions=[position(createdAt="2026-12-27T10:00:20+00:00")])
    assert result["state"] == "position_not_yet_visible"
    assert result["position_id"] is None


def test_closed_position_is_reported_as_closed_before_protection():
    result = reconcile(positions=[position(status="Closed")])
    assert result["state"] == "position_closed_pre_protection"
    assert result["position_id"] == 9901


@pytest.mark.parametrize(
    ("order", "error"),
    [
        (entry_order(id=7002), "exchange_order_id_mismatch"),
        (entry_order(tradeType="Spot"), "order_is_not_margin"),
        (entry_order(type="sell"), "exchange_order_side_mismatch"),
        (entry_order(side="close"), "exchange_order_is_not_entry"),
        (entry_order(side=None), "exchange_order_is_not_entry"),
        (entry_order(matchedAmount="0.02"), "matched_amount_exceeds_order_amount"),
        (entry_order(created_at="not-a-date"), "order_created_at_unavailable"),
    ],
)
def test_malformed_or_mismatched_exchange_order_is_rejected(order, error):
    with pytest.raises(MainOrderReconciliationError, match=error):
        reconcile(order=order)


@pytest.mark.parametrize(
    ("order_id", "error"),
    [
        (True, "invalid_exchange_order_id"),
        (7001.5, "invalid_exchange_order_id"),
        ("07001", "invalid_exchange_order_id"),
    ],
)
def test_noncanonical_exchange_order_identifiers_are_rejected(order_id, error):
    with pytest.raises(MainOrderReconciliationError, match=error):
        reconcile(order=entry_order(id=order_id))


def test_boolean_exchange_position_identifier_is_rejected():
    with pytest.raises(MainOrderReconciliationError, match="invalid_exchange_position_id"):
        reconcile(positions=[position(id=True)])


def test_naive_submitted_timestamp_is_rejected():
    with pytest.raises(MainOrderReconciliationError, match="submitted_at_unavailable"):
        reconcile_margin_entry_position(
            exchange_order_id=7001,
            order=entry_order(),
            positions=[position()],
            market_symbol="BTCUSDT",
            direction="long",
            submitted_at=datetime(2026, 12, 27, 10, 0),
        )



def test_documented_new_order_status_with_zero_fill_waits_for_fill():
    result = reconcile(order=entry_order(status="New", matchedAmount="0"))
    assert result["state"] == "awaiting_fill"
    assert result["order_status"] == "new"
