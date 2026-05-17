"""Plain data containers shared across modules.

Kept dependency-free so unit tests do not pull in py-clob-client-v2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Outcome:
    name: str
    token_id: str


@dataclass
class Market:
    market_id: str
    condition_id: str
    question: str
    outcomes: list[Outcome]
    closed: bool = False
    archived: bool = False
    active: bool = True
    minimum_order_size: Decimal | None = None


@dataclass
class Event:
    event_id: str
    slug: str
    title: str
    markets: list[Market] = field(default_factory=list)


@dataclass
class Candidate:
    """A market+outcome pair selected for a buy."""

    market: Market
    outcome: Outcome
    best_ask: Decimal


@dataclass
class TradeAttempt:
    market_id: str
    question: str
    outcome_name: str
    token_id: str
    best_ask: Decimal
    size: Decimal
    success: bool = False
    order_id: str | None = None
    error: str | None = None
