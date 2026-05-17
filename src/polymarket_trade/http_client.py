"""Shared httpx client helpers and py-clob-client-v2 proxy wiring."""

from __future__ import annotations

import httpx

_configured_clob_proxy: object | str | None = object()


def normalize_proxy_url(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def create_httpx_client(
    timeout: float,
    *,
    proxy_url: str | None = None,
    **kwargs: object,
) -> httpx.Client:
    """Build an httpx client, optionally routing traffic through *proxy_url*."""
    proxy = normalize_proxy_url(proxy_url)
    if proxy:
        return httpx.Client(timeout=timeout, proxy=proxy, **kwargs)  # type: ignore[arg-type]
    return httpx.Client(timeout=timeout, **kwargs)  # type: ignore[arg-type]


def configure_py_clob_http_proxy(proxy_url: str | None) -> None:
    """Point py-clob-client-v2's module-level HTTP client at *proxy_url*."""
    global _configured_clob_proxy

    proxy = normalize_proxy_url(proxy_url)
    if proxy == _configured_clob_proxy:
        return

    from py_clob_client_v2.http_helpers import helpers as clob_http

    try:
        clob_http._http_client.close()
    except Exception:
        pass

    if proxy:
        clob_http._http_client = httpx.Client(http2=True, proxy=proxy)
    else:
        clob_http._http_client = httpx.Client(http2=True)

    _configured_clob_proxy = proxy
