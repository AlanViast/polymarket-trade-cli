"""Tests for ``wallet_balance`` — CLOB and RPC pUSD lookups."""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from polymarket_trade.config import Config
from polymarket_trade.wallet_balance import (
    BalanceLookupError,
    fetch_pusd_balance,
    fetch_pusd_balance_via_clob,
    fetch_pusd_balance_via_rpc,
)


def _cfg(**overrides) -> Config:
    base = dict(
        private_key="0x" + "11" * 32,
        deposit_wallet="0x" + "33" * 20,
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
        clob_creds_file=".polymarket/clob_credentials.json",
    )
    base.update(overrides)
    return Config(**base)


class _FakeClob:
    def __init__(self, response):
        self.response = response
        self.updated = False

    def update_balance_allowance(self, params):
        self.updated = True

    def get_balance_allowance(self, params):
        return self.response


def test_fetch_via_clob_parses_string_balance():
    clob = _FakeClob({"balance": "12500000"})
    raw = fetch_pusd_balance_via_clob(clob)
    assert raw == 12_500_000
    assert clob.updated is True


def test_fetch_via_clob_parses_decimal_balance():
    clob = _FakeClob({"balance": "1.5"})
    raw = fetch_pusd_balance_via_clob(clob)
    assert raw == 1_500_000


def test_fetch_via_clob_missing_balance_raises():
    clob = _FakeClob({"other": "1"})
    with pytest.raises(BalanceLookupError):
        fetch_pusd_balance_via_clob(clob)


def test_fetch_via_rpc(monkeypatch):
    pusd = "0xC011a7E12a19f7B1f670d46F03B03f3342E82DFB"
    wallet = "0x" + "33" * 20
    result_hex = "0x" + (5_000_000).to_bytes(32, "big").hex()

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def post(self, url, content, headers):
            assert url == "https://rpc.test"
            assert b"eth_call" in content
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": 1, "result": result_hex},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr(
        "polymarket_trade.wallet_balance.create_httpx_client",
        lambda *a, **k: _FakeClient(),
    )

    raw = fetch_pusd_balance_via_rpc("https://rpc.test", pusd, wallet)
    assert raw == 5_000_000


def test_fetch_pusd_balance_prefers_rpc_when_configured(monkeypatch):
    cfg = _cfg(polygon_rpc_url="https://rpc.test")
    called = {}

    def fake_rpc(rpc_url, pusd, wallet, *, proxy_url=None, timeout=10.0):
        called["rpc_url"] = rpc_url
        called["pusd"] = pusd
        called["wallet"] = wallet
        return 9_000_000

    monkeypatch.setattr(
        "polymarket_trade.wallet_balance.fetch_pusd_balance_via_rpc", fake_rpc
    )

    raw = fetch_pusd_balance(cfg, clob=object())
    assert raw == 9_000_000
    assert called["rpc_url"] == "https://rpc.test"
    assert called["wallet"] == cfg.deposit_wallet


def test_fetch_pusd_balance_uses_clob_without_rpc():
    cfg = _cfg()
    clob = _FakeClob({"balance": "2000000"})
    raw = fetch_pusd_balance(cfg, clob=clob)
    assert raw == 2_000_000


def test_fetch_pusd_balance_errors_without_rpc_or_clob():
    cfg = _cfg()
    with pytest.raises(BalanceLookupError):
        fetch_pusd_balance(cfg, clob=None)
