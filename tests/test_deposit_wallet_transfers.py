"""Tests for Deposit Wallet pUSD transfer call encoding."""

from __future__ import annotations

from decimal import Decimal

import pytest
from eth_utils import keccak

from polymarket_trade.deposit_wallet_transfers import (
    PUSD_DECIMALS,
    build_pusd_transfer_call,
    decimal_to_pusd_raw,
    pusd_raw_to_decimal,
)
from polymarket_trade.trading_contracts import get_trading_contracts

_TRANSFER_SELECTOR = keccak(text="transfer(address,uint256)")[:4].hex()


def test_decimal_to_pusd_raw_round_trip():
    raw = decimal_to_pusd_raw(Decimal("10.5"))
    assert raw == 10_500_000
    assert pusd_raw_to_decimal(raw) == Decimal("10.5")


def test_decimal_to_pusd_raw_rejects_too_many_decimals():
    with pytest.raises(ValueError, match="fractional"):
        decimal_to_pusd_raw(Decimal("1.0000001"))


def test_decimal_to_pusd_raw_rejects_non_positive():
    with pytest.raises(ValueError, match="positive"):
        decimal_to_pusd_raw(Decimal("0"))
    with pytest.raises(ValueError, match="positive"):
        decimal_to_pusd_raw(Decimal("-1"))


def test_build_pusd_transfer_call_targets_pusd_and_encodes_transfer():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    recipient = "0x" + "ab" * 20
    raw = decimal_to_pusd_raw(Decimal("1"))

    call = build_pusd_transfer_call(contracts, to=recipient, amount_raw=raw)

    assert call.target == contracts.pusd
    assert call.value == "0"
    assert call.data.startswith("0x" + _TRANSFER_SELECTOR)
    # selector (4) + address (32) + uint256 (32) = 68 bytes = 136 hex chars
    assert len(call.data) == 2 + 2 * (4 + 32 + 32)
    assert recipient.lower().removeprefix("0x") in call.data.lower()


def test_build_pusd_transfer_call_rejects_zero():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    with pytest.raises(ValueError):
        build_pusd_transfer_call(contracts, to="0x" + "ab" * 20, amount_raw=0)


def test_pusd_decimals_matches_constant():
    assert PUSD_DECIMALS == 6
