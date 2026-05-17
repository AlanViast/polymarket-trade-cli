"""``polymarket trade`` — POLY_1271 bulk event buy.

See ``docs/requirements.md`` §5 and ``docs/development.md`` for the rules and
the runtime flow (Deposit Wallet → API key derivation → order placement).
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from typing import Any

from ..clob import (
    build_authenticated_clob,
    build_public_clob,
    sync_collateral_balance,
)
from ..config import Config
from ..event_resolver import GammaClient, parse_slug
from ..executor import DEFAULT_SIZE, place_order
from ..order_limits import min_marketable_buy_shares
from ..orderbook import fetch_best_ask
from ..reporter import render_preview, render_report
from ..selector import select_event
from ..types import Candidate


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.description = (
        "For a Polymarket event, buy 1 share of every market whose best ask "
        "falls inside [min-prob, max-prob]. At most one buy per market. "
        "Uses POLY_1271 deposit-wallet signing."
    )
    parser.add_argument(
        "--event-url",
        required=True,
        help="Polymarket event URL or slug (e.g. nba-phi-nyk-2026-05-06).",
    )
    parser.add_argument(
        "--min-prob",
        type=Decimal,
        default=None,
        help="Lower bound (inclusive) on best ask. Default from env / 0.80.",
    )
    parser.add_argument(
        "--max-prob",
        type=Decimal,
        default=None,
        help="Upper bound (inclusive) on best ask. Default from env / 0.95.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually place orders. Without this flag the run is a dry preview.",
    )
    parser.add_argument(
        "--api-key-nonce",
        type=int,
        default=None,
        help="Override CLOB API key derivation nonce (default: env / 0).",
    )


def run(args: argparse.Namespace) -> int:
    cfg = Config.from_env()
    min_prob = args.min_prob if args.min_prob is not None else cfg.min_prob
    max_prob = args.max_prob if args.max_prob is not None else cfg.max_prob
    if min_prob > max_prob:
        print(
            f"ERROR: min-prob ({min_prob}) > max-prob ({max_prob})",
            file=sys.stderr,
        )
        return 2

    if args.api_key_nonce is not None:
        cfg = _replace_nonce(cfg, args.api_key_nonce)

    if args.execute:
        missing = _missing_execute_env(cfg)
        if missing:
            print(
                "ERROR: --execute requires the following env vars: "
                + ", ".join(missing),
                file=sys.stderr,
            )
            return 2

    slug = parse_slug(args.event_url)
    print(f"Resolving event slug: {slug}")
    with GammaClient(cfg.gamma_api_url, proxy_url=cfg.proxy_url) as gamma:
        event = gamma.fetch_event_by_slug(slug)
    print(
        f"Event: {event.title or event.slug} "
        f"(id={event.event_id}, markets={len(event.markets)})"
    )

    clob = (
        build_authenticated_clob(cfg) if args.execute else build_public_clob(cfg)
    )

    candidates: list[Candidate] = select_event(
        event.markets,
        lambda token_id: fetch_best_ask(clob, token_id),
        min_prob,
        max_prob,
    )

    print()
    print(render_preview(candidates))

    if not args.execute:
        print("\n[Dry-run] No orders placed. Re-run with --execute to place them.")
        return 0

    if not candidates:
        return 0

    sync_collateral_balance(clob)

    print("\nPlacing orders (POLY_1271, funder=deposit_wallet)...")
    attempts = [
        place_order(
            clob,
            c,
            size=max(DEFAULT_SIZE, min_marketable_buy_shares(c.best_ask)),
        )
        for c in candidates
    ]
    print()
    print(render_report(attempts))
    return 0 if all(a.success for a in attempts) else 1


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
