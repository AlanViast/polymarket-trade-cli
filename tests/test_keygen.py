"""Unit tests for the ``polymarket keygen`` subcommand."""

from __future__ import annotations

import argparse
import io
import re

from eth_account import Account

from polymarket_trade.commands import keygen


_HEX_PRIVATE_KEY_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")
_EIP55_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def _run(capsys) -> tuple[str, int]:
    rc = keygen.run(argparse.Namespace())
    out = capsys.readouterr().out
    return out, rc


def test_keygen_prints_private_key_and_address(capsys):
    out, rc = _run(capsys)
    assert rc == 0

    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    pk_line = next(ln for ln in lines if ln.startswith("Private Key"))
    addr_line = next(ln for ln in lines if ln.startswith("Address"))

    private_key = pk_line.split(":", 1)[1].strip()
    address = addr_line.split(":", 1)[1].strip()

    assert _HEX_PRIVATE_KEY_RE.match(private_key)
    assert _EIP55_ADDRESS_RE.match(address)

    derived = Account.from_key(private_key).address
    assert derived == address


def test_keygen_produces_unique_keys(capsys):
    out_a, _ = _run(capsys)
    out_b, _ = _run(capsys)
    assert out_a != out_b


def test_keygen_warns_user_to_save_key(capsys):
    out, _ = _run(capsys)
    assert "Save" in out or "save" in out
