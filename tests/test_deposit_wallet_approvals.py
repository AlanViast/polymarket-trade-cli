"""Tests for Deposit Wallet approval call encoding."""

from __future__ import annotations

from polymarket_trade.deposit_wallet_approvals import (
    build_all_approval_calls,
)
from polymarket_trade.trading_contracts import get_trading_contracts

_APPROVE_SELECTOR = "095ea7b3"
_SET_APPROVAL_SELECTOR = "a22cb465"


def test_build_all_approval_calls_count_and_selectors():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    calls = build_all_approval_calls(contracts)
    assert len(calls) == 11
    for call in calls:
        assert call.value == "0"
        assert call.data.startswith("0x")

    approve_calls = [c for c in calls if c.data.startswith(f"0x{_APPROVE_SELECTOR}")]
    assert len(approve_calls) == 6
    for call in approve_calls:
        assert call.target == contracts.pusd

    erc1155_calls = [
        c for c in calls if c.data.startswith(f"0x{_SET_APPROVAL_SELECTOR}")
    ]
    assert len(erc1155_calls) == 5
    for call in erc1155_calls:
        assert call.target == contracts.ctf

    operators_lower = "".join(c.data.lower() for c in erc1155_calls)
    for operator in (
        contracts.ctf_exchange,
        contracts.neg_risk_ctf_exchange,
        contracts.neg_risk_adapter,
        contracts.ctf_collateral_adapter,
        contracts.neg_risk_ctf_collateral_adapter,
    ):
        assert operator.lower().removeprefix("0x") in operators_lower


def test_approve_spender_addresses_present():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    calls = build_all_approval_calls(contracts)
    combined = "".join(c.data.lower() for c in calls)
    for spender in (
        contracts.ctf,
        contracts.ctf_exchange,
        contracts.neg_risk_ctf_exchange,
        contracts.neg_risk_adapter,
        contracts.ctf_collateral_adapter,
        contracts.neg_risk_ctf_collateral_adapter,
    ):
        assert spender.lower().removeprefix("0x") in combined
