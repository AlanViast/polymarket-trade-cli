"""``polymarket withdraw`` — move pUSD out of the Deposit Wallet."""

from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from eth_utils import is_address, to_checksum_address

from ..config import Config
from ..deposit_wallet_transfers import (
    PUSD_DECIMALS,
    decimal_to_pusd_raw,
    pusd_raw_to_decimal,
)
from ..interactive import InputFn, PrintFn, confirm_yes
from ..relayer_http import (
    RelayerApiError,
    owner_address_from_private_key,
)
from ..types import TransferResult
from ..wallet_balance import BalanceLookupError, fetch_pusd_balance

TransferFn = Callable[..., TransferResult]
BalanceFn = Callable[[Config, Any | None], int]


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "Transfer pUSD out of the Deposit Wallet via a signed Builder Relayer "
        "WALLET batch. Use --to-owner to send to the EOA derived from "
        "POLYMARKET_PRIVATE_KEY, or --to ADDRESS for any other recipient."
    )

    recipient = parser.add_mutually_exclusive_group(required=True)
    recipient.add_argument(
        "--to",
        type=str,
        default=None,
        help="Destination address (0x...).",
    )
    recipient.add_argument(
        "--to-owner",
        action="store_true",
        help="Send to the owner EOA derived from POLYMARKET_PRIVATE_KEY.",
    )

    amount = parser.add_mutually_exclusive_group(required=True)
    amount.add_argument(
        "--amount",
        type=str,
        default=None,
        help="Amount of pUSD to transfer (e.g. 10.5).",
    )
    amount.add_argument(
        "--all",
        action="store_true",
        help="Transfer the full pUSD balance of the Deposit Wallet.",
    )

    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip the interactive confirmation prompt.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of human-readable text.",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Submit the batch and return without polling for confirmation.",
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
    return _run_withdraw(cfg, args)


def _run_withdraw(
    cfg: Config,
    args: argparse.Namespace,
    *,
    transfer_fn: TransferFn | None = None,
    balance_fn: BalanceFn | None = None,
    clob_factory: Callable[[Config], Any] | None = None,
    input_fn: InputFn | None = None,
    print_fn: PrintFn | None = None,
) -> int:
    _print = print_fn or print
    _input = input_fn or __import__("builtins").input

    missing = _missing_execute_env(cfg)
    if missing:
        msg = "ERROR: withdraw requires: " + ", ".join(missing)
        _print(msg)
        if print_fn is None:
            print(msg, file=sys.stderr)
        return 2

    try:
        recipient = _resolve_recipient(cfg, args)
    except ValueError as exc:
        _print(f"ERROR: {exc}")
        if print_fn is None:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    wallet = cfg.deposit_wallet
    assert wallet is not None
    if recipient.lower() == wallet.lower():
        msg = "ERROR: refusing to transfer pUSD to the Deposit Wallet itself."
        _print(msg)
        if print_fn is None:
            print(msg, file=sys.stderr)
        return 2

    amount_raw: int
    balance_raw: int | None = None
    if args.all:
        try:
            balance_raw = _lookup_balance(
                cfg,
                balance_fn=balance_fn,
                clob_factory=clob_factory,
            )
        except BalanceLookupError as exc:
            _print(f"ERROR: {exc}")
            if print_fn is None:
                print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        if balance_raw <= 0:
            _print("ERROR: Deposit Wallet has zero pUSD balance; nothing to withdraw.")
            return 2
        amount_raw = balance_raw
    else:
        try:
            amount_dec = Decimal(args.amount)
            amount_raw = decimal_to_pusd_raw(amount_dec)
        except (InvalidOperation, TypeError, ValueError) as exc:
            msg = f"ERROR: invalid --amount {args.amount!r}: {exc}"
            _print(msg)
            if print_fn is None:
                print(msg, file=sys.stderr)
            return 2

    _print_preview(
        wallet=wallet,
        recipient=recipient,
        amount_raw=amount_raw,
        balance_raw=balance_raw,
        print_fn=_print,
    )

    if not args.yes and not args.json:
        if not confirm_yes(prompt="Confirm withdraw? [y/N]: ", input_fn=_input):
            _print("\nCancelled — no transfer submitted.")
            return 0

    _print("\nSubmitting pUSD transfer (Builder Relayer WALLET)...")

    if transfer_fn is None:
        from ..relayer import transfer_pusd as transfer_fn

    try:
        result = transfer_fn(
            cfg,
            to=recipient,
            amount_raw=amount_raw,
            wait=not args.no_wait,
            max_polls=args.max_polls,
            poll_frequency_ms=args.poll_frequency_ms,
        )
    except (RelayerApiError, ValueError, RuntimeError) as exc:
        msg = f"ERROR: withdraw failed: {exc}"
        _print(msg)
        if print_fn is None:
            print(msg, file=sys.stderr)
        return 1

    return _emit(
        args,
        recipient=recipient,
        amount_raw=amount_raw,
        result=result,
        print_fn=_print,
    )


