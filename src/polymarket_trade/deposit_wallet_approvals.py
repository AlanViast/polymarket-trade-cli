"""Build Relayer ``WALLET`` batch calls for standard Deposit Wallet token approvals."""

from __future__ import annotations

from dataclasses import dataclass

from eth_abi import encode
from eth_utils import keccak

from .trading_contracts import TradingContracts

MAX_UINT256 = 2**256 - 1


def _selector_bytes(signature: str) -> bytes:
    return keccak(text=signature)[:4]


def _as_bytes(value: bytes | str) -> bytes:
    if isinstance(value, str):
        return bytes.fromhex(value.removeprefix("0x"))
    return bytes(value)


_APPROVE_SELECTOR = _selector_bytes("approve(address,uint256)")
_SET_APPROVAL_FOR_ALL_SELECTOR = _selector_bytes("setApprovalForAll(address,bool)")


@dataclass(frozen=True)
class DepositWalletCall:
    target: str
    value: str
    data: str


def _encode_approve(spender: str, amount: int = MAX_UINT256) -> str:
    body = _as_bytes(encode(["address", "uint256"], [spender, amount]))
    return "0x" + (_APPROVE_SELECTOR + body).hex()


def _encode_set_approval_for_all(operator: str, approved: bool = True) -> str:
    body = _as_bytes(encode(["address", "bool"], [operator, approved]))
    return "0x" + (_SET_APPROVAL_FOR_ALL_SELECTOR + body).hex()


def _approve_call(pusd: str, spender: str) -> DepositWalletCall:
    return DepositWalletCall(
        target=pusd,
        value="0",
        data=_encode_approve(spender),
    )


def _set_approval_for_all_call(ctf: str, operator: str) -> DepositWalletCall:
    return DepositWalletCall(
        target=ctf,
        value="0",
        data=_encode_set_approval_for_all(operator),
    )


def build_all_approval_calls(contracts: TradingContracts) -> list[DepositWalletCall]:
    """Return approval calls for full CLOB / CTF / neg-risk trading on Polygon."""
    p = contracts.pusd
    c = contracts.ctf
    return [
        _approve_call(p, contracts.ctf),
        _approve_call(p, contracts.ctf_exchange),
        _approve_call(p, contracts.neg_risk_ctf_exchange),
        _approve_call(p, contracts.neg_risk_adapter),
        _approve_call(p, contracts.ctf_collateral_adapter),
        _approve_call(p, contracts.neg_risk_ctf_collateral_adapter),
        _set_approval_for_all_call(c, contracts.ctf_exchange),
        _set_approval_for_all_call(c, contracts.neg_risk_ctf_exchange),
        _set_approval_for_all_call(c, contracts.neg_risk_adapter),
        _set_approval_for_all_call(c, contracts.ctf_collateral_adapter),
        _set_approval_for_all_call(c, contracts.neg_risk_ctf_collateral_adapter),
    ]
