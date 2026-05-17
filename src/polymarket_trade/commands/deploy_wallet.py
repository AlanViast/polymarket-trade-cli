"""``polymarket deploy-wallet`` — deploy a Deposit Wallet via Builder Relayer.

Submits a ``WALLET-CREATE`` request for the EOA in ``POLYMARKET_PRIVATE_KEY``
and prints the resulting Deposit Wallet (ERC-1967 proxy) address. The user
then writes the address into ``POLYMARKET_DEPOSIT_WALLET`` so that
``polymarket trade --execute`` can sign POLY_1271 orders against it.

See ``docs/requirements.md`` §3.2 and ``docs/development.md`` §3.3 / §3.5.
"""

from __future__ import annotations

import argparse
import json
import sys

from ..config import Config
from ..relayer import DepositWalletAlreadyDeployed, RelayerApiError, deploy_deposit_wallet


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "Deploy a Deposit Wallet (ERC-1967 proxy) on Polygon via the "
        "Polymarket Builder Relayer using POLYMARKET_PRIVATE_KEY. "
        "Prints the resulting address; write it into POLYMARKET_DEPOSIT_WALLET."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of human-readable text.",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Submit the deploy request and return immediately without polling.",
    )
    parser.add_argument(
        "--max-polls",
        type=int,
        default=60,
        help="Max poll iterations when waiting for on-chain confirmation.",
    )
    parser.add_argument(
        "--poll-frequency-ms",
        type=int,
        default=2000,
        help="Poll interval in milliseconds (>= 1000).",
    )


def run(args: argparse.Namespace) -> int:
    cfg = Config.from_env()

    try:
        result = deploy_deposit_wallet(
            cfg,
            wait=not args.no_wait,
            max_polls=args.max_polls,
            poll_frequency_ms=args.poll_frequency_ms,
        )
    except DepositWalletAlreadyDeployed as exc:
        return _emit(
            args,
            address=exc.address,
            already_deployed=True,
            transaction_id=None,
            transaction_hash=None,
            note="Deposit Wallet already deployed — skipping submission.",
            rc=0,
        )
    except RelayerApiError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    return _emit(
        args,
        address=result.address,
        already_deployed=False,
        transaction_id=result.transaction_id,
        transaction_hash=result.transaction_hash,
        note="Deposit Wallet deployment submitted.",
        rc=0,
    )


def _emit(
    args: argparse.Namespace,
    *,
    address: str,
    already_deployed: bool,
    transaction_id: str | None,
    transaction_hash: str | None,
    note: str,
    rc: int,
) -> int:
    payload = {
        "address": address,
        "alreadyDeployed": already_deployed,
        "transactionId": transaction_id,
        "transactionHash": transaction_hash,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return rc

    print(note)
    print(f"Deposit Wallet : {address}")
    if transaction_id:
        print(f"Transaction ID : {transaction_id}")
    if transaction_hash:
        print(f"Transaction Hash: {transaction_hash}")
    print()
    print("Next steps:")
    print("  1. Write the address above into your .env:")
    print(f"       POLYMARKET_DEPOSIT_WALLET={address}")
    print("  2. Fund the Deposit Wallet with pUSD and approve CTF Exchange")
    print("     (currently done via polymarket.com — see README step 3 & 4).")
    return rc
