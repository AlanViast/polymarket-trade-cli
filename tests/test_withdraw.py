"""Tests for ``polymarket withdraw`` CLI flow."""

from __future__ import annotations

import argparse
from decimal import Decimal

from eth_account import Account

from polymarket_trade.commands import withdraw as withdraw_cmd
from polymarket_trade.config import Config
from polymarket_trade.types import TransferResult


_PRIVATE_KEY = "0x" + "11" * 32
_OWNER = Account.from_key(_PRIVATE_KEY).address
_DEPOSIT_WALLET = "0x7a57144fAfde87F5cE4a880D570BAe58eeBC83f2"
_EXTERNAL = "0x0000000000000000000000000000000000ABcdEf"


def _cfg(**overrides) -> Config:
    base = dict(
        private_key=_PRIVATE_KEY,
        deposit_wallet=_DEPOSIT_WALLET,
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


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    withdraw_cmd.add_arguments(parser)
    return parser.parse_args(argv)


def test_argparse_requires_recipient_and_amount():
    parser = argparse.ArgumentParser()
    withdraw_cmd.add_arguments(parser)
    parser.exit_on_error = False
    try:
        parser.parse_args(["--to-owner"])
        raise AssertionError("expected SystemExit")
    except SystemExit:
        pass


def test_argparse_forbids_both_to_and_to_owner():
    parser = argparse.ArgumentParser()
    withdraw_cmd.add_arguments(parser)
    try:
        parser.parse_args(
            ["--to", _EXTERNAL, "--to-owner", "--amount", "1"]
        )
        raise AssertionError("expected SystemExit")
    except SystemExit:
        pass


def test_argparse_forbids_amount_and_all():
    parser = argparse.ArgumentParser()
    withdraw_cmd.add_arguments(parser)
    try:
        parser.parse_args(["--to-owner", "--amount", "1", "--all"])
        raise AssertionError("expected SystemExit")
    except SystemExit:
        pass


def test_to_owner_resolves_eoa_and_submits_transfer():
    args = _parse(["--to-owner", "--amount", "2.5", "--yes"])
    captured: dict = {}

    def fake_transfer(cfg, *, to, amount_raw, **kwargs):
        captured["to"] = to
        captured["amount_raw"] = amount_raw
        return TransferResult(
            transaction_id="tx-id",
            transaction_hash="0xabc",
        )

    printed: list[str] = []
    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=fake_transfer,
        print_fn=printed.append,
    )

    assert rc == 0
    assert captured["to"].lower() == _OWNER.lower()
    assert captured["amount_raw"] == 2_500_000
    text = "\n".join(printed)
    assert "0xabc" in text
    assert "Withdraw submitted" in text


def test_to_external_address_with_explicit_amount():
    args = _parse(["--to", _EXTERNAL, "--amount", "10", "--yes"])
    captured: dict = {}

    def fake_transfer(cfg, *, to, amount_raw, **kwargs):
        captured["to"] = to
        captured["amount_raw"] = amount_raw
        return TransferResult(transaction_id="tx", transaction_hash=None)

    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=fake_transfer,
        print_fn=lambda _: None,
    )

    assert rc == 0
    assert captured["to"].lower() == _EXTERNAL.lower()
    assert captured["amount_raw"] == 10_000_000


def test_all_uses_balance_lookup():
    args = _parse(["--to-owner", "--all", "--yes"])
    captured: dict = {}

    def fake_balance(cfg, _clob):
        return 7_250_000

    def fake_transfer(cfg, *, to, amount_raw, **kwargs):
        captured["amount_raw"] = amount_raw
        return TransferResult(transaction_id="tx", transaction_hash="0xdeadbeef")

    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=fake_transfer,
        balance_fn=fake_balance,
        print_fn=lambda _: None,
    )

    assert rc == 0
    assert captured["amount_raw"] == 7_250_000


def test_all_zero_balance_errors_out():
    args = _parse(["--to-owner", "--all", "--yes"])
    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=lambda *a, **k: TransferResult(None, None),
        balance_fn=lambda cfg, _: 0,
        print_fn=lambda _: None,
    )
    assert rc == 2


def test_confirmation_no_aborts():
    args = _parse(["--to-owner", "--amount", "1"])
    called: list = []

    def fake_transfer(cfg, *, to, amount_raw, **kwargs):
        called.append((to, amount_raw))
        return TransferResult(None, None)

    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=fake_transfer,
        input_fn=lambda _: "n",
        print_fn=lambda _: None,
    )

    assert rc == 0
    assert called == []


def test_recipient_equal_to_deposit_wallet_rejected():
    args = _parse(["--to", _DEPOSIT_WALLET, "--amount", "1", "--yes"])
    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=lambda *a, **k: TransferResult(None, None),
        print_fn=lambda _: None,
    )
    assert rc == 2


def test_missing_env_returns_2():
    args = _parse(["--to-owner", "--amount", "1", "--yes"])
    rc = withdraw_cmd._run_withdraw(
        _cfg(private_key=""),
        args,
        transfer_fn=lambda *a, **k: TransferResult(None, None),
        print_fn=lambda _: None,
    )
    assert rc == 2


def test_invalid_amount_returns_2():
    args = _parse(["--to-owner", "--amount", "0", "--yes"])
    rc = withdraw_cmd._run_withdraw(
        _cfg(),
        args,
        transfer_fn=lambda *a, **k: TransferResult(None, None),
        print_fn=lambda _: None,
    )
    assert rc == 2
