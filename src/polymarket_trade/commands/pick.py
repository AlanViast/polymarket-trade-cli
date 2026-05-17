"""``polymarket pick`` — interactively select a market/outcome and buy shares."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from ..clob import (
    build_authenticated_clob,
    build_public_clob,
    sync_collateral_balance,
)
from ..config import Config
from ..event_resolver import GammaClient, parse_slug
from ..executor import place_order
from ..order_limits import MIN_MARKETABLE_BUY_NOTIONAL_USD, min_marketable_buy_shares
from ..interactive import InputFn, PrintFn, confirm_yes, prompt_choice, prompt_decimal
from ..orderbook import fetch_best_ask
from ..reporter import render_report
from ..types import Candidate, Event, Market, Outcome, TradeAttempt

AskFn = Callable[[str], Decimal | None]


@dataclass(frozen=True)
class OutcomeQuote:
    outcome: Outcome
    best_ask: Decimal | None


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "Fetch an event by slug, pick a market and outcome in the terminal, "
        "enter a share size, and place a POLY_1271 buy at the current best ask."
    )
    parser.add_argument(
        "slug",
        help="Polymarket event slug or full event URL.",
    )
    parser.add_argument(
        "--api-key-nonce",
        type=int,
        default=None,
        help="Override CLOB API key derivation nonce (default: env / 0).",
    )


def run(args: argparse.Namespace) -> int:
    cfg = Config.from_env()
    if args.api_key_nonce is not None:
        cfg = _replace_nonce(cfg, args.api_key_nonce)

    slug = parse_slug(args.slug)

    def _fetch_event(s: str) -> Event:
        with GammaClient(cfg.gamma_api_url, proxy_url=cfg.proxy_url) as gamma:
            return gamma.fetch_event_by_slug(s)

    public = build_public_clob(cfg)

    def _ask(token_id: str) -> Decimal | None:
        return fetch_best_ask(public, token_id)

    return _run_pick_flow(
        cfg,
        slug,
        fetch_event=_fetch_event,
        fetch_ask=_ask,
        place_order_fn=place_order,
    )


def _run_pick_flow(
    cfg: Config,
    slug: str,
    *,
    fetch_event: Callable[[str], Event],
    fetch_ask: AskFn,
    place_order_fn: Callable[..., TradeAttempt],
    input_fn: InputFn | None = None,
    print_fn: PrintFn | None = None,
) -> int:
    _print = print_fn or print

    _print(f"Resolving event slug: {slug}")
    event = fetch_event(slug)

    tradable = _tradable_markets(event.markets)
    if not tradable:
        msg = "ERROR: no tradable markets in this event."
        if print_fn is None:
            print(msg, file=sys.stderr)
        else:
            _print(msg)
        return 2

    _print(f"\nEvent: {event.title or event.slug} ({len(tradable)} tradable market(s))")
    _print("\nMarkets:")

    market = prompt_choice(
        "Select market",
        tradable,
        display=lambda i, m: f"  [{i}] {_clip(m.question, 72)}",
        input_fn=input_fn or __import__("builtins").input,
        print_fn=_print,
    )

    quotes = [
        OutcomeQuote(outcome=o, best_ask=fetch_ask(o.token_id))
        for o in market.outcomes
    ]
    _print("\nOutcomes (best ask):")
    quote = prompt_choice(
        "Select outcome",
        quotes,
        display=_format_outcome_line,
        input_fn=input_fn or __import__("builtins").input,
        print_fn=_print,
    )
    if quote.best_ask is None:
        msg = "ERROR: selected outcome has no ask on the order book; cannot buy."
        _print(msg)
        if print_fn is None:
            print(msg, file=sys.stderr)
        return 2

    min_shares = min_marketable_buy_shares(quote.best_ask)
    size = prompt_decimal(
        f"Size (shares, min {min_shares} for >= ${MIN_MARKETABLE_BUY_NOTIONAL_USD} notional)",
        min_value=min_shares,
        input_fn=input_fn or __import__("builtins").input,
        print_fn=_print,
    )

    candidate = Candidate(
        market=market,
        outcome=quote.outcome,
        best_ask=quote.best_ask,
    )
    _print_preview(candidate, event, size, print_fn=_print)

    if not confirm_yes(input_fn=input_fn or __import__("builtins").input):
        _print("\nCancelled — no order placed.")
        return 0

    missing = _missing_execute_env(cfg)
    if missing:
        msg = "ERROR: placing an order requires: " + ", ".join(missing)
        _print(msg)
        if print_fn is None:
            print(msg, file=sys.stderr)
        return 2

    _print("\nPlacing order (POLY_1271)...")
    clob = build_authenticated_clob(cfg)
    sync_collateral_balance(clob)
    attempt = place_order_fn(clob, candidate, size=size)
    _print("")
    _print(render_report([attempt]))
    return 0 if attempt.success else 1


def _tradable_markets(markets: list[Market]) -> list[Market]:
    return [m for m in markets if m.active and not m.closed and not m.archived]


def _format_outcome_line(i: int, q: OutcomeQuote) -> str:
    if q.best_ask is None:
        price = "— (no ask)"
    else:
        price = str(q.best_ask)
    return f"  [{i}] {_clip(q.outcome.name, 28):<28} {price:>12}"


def _print_preview(
    candidate: Candidate,
    event: Event,
    size: Decimal,
    *,
    print_fn: PrintFn,
) -> None:
    notional = size * candidate.best_ask
    print_fn("\n--- Preview ---")
    print_fn(f"  Event:    {_clip(event.title or event.slug, 60)}")
    print_fn(f"  Market:   {_clip(candidate.market.question, 60)}")
    print_fn(f"  Outcome:  {candidate.outcome.name}")
    print_fn(f"  Token:    {_clip(candidate.outcome.token_id, 42)}")
    print_fn(f"  Price:    {candidate.best_ask} (best ask)")
    print_fn(f"  Size:     {size}")
    print_fn(f"  Notional: ~{notional.quantize(Decimal('0.01'))} USDC")
    print_fn("")


def _missing_execute_env(cfg: Config) -> list[str]:
    missing = []
    if not cfg.private_key:
        missing.append("POLYMARKET_PRIVATE_KEY")
    if not cfg.deposit_wallet:
        missing.append("POLYMARKET_DEPOSIT_WALLET")
    return missing


def _replace_nonce(cfg: Config, nonce: int) -> Config:
    from dataclasses import replace

    return replace(cfg, api_key_nonce=nonce)


def _clip(text: str, n: int) -> str:
    text = (text or "").replace("\n", " ")
    return text if len(text) <= n else text[: n - 1] + "…"
