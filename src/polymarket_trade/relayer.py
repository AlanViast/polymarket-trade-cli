"""Deposit Wallet setup via Builder Relayer — deploy (``WALLET-CREATE``) and approvals (``WALLET``)."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional

from .config import Config
from .deposit_wallet_approvals import DepositWalletCall, build_all_approval_calls
from .deposit_wallet_redeem import build_redeem_call
from .deposit_wallet_transfers import build_pusd_transfer_call
from .deposit_wallet_derive import derive_deposit_wallet
from .deposit_wallet_sign import build_wallet_batch_payload, sign_deposit_wallet_batch
from .relayer_contracts import get_deposit_wallet_contracts
from .relayer_http import (
    RelayerHttpClient,
    STATE_CONFIRMED,
    STATE_FAILED,
    STATE_MINED,
    owner_address_from_private_key,
)
from .trading_contracts import get_trading_contracts
from .types import Position, RedeemPositionResult, TransferResult

DEFAULT_BATCH_DEADLINE_SEC = 600


class DepositWalletAlreadyDeployed(RuntimeError):
    """Legacy: raised only by :func:`deploy_deposit_wallet` when wallet exists."""

    def __init__(self, address: str) -> None:
        super().__init__(f"Deposit Wallet {address} is already deployed.")
        self.address = address


@dataclass(frozen=True)
class DeployWalletResult:
    address: str
    transaction_id: Optional[str]
    transaction_hash: Optional[str]
    already_deployed: bool


@dataclass(frozen=True)
class SetupDepositWalletResult:
    address: str
    deploy_transaction_id: Optional[str]
    deploy_transaction_hash: Optional[str]
    already_deployed: bool
    approve_transaction_id: Optional[str]
    approve_transaction_hash: Optional[str]
    approvals_submitted: bool
    approvals_skipped: bool


RelayerClientFactory = Callable[[Config], RelayerHttpClient]

_default_factory: RelayerClientFactory = RelayerHttpClient


def set_relayer_http_client_factory(factory: Optional[RelayerClientFactory]) -> None:
    """Override the relayer HTTP client factory (for tests). Pass ``None`` to reset."""
    global _default_factory
    _default_factory = factory or RelayerHttpClient


set_relay_client_factory = set_relayer_http_client_factory


def _require_deploy_wallet_config(cfg: Config) -> None:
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


def _submit_wallet_batch(
    cfg: Config,
    *,
    wallet_address: str,
    calls: list[DepositWalletCall],
    wait: bool,
    poll_states: tuple[str, ...],
    fail_state: str,
    max_polls: int,
    poll_frequency_ms: int,
    deadline_sec: int,
    client: RelayerHttpClient | None,
) -> tuple[Optional[str], Optional[str]]:
    """Sign and submit a single ``WALLET`` batch, optionally polling for state."""
    owner = owner_address_from_private_key(cfg.private_key)
    wallet_contracts = get_deposit_wallet_contracts(cfg.chain_id)
    deadline = str(int(time.time()) + deadline_sec)

    owns_client = client is None
    relayer = client or _default_factory(cfg)
    try:
        nonce = relayer.get_wallet_nonce(owner)
        signature = sign_deposit_wallet_batch(
            cfg.private_key,
            chain_id=cfg.chain_id,
            wallet_address=wallet_address,
            nonce=nonce,
            deadline=deadline,
            calls=calls,
        )
        payload = build_wallet_batch_payload(
            from_address=owner,
            factory=wallet_contracts.factory,
            wallet_address=wallet_address,
            nonce=nonce,
            deadline=deadline,
            signature=signature,
            calls=calls,
        )
        resp = relayer.submit_wallet_batch(payload)
        transaction_id = resp.transaction_id or None
        transaction_hash = resp.transaction_hash

        if wait and transaction_id:
            relayer.poll_until_state(
                transaction_id,
                states=poll_states,
                fail_state=fail_state,
                max_polls=max_polls,
                poll_frequency_ms=poll_frequency_ms,
            )

        return transaction_id, transaction_hash
    finally:
        if owns_client:
            relayer.close()


def approve_deposit_wallet(
    cfg: Config,
    *,
    wallet_address: str,
    wait: bool = True,
    poll_states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
    fail_state: str = STATE_FAILED,
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
    deadline_sec: int = DEFAULT_BATCH_DEADLINE_SEC,
    client: RelayerHttpClient | None = None,
) -> tuple[Optional[str], Optional[str]]:
    """Submit a single ``WALLET`` batch with all standard token approvals.

    Returns ``(transaction_id, transaction_hash)``.
    """
    trading = get_trading_contracts(cfg.chain_id)
    if trading is None:
        raise ValueError(
            f"Token approvals are not configured for chain_id={cfg.chain_id}. "
            "Use Polygon mainnet (137) or pass --skip-approvals."
        )

    calls = build_all_approval_calls(trading)
    return _submit_wallet_batch(
        cfg,
        wallet_address=wallet_address,
        calls=calls,
        wait=wait,
        poll_states=poll_states,
        fail_state=fail_state,
        max_polls=max_polls,
        poll_frequency_ms=poll_frequency_ms,
        deadline_sec=deadline_sec,
        client=client,
    )


def redeem_position(
    cfg: Config,
    position: Position,
    *,
    wallet_address: str | None = None,
    wait: bool = True,
    poll_states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
    fail_state: str = STATE_FAILED,
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
    deadline_sec: int = DEFAULT_BATCH_DEADLINE_SEC,
    client: RelayerHttpClient | None = None,
) -> RedeemPositionResult:
    """Redeem a resolved position via collateral adapter in a single ``WALLET`` batch."""
    _require_deploy_wallet_config(cfg)

    if not position.redeemable:
        raise ValueError("position is not redeemable; sell on the CLOB instead.")

    trading = get_trading_contracts(cfg.chain_id)
    if trading is None:
        raise ValueError(
            f"Position redeem is not configured for chain_id={cfg.chain_id}. "
            "Use Polygon mainnet (137)."
        )

    wallet = wallet_address or cfg.deposit_wallet
    if not wallet:
        raise RuntimeError("POLYMARKET_DEPOSIT_WALLET is required to redeem positions.")

    transaction_id, transaction_hash = _submit_wallet_batch(
        cfg,
        wallet_address=wallet,
        calls=[build_redeem_call(position, trading)],
        wait=wait,
        poll_states=poll_states,
        fail_state=fail_state,
        max_polls=max_polls,
        poll_frequency_ms=poll_frequency_ms,
        deadline_sec=deadline_sec,
        client=client,
    )
    return RedeemPositionResult(
        transaction_id=transaction_id,
        transaction_hash=transaction_hash,
    )


def transfer_pusd(
    cfg: Config,
    *,
    to: str,
    amount_raw: int,
    wallet_address: str | None = None,
    wait: bool = True,
    poll_states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
    fail_state: str = STATE_FAILED,
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
    deadline_sec: int = DEFAULT_BATCH_DEADLINE_SEC,
    client: RelayerHttpClient | None = None,
) -> TransferResult:
    """Transfer pUSD from the Deposit Wallet via a single ``WALLET`` batch."""
    _require_deploy_wallet_config(cfg)

    trading = get_trading_contracts(cfg.chain_id)
    if trading is None:
        raise ValueError(
            f"pUSD transfers are not configured for chain_id={cfg.chain_id}. "
            "Use Polygon mainnet (137)."
        )

    wallet = wallet_address or cfg.deposit_wallet
    if not wallet:
        raise RuntimeError("POLYMARKET_DEPOSIT_WALLET is required to transfer pUSD.")

    if to.lower() == wallet.lower():
        raise ValueError("refusing to transfer pUSD to the Deposit Wallet itself.")

    transaction_id, transaction_hash = _submit_wallet_batch(
        cfg,
        wallet_address=wallet,
        calls=[build_pusd_transfer_call(trading, to=to, amount_raw=amount_raw)],
        wait=wait,
        poll_states=poll_states,
        fail_state=fail_state,
        max_polls=max_polls,
        poll_frequency_ms=poll_frequency_ms,
        deadline_sec=deadline_sec,
        client=client,
    )
    return TransferResult(
        transaction_id=transaction_id,
        transaction_hash=transaction_hash,
    )


def setup_deposit_wallet(
    cfg: Config,
    *,
    skip_approvals: bool = False,
    wait: bool = True,
    poll_states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
    fail_state: str = STATE_FAILED,
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
) -> SetupDepositWalletResult:
    """Deploy Deposit Wallet if needed, then submit merged approval batch."""
    _require_deploy_wallet_config(cfg)

    owner = owner_address_from_private_key(cfg.private_key)
    wallet_contracts = get_deposit_wallet_contracts(cfg.chain_id)
    wallet_address = derive_deposit_wallet(
        owner, wallet_contracts.factory, wallet_contracts.implementation
    )

    deploy_tx_id: Optional[str] = None
    deploy_tx_hash: Optional[str] = None
    already_deployed = False
    approve_tx_id: Optional[str] = None
    approve_tx_hash: Optional[str] = None
    approvals_submitted = False
    approvals_skipped = False

    client = _default_factory(cfg)
    try:
        if client.get_deployed(wallet_address, wallet_type="WALLET"):
            already_deployed = True
        else:
            resp = client.submit_wallet_create(owner, wallet_contracts.factory)
            deploy_tx_id = resp.transaction_id or None
            deploy_tx_hash = resp.transaction_hash
            if wait and deploy_tx_id:
                client.poll_until_state(
                    deploy_tx_id,
                    states=poll_states,
                    fail_state=fail_state,
                    max_polls=max_polls,
                    poll_frequency_ms=poll_frequency_ms,
                )

        if skip_approvals:
            approvals_skipped = True
        elif get_trading_contracts(cfg.chain_id) is None:
            approvals_skipped = True
        else:
            approve_tx_id, approve_tx_hash = approve_deposit_wallet(
                cfg,
                wallet_address=wallet_address,
                wait=wait,
                poll_states=poll_states,
                fail_state=fail_state,
                max_polls=max_polls,
                poll_frequency_ms=poll_frequency_ms,
                client=client,
            )
            approvals_submitted = True

        return SetupDepositWalletResult(
            address=wallet_address,
            deploy_transaction_id=deploy_tx_id,
            deploy_transaction_hash=deploy_tx_hash,
            already_deployed=already_deployed,
            approve_transaction_id=approve_tx_id,
            approve_transaction_hash=approve_tx_hash,
            approvals_submitted=approvals_submitted,
            approvals_skipped=approvals_skipped,
        )
    finally:
        client.close()


def deploy_deposit_wallet(
    cfg: Config,
    *,
    wait: bool = True,
    poll_states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
    fail_state: str = STATE_FAILED,
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
) -> DeployWalletResult:
    """Deploy only (legacy API). Raises if wallet already exists."""
    _require_deploy_wallet_config(cfg)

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
