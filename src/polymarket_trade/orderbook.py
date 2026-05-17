"""Order book access — read the best ask for a given CLOB token.

Works against both ``py-clob-client`` v1 and ``py-clob-client-v2`` shapes,
plus any HTTP fetcher that returns ``{"asks": [...]}``.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Protocol


class _OrderBookReader(Protocol):
    """Subset of ClobClient surface we depend on."""

    def get_order_book(self, token_id: str) -> Any: ...


def fetch_best_ask(client: _OrderBookReader, token_id: str) -> Decimal | None:
    """Return the lowest ask price as Decimal, or None if no asks / on error."""
    try:
        book = client.get_order_book(token_id)
    except Exception:
        return None
    if book is None:
        return None

    asks = _extract_asks(book)
    if not asks:
        return None

    best: Decimal | None = None
    for level in asks:
        price = _level_price(level)
        if price is None:
            continue
        if best is None or price < best:
            best = price
    return best


def _extract_asks(book: Any) -> list[Any]:
    if hasattr(book, "asks"):
        return list(getattr(book, "asks") or [])
    if isinstance(book, dict):
        return list(book.get("asks") or [])
    return []


def _level_price(level: Any) -> Decimal | None:
    raw: Any
    if hasattr(level, "price"):
        raw = getattr(level, "price")
    elif isinstance(level, dict):
        raw = level.get("price")
    else:
        return None
    if raw is None:
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
