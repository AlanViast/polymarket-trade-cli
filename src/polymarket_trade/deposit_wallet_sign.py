"""EIP-712 signing and Relayer payload assembly for Deposit Wallet ``WALLET`` batches."""

from __future__ import annotations

from eth_account import Account

from .deposit_wallet_approvals import DepositWalletCall

TX_TYPE_WALLET = "WALLET"

DEPOSIT_WALLET_DOMAIN_NAME = "DepositWallet"
DEPOSIT_WALLET_DOMAIN_VERSION = "1"

DEPOSIT_WALLET_TYPES = {
    "EIP712Domain": [
        {"name": "name", "type": "string"},
        {"name": "version", "type": "string"},
        {"name": "chainId", "type": "uint256"},
        {"name": "verifyingContract", "type": "address"},
    ],
    "Call": [
        {"name": "target", "type": "address"},
        {"name": "value", "type": "uint256"},
        {"name": "data", "type": "bytes"},
    ],
    "Batch": [
        {"name": "wallet", "type": "address"},
        {"name": "nonce", "type": "uint256"},
        {"name": "deadline", "type": "uint256"},
        {"name": "calls", "type": "Call[]"},
    ],
}


def _call_to_typed_data(call: DepositWalletCall) -> dict:
    data = call.data
    if isinstance(data, str):
        data = bytes.fromhex(data.removeprefix("0x"))
    return {
        "target": call.target,
        "value": int(call.value),
        "data": data,
    }


def _call_to_relayer_dict(call: DepositWalletCall) -> dict[str, str]:
    return {
        "target": call.target,
        "value": call.value,
        "data": call.data,
    }


def sign_deposit_wallet_batch(
    private_key: str,
    *,
    chain_id: int,
    wallet_address: str,
    nonce: str,
    deadline: str,
    calls: list[DepositWalletCall],
) -> str:
    """Sign a Deposit Wallet batch; returns ``0x``-prefixed 65-byte ECDSA signature."""
    full_message = {
        "primaryType": "Batch",
        "types": DEPOSIT_WALLET_TYPES,
        "domain": {
            "name": DEPOSIT_WALLET_DOMAIN_NAME,
            "version": DEPOSIT_WALLET_DOMAIN_VERSION,
            "chainId": chain_id,
            "verifyingContract": wallet_address,
        },
        "message": {
            "wallet": wallet_address,
            "nonce": int(nonce),
            "deadline": int(deadline),
            "calls": [_call_to_typed_data(c) for c in calls],
        },
    }
    signed = Account.sign_typed_data(
        private_key=private_key, full_message=full_message
    )
    sig = signed.signature.hex()
    return sig if sig.startswith("0x") else f"0x{sig}"


def build_wallet_batch_payload(
    *,
    from_address: str,
    factory: str,
    wallet_address: str,
    nonce: str,
    deadline: str,
    signature: str,
    calls: list[DepositWalletCall],
) -> dict:
    sig = signature if signature.startswith("0x") else f"0x{signature}"
    return {
        "type": TX_TYPE_WALLET,
        "from": from_address,
        "to": factory,
        "nonce": nonce,
        "signature": sig,
        "depositWalletParams": {
            "depositWallet": wallet_address,
            "deadline": deadline,
            "calls": [_call_to_relayer_dict(c) for c in calls],
        },
    }
