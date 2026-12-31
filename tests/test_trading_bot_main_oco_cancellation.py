from services.trading_bot_main_oco_cancellation import (
    MainOcoCancellationError,
    cancel_main_oco_pair_safely,
)


def _pair_reader(statuses, calls=None):
    calls = calls if calls is not None else []

    def read_order(order_id):
        calls.append(order_id)
        peer_id = 22 if order_id == 11 else 11
        return {
            "id": order_id,
            "pairId": peer_id,
            "status": statuses[order_id],
        }

    return read_order


def test_cancel_main_oco_pair_cancels_once_and_verifies_both_exact_ids():
    reads = []
    writes = []

    def cancel_order(order_id):
        writes.append(order_id)
        return {
            "status": "ok",
            "order": {"id": order_id, "status": "Canceled"},
        }

    snapshots = [
        {11: "Active", 22: "Inactive"},
        {11: "Canceled", 22: "Canceled"},
    ]

    def read_order(order_id):
        reads.append(order_id)
        state = snapshots[0] if len(reads) <= 2 else snapshots[1]
        return {
            "id": order_id,
            "pairId": 22 if order_id == 11 else 11,
            "status": state[order_id],
        }

    result = cancel_main_oco_pair_safely(
        order_ids=[11, 22],
        read_order=read_order,
        cancel_order=cancel_order,
    )

    assert result["outcome"] == "canceled"
    assert result["cancel_requested_order_id"] == 11
    assert writes == [11]
    assert reads == [11, 22, 11, 22]
    assert result["cancel_response_verified"] is True


def test_cancel_main_oco_pair_accepts_documented_updated_status_acknowledgement():
    reads = []
    writes = []

    def read_order(order_id):
        reads.append(order_id)
        status = "Active" if len(reads) <= 2 else "Canceled"
        return {
            "id": order_id,
            "pairId": 22 if order_id == 11 else 11,
            "status": status,
        }

    def cancel_order(order_id):
        writes.append(order_id)
        return {"status": "ok", "updatedStatus": "Canceled"}

    result = cancel_main_oco_pair_safely(
        order_ids=[11, 22],
        read_order=read_order,
        cancel_order=cancel_order,
    )

    assert writes == [11]
    assert result["outcome"] == "canceled"
    assert result["cancel_response_verified"] is True


def test_cancel_main_oco_pair_never_writes_when_a_leg_is_done():
    writes = []
    result = cancel_main_oco_pair_safely(
        order_ids=[11, 22],
        read_order=_pair_reader({11: "Done", 22: "Canceled"}),
        cancel_order=lambda order_id: writes.append(order_id),
    )

    assert result["outcome"] == "executed_unverified"
    assert writes == []


def test_cancel_main_oco_pair_never_writes_for_new_or_mixed_states():
    for statuses in (
        {11: "New", 22: "Active"},
        {11: "Canceled", 22: "Active"},
    ):
        writes = []
        result = cancel_main_oco_pair_safely(
            order_ids=[11, 22],
            read_order=_pair_reader(statuses),
            cancel_order=lambda order_id: writes.append(order_id),
        )
        assert result["outcome"] == "reconciliation_required"
        assert writes == []


def test_cancel_main_oco_pair_rejects_mismatched_exact_id_before_write():
    writes = []

    def read_order(order_id):
        return {
            "id": 999,
            "pairId": 22,
            "status": "Active",
        }

    try:
        cancel_main_oco_pair_safely(
            order_ids=[11, 22],
            read_order=read_order,
            cancel_order=lambda order_id: writes.append(order_id),
        )
    except MainOcoCancellationError as exc:
        assert str(exc) == "oco_cancel_snapshot_id_mismatch"
    else:
        raise AssertionError("expected exact-ID mismatch to fail closed")

    assert writes == []


def test_cancel_timeout_is_resolved_only_by_exact_post_write_reads():
    reads = []
    writes = []

    def read_order(order_id):
        reads.append(order_id)
        status = "Active" if len(reads) <= 2 else "Canceled"
        return {
            "id": order_id,
            "pairId": 22 if order_id == 11 else 11,
            "status": status,
        }

    def cancel_order(order_id):
        writes.append(order_id)
        raise TimeoutError("ambiguous transport result")

    result = cancel_main_oco_pair_safely(
        order_ids=[11, 22],
        read_order=read_order,
        cancel_order=cancel_order,
    )

    assert writes == [11]
    assert reads == [11, 22, 11, 22]
    assert result["outcome"] == "canceled"
    assert result["cancel_response_verified"] is False

def test_cancel_main_oco_pair_already_canceled_is_idempotent_without_write():
    writes = []
    result = cancel_main_oco_pair_safely(
        order_ids=[11, 22],
        read_order=_pair_reader({11: "Canceled", 22: "Canceled"}),
        cancel_order=lambda order_id: writes.append(order_id),
    )

    assert result["outcome"] == "canceled"
    assert result["cancel_requested_order_id"] is None
    assert writes == []


def test_cancel_main_oco_pair_unknown_status_fails_closed_without_write():
    writes = []
    result = cancel_main_oco_pair_safely(
        order_ids=[11, 22],
        read_order=_pair_reader({11: "PartiallyFilled", 22: "Active"}),
        cancel_order=lambda order_id: writes.append(order_id),
    )

    assert result["outcome"] == "reconciliation_required"
    assert writes == []


def test_cancel_main_oco_pair_rejects_wrong_peer_id_before_write():
    writes = []

    def read_order(order_id):
        return {
            "id": order_id,
            "pairId": 77,
            "status": "Active",
        }

    try:
        cancel_main_oco_pair_safely(
            order_ids=[11, 22],
            read_order=read_order,
            cancel_order=lambda order_id: writes.append(order_id),
        )
    except MainOcoCancellationError as exc:
        assert str(exc) == "oco_cancel_snapshot_pair_mismatch"
    else:
        raise AssertionError("expected exact pair mismatch to fail closed")

    assert writes == []


def test_cancel_main_oco_pair_rejects_duplicate_ids_before_any_read_or_write():
    reads = []
    writes = []

    try:
        cancel_main_oco_pair_safely(
            order_ids=[11, 11],
            read_order=lambda order_id: reads.append(order_id),
            cancel_order=lambda order_id: writes.append(order_id),
        )
    except MainOcoCancellationError as exc:
        assert str(exc) == "duplicate_oco_order_id"
    else:
        raise AssertionError("expected duplicate OCO ids to fail closed")

    assert reads == []
    assert writes == []

