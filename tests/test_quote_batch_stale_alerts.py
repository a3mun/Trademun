"""Regression tests for quote freshness exposed to price-alert consumers."""

import asyncio
from types import SimpleNamespace

from api.routers.analyze import (
    QuoteBatchItem,
    QuoteBatchRequest,
    quote_batch_endpoint,
)


def test_quote_batch_exposes_stale_status(monkeypatch):
    quotes = {
        ("BTC-USD", "nobitex"): {"price": 50000.0, "is_stale": False},
        ("فولاد", "tsetmc"): {"price": 2500.0, "is_stale": True},
    }

    monkeypatch.setattr(
        "services.analyzer_service.quote",
        lambda ticker, source: quotes[(ticker, source)],
    )
    payload = QuoteBatchRequest(
        items=[
            QuoteBatchItem(ticker="BTC-USD", source="nobitex"),
            QuoteBatchItem(ticker="فولاد", source="tsetmc"),
        ]
    )

    response = asyncio.run(
        quote_batch_endpoint(
            payload,
            SimpleNamespace(),
            SimpleNamespace(is_admin=True),
        )
    )

    items = {(item["ticker"], item["source"]): item for item in response["items"]}
    assert items[("BTC-USD", "nobitex")]["price"] == 50000.0
    assert items[("BTC-USD", "nobitex")]["is_stale"] is False
    assert items[("فولاد", "tsetmc")]["price"] == 2500.0
    assert items[("فولاد", "tsetmc")]["is_stale"] is True


def test_quote_batch_marks_missing_quote_as_stale(monkeypatch):
    monkeypatch.setattr("services.analyzer_service.quote", lambda **kwargs: None)
    payload = QuoteBatchRequest(
        items=[QuoteBatchItem(ticker="BTC-USD", source="nobitex")]
    )

    response = asyncio.run(
        quote_batch_endpoint(
            payload,
            SimpleNamespace(),
            SimpleNamespace(is_admin=True),
        )
    )

    assert response["items"] == [
        {
            "ticker": "BTC-USD",
            "source": "nobitex",
            "price": None,
            "is_stale": True,
        }
    ]
