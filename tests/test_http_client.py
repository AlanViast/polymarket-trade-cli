"""Tests for shared HTTP proxy helpers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from polymarket_trade import http_client as http_client_mod
from polymarket_trade.http_client import (
    configure_py_clob_http_proxy,
    create_httpx_client,
    normalize_proxy_url,
)


@pytest.fixture(autouse=True)
def _reset_clob_proxy_state():
    http_client_mod._configured_clob_proxy = object()
    yield
    http_client_mod._configured_clob_proxy = object()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("http://127.0.0.1:7890", "http://127.0.0.1:7890"),
    ],
)
def test_normalize_proxy_url(raw, expected):
    assert normalize_proxy_url(raw) == expected


def test_create_httpx_client_without_proxy():
    with patch("polymarket_trade.http_client.httpx.Client") as mock_cls:
        mock_cls.return_value = MagicMock()
        create_httpx_client(5.0)
        mock_cls.assert_called_once_with(timeout=5.0)


def test_create_httpx_client_with_proxy():
    with patch("polymarket_trade.http_client.httpx.Client") as mock_cls:
        mock_cls.return_value = MagicMock()
        create_httpx_client(5.0, proxy_url="http://127.0.0.1:7890")
        mock_cls.assert_called_once_with(
            timeout=5.0,
            proxy="http://127.0.0.1:7890",
        )


def test_configure_py_clob_http_proxy(monkeypatch):
    try:
        from py_clob_client_v2.http_helpers import helpers as clob_http
    except ImportError:
        pytest.skip("py-clob-client-v2 not installed")

    old_client = clob_http._http_client
    created: list[dict] = []
    real_client = httpx.Client

    def capture_client(**kwargs):
        created.append(kwargs)
        return real_client(**kwargs)

    monkeypatch.setattr(httpx, "Client", capture_client)
    try:
        configure_py_clob_http_proxy("http://127.0.0.1:7890")
        assert created[-1]["proxy"] == "http://127.0.0.1:7890"
        assert created[-1]["http2"] is True

        same_client = clob_http._http_client
        configure_py_clob_http_proxy("http://127.0.0.1:7890")
        assert clob_http._http_client is same_client
        assert len(created) == 1
    finally:
        try:
            clob_http._http_client.close()
        except Exception:
            pass
        clob_http._http_client = old_client

