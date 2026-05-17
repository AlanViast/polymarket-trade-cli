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


def fetch_best_bid(client: _OrderBookReader, token_id: str) -> Decimal | None:
    """Return the highest bid price as Decimal, or None if no bids / on error."""
    try:
        book = client.get_order_book(token_id)
    except Exception:
        return None
    if book is None:
        return None

    bids = _extract_bids(book)
    if not bids:
        return None

    best: Decimal | None = None
    for level in bids:
        price = _level_price(level)
        if price is None:
            continue
        if best is None or price > best:
            best = price
    return best


def fetch_min_order_size(client: _OrderBookReader, token_id: str) -> Decimal | None:
    """Return per-market minimum order size (shares) from the CLOB order book.

    Polymarket enforces this on every order type (FOK/GTC/…); below minimum
    the API returns ``INVALID_ORDER_MIN_SIZE``. Value is market-specific
    (commonly ``5``); not a global constant.
    """
    try:
        book = client.get_order_book(token_id)
    except Exception:
        return None
    if book is None:
        return None
    raw: Any
    if hasattr(book, "min_order_size"):
        raw = getattr(book, "min_order_size")
    elif isinstance(book, dict):
        raw = book.get("min_order_size")
    else:
        return None
    if raw is None:
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None


def _extract_bids(book: Any) -> list[Any]:
    if hasattr(book, "bids"):
        return list(getattr(book, "bids") or [])
    if isinstance(book, dict):
        return list(book.get("bids") or [])
    return []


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
