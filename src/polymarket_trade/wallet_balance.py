"""Read the Deposit Wallet's pUSD balance via CLOB, with optional RPC fallback."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import httpx
from eth_abi import decode as abi_decode, encode as abi_encode
from eth_utils import keccak, to_checksum_address

from .config import Config
from .deposit_wallet_transfers import PUSD_DECIMALS, pusd_raw_to_decimal
from .http_client import create_httpx_client, normalize_proxy_url
from .trading_contracts import get_trading_contracts

_BALANCE_OF_SELECTOR = keccak(text="balanceOf(address)")[:4]


class BalanceLookupError(RuntimeError):
    """Raised when neither CLOB nor RPC could return a pUSD balance."""


def fetch_pusd_balance_via_clob(clob: Any) -> int:
    """Return the deposit wallet's pUSD balance (6-decimal raw) via CLOB.

    Calls ``update_balance_allowance`` first so the CLOB cache is current.
    """
    from py_clob_client_v2 import AssetType, BalanceAllowanceParams

    params = BalanceAllowanceParams(asset_type=AssetType.COLLATERAL)
    try:
        clob.update_balance_allowance(params)
    except Exception:
        pass

    data = clob.get_balance_allowance(params)
    raw = _extract_balance(data)
    if raw is None:
        raise BalanceLookupError(
            f"CLOB get_balance_allowance returned no balance field: {data!r}"
        )
    return raw


def fetch_pusd_balance_via_rpc(
    rpc_url: str,
    pusd_address: str,
    wallet_address: str,
    *,
    proxy_url: str | None = None,
    timeout: float = 10.0,
) -> int:
    """Call ``pUSD.balanceOf(wallet_address)`` via JSON-RPC ``eth_call``."""
    wallet = to_checksum_address(wallet_address)
    body = abi_encode(["address"], [wallet])
    calldata = "0x" + (_BALANCE_OF_SELECTOR + body).hex()

    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "eth_call",
        "params": [
            {"to": to_checksum_address(pusd_address), "data": calldata},
            "latest",
        ],
    }

    with create_httpx_client(timeout, proxy_url=normalize_proxy_url(proxy_url)) as client:
        resp = client.post(rpc_url, content=json.dumps(payload).encode("utf-8"),
                           headers={"Content-Type": "application/json"})

    if resp.status_code != 200:
        raise BalanceLookupError(
            f"RPC eth_call failed with HTTP {resp.status_code}: {resp.text}"
        )

    try:
        data = resp.json()
    except json.JSONDecodeError as exc:
        raise BalanceLookupError(f"RPC eth_call returned non-JSON: {resp.text!r}") from exc

    if "error" in data:
        raise BalanceLookupError(f"RPC eth_call error: {data['error']!r}")

    result = data.get("result")
    if not isinstance(result, str) or not result.startswith("0x"):
        raise BalanceLookupError(f"RPC eth_call unexpected result: {data!r}")

    raw_bytes = bytes.fromhex(result.removeprefix("0x")) or b"\x00"
    if len(raw_bytes) < 32:
        raw_bytes = raw_bytes.rjust(32, b"\x00")
    (value,) = abi_decode(["uint256"], raw_bytes)
    return int(value)


def fetch_pusd_balance(cfg: Config, *, clob: Any | None) -> int:
    """Return the deposit wallet's pUSD balance, preferring RPC when configured."""
    if cfg.polygon_rpc_url:
        trading = get_trading_contracts(cfg.chain_id)
        if trading is None:
            raise BalanceLookupError(
                f"pUSD contract is not configured for chain_id={cfg.chain_id}."
            )
        wallet = cfg.deposit_wallet
        if not wallet:
            raise BalanceLookupError(
                "POLYMARKET_DEPOSIT_WALLET is required to look up pUSD balance."
            )
        return fetch_pusd_balance_via_rpc(
            cfg.polygon_rpc_url,
            trading.pusd,
            wallet,
            proxy_url=cfg.proxy_url,
        )

    if clob is None:
        raise BalanceLookupError(
            "No POLYGON_RPC_URL configured and no CLOB client available; "
            "pass --amount explicitly."
        )
    return fetch_pusd_balance_via_clob(clob)


def _extract_balance(data: Any) -> int | None:
    """Extract the raw uint256 balance from a CLOB balance-allowance response."""
    if not isinstance(data, dict):
        return None
    raw = data.get("balance")
    if raw is None:
        raw = data.get("collateralBalance")
    if raw is None:
        return None
    try:
        if isinstance(raw, (int,)):
            return int(raw)
        if isinstance(raw, str):
            stripped = raw.strip()
            if not stripped:
                return None
            if "." in stripped:
                return int((Decimal(stripped) * (10**PUSD_DECIMALS)).to_integral_value())
            return int(stripped)
        return int(raw)
    except (ValueError, TypeError):
        return None


__all__ = [
    "BalanceLookupError",
    "fetch_pusd_balance",
    "fetch_pusd_balance_via_clob",
    "fetch_pusd_balance_via_rpc",
    "pusd_raw_to_decimal",
]
