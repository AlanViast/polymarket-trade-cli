"""Tests for authenticated CLOB client construction."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from polymarket_trade.clob import build_authenticated_clob
from polymarket_trade.clob_credentials import CachedApiCreds, load_cached_creds
from polymarket_trade.config import Config


def _cfg(creds_file: Path) -> Config:
    return Config(
        private_key="0x" + "11" * 32,
        deposit_wallet="0x" + "22" * 20,
        chain_id=137,
        clob_api_url="https://clob.polymarket.com",
        gamma_api_url="https://gamma-api.polymarket.com",
        data_api_url="https://data-api.polymarket.com",
        min_prob=Decimal("0.80"),
        max_prob=Decimal("0.95"),
        api_key_nonce=0,
        relayer_url="https://relayer.test",
        builder_api_key="k",
        builder_api_secret="s",
        builder_passphrase="p",
        proxy_url=None,
        clob_creds_file=str(creds_file),
    )


def test_build_authenticated_clob_uses_cache_without_api_call(tmp_path: Path):
    creds_path = tmp_path / "clob_credentials.json"
    cfg = _cfg(creds_path)

    from eth_account import Account

    signer = Account.from_key(cfg.private_key).address

    save = CachedApiCreds("cached-key", "cached-secret", "cached-pass")
    from polymarket_trade.clob_credentials import save_cached_creds

    save_cached_creds(
        creds_path,
        chain_id=137,
        signer_address=signer,
        nonce=0,
        creds=save,
    )

    mock_client_cls = MagicMock()
    with patch("py_clob_client_v2.ClobClient", mock_client_cls):
        build_authenticated_clob(cfg)

    mock_client_cls.assert_called_once()
    _, kwargs = mock_client_cls.call_args
    assert kwargs["creds"].api_key == "cached-key"


def test_build_authenticated_clob_derives_and_writes_cache(tmp_path: Path):
    creds_path = tmp_path / "clob_credentials.json"
    cfg = _cfg(creds_path)

    from eth_account import Account

    signer = Account.from_key(cfg.private_key).address

    derived = MagicMock()
    derived.api_key = "new-key"
    derived.api_secret = "new-secret"
    derived.api_passphrase = "new-pass"

    bootstrap = MagicMock()
    bootstrap.derive_api_key.return_value = derived

    mock_client_cls = MagicMock()
    mock_client_cls.side_effect = [bootstrap, MagicMock()]

    with patch("py_clob_client_v2.ClobClient", mock_client_cls):
        build_authenticated_clob(cfg)

    bootstrap.derive_api_key.assert_called_once_with(nonce=0)
    bootstrap.create_api_key.assert_not_called()

    loaded = load_cached_creds(
        creds_path, chain_id=137, signer_address=signer, nonce=0
    )
    assert loaded is not None
    assert loaded.api_key == "new-key"
