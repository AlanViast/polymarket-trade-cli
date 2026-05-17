"""Build Relayer ``WALLET`` batch call to transfer pUSD out of a Deposit Wallet."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from eth_abi import encode
from eth_utils import keccak, to_checksum_address

from .deposit_wallet_approvals import DepositWalletCall, _as_bytes
from .trading_contracts import TradingContracts

PUSD_DECIMALS = 6
_PUSD_UNIT = 10**PUSD_DECIMALS
_MAX_UINT256 = 2**256 - 1

_TRANSFER_SELECTOR = keccak(text="transfer(address,uint256)")[:4]


def decimal_to_pusd_raw(amount: Decimal) -> int:
    """Convert a human-readable pUSD amount to a 6-decimal integer.

    Raises ``ValueError`` if *amount* is non-positive, not finite, or has more
    than 6 fractional digits.
    """
    if not isinstance(amount, Decimal):
        raise TypeError(f"amount must be Decimal, got {type(amount).__name__}")
    if not amount.is_finite():
        raise ValueError(f"amount must be finite, got {amount}")
    if amount <= 0:
        raise ValueError(f"amount must be positive, got {amount}")

    scaled = amount * _PUSD_UNIT
    if scaled != scaled.to_integral_value():
        raise ValueError(
            f"amount has more than {PUSD_DECIMALS} fractional digits: {amount}"
        )
    raw = int(scaled)
    if raw > _MAX_UINT256:
        raise ValueError(f"amount exceeds uint256: {amount}")
    return raw


def pusd_raw_to_decimal(raw: int) -> Decimal:
    """Inverse of :func:`decimal_to_pusd_raw`."""
    try:
        return Decimal(int(raw)) / _PUSD_UNIT
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"invalid pUSD raw amount: {raw!r}") from exc


def build_pusd_transfer_call(
    contracts: TradingContracts,
    *,
    to: str,
    amount_raw: int,
) -> DepositWalletCall:
    """Encode ``pUSD.transfer(to, amount_raw)`` as a Deposit Wallet batch call."""
    if amount_raw <= 0:
        raise ValueError(f"amount_raw must be positive, got {amount_raw}")
    if amount_raw > _MAX_UINT256:
        raise ValueError(f"amount_raw exceeds uint256: {amount_raw}")
    recipient = to_checksum_address(to)
    body = _as_bytes(encode(["address", "uint256"], [recipient, amount_raw]))
    return DepositWalletCall(
        target=contracts.pusd,
        value="0",
        data="0x" + (_TRANSFER_SELECTOR + body).hex(),
    )
