"""CLOB v2 client factory — POLY_1271 trading only.

Two flavors:
- ``build_public_clob``: host-only client, sufficient for ``get_order_book`` and
  other public read endpoints. No private key needed.
- ``build_authenticated_clob``: fully authenticated POLY_1271 client. Loads L2
  credentials from a local JSON cache when possible; otherwise derives (or
  creates) via the CLOB API and writes the cache.
"""

from __future__ import annotations

from typing import Any

from eth_account import Account

from .clob_credentials import (
    creds_from_api_creds,
    load_cached_creds,
    resolve_creds_path,
    save_cached_creds,
)
from .config import Config, SIGNATURE_TYPE_POLY_1271
from .http_client import configure_py_clob_http_proxy


def build_public_clob(cfg: Config) -> Any:
    """Public, unauthenticated CLOB client (host + chain only)."""
    configure_py_clob_http_proxy(cfg.proxy_url)
    from py_clob_client_v2 import ClobClient

    return ClobClient(host=cfg.clob_api_url, chain_id=cfg.chain_id)


def build_authenticated_clob(cfg: Config) -> Any:
    """Authenticated POLY_1271 CLOB client.

    Requires:
    - ``cfg.private_key``  — EOA private key, also Deposit Wallet owner/signer.
    - ``cfg.deposit_wallet`` — pre-deployed Deposit Wallet address (see
      ``docs/development.md`` §4 for the one-time bootstrap procedure).
    """
    if not cfg.private_key:
        raise RuntimeError(
            "POLYMARKET_PRIVATE_KEY is required to place orders. "
            "Run `polymarket keygen` if you do not have one yet."
        )
    if not cfg.deposit_wallet:
        raise RuntimeError(
            "POLYMARKET_DEPOSIT_WALLET is required for POLY_1271 trading. "
            "Deploy a deposit wallet with `polymarket deploy-wallet` (or via "
            "polymarket.com Settings) and copy its address into your .env."
        )

    configure_py_clob_http_proxy(cfg.proxy_url)
    from py_clob_client_v2 import ClobClient

    signer_address = Account.from_key(cfg.private_key).address
    creds_path = resolve_creds_path(cfg.clob_creds_file)
    cached = load_cached_creds(
        creds_path,
        chain_id=cfg.chain_id,
        signer_address=signer_address,
        nonce=cfg.api_key_nonce,
    )

    if cached is not None:
        return ClobClient(
            host=cfg.clob_api_url,
            chain_id=cfg.chain_id,
            key=cfg.private_key,
            creds=cached.to_api_creds(),
            signature_type=SIGNATURE_TYPE_POLY_1271,
            funder=cfg.deposit_wallet,
        )

    bootstrap = ClobClient(
        host=cfg.clob_api_url,
        chain_id=cfg.chain_id,
        key=cfg.private_key,
    )
    creds = _fetch_clob_api_creds(bootstrap, nonce=cfg.api_key_nonce)
    save_cached_creds(
        creds_path,
        chain_id=cfg.chain_id,
        signer_address=signer_address,
        nonce=cfg.api_key_nonce,
        creds=creds_from_api_creds(creds),
    )

    return ClobClient(
        host=cfg.clob_api_url,
        chain_id=cfg.chain_id,
        key=cfg.private_key,
        creds=creds,
        signature_type=SIGNATURE_TYPE_POLY_1271,
        funder=cfg.deposit_wallet,
    )


def _fetch_clob_api_creds(bootstrap: Any, *, nonce: int) -> Any:
    """Derive existing API key, or create one if this nonce is new."""
    try:
        return bootstrap.derive_api_key(nonce=nonce)
    except Exception:
        return bootstrap.create_api_key(nonce=nonce)


def sync_collateral_balance(clob: Any) -> None:
    """Refresh CLOB's cached collateral balance for the deposit wallet.

    Required after funding/approval changes; safe to call before any order.
    """
    from py_clob_client_v2 import AssetType, BalanceAllowanceParams

    try:
        clob.update_balance_allowance(
            BalanceAllowanceParams(asset_type=AssetType.COLLATERAL)
        )
    except Exception:
        pass


def sync_conditional_balance(clob: Any, token_id: str) -> None:
    """Refresh CLOB's cached conditional-token balance before selling."""
    from py_clob_client_v2 import AssetType, BalanceAllowanceParams

    try:
        clob.update_balance_allowance(
            BalanceAllowanceParams(
                asset_type=AssetType.CONDITIONAL,
                token_id=token_id,
            )
        )
    except Exception:
        pass
