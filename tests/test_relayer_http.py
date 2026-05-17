"""Unit tests for relayer HTTP client (mocked httpx)."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from polymarket_trade.config import Config
from polymarket_trade.relayer_http import (
    RelayerApiError,
    RelayerHttpClient,
    build_wallet_create_payload,
)


def _cfg() -> Config:
    return Config(
        private_key="0x" + "11" * 32,
        deposit_wallet=None,
        chain_id=137,
        clob_api_url="https://clob.polymarket.com",
        gamma_api_url="https://gamma-api.polymarket.com",
        data_api_url="https://data-api.polymarket.com",
        min_prob=__import__("decimal").Decimal("0.80"),
        max_prob=__import__("decimal").Decimal("0.95"),
        api_key_nonce=0,
        relayer_url="https://relayer.test",
        builder_api_key="key",
        builder_api_secret="secret",
        builder_passphrase="pass",
        proxy_url=None,
        clob_creds_file=".polymarket/clob_credentials.json",
    )


def test_build_wallet_create_payload():
    payload = build_wallet_create_payload(
        "0xOwner0000000000000000000000000000000001",
        "0x00000000000Fb5C9ADea0298D729A0CB3823Cc07",
    )
    assert payload == {
        "type": "WALLET-CREATE",
        "from": "0xOwner0000000000000000000000000000000001",
        "to": "0x00000000000Fb5C9ADea0298D729A0CB3823Cc07",
    }


def test_submit_wallet_create_posts_compact_json():
    cfg = _cfg()
    mock_http = MagicMock(spec=httpx.Client)
    submit_resp = httpx.Response(
        200,
        json={
            "transactionID": "tx-abc",
            "transactionHash": "0xhash",
            "state": "STATE_NEW",
        },
    )
    mock_http.post.return_value = submit_resp

    with patch.object(
        RelayerHttpClient,
        "_builder_headers",
        return_value={
            "POLY_BUILDER_API_KEY": "key",
            "POLY_BUILDER_SIGNATURE": "sig",
            "POLY_BUILDER_TIMESTAMP": "1",
            "POLY_BUILDER_PASSPHRASE": "pass",
        },
    ):
        client = RelayerHttpClient(cfg, client=mock_http)
        result = client.submit_wallet_create(
            "0xOwner0000000000000000000000000000000001",
            "0x00000000000Fb5C9ADea0298D729A0CB3823Cc07",
        )

    assert result.transaction_id == "tx-abc"
    assert result.transaction_hash == "0xhash"
    mock_http.post.assert_called_once()
    call_kwargs = mock_http.post.call_args.kwargs
    body = call_kwargs["content"].decode("utf-8")
    assert body == json.dumps(
        build_wallet_create_payload(
            "0xOwner0000000000000000000000000000000001",
            "0x00000000000Fb5C9ADea0298D729A0CB3823Cc07",
        ),
        separators=(",", ":"),
    )
    assert "POLY_BUILDER_API_KEY" in call_kwargs["headers"]


def test_get_deployed_parses_response():
    cfg = _cfg()
    mock_http = MagicMock(spec=httpx.Client)
    mock_http.get.return_value = httpx.Response(200, json={"deployed": True})

    client = RelayerHttpClient(cfg, client=mock_http)
    assert client.get_deployed("0xWallet", wallet_type="WALLET") is True
    mock_http.get.assert_called_once()
    params = mock_http.get.call_args.kwargs.get("params") or mock_http.get.call_args[1].get("params")
    assert params["type"] == "WALLET"


def test_get_wallet_nonce_parses_response():
    cfg = _cfg()
    mock_http = MagicMock(spec=httpx.Client)
    mock_http.get.return_value = httpx.Response(200, json={"nonce": "42"})

    client = RelayerHttpClient(cfg, client=mock_http)
    assert client.get_wallet_nonce("0xOwner0000000000000000000000000000000001") == "42"
    params = mock_http.get.call_args.kwargs.get("params") or mock_http.get.call_args[1].get(
        "params"
    )
    assert params["type"] == "WALLET"


def test_submit_wallet_batch_posts_compact_json():
    cfg = _cfg()
    mock_http = MagicMock(spec=httpx.Client)
    mock_http.post.return_value = httpx.Response(
        200,
        json={"transactionID": "tx-wallet", "state": "STATE_NEW"},
    )
    payload = {
        "type": "WALLET",
        "from": "0xOwner",
        "to": "0xFactory",
        "nonce": "1",
        "signature": "0xsig",
        "depositWalletParams": {
            "depositWallet": "0xWallet",
            "deadline": "999",
            "calls": [],
        },
    }

    with patch.object(
        RelayerHttpClient,
        "_builder_headers",
        return_value={
            "POLY_BUILDER_API_KEY": "key",
            "POLY_BUILDER_SIGNATURE": "sig",
            "POLY_BUILDER_TIMESTAMP": "1",
            "POLY_BUILDER_PASSPHRASE": "pass",
        },
    ):
        client = RelayerHttpClient(cfg, client=mock_http)
        result = client.submit_wallet_batch(payload)

    assert result.transaction_id == "tx-wallet"
    body = mock_http.post.call_args.kwargs["content"].decode("utf-8")
    assert body == json.dumps(payload, separators=(",", ":"))
    assert "depositWalletParams" in body


def test_non_200_raises_relayer_api_error():
    cfg = _cfg()
    mock_http = MagicMock(spec=httpx.Client)
    mock_http.get.return_value = httpx.Response(403, text="forbidden")

    client = RelayerHttpClient(cfg, client=mock_http)
    with pytest.raises(RelayerApiError, match="403"):
        client.get_deployed("0xWallet")
