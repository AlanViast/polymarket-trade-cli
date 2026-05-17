"""Smoke tests for ``Config`` — POLY_1271 is locked in, no legacy fields."""

from __future__ import annotations

from decimal import Decimal

import pytest

from polymarket_trade.config import SIGNATURE_TYPE_POLY_1271, Config


def _set(monkeypatch, **kwargs):
    for k, v in kwargs.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, str(v))


def test_signature_type_is_always_poly_1271(monkeypatch):
    _set(monkeypatch, POLYMARKET_SIGNATURE_TYPE="0", POLYMARKET_PRIVATE_KEY="")
    cfg = Config.from_env()
    assert cfg.signature_type == SIGNATURE_TYPE_POLY_1271
    assert cfg.signature_type == 3


def test_defaults_when_env_empty(monkeypatch):
    for key in [
        "POLYMARKET_PRIVATE_KEY",
        "POLYMARKET_DEPOSIT_WALLET",
        "POLYMARKET_CHAIN_ID",
        "POLYMARKET_API_KEY_NONCE",
        "MIN_PROB",
        "MAX_PROB",
        "POLYMARKET_RELAYER_URL",
        "POLY_BUILDER_API_KEY",
        "POLY_BUILDER_API_SECRET",
        "POLY_BUILDER_PASSPHRASE",
        "POLYMARKET_PROXY",
        "POLYMARKET_CLOB_CREDS_FILE",
    ]:
        monkeypatch.delenv(key, raising=False)

    cfg = Config.from_env()
    assert cfg.private_key == ""
    assert cfg.deposit_wallet is None
    assert cfg.chain_id == 137
    assert cfg.api_key_nonce == 0
    assert cfg.min_prob == Decimal("0.80")
    assert cfg.max_prob == Decimal("0.95")
    assert cfg.relayer_url == "https://relayer-v2.polymarket.com"
    assert cfg.builder_api_key == ""
    assert cfg.builder_api_secret == ""
    assert cfg.builder_passphrase == ""
    assert cfg.proxy_url is None
    assert cfg.clob_creds_file == ".polymarket/clob_credentials.json"


def test_reads_proxy_url(monkeypatch):
    _set(monkeypatch, POLYMARKET_PROXY="http://127.0.0.1:7890")
    cfg = Config.from_env()
    assert cfg.proxy_url == "http://127.0.0.1:7890"


def test_reads_deposit_wallet_and_nonce(monkeypatch):
    _set(
        monkeypatch,
        POLYMARKET_PRIVATE_KEY="0xabc",
        POLYMARKET_DEPOSIT_WALLET="0xDEADBEEF",
        POLYMARKET_API_KEY_NONCE="7",
    )
    cfg = Config.from_env()
    assert cfg.private_key == "0xabc"
    assert cfg.deposit_wallet == "0xDEADBEEF"
    assert cfg.api_key_nonce == 7
