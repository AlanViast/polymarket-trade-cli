"""Unit tests for ``polymarket deploy-wallet`` and the relayer wrapper.

The real ``py-builder-relayer-client 0.0.1`` does not implement Deposit Wallet
APIs (see docs/development.md §3.5). These tests therefore inject a fake
relay client via :func:`polymarket_trade.relayer.set_relay_client_factory`,
covering:

  * happy-path deployment → address + transaction IDs are surfaced.
  * forward-compatible dynamic dispatch — ``get_expected_deposit_wallet`` /
    ``deploy_deposit_wallet`` discovered through ``getattr``.
  * idempotency — already-deployed Deposit Wallets surface the existing
    address with rc=0 and an explanatory note.
  * missing SDK methods → ``DepositWalletNotSupported`` (rc=3).
  * missing env vars → clear ``RuntimeError`` (rc=2).
"""

from __future__ import annotations

import argparse
import json

import pytest

from polymarket_trade import relayer
from polymarket_trade.commands import deploy_wallet as deploy_wallet_cmd


_VALID_ENV = {
    "POLYMARKET_PRIVATE_KEY": "0x" + "11" * 32,
    "POLY_BUILDER_API_KEY": "k",
    "POLY_BUILDER_API_SECRET": "s",
    "POLY_BUILDER_PASSPHRASE": "p",
    "POLYMARKET_RELAYER_URL": "https://relayer.test",
    "POLYMARKET_CHAIN_ID": "137",
}


def _apply_env(monkeypatch, env: dict[str, str]) -> None:
    for key, value in env.items():
        monkeypatch.setenv(key, value)


def _args(**overrides) -> argparse.Namespace:
    defaults = dict(
        json=False,
        no_wait=True,
        max_polls=1,
        poll_frequency_ms=1000,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


class _FakeResponse:
    def __init__(self, tx_id: str, tx_hash: str) -> None:
        self.transaction_id = tx_id
        self.transaction_hash = tx_hash


class _FakeRelayClient:
    """Mirrors the forward-compatible Deposit Wallet API surface."""

    def __init__(self, *, expected: str, already_deployed: bool = False) -> None:
        self._expected = expected
        self._already = already_deployed
        self.submitted = False

    def get_expected_deposit_wallet(self) -> str:
        return self._expected

    def is_deposit_wallet_deployed(self, address: str) -> bool:
        assert address == self._expected
        return self._already

    def deploy_deposit_wallet(self) -> _FakeResponse:
        self.submitted = True
        return _FakeResponse("tx-id-1", "0xabc")


class _LegacyRelayClient:
    """SDK 0.0.1 shape — Safe-only, lacks Deposit Wallet methods."""

    def get_expected_safe(self) -> str:
        return "0xsafe"

    def deploy(self) -> _FakeResponse:  # pragma: no cover - not used
        return _FakeResponse("legacy", "legacy")


@pytest.fixture(autouse=True)
def _reset_factory():
    yield
    relayer.set_relay_client_factory(None)


def test_deploy_wallet_happy_path(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayClient(expected="0xDEADBEEF" + "0" * 32)
    relayer.set_relay_client_factory(lambda cfg: fake)

    rc = deploy_wallet_cmd.run(_args())

    assert rc == 0
    assert fake.submitted is True
    out = capsys.readouterr().out
    assert fake._expected in out
    assert "tx-id-1" in out
    assert "POLYMARKET_DEPOSIT_WALLET=" in out


def test_deploy_wallet_json_output(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayClient(expected="0xCAFEBABE" + "0" * 32)
    relayer.set_relay_client_factory(lambda cfg: fake)

    rc = deploy_wallet_cmd.run(_args(json=True))
    out = capsys.readouterr().out
    payload = json.loads(out)

    assert rc == 0
    assert payload["address"] == fake._expected
    assert payload["alreadyDeployed"] is False
    assert payload["transactionId"] == "tx-id-1"
    assert payload["transactionHash"] == "0xabc"


def test_deploy_wallet_idempotent_when_already_deployed(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayClient(
        expected="0xABCDEF" + "0" * 34, already_deployed=True
    )
    relayer.set_relay_client_factory(lambda cfg: fake)

    rc = deploy_wallet_cmd.run(_args())

    assert rc == 0
    assert fake.submitted is False
    out = capsys.readouterr().out
    assert "already deployed" in out.lower()
    assert fake._expected in out


def test_deploy_wallet_errors_when_sdk_lacks_methods(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)
    relayer.set_relay_client_factory(lambda cfg: _LegacyRelayClient())

    rc = deploy_wallet_cmd.run(_args())
    err = capsys.readouterr().err

    assert rc == 3
    assert "get_expected_deposit_wallet" in err


def test_deploy_wallet_errors_when_env_missing(monkeypatch, capsys):
    for key in _VALID_ENV:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("POLYMARKET_PRIVATE_KEY", "")

    rc = deploy_wallet_cmd.run(_args())
    err = capsys.readouterr().err

    assert rc == 2
    assert "POLYMARKET_PRIVATE_KEY" in err
