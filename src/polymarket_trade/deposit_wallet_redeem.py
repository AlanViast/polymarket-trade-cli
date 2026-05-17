"""Build Relayer ``WALLET`` batch call to redeem a resolved position via collateral adapter."""

from __future__ import annotations

from eth_abi import encode
from eth_utils import keccak

from .deposit_wallet_approvals import DepositWalletCall, _as_bytes
from .trading_contracts import TradingContracts
from .types import Position

_REDEEM_SELECTOR = keccak(text="redeemPositions(address,bytes32,bytes32,uint256[])")[:4]
_ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
_ZERO_BYTES32 = b"\x00" * 32


def _condition_id_bytes(condition_id: str) -> bytes:
    hex_part = condition_id.removeprefix("0x")
    if not hex_part or len(hex_part) > 64:
        raise ValueError(f"invalid conditionId: {condition_id!r}")
    return bytes.fromhex(hex_part.zfill(64))


def build_redeem_call(position: Position, contracts: TradingContracts) -> DepositWalletCall:
    """Encode ``CtfCollateralAdapter.redeemPositions`` (or neg-risk variant) for *position*."""
    if not position.condition_id:
        raise ValueError("position is missing conditionId")

    adapter = (
        contracts.neg_risk_ctf_collateral_adapter
        if position.negative_risk
        else contracts.ctf_collateral_adapter
    )
    cond = _condition_id_bytes(position.condition_id)
    body = _as_bytes(
        encode(
            ["address", "bytes32", "bytes32", "uint256[]"],
            [_ZERO_ADDRESS, _ZERO_BYTES32, cond, []],
        )
    )
    return DepositWalletCall(
        target=adapter,
        value="0",
        data="0x" + (_REDEEM_SELECTOR + body).hex(),
    )
