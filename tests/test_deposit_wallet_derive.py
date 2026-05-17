"""Unit tests for CREATE2 Deposit Wallet address derivation."""

from __future__ import annotations

import pytest

from polymarket_trade.deposit_wallet_derive import derive_deposit_wallet
from polymarket_trade.relayer_contracts import get_deposit_wallet_contracts

# Golden vector: Polygon mainnet contracts + owner 0x...01 (verified against TS derive.ts logic).
_GOLDEN_OWNER = "0x0000000000000000000000000000000000000001"
_GOLDEN_ADDRESS = "0x57ffBc34De23124fAeb8387fcd689d314E57aCcD"


def test_derive_deposit_wallet_polygon_golden():
    contracts = get_deposit_wallet_contracts(137)
    address = derive_deposit_wallet(
        _GOLDEN_OWNER,
        contracts.factory,
        contracts.implementation,
    )
    assert address == _GOLDEN_ADDRESS


def test_derive_is_deterministic():
    contracts = get_deposit_wallet_contracts(137)
    a = derive_deposit_wallet(
        "0xAbC0000000000000000000000000000000000001",
        contracts.factory,
        contracts.implementation,
    )
    b = derive_deposit_wallet(
        "0xabc0000000000000000000000000000000000001",
        contracts.factory,
        contracts.implementation,
    )
    assert a == b


def test_unsupported_chain_raises():
    with pytest.raises(ValueError, match="chain_id=999"):
        get_deposit_wallet_contracts(999)
