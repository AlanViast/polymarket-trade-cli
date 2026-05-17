"""``polymarket keygen`` — offline private-key generator.

No network access. Output goes to stdout only; nothing is written to disk
or to any log file. The user is responsible for storing the private key
somewhere safe (password manager, hardware wallet, etc.).
"""

from __future__ import annotations

import argparse


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Register CLI arguments. ``keygen`` currently has no options."""
    parser.description = (
        "Generate a new Ethereum private key offline. "
        "The key is printed once to stdout and NOT saved anywhere."
    )


def run(args: argparse.Namespace) -> int:
    from eth_account import Account

    acct = Account.create()
    raw_hex = acct.key.hex()
    private_key = raw_hex if raw_hex.startswith("0x") else f"0x{raw_hex}"
    print(f"Private Key : {private_key}")
    print(f"Address     : {acct.address}")
    print()
    print("⚠  Save the private key somewhere safe. It will not be shown again.")
    print("⚠  Anyone with this key controls funds in the matching deposit wallet.")
    return 0
