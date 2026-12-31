import pytest

from services.trading_bot_main_oco import (
    MainOcoPlanningError,
    verify_main_oco_aggregate_snapshot,
)


def _sample_pairs():
    return [
        {"target": "TP1", "amount": "1.0", "exchange_order_ids": [101, 102]},
        {"target": "TP2", "amount": "2.0", "exchange_order_ids": [201, 202]},
        {"target": "TP3", "amount": "3.0", "exchange_order_ids": [301, 302]},
    ]


def _pair_rows(id_a, id_b, amount, status_a, status_b):
    return [
        {"id": id_a, "pairId": id_b, "amount": amount, "status": status_a},
        {"id": id_b, "pairId": id_a, "amount": amount, "status": status_b},
    ]


def _long_position(*, liability="6.0", liability_in_order="6.0"):
    return {
        "id": 77,
        "status": "open",
        "side": "buy",
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "liability": liability,
        "liabilityInOrder": liability_in_order,
        "assetInOrder": "0",
        "totalAsset": "10.0",
    }


def _short_position(*, liability="6.0", liability_in_order="6.0"):
    return {
        "id": 77,
        "status": "open",
        "side": "sell",
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "liability": liability,
        "liabilityInOrder": liability_in_order,
        "assetInOrder": "100.0",
        "totalAsset": "500.0",
    }


def test_aggregate_snapshot_full_three_pairs_active_long_and_short():
    snaps = {
        "TP1": _pair_rows(101, 102, "1.0", "Active", "Inactive"),
        "TP2": _pair_rows(201, 202, "2.0", "Active", "Inactive"),
        "TP3": _pair_rows(301, 302, "3.0", "Active", "Inactive"),
    }
    res_long = verify_main_oco_aggregate_snapshot(
        position=_long_position(),
        expected_position_id=77,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_sample_pairs(),
        exchange_snapshots=snaps,
    )
    assert res_long["active_oco_amount"] == "6.0"
    assert res_long["remaining_liability"] == "0.0"

    res_short = verify_main_oco_aggregate_snapshot(
        position=_short_position(),
        expected_position_id=77,
        market_symbol="BTCUSDT",
        direction="short",
        oco_pairs=_sample_pairs(),
        exchange_snapshots=snaps,
    )
    assert res_short["active_oco_amount"] == "6.0"


def test_aggregate_snapshot_partial_cancel_long_succeeds_when_reserved_matches():
    snaps = {
        "TP1": _pair_rows(101, 102, "1.0", "Canceled", "Canceled"),
        "TP2": _pair_rows(201, 202, "2.0", "Active", "Inactive"),
        "TP3": _pair_rows(301, 302, "3.0", "Active", "Inactive"),
    }
    res = verify_main_oco_aggregate_snapshot(
        position=_long_position(liability="6.0", liability_in_order="5.0"),
        expected_position_id=77,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_sample_pairs(),
        exchange_snapshots=snaps,
    )
    assert res["active_oco_amount"] == "5.0"
    assert res["remaining_liability"] == "1.0"


def test_aggregate_snapshot_all_canceled_long_succeeds_with_zero_reserve():
    snaps = {
        "TP1": _pair_rows(101, 102, "1.0", "Canceled", "Canceled"),
        "TP2": _pair_rows(201, 202, "2.0", "Canceled", "Canceled"),
        "TP3": _pair_rows(301, 302, "3.0", "Canceled", "Canceled"),
    }
    res = verify_main_oco_aggregate_snapshot(
        position=_long_position(liability="6.0", liability_in_order="0"),
        expected_position_id=77,
        market_symbol="BTCUSDT",
        direction="long",
        oco_pairs=_sample_pairs(),
        exchange_snapshots=snaps,
    )
    assert res["active_oco_amount"] == "0"
    assert res["remaining_liability"] == "6.0"


@pytest.mark.parametrize("bad_status", ["Done", "Unknown", "Pending"])
def test_aggregate_snapshot_fails_closed_on_done_or_unknown_status(bad_status):
    snaps = {
        "TP1": _pair_rows(101, 102, "1.0", bad_status, "Canceled"),
        "TP2": _pair_rows(201, 202, "2.0", "Active", "Inactive"),
        "TP3": _pair_rows(301, 302, "3.0", "Active", "Inactive"),
    }
    with pytest.raises(MainOcoPlanningError, match="oco_pair_status_unresolved"):
        verify_main_oco_aggregate_snapshot(
            position=_long_position(liability="6.0", liability_in_order="5.0"),
            expected_position_id=77,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=_sample_pairs(),
            exchange_snapshots=snaps,
        )


def test_aggregate_snapshot_fails_closed_on_short_partial_and_reserve_mismatch():
    snaps = {
        "TP1": _pair_rows(101, 102, "1.0", "Canceled", "Canceled"),
        "TP2": _pair_rows(201, 202, "2.0", "Active", "Inactive"),
        "TP3": _pair_rows(301, 302, "3.0", "Active", "Inactive"),
    }
    with pytest.raises(MainOcoPlanningError, match="oco_partial_short_reservation_unverified"):
        verify_main_oco_aggregate_snapshot(
            position=_short_position(liability="6.0", liability_in_order="5.0"),
            expected_position_id=77,
            market_symbol="BTCUSDT",
            direction="short",
            oco_pairs=_sample_pairs(),
            exchange_snapshots=snaps,
        )

    with pytest.raises(MainOcoPlanningError, match="oco_position_liability_reservation_mismatch"):
        verify_main_oco_aggregate_snapshot(
            position=_long_position(liability="6.0", liability_in_order="4.0"),
            expected_position_id=77,
            market_symbol="BTCUSDT",
            direction="long",
            oco_pairs=_sample_pairs(),
            exchange_snapshots=snaps,
        )

    with pytest.raises(MainOcoPlanningError, match="unsupported_oco_market"):
        verify_main_oco_aggregate_snapshot(
            position=_long_position(liability="6.0", liability_in_order="5.0"),
            expected_position_id=77,
            market_symbol="BTCIRT",
            direction="long",
            oco_pairs=_sample_pairs(),
            exchange_snapshots=snaps,
        )
