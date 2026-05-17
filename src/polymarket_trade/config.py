"""Runtime configuration loaded from environment variables / .env.

Loaded lazily so that simply importing the package (e.g. for tests) does not
require any environment to be present.

This is the POLY_1271 deposit-wallet flow only — signature type is hard-coded
to 3 and the CLOB L2 API credentials are derived at runtime via the signer's
private key (see ``clob.build_authenticated_clob``).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    pass


SIGNATURE_TYPE_POLY_1271 = 3


@dataclass(frozen=True)
class Config:
    private_key: str
    deposit_wallet: str | None
    chain_id: int
    clob_api_url: str
    gamma_api_url: str
    data_api_url: str
    min_prob: Decimal
    max_prob: Decimal
    api_key_nonce: int
    relayer_url: str
    builder_api_key: str
    builder_api_secret: str
    builder_passphrase: str
    proxy_url: str | None
    clob_creds_file: str
    polygon_rpc_url: str | None = None

    @property
    def signature_type(self) -> int:
        return SIGNATURE_TYPE_POLY_1271

    @classmethod
    def from_env(cls) -> "Config":
        deposit = os.environ.get("POLYMARKET_DEPOSIT_WALLET", "").strip() or None
        return cls(
            private_key=os.environ.get("POLYMARKET_PRIVATE_KEY", "").strip(),
            deposit_wallet=deposit,
            chain_id=int(os.environ.get("POLYMARKET_CHAIN_ID", "137")),
            clob_api_url=os.environ.get(
                "CLOB_API_URL", "https://clob.polymarket.com"
            ).rstrip("/"),
            gamma_api_url=os.environ.get(
                "GAMMA_API_URL", "https://gamma-api.polymarket.com"
            ).rstrip("/"),
            data_api_url=os.environ.get(
                "DATA_API_URL", "https://data-api.polymarket.com"
            ).rstrip("/"),
            min_prob=Decimal(os.environ.get("MIN_PROB", "0.80")),
            max_prob=Decimal(os.environ.get("MAX_PROB", "0.95")),
            api_key_nonce=int(os.environ.get("POLYMARKET_API_KEY_NONCE", "0")),
            relayer_url=os.environ.get(
                "POLYMARKET_RELAYER_URL", "https://relayer-v2.polymarket.com"
            ).rstrip("/"),
            builder_api_key=os.environ.get("POLY_BUILDER_API_KEY", "").strip(),
            builder_api_secret=os.environ.get("POLY_BUILDER_API_SECRET", "").strip(),
            builder_passphrase=os.environ.get(
                "POLY_BUILDER_PASSPHRASE", ""
            ).strip(),
            proxy_url=_optional_env("POLYMARKET_PROXY"),
            clob_creds_file=os.environ.get(
                "POLYMARKET_CLOB_CREDS_FILE", ""
            ).strip()
            or ".polymarket/clob_credentials.json",
            polygon_rpc_url=_optional_env("POLYGON_RPC_URL"),
        )


def _optional_env(key: str) -> str | None:
    value = os.environ.get(key, "").strip()
    return value or None
