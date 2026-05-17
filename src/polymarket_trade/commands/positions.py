"""``polymarket positions`` — list open positions; sell or redeem interactively."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from decimal import Decimal
from typing import Callable

from ..clob import (
    build_authenticated_clob,
    build_public_clob,
    sync_conditional_balance,
)
from ..config import Config
from ..executor import place_sell_order
from ..interactive import InputFn, PrintFn, confirm_yes, prompt_choice, prompt_decimal
from ..orderbook import fetch_best_bid
from ..positions_api import fetch_open_positions
from ..reporter import render_report
from ..types import Position, RedeemPositionResult, TradeAttempt

FetchPositionsFn = Callable[[str], list[Position]]
FetchBidFn = Callable[[str], Decimal | None]
PlaceSellFn = Callable[..., TradeAttempt]
RedeemFn = Callable[..., RedeemPositionResult]


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "List open outcome-token positions for your Deposit Wallet. "
        "Redeem resolved markets or sell open positions at the current best bid."
    )
    parser.add_argument(
        "--api-key-nonce",
        type=int,
        default=None,
        help="Override CLOB API key derivation nonce (default: env / 0).",
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Print positions and exit without offering to sell or redeem.",
    )


def run(args: argparse.Namespace) -> int:
    cfg = Config.from_env()
    if args.api_key_nonce is not None:
        cfg = replace(cfg, api_key_nonce=args.api_key_nonce)

    missing = _missing_execute_env(cfg)
    if missing:
        print(
            "ERROR: positions requires: " + ", ".join(missing),
            file=sys.stderr,
        )
        return 2

    public = build_public_clob(cfg)

    def _fetch(user: str) -> list[Position]:
        return fetch_open_positions(
            user,
            base_url=cfg.data_api_url,
            proxy_url=cfg.proxy_url,
        )

    def _bid(token_id: str) -> Decimal | None:
        return fetch_best_bid(public, token_id)

    return _run_positions_flow(
        cfg,
        fetch_positions=_fetch,
        fetch_bid=_bid,
        place_sell_fn=place_sell_order,
        list_only=args.list_only,
    )


def _run_positions_flow(
    cfg: Config,
    *,
    fetch_positions: FetchPositionsFn,
    fetch_bid: FetchBidFn,
    place_sell_fn: PlaceSellFn,
    redeem_fn: RedeemFn | None = None,
    list_only: bool = False,
    input_fn: InputFn | None = None,
    print_fn: PrintFn | None = None,
) -> int:
    _print = print_fn or print
    _input = input_fn or __import__("builtins").input

    wallet = cfg.deposit_wallet
    assert wallet is not None

    _print(f"Fetching positions for {wallet}...")
    positions = fetch_positions(wallet)
    if not positions:
        _print("\nNo open positions.")
        return 0

    _print(f"\nOpen positions ({len(positions)}):")
    for i, pos in enumerate(positions, start=1):
        _print(_format_position_line(i, pos))

    if list_only:
        return 0

    _print("\n  [0] Exit without action")
    position = _prompt_position(positions, input_fn=_input, print_fn=_print)
    if position is None:
        _print("\nExiting — no transaction submitted.")
        return 0

    if position.redeemable:
        _redeem = redeem_fn
        if _redeem is None:
            from ..relayer import redeem_position as _redeem

        return _run_redeem_flow(
            cfg,
            position,
            redeem_fn=_redeem,
            input_fn=_input,
            print_fn=_print,
        )

    return _run_sell_flow(
        cfg,
        position,
        fetch_bid=fetch_bid,
        place_sell_fn=place_sell_fn,
        input_fn=_input,
        print_fn=_print,
    )


def _run_redeem_flow(
    cfg: Config,
    position: Position,
    *,
    redeem_fn: RedeemFn,
    input_fn: InputFn,
    print_fn: PrintFn,
) -> int:
    missing = _missing_redeem_env(cfg)
    if missing:
        msg = "ERROR: redeem requires: " + ", ".join(missing)
        print_fn(msg)
        if print_fn is print:
            print(msg, file=sys.stderr)
        return 2

    _print_redeem_preview(position, print_fn=print_fn)

    if not confirm_yes(
        prompt="Confirm redeem? [y/N]: ",
        input_fn=input_fn,
    ):
        print_fn("\nCancelled — no transaction submitted.")
        return 0

    print_fn("\nSubmitting redeem batch (Builder Relayer WALLET)...")
    try:
        result = redeem_fn(cfg, position)
    except Exception as exc:
        msg = f"ERROR: redeem failed: {exc}"
        print_fn(msg)
        if print_fn is print:
            print(msg, file=sys.stderr)
        return 1

    print_fn("")
    if result.transaction_hash:
        print_fn(f"  transactionHash: {result.transaction_hash}")
    if result.transaction_id:
        print_fn(f"  transactionID:   {result.transaction_id}")
    print_fn("\nRedeem submitted.")
    return 0


def _run_sell_flow(
    cfg: Config,
    position: Position,
    *,
    fetch_bid: FetchBidFn,
    place_sell_fn: PlaceSellFn,
    input_fn: InputFn,
    print_fn: PrintFn,
) -> int:
    best_bid = fetch_bid(position.token_id)
    if best_bid is None:
        msg = "ERROR: selected position has no bid on the order book; cannot sell."
        print_fn(msg)
        if print_fn is print:
            print(msg, file=sys.stderr)
        return 2

    size = _prompt_sell_size(
        position,
        input_fn=input_fn,
        print_fn=print_fn,
    )

    _print_sell_preview(position, size, best_bid, print_fn=print_fn)

    if not confirm_yes(
        prompt="Confirm sell? [y/N]: ",
        input_fn=input_fn,
    ):
        print_fn("\nCancelled — no order placed.")
        return 0

    print_fn("\nPlacing sell order (POLY_1271)...")
    clob = build_authenticated_clob(cfg)
    sync_conditional_balance(clob, position.token_id)
    attempt = place_sell_fn(clob, position, size=size, best_bid=best_bid)
    print_fn("")
    print_fn(render_report([attempt]))
    return 0 if attempt.success else 1


def _prompt_position(
    positions: list[Position],
    *,
    input_fn: InputFn,
    print_fn: PrintFn,
) -> Position | None:
    while True:
        raw = input_fn(
            f"Select position to exit (0-{len(positions)}): "
        ).strip()
        if raw == "0":
            return None
        try:
            idx = int(raw)
        except ValueError:
            print_fn(f"  Invalid input {raw!r}; enter 0 to exit or 1–{len(positions)}.")
            continue
        if 1 <= idx <= len(positions):
            return positions[idx - 1]
        print_fn(f"  Out of range; enter 0 to exit or 1–{len(positions)}.")


def _prompt_sell_size(
    position: Position,
    *,
    input_fn: InputFn,
    print_fn: PrintFn,
) -> Decimal:
    print_fn("\nSell size:")
    mode = prompt_choice(
        "Choose",
        ["all", "partial"],
        display=lambda i, opt: (
            f"  [{i}] Sell all ({position.size} shares)"
            if opt == "all"
            else f"  [{i}] Sell partial amount"
        ),
        input_fn=input_fn,
        print_fn=print_fn,
    )
    if mode == "all":
        return position.size
    return prompt_decimal(
        "Shares to sell",
        max_value=position.size,
        input_fn=input_fn,
        print_fn=print_fn,
    )


def _format_position_line(i: int, pos: Position) -> str:
    price = f" @ {pos.cur_price}" if pos.cur_price is not None else ""
    avg = f" (avg {pos.avg_price})" if pos.avg_price is not None else ""
    return (
        f"  [{i}] {_clip(pos.title, 48):<48} "
        f"{pos.exit_action:<6} "
        f"{_clip(pos.outcome, 10):<10} "
        f"{pos.size:>8} sh{price}{avg}"
    )


def _print_redeem_preview(position: Position, *, print_fn: PrintFn) -> None:
    print_fn("\n--- Redeem preview ---")
    print_fn(f"  Market:      {_clip(position.title, 60)}")
    print_fn(f"  Outcome:     {position.outcome}")
    print_fn(f"  Condition:   {_clip(position.condition_id, 42)}")
    print_fn(f"  Shares:      {position.size} (full balance redeemed on-chain)")
    print_fn(f"  Neg risk:    {position.negative_risk}")
    print_fn("  Proceeds:    winning payout in pUSD (after resolution)")
    print_fn("")


def _print_sell_preview(
    position: Position,
    size: Decimal,
    best_bid: Decimal,
    *,
    print_fn: PrintFn,
) -> None:
    notional = (size * best_bid).quantize(Decimal("0.01"))
    print_fn("\n--- Sell preview ---")
    print_fn(f"  Market:   {_clip(position.title, 60)}")
    print_fn(f"  Outcome:  {position.outcome}")
    print_fn(f"  Token:    {_clip(position.token_id, 42)}")
    print_fn(f"  Price:    {best_bid} (best bid)")
    print_fn(f"  Size:     {size} / {position.size} shares")
    print_fn(f"  Proceeds: ~{notional} USDC (if filled at bid)")
    print_fn("")


def _missing_execute_env(cfg: Config) -> list[str]:
    missing = []
    if not cfg.private_key:
        missing.append("POLYMARKET_PRIVATE_KEY")
    if not cfg.deposit_wallet:
        missing.append("POLYMARKET_DEPOSIT_WALLET")
    return missing


def _missing_redeem_env(cfg: Config) -> list[str]:
    missing = list(_missing_execute_env(cfg))
    if not (cfg.builder_api_key and cfg.builder_api_secret and cfg.builder_passphrase):
        missing.append(
            "POLY_BUILDER_API_KEY, POLY_BUILDER_API_SECRET, POLY_BUILDER_PASSPHRASE"
        )
    if not cfg.relayer_url:
        missing.append("POLYMARKET_RELAYER_URL")
    return missing


def _clip(text: str, n: int) -> str:
    text = (text or "").replace("\n", " ")
    return text if len(text) <= n else text[: n - 1] + "…"