def _resolve_recipient(cfg: Config, args: argparse.Namespace) -> str:
    if args.to_owner:
        if not cfg.private_key:
            raise ValueError(
                "POLYMARKET_PRIVATE_KEY is required to resolve --to-owner."
            )
        return owner_address_from_private_key(cfg.private_key)
    raw = (args.to or "").strip()
    if not raw or not is_address(raw):
        raise ValueError(f"invalid --to address: {args.to!r}")
    return to_checksum_address(raw)


def _lookup_balance(
    cfg: Config,
    *,
    balance_fn: BalanceFn | None,
    clob_factory: Callable[[Config], Any] | None,
) -> int:
    if balance_fn is not None:
        return balance_fn(cfg, None)

    if cfg.polygon_rpc_url:
        return fetch_pusd_balance(cfg, clob=None)

    factory = clob_factory
    if factory is None:
        from ..clob import build_authenticated_clob

        factory = build_authenticated_clob
    clob = factory(cfg)
    return fetch_pusd_balance(cfg, clob=clob)


def _print_preview(
    *,
    wallet: str,
    recipient: str,
    amount_raw: int,
    balance_raw: int | None,
    print_fn: PrintFn,
) -> None:
    amount_dec = pusd_raw_to_decimal(amount_raw)
    print_fn("\n--- Withdraw preview ---")
    print_fn(f"  From:    {wallet}")
    print_fn(f"  To:      {recipient}")
    print_fn(f"  Amount:  {amount_dec} pUSD  ({amount_raw} raw, {PUSD_DECIMALS} decimals)")
    if balance_raw is not None:
        print_fn(f"  Balance: {pusd_raw_to_decimal(balance_raw)} pUSD (full balance)")
    print_fn("")


def _emit(
    args: argparse.Namespace,
    *,
    recipient: str,
    amount_raw: int,
    result: TransferResult,
    print_fn: PrintFn,
) -> int:
    if args.json:
        payload = {
            "to": recipient,
            "amountRaw": str(amount_raw),
            "amount": str(pusd_raw_to_decimal(amount_raw)),
            "transactionId": result.transaction_id,
            "transactionHash": result.transaction_hash,
        }
        print_fn(json.dumps(payload, indent=2))
        return 0

    print_fn("")
    if result.transaction_hash:
        print_fn(f"  transactionHash: {result.transaction_hash}")
    if result.transaction_id:
        print_fn(f"  transactionID:   {result.transaction_id}")
    print_fn("\nWithdraw submitted.")
    return 0


def _missing_execute_env(cfg: Config) -> list[str]:
    missing: list[str] = []
    if not cfg.private_key:
        missing.append("POLYMARKET_PRIVATE_KEY")
    if not cfg.deposit_wallet:
        missing.append("POLYMARKET_DEPOSIT_WALLET")
    if not (cfg.builder_api_key and cfg.builder_api_secret and cfg.builder_passphrase):
        missing.append(
            "POLY_BUILDER_API_KEY, POLY_BUILDER_API_SECRET, POLY_BUILDER_PASSPHRASE"
        )
    if not cfg.relayer_url:
        missing.append("POLYMARKET_RELAYER_URL")
    return missing
