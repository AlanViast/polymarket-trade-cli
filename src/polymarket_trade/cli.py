"""``polymarket`` — top-level multi-command CLI.

Subcommands:
    polymarket keygen          generate a new private key offline
    polymarket deploy-wallet   deploy a Deposit Wallet via Builder Relayer
    polymarket trade ...       POLY_1271 bulk event buy
    polymarket pick <slug>     interactive single-market buy
    polymarket positions       list positions and sell shares
    polymarket withdraw        transfer pUSD out of the deposit wallet
"""

from __future__ import annotations

import argparse

from .commands import deploy_wallet as deploy_wallet_cmd
from .commands import keygen as keygen_cmd
from .commands import pick as pick_cmd
from .commands import positions as positions_cmd
from .commands import trade as trade_cmd
from .commands import withdraw as withdraw_cmd


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="polymarket",
        description="Polymarket CLI — POLY_1271 deposit-wallet tooling.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    keygen_parser = subparsers.add_parser(
        "keygen",
        help="Generate a new Ethereum private key offline.",
    )
    keygen_cmd.add_arguments(keygen_parser)
    keygen_parser.set_defaults(func=keygen_cmd.run)

    deploy_parser = subparsers.add_parser(
        "deploy-wallet",
        help="Deploy a Deposit Wallet (ERC-1967) via Builder Relayer.",
    )
    deploy_wallet_cmd.add_arguments(deploy_parser)
    deploy_parser.set_defaults(func=deploy_wallet_cmd.run)

    trade_parser = subparsers.add_parser(
        "trade",
        help="Buy 1 share per market in an event (POLY_1271).",
    )
    trade_cmd.add_arguments(trade_parser)
    trade_parser.set_defaults(func=trade_cmd.run)

    pick_parser = subparsers.add_parser(
        "pick",
        help="Interactively pick a market/outcome and buy shares.",
    )
    pick_cmd.add_arguments(pick_parser)
    pick_parser.set_defaults(func=pick_cmd.run)

    positions_parser = subparsers.add_parser(
        "positions",
        help="List open positions and sell shares interactively.",
    )
    positions_cmd.add_arguments(positions_parser)
    positions_parser.set_defaults(func=positions_cmd.run)

    withdraw_parser = subparsers.add_parser(
        "withdraw",
        help="Transfer pUSD out of the Deposit Wallet via a WALLET batch.",
    )
    withdraw_cmd.add_arguments(withdraw_parser)
    withdraw_parser.set_defaults(func=withdraw_cmd.run)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
