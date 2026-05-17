"""CLOB order sizing rules shared by CLI commands."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal

# Polymarket rejects marketable BUY orders when size * price < $1 USDC.
MIN_MARKETABLE_BUY_NOTIONAL_USD = Decimal("1")


def buy_notional_usd(size: Decimal, price: Decimal) -> Decimal:
    """Return approximate USDC notional for a BUY (shares × limit price)."""
    return size * price


def min_marketable_buy_shares(price: Decimal) -> Decimal:
    """Minimum whole shares so notional at *price* is at least $1."""
    if price <= 0:
        raise ValueError("price must be positive")
    return (MIN_MARKETABLE_BUY_NOTIONAL_USD / price).to_integral_value(
        rounding=ROUND_CEILING
    )
