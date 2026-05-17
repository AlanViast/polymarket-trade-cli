"""Order placement — turn Candidates / positions into live CLOB orders.

Built against ``py-clob-client-v2``. Orders are placed with
``signatureType = POLY_1271`` (3) and ``maker = signer = deposit_wallet`` —
ERC-1271 verifies the wrapped signature on-chain via the deposit wallet
proxy. See ``docs/development.md`` §6.2 for the signing details.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .order_limits import MIN_MARKETABLE_BUY_NOTIONAL_USD, min_marketable_buy_shares
from .types import Candidate, Position, TradeAttempt

DEFAULT_SIZE = Decimal("1")


def place_order(
    client: Any,
    candidate: Candidate,
    size: Decimal = DEFAULT_SIZE,
) -> TradeAttempt:
    """Place a BUY FOK limit order at the candidate's snapshot best-ask price.

    FOK must fill immediately at the limit price or the order is cancelled.
    Marketable BUY notional (size × price) must be at least $1 USDC.
    """
    attempt = TradeAttempt(
        market_id=candidate.market.market_id,
        question=candidate.market.question,
        outcome_name=candidate.outcome.name,
        token_id=candidate.outcome.token_id,
        best_ask=candidate.best_ask,
        size=size,
    )

    try:
        from py_clob_client_v2 import (
            OrderArgs,
            OrderType,
            PartialCreateOrderOptions,
            Side,
        )
    except Exception as exc:
        attempt.error = f"py-clob-client-v2 not available: {exc}"
        return attempt

    min_shares = min_marketable_buy_shares(candidate.best_ask)
    if size < min_shares:
        attempt.error = (
            f"marketable BUY notional must be at least "
            f"${MIN_MARKETABLE_BUY_NOTIONAL_USD} "
            f"(need >= {min_shares} shares at price {candidate.best_ask})"
        )
        return attempt

    try:
        args = OrderArgs(
            token_id=candidate.outcome.token_id,
            price=float(candidate.best_ask),
            size=float(size),
            side=Side.BUY,
        )
        resp = client.create_and_post_order(
            args,
            options=PartialCreateOrderOptions(neg_risk=None),
            order_type=OrderType.FOK,
        )
        _populate_from_response(attempt, resp)
    except Exception as exc:
        attempt.error = str(exc)
    return attempt


def place_sell_order(
    client: Any,
    position: Position,
    *,
    size: Decimal,
    best_bid: Decimal,
) -> TradeAttempt:
    """Place a SELL FOK limit order at the snapshot best-bid price.

    Minimum size is the market's ``min_order_size``; FOK additionally requires
    full fill or the order is killed (``FOK_ORDER_NOT_FILLED_ERROR``).
    """
    attempt = TradeAttempt(
        market_id=position.condition_id,
        question=position.title,
        outcome_name=position.outcome,
        token_id=position.token_id,
        best_ask=best_bid,
        size=size,
        side="SELL",
    )

    try:
        from py_clob_client_v2 import (
            OrderArgs,
            OrderType,
            PartialCreateOrderOptions,
            Side,
        )
    except Exception as exc:
        attempt.error = f"py-clob-client-v2 not available: {exc}"
        return attempt

    try:
        options = PartialCreateOrderOptions(neg_risk=None)
        if position.negative_risk:
            options = PartialCreateOrderOptions(neg_risk=True)
        args = OrderArgs(
            token_id=position.token_id,
            price=float(best_bid),
            size=float(size),
            side=Side.SELL,
        )
        resp = client.create_and_post_order(
            args,
            options=options,
            order_type=OrderType.FOK,
        )
        _populate_from_response(attempt, resp)
    except Exception as exc:
        attempt.error = str(exc)
    return attempt


def _populate_from_response(attempt: TradeAttempt, resp: Any) -> None:
    if isinstance(resp, dict):
        success = resp.get("success")
        if success is None:
            success = bool(
                resp.get("orderID") or resp.get("order_id") or resp.get("id")
            )
        attempt.success = bool(success)
        attempt.order_id = (
            resp.get("orderID") or resp.get("order_id") or resp.get("id")
        )
        attempt.transaction_hashes = _extract_transaction_hashes(resp)
        if not attempt.success and attempt.error is None:
            attempt.error = (
                resp.get("errorMsg")
                or resp.get("error")
                or f"unexpected response: {resp!r}"
            )
    else:
        attempt.success = True


def _extract_transaction_hashes(resp: dict[str, Any]) -> list[str]:
    raw = (
        resp.get("transactionsHashes")
        or resp.get("transactionHashes")
        or resp.get("transactions_hashes")
        or []
    )
    if not isinstance(raw, list):
        return []
    return [str(h) for h in raw if h]
