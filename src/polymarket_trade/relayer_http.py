"""HTTP client for Polymarket Builder Relayer — ``WALLET-CREATE`` and ``WALLET`` batches."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx
from eth_account import Account
from py_builder_signing_sdk.config import BuilderConfig
from py_builder_signing_sdk.sdk_types import BuilderApiKeyCreds

from .config import Config
from .http_client import create_httpx_client

GET_DEPLOYED = "/deployed"
GET_NONCE = "/nonce"
GET_TRANSACTION = "/transaction"
SUBMIT_TRANSACTION = "/submit"

WALLET_TYPE_WALLET = "WALLET"
TX_TYPE_WALLET_CREATE = "WALLET-CREATE"

STATE_MINED = "STATE_MINED"
STATE_CONFIRMED = "STATE_CONFIRMED"
STATE_FAILED = "STATE_FAILED"


class RelayerApiError(RuntimeError):
    """Relayer HTTP request failed."""

    def __init__(self, message: str, *, status_code: int | None = None, body: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass(frozen=True)
class SubmitResponse:
    transaction_id: str
    transaction_hash: Optional[str]
    state: Optional[str]


def owner_address_from_private_key(private_key: str) -> str:
    return Account.from_key(private_key).address


def build_wallet_create_payload(from_address: str, factory: str) -> dict[str, str]:
    return {
        "type": TX_TYPE_WALLET_CREATE,
        "from": from_address,
        "to": factory,
    }


class RelayerHttpClient:
    """Minimal relayer client for Deposit Wallet deployment."""

    def __init__(self, cfg: Config, *, client: httpx.Client | None = None) -> None:
        self._base = cfg.relayer_url.rstrip("/")
        creds = BuilderApiKeyCreds(
            key=cfg.builder_api_key,
            secret=cfg.builder_api_secret,
            passphrase=cfg.builder_passphrase,
        )
        self._builder = BuilderConfig(local_builder_creds=creds)
        self._owns_client = client is None
        self._client = client or create_httpx_client(
            60.0, proxy_url=cfg.proxy_url
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> RelayerHttpClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def get_deployed(self, address: str, *, wallet_type: str = WALLET_TYPE_WALLET) -> bool:
        data = self._get(
            GET_DEPLOYED,
            params={"address": address, "type": wallet_type},
        )
        if isinstance(data, dict):
            return bool(data.get("deployed"))
        return False

    def get_wallet_nonce(self, owner: str) -> str:
        data = self._get(
            GET_NONCE,
            params={"address": owner, "type": WALLET_TYPE_WALLET},
        )
        if not isinstance(data, dict) or data.get("nonce") is None:
            raise RelayerApiError(f"invalid nonce response for {owner!r}: {data!r}")
        return str(data["nonce"])

    def submit_wallet_create(self, from_address: str, factory: str) -> SubmitResponse:
        payload = build_wallet_create_payload(from_address, factory)
        return self._submit_payload(payload)

    def submit_wallet_batch(self, payload: dict[str, Any]) -> SubmitResponse:
        return self._submit_payload(payload)

    def _submit_payload(self, payload: dict[str, Any]) -> SubmitResponse:
        data = self._post_authed(SUBMIT_TRANSACTION, payload)
        return SubmitResponse(
            transaction_id=str(data.get("transactionID", "")),
            transaction_hash=_optional_str(data.get("transactionHash")),
            state=_optional_str(data.get("state")),
        )

    def poll_until_state(
        self,
        transaction_id: str,
        *,
        states: tuple[str, ...] = (STATE_MINED, STATE_CONFIRMED),
        fail_state: str = STATE_FAILED,
        max_polls: int = 60,
        poll_frequency_ms: int = 2000,
    ) -> Optional[dict[str, Any]]:
        target = set(states)
        interval = max(poll_frequency_ms, 1000) / 1000.0
        for _ in range(max_polls):
            txns = self.get_transaction(transaction_id)
            if txns:
                txn = txns[0]
                txn_state = txn.get("state")
                if isinstance(txn_state, str) and txn_state in target:
                    return txn
                if txn_state == fail_state:
                    return None
            time.sleep(interval)
        return None

    def get_transaction(self, transaction_id: str) -> list[dict[str, Any]]:
        data = self._get(GET_TRANSACTION, params={"id": transaction_id})
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return [data]
        return []

    def _get(self, path: str, *, params: dict[str, str] | None = None) -> Any:
        url = f"{self._base}{path}"
        resp = self._client.get(url, params=params)
        return self._parse_response(resp, path)

    def _post_authed(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body_str = json.dumps(payload, separators=(",", ":"))
        headers = self._builder_headers("POST", path, body_str)
        url = f"{self._base}{path}"
        resp = self._client.post(
            url,
            content=body_str.encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
        )
        data = self._parse_response(resp, path)
        if not isinstance(data, dict):
            raise RelayerApiError(f"unexpected relayer response for {path}: {data!r}")
        return data

    def _builder_headers(self, method: str, path: str, body: str | None) -> dict[str, str]:
        payload = self._builder.generate_builder_headers(method, path, body)
        if payload is None:
            raise RelayerApiError("could not generate builder authentication headers")
        return payload.to_dict()

    def _parse_response(self, resp: httpx.Response, path: str) -> Any:
        if resp.status_code != 200:
            raise RelayerApiError(
                f"relayer {path} failed with HTTP {resp.status_code}: {resp.text}",
                status_code=resp.status_code,
                body=resp.text,
            )
        try:
            return resp.json()
        except json.JSONDecodeError:
            return resp.text


def _optional_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    return str(value)
