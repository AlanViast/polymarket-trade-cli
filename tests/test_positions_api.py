"""Tests for Polymarket Data API position parsing."""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from polymarket_trade.positions_api import fetch_open_positions


def test_fetch_open_positions_parses_and_filters(monkeypatch):
    rows = [
        {
            "asset": "111",
            "conditionId": "0xcond",
            "title": "Market B",
            "outcome": "No",
            "eventSlug": "event-b",
            "size": 0,
            "avgPrice": 0.5,
            "curPrice": 0.48,
            "negativeRisk": False,
        },
        {
            "asset": "222",
            "conditionId": "0xcond2",
            "title": "Market A",
            "outcome": "Yes",
            "eventSlug": "event-a",
            "size": 5,
            "avgPrice": 0.59,
            "curPrice": 0.585,
            "negativeRisk": True,
            "redeemable": True,
            "outcomeIndex": 0,
        },
    ]

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def get(self, url, params=None):
            assert params == {"user": "0xUSER"}
            req = httpx.Request("GET", url)
            return httpx.Response(200, json=rows, request=req)

    monkeypatch.setattr(
        "polymarket_trade.positions_api.create_httpx_client",
        lambda *a, **k: _FakeClient(),
    )

    positions = fetch_open_positions("0xUSER", base_url="https://data.test")
    assert len(positions) == 1
    p = positions[0]
    assert p.token_id == "222"
    assert p.title == "Market A"
    assert p.outcome == "Yes"
    assert p.size == Decimal("5")
    assert p.avg_price == Decimal("0.59")
    assert p.cur_price == Decimal("0.585")
    assert p.negative_risk is True
    assert p.redeemable is True
    assert p.outcome_index == 0
    assert p.exit_action == "REDEEM"


def test_fetch_open_positions_rejects_non_list(monkeypatch):
    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def get(self, url, params=None):
            req = httpx.Request("GET", url)
            return httpx.Response(200, json={"error": "nope"}, request=req)

    monkeypatch.setattr(
        "polymarket_trade.positions_api.create_httpx_client",
        lambda *a, **k: _FakeClient(),
    )

    with pytest.raises(ValueError, match="unexpected positions"):
        fetch_open_positions("0xUSER")
