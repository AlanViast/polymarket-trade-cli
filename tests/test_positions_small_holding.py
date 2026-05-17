"""Sell flow with position smaller than typical CLOB min_order_size."""

from __future__ import annotations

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
        clob_creds_file=".polymarket/clob_credentials.json",
    )


def test_positions_allows_sell_when_holding_below_market_min_shares():
    """Regression: do not block sell when position.size < book min_order_size."""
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
            order_id="oid-1",
        )

    position = Position(
        token_id="tok-1",
        condition_id="0xcond",
        title="Will team win?",
        outcome="Yes",
        event_slug="test-event",
        size=Decimal("2"),
    )

    inputs = iter(["1", "1", "y"])
    with patch.object(
        positions_cmd, "build_authenticated_clob", return_value=object()
    ), patch.object(positions_cmd, "sync_conditional_balance", return_value=None):
        rc = positions_cmd._run_positions_flow(
            _cfg(),
            fetch_positions=lambda _: [position],
            fetch_bid=lambda _: Decimal("0.55"),
            place_sell_fn=fake_sell,
            input_fn=lambda _: next(inputs),
            print_fn=lambda _: None,
        )

    assert rc == 0
    assert sold == [Decimal("2")]
