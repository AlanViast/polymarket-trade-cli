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
    setup_deposit_wallet,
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

_DERIVED_WALLET = "0x7a57144fAfde87F5cE4a880D570BAe58eeBC83f2"


def _apply_env(monkeypatch, env: dict[str, str]) -> None:
    for key, value in env.items():
        monkeypatch.setenv(key, value)


def _args(**overrides) -> argparse.Namespace:
    defaults = dict(
        json=False,
        no_wait=True,
        skip_approvals=False,
        max_polls=1,
        poll_frequency_ms=1000,
    )
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


class _FakeRelayerHttp:
    def __init__(self, *, expected: str, already_deployed: bool = False) -> None:
        self._expected = expected
        self._already = already_deployed
        self.deploy_submitted = False
        self.approve_submitted = False

    def close(self) -> None:
        pass

    def get_deployed(self, address: str, *, wallet_type: str = "WALLET") -> bool:
        assert address == self._expected
        assert wallet_type == "WALLET"
        return self._already

    def submit_wallet_create(self, from_address: str, factory: str) -> SubmitResponse:
        self.deploy_submitted = True
        return SubmitResponse(
            transaction_id="tx-deploy-1",
            transaction_hash="0xdeploy",
            state="STATE_NEW",
        )

    def get_wallet_nonce(self, owner: str) -> str:
        return "0"

    def submit_wallet_batch(self, payload: dict) -> SubmitResponse:
        self.approve_submitted = True
        assert payload["type"] == "WALLET"
        assert payload["depositWalletParams"]["depositWallet"] == self._expected
        assert len(payload["depositWalletParams"]["calls"]) == 11
        return SubmitResponse(
            transaction_id="tx-approve-1",
            transaction_hash="0xapprove",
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
    assert "tx-deploy-1" in out
    assert "tx-approve-1" in out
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
    assert payload["transactionId"] == "tx-deploy-1"
    assert payload["approveTransactionId"] == "tx-approve-1"
    assert payload["approvalsSubmitted"] is True
    assert payload["approvalsSkipped"] is False


def test_deploy_wallet_already_deployed_still_approves(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayerHttp(expected=_DERIVED_WALLET, already_deployed=True)
    set_relayer_http_client_factory(lambda cfg: fake)

    rc = deploy_wallet_cmd.run(_args())

    assert rc == 0
    assert fake.deploy_submitted is False
    assert fake.approve_submitted is True
    out = capsys.readouterr().out
    assert "already deployed" in out.lower()
    assert _DERIVED_WALLET in out


def test_deploy_wallet_skip_approvals(monkeypatch, capsys):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayerHttp(expected=_DERIVED_WALLET)
    set_relayer_http_client_factory(lambda cfg: fake)

    rc = deploy_wallet_cmd.run(_args(skip_approvals=True))

    assert rc == 0
    assert fake.deploy_submitted is True
    assert fake.approve_submitted is False
    assert "skip" in capsys.readouterr().out.lower()


def test_deploy_wallet_errors_when_env_missing(monkeypatch, capsys):
    for key in _VALID_ENV:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("POLYMARKET_PRIVATE_KEY", "")

    rc = deploy_wallet_cmd.run(_args())
    err = capsys.readouterr().err

    assert rc == 2
    assert "POLYMARKET_PRIVATE_KEY" in err


def test_setup_deposit_wallet_orchestration(monkeypatch):
    _apply_env(monkeypatch, _VALID_ENV)
    fake = _FakeRelayerHttp(expected=_DERIVED_WALLET)
    set_relayer_http_client_factory(lambda cfg: fake)

    from polymarket_trade.config import Config

    result = setup_deposit_wallet(Config.from_env(), wait=False)

    assert fake.deploy_submitted is True
    assert fake.approve_submitted is True
    assert result.deploy_transaction_id == "tx-deploy-1"
    assert result.approve_transaction_id == "tx-approve-1"
    assert result.approvals_submitted is True


def test_deploy_deposit_wallet_legacy_raises_when_deployed(monkeypatch):
    _apply_env(monkeypatch, _VALID_ENV)
    set_relayer_http_client_factory(
        lambda cfg: _FakeRelayerHttp(expected=_DERIVED_WALLET, already_deployed=True)
    )

    from polymarket_trade.config import Config

    with pytest.raises(DepositWalletAlreadyDeployed):
        deploy_deposit_wallet(Config.from_env(), wait=False)
