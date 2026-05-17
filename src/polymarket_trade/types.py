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
    # Per-market minimum shares per order (CLOB ``min_order_size`` / Gamma
    # ``orderMinSize``). Same for FOK and GTC; often 5 on liquid markets.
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


@dataclass(frozen=True)
class Position:
    """Open outcome-token position from the Polymarket Data API."""

    token_id: str
    condition_id: str
    title: str
    outcome: str
    event_slug: str
    size: Decimal
    avg_price: Decimal | None = None
    cur_price: Decimal | None = None
    negative_risk: bool = False
    redeemable: bool = False
    outcome_index: int | None = None

    @property
    def exit_action(self) -> str:
        """``REDEEM`` after market resolution, else ``SELL`` on the CLOB."""
        return "REDEEM" if self.redeemable else "SELL"


@dataclass(frozen=True)
class RedeemPositionResult:
    transaction_id: str | None
    transaction_hash: str | None


@dataclass(frozen=True)
class TransferResult:
    transaction_id: str | None
    transaction_hash: str | None


@dataclass
class TradeAttempt:
    market_id: str
    question: str
    outcome_name: str
    token_id: str
    best_ask: Decimal
    size: Decimal
    side: str = "BUY"
    success: bool = False
    order_id: str | None = None
    transaction_hashes: list[str] = field(default_factory=list)
    error: str | None = None
