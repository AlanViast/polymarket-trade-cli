"""Deposit Wallet deployment via Builder Relayer (``WALLET-CREATE``).

Native Python implementation aligned with ``@polymarket/builder-relayer-client``
TypeScript SDK — does not depend on ``py-builder-relayer-client`` Deposit Wallet APIs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from .config import Config
from .deposit_wallet_derive import derive_deposit_wallet
from .relayer_contracts import get_deposit_wallet_contracts
from .relayer_http import (
    RelayerApiError,
    RelayerHttpClient,
    STATE_CONFIRMED,
    STATE_FAILED,
    STATE_MINED,
    owner_address_from_private_key,
)


class DepositWalletAlreadyDeployed(RuntimeError):
    """A Deposit Wallet already exists on-chain for this EOA."""

    def __init__(self, address: str) -> None:
        super().__init__(f"Deposit Wallet {address} is already deployed.")
        self.address = address


@dataclass(frozen=True)
class DeployWalletResult:
    address: str
    transaction_id: Optional[str]
    transaction_hash: Optional[str]
    already_deployed: bool


RelayerClientFactory = Callable[[Config], RelayerHttpClient]

_default_factory: RelayerClientFactory = RelayerHttpClient


def set_relayer_http_client_factory(factory: Optional[RelayerClientFactory]) -> None:
    """Override the relayer HTTP client factory (for tests). Pass ``None`` to reset."""
    global _default_factory
    _default_factory = factory or RelayerHttpClient


# Backward-compatible alias used by existing tests
set_relay_client_factory = set_relayer_http_client_factory


def deploy_deposit_wallet(
    cfg: Config,
    *,
    wait: bool = True,
    poll_states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
    fail_state: str = STATE_FAILED,
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
) -> DeployWalletResult:
    """Deploy a Deposit Wallet for ``cfg.private_key`` via Builder Relayer."""
    if not cfg.private_key:
        raise RuntimeError(
            "POLYMARKET_PRIVATE_KEY is required for deploy-wallet. "
            "Run `polymarket keygen` if you do not have one yet."
        )
    if not (cfg.builder_api_key and cfg.builder_api_secret and cfg.builder_passphrase):
        raise RuntimeError(
            "deploy-wallet requires builder API credentials: "
            "POLY_BUILDER_API_KEY, POLY_BUILDER_API_SECRET, POLY_BUILDER_PASSPHRASE."
        )
    if not cfg.relayer_url:
        raise RuntimeError("POLYMARKET_RELAYER_URL is required for deploy-wallet.")

    owner = owner_address_from_private_key(cfg.private_key)
    contracts = get_deposit_wallet_contracts(cfg.chain_id)
    expected = derive_deposit_wallet(
        owner, contracts.factory, contracts.implementation
    )

    client = _default_factory(cfg)
    try:
        if client.get_deployed(expected, wallet_type="WALLET"):
            raise DepositWalletAlreadyDeployed(expected)

        resp = client.submit_wallet_create(owner, contracts.factory)
        transaction_id = resp.transaction_id or None
        transaction_hash = resp.transaction_hash

        if wait and transaction_id:
            client.poll_until_state(
                transaction_id,
                states=poll_states,
                fail_state=fail_state,
                max_polls=max_polls,
                poll_frequency_ms=poll_frequency_ms,
            )

        return DeployWalletResult(
            address=expected,
            transaction_id=transaction_id,
            transaction_hash=transaction_hash,
            already_deployed=False,
        )
    finally:
        client.close()
