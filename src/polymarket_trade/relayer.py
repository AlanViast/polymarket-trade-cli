"""Builder Relayer client wrapper — Deposit Wallet deployment (``WALLET-CREATE``).

This module isolates ``polymarket deploy-wallet`` from the rest of the package.
It is intentionally tolerant about the underlying ``py-builder-relayer-client``
version: the installed 0.0.1 release only exposes Safe-related primitives
(``deploy`` / ``get_expected_safe``), so any attempt to deploy a Deposit Wallet
will raise :class:`DepositWalletNotSupported` with actionable guidance. When a
forward-compatible SDK release adds ``deploy_deposit_wallet`` /
``get_expected_deposit_wallet``, this wrapper picks them up automatically via
``getattr`` — no changes to the CLI surface required.

See ``docs/development.md`` §3.3 and §3.5 for the contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from .config import Config


class DepositWalletNotSupported(RuntimeError):
    """The installed Builder Relayer SDK does not yet expose Deposit Wallet APIs."""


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


RelayClientFactory = Callable[[Config], Any]


def _default_relay_client_factory(cfg: Config) -> Any:
    """Build a ``RelayClient`` using the installed ``py-builder-relayer-client``."""
    from py_builder_relayer_client.client import RelayClient
    from py_builder_signing_sdk.config import BuilderConfig
    from py_builder_signing_sdk.sdk_types import BuilderApiKeyCreds

    creds = BuilderApiKeyCreds(
        key=cfg.builder_api_key,
        secret=cfg.builder_api_secret,
        passphrase=cfg.builder_passphrase,
    )
    builder_config = BuilderConfig(local_builder_creds=creds)
    return RelayClient(
        relayer_url=cfg.relayer_url,
        chain_id=cfg.chain_id,
        private_key=cfg.private_key,
        builder_config=builder_config,
    )


# Test seam: tests override this with a fake client factory.
_relay_client_factory: RelayClientFactory = _default_relay_client_factory


def set_relay_client_factory(factory: Optional[RelayClientFactory]) -> None:
    """Override the relay client factory (for tests). Pass ``None`` to reset."""
    global _relay_client_factory
    _relay_client_factory = factory or _default_relay_client_factory


def _expected_deposit_wallet(client: Any) -> str:
    method = getattr(client, "get_expected_deposit_wallet", None)
    if method is None:
        raise DepositWalletNotSupported(
            "The installed py-builder-relayer-client does not expose "
            "`get_expected_deposit_wallet`. Upgrade the SDK to a release that "
            "supports Deposit Wallet (ERC-1967) deployment, or deploy via "
            "polymarket.com Settings and copy the address into "
            "POLYMARKET_DEPOSIT_WALLET."
        )
    return str(method())


def _is_deployed(client: Any, address: str) -> bool:
    is_deployed = getattr(client, "is_deposit_wallet_deployed", None)
    if callable(is_deployed):
        return bool(is_deployed(address))
    get_deployed = getattr(client, "get_deployed", None)
    if callable(get_deployed):
        try:
            return bool(get_deployed(address))
        except Exception:
            return False
    return False


def _submit_deploy(client: Any) -> Any:
    method = getattr(client, "deploy_deposit_wallet", None)
    if method is None:
        raise DepositWalletNotSupported(
            "The installed py-builder-relayer-client does not expose "
            "`deploy_deposit_wallet`. The current PyPI release (0.0.1) only "
            "supports the legacy Safe flow. Either upgrade the SDK once it "
            "ships Deposit Wallet support, or deploy the Deposit Wallet via "
            "polymarket.com Settings."
        )
    return method()


def deploy_deposit_wallet(
    cfg: Config,
    *,
    wait: bool = True,
    poll_states: tuple[str, ...] = ("STATE_EXECUTED", "STATE_CONFIRMED"),
    fail_state: str = "STATE_FAILED",
    max_polls: int = 60,
    poll_frequency_ms: int = 2000,
) -> DeployWalletResult:
    """Deploy a Deposit Wallet for ``cfg.private_key`` via Builder Relayer.

    Returns a :class:`DeployWalletResult` describing the resulting address.
    Raises :class:`DepositWalletAlreadyDeployed` if the EOA already has a
    Deposit Wallet on-chain. Raises :class:`DepositWalletNotSupported` if the
    installed SDK does not expose the necessary methods.
    """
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
        raise RuntimeError(
            "POLYMARKET_RELAYER_URL is required for deploy-wallet."
        )

    client = _relay_client_factory(cfg)

    expected_address = _expected_deposit_wallet(client)

    if _is_deployed(client, expected_address):
        raise DepositWalletAlreadyDeployed(expected_address)

    response = _submit_deploy(client)
    transaction_id = _attr(response, "transaction_id", "transactionID")
    transaction_hash = _attr(response, "transaction_hash", "transactionHash")

    if wait and transaction_id and hasattr(client, "poll_until_state"):
        try:
            client.poll_until_state(
                transaction_id,
                list(poll_states),
                fail_state,
                max_polls=max_polls,
                poll_frequency=poll_frequency_ms,
            )
        except Exception:
            pass

    return DeployWalletResult(
        address=expected_address,
        transaction_id=transaction_id,
        transaction_hash=transaction_hash,
        already_deployed=False,
    )


def _attr(obj: Any, *names: str) -> Optional[str]:
    if obj is None:
        return None
    for name in names:
        value = getattr(obj, name, None)
        if value is None and isinstance(obj, dict):
            value = obj.get(name)
        if value is not None:
            return str(value)
    return None
