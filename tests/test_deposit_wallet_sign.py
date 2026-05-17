"""Tests for Deposit Wallet batch EIP-712 signing."""

from __future__ import annotations

from polymarket_trade.deposit_wallet_approvals import (
    DepositWalletCall,
    build_all_approval_calls,
)
from polymarket_trade.deposit_wallet_sign import (
    build_wallet_batch_payload,
    sign_deposit_wallet_batch,
)
from polymarket_trade.trading_contracts import get_trading_contracts

_PRIVATE_KEY = "0x" + "11" * 32
_WALLET = "0x7a57144fAfde87F5cE4a880D570BAe58eeBC83f2"
_FACTORY = "0x00000000000Fb5C9ADea0298D729A0CB3823Cc07"


def test_sign_deposit_wallet_batch_deterministic():
    contracts = get_trading_contracts(137)
    assert contracts is not None
    calls = build_all_approval_calls(contracts)
    sig1 = sign_deposit_wallet_batch(
        _PRIVATE_KEY,
        chain_id=137,
        wallet_address=_WALLET,
        nonce="0",
        deadline="9999999999",
        calls=calls,
    )
    sig2 = sign_deposit_wallet_batch(
        _PRIVATE_KEY,
        chain_id=137,
        wallet_address=_WALLET,
        nonce="0",
        deadline="9999999999",
        calls=calls,
    )
    assert sig1 == sig2
    assert sig1.startswith("0x")
    assert len(sig1) == 132  # 0x + 130 hex chars = 65 bytes


def test_build_wallet_batch_payload_shape():
    call = DepositWalletCall(
        target="0xC011a7E12a19f7B1f670d46F03B03f3342E82DFB",
        value="0",
        data="0x095ea7b300",
    )
    payload = build_wallet_batch_payload(
        from_address="0x" + "22" * 20,
        factory=_FACTORY,
        wallet_address=_WALLET,
        nonce="3",
        deadline="1700000000",
        signature="0x" + "ab" * 65,
        calls=[call],
    )
    assert payload["type"] == "WALLET"
    assert payload["nonce"] == "3"
    assert payload["depositWalletParams"]["depositWallet"] == _WALLET
    assert payload["depositWalletParams"]["deadline"] == "1700000000"
    assert len(payload["depositWalletParams"]["calls"]) == 1
    assert payload["depositWalletParams"]["calls"][0]["target"] == call.target
