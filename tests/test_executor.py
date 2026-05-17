"""Tests for order response parsing."""

from __future__ import annotations

from decimal import Decimal

from polymarket_trade.executor import _populate_from_response, place_order
from polymarket_trade.types import Candidate, Market, Outcome
from polymarket_trade.reporter import render_report
from polymarket_trade.types import TradeAttempt


def test_populate_from_response_reads_transactions_hashes():
    attempt = TradeAttempt(
        market_id="m1",
        question="Q",
        outcome_name="Yes",
        token_id="tok",
        best_ask=Decimal("0.5"),
        size=Decimal("5"),
    )
    _populate_from_response(
        attempt,
        {
            "success": True,
            "orderID": "0xorder",
            "transactionsHashes": [
                "0xtx1",
                "0xtx2",
            ],
        },
    )
    assert attempt.success is True
    assert attempt.order_id == "0xorder"
    assert attempt.transaction_hashes == ["0xtx1", "0xtx2"]


def test_place_order_rejects_below_one_dollar_notional():
    candidate = Candidate(
        market=Market(
            market_id="m1",
            condition_id="c1",
            question="Q",
            outcomes=[Outcome(name="Yes", token_id="tok")],
        ),
        outcome=Outcome(name="Yes", token_id="tok"),
        best_ask=Decimal("0.59"),
    )
    attempt = place_order(object(), candidate, size=Decimal("1"))
    assert attempt.success is False
    assert "at least $1" in (attempt.error or "")


def test_render_report_prints_transaction_hashes_on_success():
    report = render_report(
        [
            TradeAttempt(
                market_id="m1",
                question="Will win?",
                outcome_name="Yes",
                token_id="tok",
                best_ask=Decimal("0.59"),
                size=Decimal("5"),
                success=True,
                order_id="0xorder",
                transaction_hashes=["0xtxabc"],
            )
        ]
    )
    assert "0xorder" in report
    assert "transactionsHashes: 0xtxabc" in report
