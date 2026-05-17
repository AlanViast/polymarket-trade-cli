"""Unit tests for ``polymarket deploy-wallet`` and deployment orchestration."""

from __future__ import annotations

import argparse
import json
from unittest.mock import MagicMock

import pytest

from polymarket_trade.commands import deploy_wallet as deploy_wallet_cmd
from polymarket_trade.relayer import (
    DepositWalletAlreadyDeployed,
    DeployWalletResult,
    deploy_deposit_wallet,
    set_relayer_http_client_factory,
)
from polymarket_trade.relayer_http import SubmitResponse


_VALID_ENV = {
    "POLYMARKET_PRIVATE_KEY": "0x" + "11" * 32,
    "POLY_BUILDER_API_KEY": "k",
    "POLY_BUILDER_API_SECRET": "s",
    "POLY_BUILDER_PASSPHRASE": "p",
    "POLYMARKET_RELAYER_URL": "https://relayer.test",
    "POLYMARKET_CHAIN_ID": "137",
}

# CREATE2 address for _VALID_ENV private key on Polygon (see test_deposit_wallet_derive).
_DERIVED_WALLET = "0x7a57144fAfde87F5cE4a880D570BAe58eeBC83f2"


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


class _FakeRelayerHttp:
    def __init__(self, *, expected: str, already_deployed: bool = False) -> None:
        self._expected = expected
        self._already = already_deployed
        self.submitted = False

    def close(self) -> None:
        pass

    def get_deployed(self, address: str, *, wallet_type: str = "WALLET") -> bool:
        assert address == self._expected
        assert wallet_type == "WALLET"
        return self._already

    def submit_wallet_create(self, from_address: str, factory: str) -> SubmitResponse:
        self.submitted = True
        return SubmitResponse(
            transaction_id="tx-id-1",
            transaction_hash="0xabc",
            state="STATE_NEW",
        )

    def poll_until_state(self, *args, **kwargs):
        return {"state": "STATE_CONFIRMED"}


@pytest.fixture(autouse=True)
def _reset_factory():
    yield
    set_relayer_http_client_factory(None)


def test_deploy_wallet_happy_path(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)

    set_relayer_http_client_factory(
        lambda cfg: _FakeRelayerHttp(expected=_DERIVED_WALLET)
    )

    rc = deploy_wallet_cmd.run(_args())

    assert rc == 0
    out = capsys.readouterr().out
    assert _DERIVED_WALLET in out
    assert "tx-id-1" in out
    assert "POLYMARKET_DEPOSIT_WALLET=" in out


def test_deploy_wallet_json_output(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)

    set_relayer_http_client_factory(
        lambda cfg: _FakeRelayerHttp(expected=_DERIVED_WALLET)
    )

    rc = deploy_wallet_cmd.run(_args(json=True))
    payload = json.loads(capsys.readouterr().out)

    assert rc == 0
    assert payload["address"] == _DERIVED_WALLET
    assert payload["alreadyDeployed"] is False
    assert payload["transactionId"] == "tx-id-1"


def test_deploy_wallet_idempotent_when_already_deployed(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)

    set_relayer_http_client_factory(
        lambda cfg: _FakeRelayerHttp(expected=_DERIVED_WALLET, already_deployed=True)
    )

    rc = deploy_wallet_cmd.run(_args())

    assert rc == 0
    out = capsys.readouterr().out
    assert "already deployed" in out.lower()
    assert _DERIVED_WALLET in out


def test_deploy_wallet_errors_when_env_missing(monkeypatch, capsys):
    for key in _VALID_ENV:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("POLYMARKET_PRIVATE_KEY", "")

    rc = deploy_wallet_cmd.run(_args())
    err = capsys.readouterr().err

    assert rc == 2
    assert "POLYMARKET_PRIVATE_KEY" in err


def test_deploy_deposit_wallet_orchestration(monkeypatch):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayerHttp(expected=_DERIVED_WALLET)
    set_relayer_http_client_factory(lambda cfg: fake)

    from polymarket_trade.config import Config

    result = deploy_deposit_wallet(Config.from_env(), wait=False)

    assert fake.submitted is True
    assert isinstance(result, DeployWalletResult)
    assert result.transaction_id == "tx-id-1"
