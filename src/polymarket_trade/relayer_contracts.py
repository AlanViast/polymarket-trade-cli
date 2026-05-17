"""Per-chain Deposit Wallet factory addresses (aligned with TS ``src/config/index.ts``)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DepositWalletContracts:
    factory: str
    implementation: str


CHAIN_DEPOSIT_WALLET: dict[int, DepositWalletContracts] = {
    137: DepositWalletContracts(
        factory="0x00000000000Fb5C9ADea0298D729A0CB3823Cc07",
        implementation="0x58CA52ebe0DadfdF531Cde7062e76746de4Db1eB",
    ),
    80002: DepositWalletContracts(
        factory="0x00000000000Fb5C9ADea0298D729A0CB3823Cc07",
        implementation="0x50a88fE9a441cB4c9c2aD6A2207CE2795C7D7Fbd",
    ),
}


def get_deposit_wallet_contracts(chain_id: int) -> DepositWalletContracts:
    contracts = CHAIN_DEPOSIT_WALLET.get(chain_id)
    if contracts is None:
        raise ValueError(
            f"Deposit Wallet contracts are not configured for chain_id={chain_id}. "
            f"Supported chains: {sorted(CHAIN_DEPOSIT_WALLET)}"
        )
    return contracts
