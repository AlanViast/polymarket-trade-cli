"""Resolve a Polymarket event URL/slug into Event metadata via Gamma API."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .http_client import create_httpx_client, normalize_proxy_url
from .types import Event, Market, Outcome

_SLUG_RE = re.compile(
    r"polymarket\.com/(?:event|sports/[^/]+|markets/[^/]+)/([^/?#]+)"
)


def parse_slug(url_or_slug: str) -> str:
    """Extract the event slug from a polymarket URL, or return the input as-is."""
    s = (url_or_slug or "").strip()
    m = _SLUG_RE.search(s)
    if m:
        return m.group(1)
    return s


class GammaClient:
    """Thin Gamma API client. Only needs the events endpoint for this tool."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 15.0,
        *,
        proxy_url: str | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self._client = create_httpx_client(
            timeout,
            proxy_url=normalize_proxy_url(proxy_url),
            headers={"User-Agent": "polymarket-cli/0.2"},
        )

    def __enter__(self) -> "GammaClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def fetch_event_by_slug(self, slug: str) -> Event:
        url = f"{self.base_url}/events"
        resp = self._client.get(url, params={"slug": slug})
        resp.raise_for_status()
        data = resp.json()
        record = _first_record(data)
        if record is None:
            raise ValueError(f"No Polymarket event found for slug {slug!r}")
        return _parse_event(record)


def _first_record(data: Any) -> dict | None:
    if isinstance(data, list):
        return data[0] if data else None
    if isinstance(data, dict):
        if "data" in data and isinstance(data["data"], list):
            return data["data"][0] if data["data"] else None
        return data
    return None


def _parse_event(ev: dict) -> Event:
    markets: list[Market] = []
    for raw in ev.get("markets") or []:
        try:
            m = _parse_market(raw)
        except Exception:
            continue
        if m is not None:
            markets.append(m)
    return Event(
        event_id=str(ev.get("id") or ""),
        slug=str(ev.get("slug") or ""),
        title=str(ev.get("title") or ev.get("question") or ""),
        markets=markets,
    )


def _parse_market(m: dict) -> Market | None:
    outcomes_raw = _maybe_json(m.get("outcomes"))
    token_ids_raw = _maybe_json(m.get("clobTokenIds"))
    if not outcomes_raw or not token_ids_raw:
        return None
    if len(outcomes_raw) != len(token_ids_raw):
        return None
    outcomes = [
        Outcome(name=str(name), token_id=str(tid))
        for name, tid in zip(outcomes_raw, token_ids_raw)
        if tid
    ]
    if not outcomes:
        return None

    # Minimum shares per order for this market (used by ``pick`` prompts).
    min_size: Decimal | None = None
    raw_min = m.get("orderMinSize") or m.get("minimumOrderSize")
    if raw_min is not None:
        try:
            min_size = Decimal(str(raw_min))
        except (InvalidOperation, ValueError):
            min_size = None

    return Market(
        market_id=str(m.get("id") or ""),
        condition_id=str(m.get("conditionId") or ""),
        question=str(m.get("question") or ""),
        outcomes=outcomes,
        closed=bool(m.get("closed", False)),
        archived=bool(m.get("archived", False)),
        active=bool(m.get("active", True)),
        minimum_order_size=min_size,
    )


def _maybe_json(value: Any) -> list[Any] | None:
    """Gamma encodes arrays as JSON-strings ('["Yes","No"]'); accept both."""
    if value is None:
        return None
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return None
        if isinstance(parsed, list):
            return parsed
    return None
