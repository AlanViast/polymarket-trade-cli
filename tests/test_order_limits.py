"""Tests for marketable BUY notional limits."""

from __future__ import annotations

from decimal import Decimal

import pytest

from polymarket_trade.order_limits import (
    MIN_MARKETABLE_BUY_NOTIONAL_USD,
    buy_notional_usd,
    min_marketable_buy_shares,
)


def test_min_marketable_buy_shares_at_059():
    assert min_marketable_buy_shares(Decimal("0.59")) == Decimal("2")
    assert buy_notional_usd(Decimal("2"), Decimal("0.59")) >= MIN_MARKETABLE_BUY_NOTIONAL_USD


def test_min_marketable_buy_shares_at_one_dollar_price():
    assert min_marketable_buy_shares(Decimal("1")) == Decimal("1")


def test_min_marketable_buy_shares_rejects_non_positive_price():
    with pytest.raises(ValueError):
        min_marketable_buy_shares(Decimal("0"))
