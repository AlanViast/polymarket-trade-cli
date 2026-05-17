"""Tests for Deposit Wallet redeem call encoding."""

from __future__ import annotations

from decimal import Decimal

from polymarket_trade.deposit_wallet_redeem import build_redeem_call
from polymarket_trade.trading_contracts import get_trading_contracts
from polymarket_trade.types import Position


def _position(*, negative_risk: bool = False) -> Position:
    return Position(
        token_id="111",
        condition_id="0x" + "ab" * 32,
        title="Resolved market",
        outcome="Yes",
        event_slug="evt",
        size=Decimal("5"),
        negative_risk=negative_risk,
        redeemable=True,
    )


def test_build_redeem_call_standard_adapter():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    call = build_redeem_call(_position(), contracts)
    assert call.target == contracts.ctf_collateral_adapter
    assert call.value == "0"
    assert call.data.startswith("0x")
    assert len(call.data) > 10


def test_build_redeem_call_neg_risk_adapter():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    call = build_redeem_call(_position(negative_risk=True), contracts)
    assert call.target == contracts.neg_risk_ctf_collateral_adapter


def test_build_redeem_call_rejects_missing_condition_id():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    pos = Position(
        token_id="1",
        condition_id="",
        title="t",
        outcome="Yes",
        event_slug="e",
        size=Decimal("1"),
        redeemable=True,
    )
    try:
        build_redeem_call(pos, contracts)
        raise AssertionError("expected ValueError")
    except ValueError as exc:
        assert "conditionId" in str(exc)
