"""Unit tests for ``polymarket pick`` interactive buy flow."""

from __future__ import annotations

import argparse
from decimal import Decimal
from unittest.mock import patch

import pytest

from polymarket_trade.commands import pick as pick_cmd
from polymarket_trade.config import Config
from polymarket_trade.types import Event, Market, Outcome, TradeAttempt


def _event() -> Event:
    return Event(
        event_id="1",
        slug="test-event",
        title="Test Event",
        markets=[
            Market(
                market_id="m1",
                condition_id="c1",
                question="Will team A win?",
                outcomes=[
                    Outcome(name="Yes", token_id="tok-yes"),
                    Outcome(name="No", token_id="tok-no"),
                ],
                active=True,
            ),
            Market(
                market_id="m2",
                condition_id="c2",
                question="Closed market",
                outcomes=[Outcome(name="Yes", token_id="tok-x")],
                closed=True,
            ),
        ],
    )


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


def test_pick_cancelled_at_confirm(monkeypatch):
    inputs = iter(["1", "1", "3", "n"])
    printed: list[str] = []

    def fake_ask(token_id: str) -> Decimal | None:
        return {"tok-yes": Decimal("0.83"), "tok-no": Decimal("0.20")}.get(token_id)

    rc = pick_cmd._run_pick_flow(
        _cfg(),
        "test-event",
        fetch_event=lambda _: _event(),
        fetch_ask=fake_ask,
        place_order_fn=lambda *a, **k: TradeAttempt(
            market_id="m1",
            question="q",
            outcome_name="Yes",
            token_id="tok-yes",
            best_ask=Decimal("0.83"),
            size=Decimal("3"),
            success=True,
            order_id="oid-1",
        ),
        input_fn=lambda _: next(inputs),
        print_fn=printed.append,
    )

    assert rc == 0
    assert any("Cancelled" in line for line in printed)
    assert not any("Execution report" in line for line in printed)


def test_pick_places_order_on_confirm(monkeypatch):
    inputs = iter(["1", "1", "2", "y"])
    printed: list[str] = []
    placed: list[Decimal] = []

    def fake_ask(token_id: str) -> Decimal | None:
        return {"tok-yes": Decimal("0.83"), "tok-no": Decimal("0.20")}.get(token_id)

    def fake_place(clob, candidate, size=Decimal("1")):
        placed.append(size)
        return TradeAttempt(
            market_id=candidate.market.market_id,
            question=candidate.market.question,
            outcome_name=candidate.outcome.name,
            token_id=candidate.outcome.token_id,
            best_ask=candidate.best_ask,
            size=size,
            success=True,
            order_id="oid-99",
        )

    with patch.object(pick_cmd, "build_authenticated_clob", return_value=object()), patch.object(
        pick_cmd, "sync_collateral_balance", return_value=None
    ):
        rc = pick_cmd._run_pick_flow(
            _cfg(),
            "test-event",
            fetch_event=lambda _: _event(),
            fetch_ask=fake_ask,
            place_order_fn=fake_place,
            input_fn=lambda _: next(inputs),
            print_fn=printed.append,
        )

    assert rc == 0
    assert placed == [Decimal("2")]
    assert any("oid-99" in line for line in printed)


def test_pick_no_tradable_markets():
    ev = Event(event_id="1", slug="e", title="Empty", markets=[])
    rc = pick_cmd._run_pick_flow(
        _cfg(),
        "e",
        fetch_event=lambda _: ev,
        fetch_ask=lambda _: None,
        place_order_fn=lambda *a, **k: TradeAttempt(
            market_id="",
            question="",
            outcome_name="",
            token_id="",
            best_ask=Decimal("1"),
            size=Decimal("1"),
        ),
        input_fn=lambda _: "1",
        print_fn=lambda _: None,
    )
    assert rc == 2


def test_pick_cli_parses_slug():
    parser = argparse.ArgumentParser()
    pick_cmd.add_arguments(parser)
    parsed = parser.parse_args(["nba-slug", "--api-key-nonce", "2"])
    assert parsed.slug == "nba-slug"
    assert parsed.api_key_nonce == 2
