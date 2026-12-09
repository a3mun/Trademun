"""Regression tests for the AlanChand/TGJU price merge and fallback path."""

import pytest

from core import data_fetcher


def test_complete_alanchand_core_enriches_missing_marquee_prices(monkeypatch):
    requested = []
    calls = []
    alanchand = {
        "dollar": 100.0,
        "geram18": 200.0,
        "sekee": 300.0,
    }
    tgju = {
        "dollar": 95.0,
        "ons": 10.0,
        "brent": 70.0,
    }

    def fake_fetch_html(url, **kwargs):
        requested.append(url)
        calls.append(kwargs)
        return "html"

    monkeypatch.setattr(data_fetcher, "fetch_html", fake_fetch_html)
    monkeypatch.setattr(data_fetcher, "extract_alanchand", lambda _html: alanchand)
    monkeypatch.setattr(data_fetcher, "extract_tgju", lambda _html: tgju)

    result = data_fetcher.fetch_iran_prices()

    assert result["source"] == "AlanChand + TGJU"
    assert result["prices"] == {
        "dollar": 100.0,
        "geram18": 200.0,
        "sekee": 300.0,
        "ons": 10.0,
        "brent": 70.0,
    }
    assert requested == [data_fetcher.ALANCHAND_URL, data_fetcher.TGJU_URL]
    assert calls == [{}, {"timeout": 2, "retries": 0}]

def test_partial_alanchand_response_is_completed_by_tgju(monkeypatch):
    requested = []
    alanchand = {
        "dollar": 110.0,
        "geram18": 0,
        "mesghal": 500.0,
        "invalid": "not-a-price",
    }
    tgju = {
        "dollar": 100.0,
        "geram18": 200.0,
        "sekee": 300.0,
        "ons": 10.0,
        "brent": 70.0,
        "invalid": -1,
    }
    monkeypatch.setattr(
        data_fetcher, "fetch_html", lambda url, **_kwargs: requested.append(url) or url
    )
    monkeypatch.setattr(
        data_fetcher, "extract_alanchand", lambda _html: alanchand
    )
    monkeypatch.setattr(data_fetcher, "extract_tgju", lambda _html: tgju)

    result = data_fetcher.fetch_iran_prices()

    assert result["source"] == "AlanChand + TGJU"
    assert result["prices"] == {
        "dollar": 110.0,
        "geram18": 200.0,
        "sekee": 300.0,
        "ons": 10.0,
        "brent": 70.0,
        "mesghal": 500.0,
    }
    assert requested == [data_fetcher.ALANCHAND_URL, data_fetcher.TGJU_URL]


def test_invalid_prices_are_not_returned_or_fabricated(monkeypatch):
    monkeypatch.setattr(data_fetcher, "fetch_html", lambda _url: "html")
    monkeypatch.setattr(
        data_fetcher,
        "extract_alanchand",
        lambda _html: {"dollar": 0, "geram18": None, "sekee": "300"},
    )
    monkeypatch.setattr(
        data_fetcher, "extract_tgju", lambda _html: {"dollar": -1, "ons": 0}
    )

    result = data_fetcher.fetch_iran_prices()

    assert result["source"] == "None"
    assert result["prices"] == {}
