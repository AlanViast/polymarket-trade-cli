"""``polymarket deploy-wallet`` — deploy Deposit Wallet and approve CTF contracts."""

from __future__ import annotations

import argparse
import json
import sys

from ..config import Config
from ..relayer import setup_deposit_wallet
from ..relayer_http import RelayerApiError


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "Deploy a Deposit Wallet (ERC-1967 proxy) on Polygon via the "
        "Polymarket Builder Relayer using POLYMARKET_PRIVATE_KEY, then "
        "submit a single WALLET batch with all standard token approvals. "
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
        help="Submit requests and return immediately without polling.",
    )
    parser.add_argument(
        "--skip-approvals",
        action="store_true",
        help="Deploy only; do not submit the token-approval WALLET batch.",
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
        result = setup_deposit_wallet(
            cfg,
            skip_approvals=args.skip_approvals,
            wait=not args.no_wait,
            max_polls=args.max_polls,
            poll_frequency_ms=args.poll_frequency_ms,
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

    if result.already_deployed:
        note = "Deposit Wallet already deployed."
    elif result.deploy_transaction_id:
        note = "Deposit Wallet deployment submitted."
    else:
        note = "Deposit Wallet setup completed."

    if result.approvals_submitted:
        note += " Token approvals submitted in one WALLET batch."
    elif result.approvals_skipped and args.skip_approvals:
        note += " Approvals skipped (--skip-approvals)."
    elif result.approvals_skipped:
        note += " Token approvals skipped (unsupported on this chain)."

    return _emit(
        args,
        address=result.address,
        already_deployed=result.already_deployed,
        deploy_transaction_id=result.deploy_transaction_id,
        deploy_transaction_hash=result.deploy_transaction_hash,
        approve_transaction_id=result.approve_transaction_id,
        approve_transaction_hash=result.approve_transaction_hash,
        approvals_submitted=result.approvals_submitted,
        approvals_skipped=result.approvals_skipped,
        note=note,
        rc=0,
    )


def _emit(
    args: argparse.Namespace,
    *,
    address: str,
    already_deployed: bool,
    deploy_transaction_id: str | None,
    deploy_transaction_hash: str | None,
    approve_transaction_id: str | None,
    approve_transaction_hash: str | None,
    approvals_submitted: bool,
    approvals_skipped: bool,
    note: str,
    rc: int,
) -> int:
    payload = {
        "address": address,
        "alreadyDeployed": already_deployed,
        "transactionId": deploy_transaction_id,
        "transactionHash": deploy_transaction_hash,
        "approveTransactionId": approve_transaction_id,
        "approveTransactionHash": approve_transaction_hash,
        "approvalsSubmitted": approvals_submitted,
        "approvalsSkipped": approvals_skipped,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return rc

    print(note)
    print(f"Deposit Wallet : {address}")
    if deploy_transaction_id:
        print(f"Deploy Tx ID   : {deploy_transaction_id}")
    if deploy_transaction_hash:
        print(f"Deploy Tx Hash : {deploy_transaction_hash}")
    if approve_transaction_id:
        print(f"Approve Tx ID  : {approve_transaction_id}")
    if approve_transaction_hash:
        print(f"Approve Tx Hash: {approve_transaction_hash}")
    print()
    print("Next steps:")
    print("  1. Write the address above into your .env:")
    print(f"       POLYMARKET_DEPOSIT_WALLET={address}")
    if approvals_skipped:
        print(
            "  2. Complete token approvals (polymarket.com or re-run without "
            "--skip-approvals on Polygon mainnet)."
        )
    else:
        print("  2. CTF / Exchange approvals were submitted with this command.")
    print("  3. Fund the Deposit Wallet with pUSD via polymarket.com Deposit.")
    return rc
