"""Unit tests for ``polymarket positions`` sell flow."""

from __future__ import annotations

import argparse
from decimal import Decimal
from unittest.mock import patch

from polymarket_trade.commands import positions as positions_cmd
from polymarket_trade.config import Config
from polymarket_trade.types import Position, TradeAttempt


def _cfg() -> Config:
    return Config(
        private_key="0x" + "22" * 32,
        deposit_wallet="0x" + "33" * 20,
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
    )


def _position(size: str = "10") -> Position:
    return Position(
        token_id="tok-1",
        condition_id="0xcond",
        title="Will team win?",
        outcome="Yes",
        event_slug="test-event",
        size=Decimal(size),
        avg_price=Decimal("0.60"),
        cur_price=Decimal("0.58"),
        negative_risk=False,
    )


def test_positions_list_only_exits_without_sell_prompt():
    printed: list[str] = []

    rc = positions_cmd._run_positions_flow(
        _cfg(),
        fetch_positions=lambda _: [_position()],
        fetch_bid=lambda _: Decimal("0.55"),
        fetch_min_size=lambda _: Decimal("1"),
        place_sell_fn=lambda *a, **k: TradeAttempt(
            market_id="",
            question="",
            outcome_name="",
            token_id="",
            best_ask=Decimal("1"),
            size=Decimal("1"),
        ),
        list_only=True,
        print_fn=printed.append,
    )

    assert rc == 0
    assert any("Open positions" in line for line in printed)
    assert not any("Select position" in line for line in printed)


def test_positions_sell_all_on_confirm():
    inputs = iter(["1", "1", "y"])
    printed: list[str] = []
    sold: list[Decimal] = []

    def fake_sell(clob, position, *, size, best_bid):
        sold.append(size)
        return TradeAttempt(
            market_id=position.condition_id,
            question=position.title,
            outcome_name=position.outcome,
            token_id=position.token_id,
            best_ask=best_bid,
            size=size,
            side="SELL",
            success=True,
            order_id="oid-sell",
        )

    with patch.object(
        positions_cmd, "build_authenticated_clob", return_value=object()
    ), patch.object(positions_cmd, "sync_conditional_balance", return_value=None):
        rc = positions_cmd._run_positions_flow(
            _cfg(),
            fetch_positions=lambda _: [_position("10")],
            fetch_bid=lambda _: Decimal("0.55"),
            fetch_min_size=lambda _: Decimal("1"),
            place_sell_fn=fake_sell,
            input_fn=lambda _: next(inputs),
            print_fn=printed.append,
        )

    assert rc == 0
    assert sold == [Decimal("10")]
    assert any("oid-sell" in line for line in printed)


def test_positions_partial_sell():
    inputs = iter(["1", "2", "3", "y"])
    sold: list[Decimal] = []

    def fake_sell(clob, position, *, size, best_bid):
        sold.append(size)
        return TradeAttempt(
            market_id=position.condition_id,
            question=position.title,
            outcome_name=position.outcome,
            token_id=position.token_id,
            best_ask=best_bid,
            size=size,
            side="SELL",
            success=True,
            order_id="oid-partial",
        )

    with patch.object(
        positions_cmd, "build_authenticated_clob", return_value=object()
    ), patch.object(positions_cmd, "sync_conditional_balance", return_value=None):
        rc = positions_cmd._run_positions_flow(
            _cfg(),
            fetch_positions=lambda _: [_position("10")],
            fetch_bid=lambda _: Decimal("0.55"),
            fetch_min_size=lambda _: Decimal("1"),
            place_sell_fn=fake_sell,
            input_fn=lambda _: next(inputs),
            print_fn=lambda _: None,
        )

    assert rc == 0
    assert sold == [Decimal("3")]


def test_positions_exit_zero():
    rc = positions_cmd._run_positions_flow(
        _cfg(),
        fetch_positions=lambda _: [_position()],
        fetch_bid=lambda _: Decimal("0.55"),
        fetch_min_size=lambda _: Decimal("1"),
        place_sell_fn=lambda *a, **k: TradeAttempt(
            market_id="",
            question="",
            outcome_name="",
            token_id="",
            best_ask=Decimal("1"),
            size=Decimal("1"),
        ),
        input_fn=lambda _: "0",
        print_fn=lambda _: None,
    )
    assert rc == 0


def test_positions_cli_parses_flags():
    parser = argparse.ArgumentParser()
    positions_cmd.add_arguments(parser)
    parsed = parser.parse_args(["--list-only", "--api-key-nonce", "3"])
    assert parsed.list_only is True
    assert parsed.api_key_nonce == 3
