"""Outcome selection — implements requirements §5.3 ~ §5.6.

Rules (see docs/requirements.md):
- "Probability" of an outcome = the order book's best ask (lowest ask price).
- Buy only if best ask falls in the closed interval [min_prob, max_prob].
- For a binary market, only the side that satisfies the interval gets a buy.
- For multi-outcome markets, each outcome is evaluated independently.
- Each market produces at most ONE buy of size 1; if multiple outcomes qualify,
  pick the one with the highest best ask. Ties broken by token_id (deterministic).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Callable

from .types import Candidate, Market

AskFn = Callable[[str], Decimal | None]


def select_for_market(
    market: Market,
    fetch_ask: AskFn,
    min_prob: Decimal,
    max_prob: Decimal,
) -> Candidate | None:
    """Return at most one Candidate for this market, or None to skip."""
    if market.closed or market.archived or not market.active:
        return None

    candidates: list[Candidate] = []
    for outcome in market.outcomes:
        ask = fetch_ask(outcome.token_id)
        if ask is None:
            continue
        if min_prob <= ask <= max_prob:
            candidates.append(
                Candidate(market=market, outcome=outcome, best_ask=ask)
            )

    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    candidates.sort(key=lambda c: (-c.best_ask, c.outcome.token_id))
    return candidates[0]


def select_event(
    markets: list[Market],
    fetch_ask: AskFn,
    min_prob: Decimal,
    max_prob: Decimal,
) -> list[Candidate]:
    out: list[Candidate] = []
    for m in markets:
        c = select_for_market(m, fetch_ask, min_prob, max_prob)
        if c is not None:
            out.append(c)
    return out
