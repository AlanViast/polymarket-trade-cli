"""Polymarket Data API — fetch open positions for a wallet."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .http_client import create_httpx_client, normalize_proxy_url
from .types import Position

DEFAULT_DATA_API_URL = "https://data-api.polymarket.com"


def fetch_open_positions(
    user_address: str,
    *,
    base_url: str = DEFAULT_DATA_API_URL,
    proxy_url: str | None = None,
    timeout: float = 15.0,
    size_threshold: Decimal = Decimal("0"),
) -> list[Position]:
    """Return open positions for *user_address*, sorted by title then outcome."""
    url = f"{base_url.rstrip('/')}/positions"
    with create_httpx_client(
        timeout,
        proxy_url=normalize_proxy_url(proxy_url),
        headers={"User-Agent": "polymarket-cli/0.2"},
    ) as client:
        resp = client.get(url, params={"user": user_address})
        resp.raise_for_status()
        data = resp.json()

    if not isinstance(data, list):
        raise ValueError(f"unexpected positions response: {data!r}")

    positions = [_parse_position(row) for row in data]
    positions = [p for p in positions if p.size > size_threshold]
    positions.sort(key=lambda p: (p.title.lower(), p.outcome.lower()))
    return positions


def _parse_position(row: dict[str, Any]) -> Position:
    size = _decimal_field(row, "size", default="0")
    return Position(
        token_id=str(row.get("asset") or ""),
        condition_id=str(row.get("conditionId") or ""),
        title=str(row.get("title") or ""),
        outcome=str(row.get("outcome") or ""),
        event_slug=str(row.get("eventSlug") or ""),
        size=size,
        avg_price=_optional_decimal(row.get("avgPrice")),
        cur_price=_optional_decimal(row.get("curPrice")),
        negative_risk=bool(row.get("negativeRisk")),
        redeemable=bool(row.get("redeemable")),
        outcome_index=_optional_int(row.get("outcomeIndex")),
    )


def _decimal_field(row: dict[str, Any], key: str, *, default: str) -> Decimal:
    raw = row.get(key, default)
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid {key} in position row: {raw!r}") from exc


def _optional_int(raw: Any) -> int | None:
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _optional_decimal(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
