"""Deterministic Deposit Wallet address derivation (CREATE2).

Port of ``deriveDepositWallet`` from
``@polymarket/builder-relayer-client`` ``src/builder/derive.ts``.
"""

from __future__ import annotations

from eth_abi import encode
from eth_utils import keccak, to_checksum_address

# Solady LibClone.initCodeHashERC1967 constants (viem / TS SDK)
ERC1967_CONST1 = bytes.fromhex(
    "cc3735a920a3ca505d382bbc545af43d6000803e6038573d6000fd5b3d6000f3"
)
ERC1967_CONST2 = bytes.fromhex(
    "5155f3363d3d373d3d363d7f360894a13ba1a3210667c828492db98dca3e2076"
)
ERC1967_PREFIX = 0x61003D3D8160233D3973


def _init_code_hash_erc1967(implementation: str, args: bytes) -> bytes:
    n = len(args)
    combined = ERC1967_PREFIX + (n << 56)
    prefix_bytes = combined.to_bytes(10, byteorder="big")
    impl_bytes = bytes.fromhex(implementation.removeprefix("0x").lower())
    if len(impl_bytes) != 20:
        raise ValueError(f"invalid implementation address: {implementation}")
    payload = prefix_bytes + impl_bytes + b"\x60\x09" + ERC1967_CONST2 + ERC1967_CONST1 + args
    return keccak(payload)


def _create2_address(factory: str, salt: bytes, bytecode_hash: bytes) -> str:
    factory_bytes = bytes.fromhex(factory.removeprefix("0x").lower())
    digest = keccak(b"\xff" + factory_bytes + salt + bytecode_hash)
    return to_checksum_address(digest[-20:])


def derive_deposit_wallet(owner: str, factory: str, implementation: str) -> str:
    """Compute the CREATE2 Deposit Wallet address for ``owner``."""
    owner = to_checksum_address(owner)
    factory = to_checksum_address(factory)
    implementation = to_checksum_address(implementation)

    owner_bytes = bytes.fromhex(owner.removeprefix("0x"))
    wallet_id = owner_bytes.rjust(32, b"\x00")

    args = encode(["address", "bytes32"], [factory, wallet_id])
    salt = keccak(args)
    bytecode_hash = _init_code_hash_erc1967(implementation, args)
    return _create2_address(factory, salt, bytecode_hash)
