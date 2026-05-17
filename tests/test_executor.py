"""Tests for order response parsing."""

from __future__ import annotations

from decimal import Decimal

from polymarket_trade.executor import _populate_from_response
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
