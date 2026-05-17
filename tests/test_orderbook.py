"""Tests for order book helpers."""

from __future__ import annotations

from decimal import Decimal

from polymarket_trade.orderbook import fetch_best_ask, fetch_best_bid, fetch_min_order_size


class _FakeBookClient:
    def __init__(self, book):
        self._book = book

    def get_order_book(self, token_id: str):
        return self._book


def test_fetch_best_bid_returns_highest():
    book = {
        "bids": [{"price": "0.40"}, {"price": "0.42"}],
        "asks": [{"price": "0.45"}],
    }
    client = _FakeBookClient(book)
    assert fetch_best_bid(client, "tok") == Decimal("0.42")
    assert fetch_best_ask(client, "tok") == Decimal("0.45")


def test_fetch_best_bid_none_when_empty():
    client = _FakeBookClient({"bids": [], "asks": []})
    assert fetch_best_bid(client, "tok") is None


def test_fetch_min_order_size_from_dict():
    client = _FakeBookClient({"min_order_size": "5"})
    assert fetch_min_order_size(client, "tok") == Decimal("5")
