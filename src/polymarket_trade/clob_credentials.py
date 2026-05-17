"""Persist CLOB L2 API credentials in a local JSON file."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_CREDS_PATH = ".polymarket/clob_credentials.json"
_CACHE_VERSION = 1


@dataclass(frozen=True)
class CachedApiCreds:
    api_key: str
    api_secret: str
    api_passphrase: str

    def to_api_creds(self) -> Any:
        from py_clob_client_v2 import ApiCreds

        return ApiCreds(
            api_key=self.api_key,
            api_secret=self.api_secret,
            api_passphrase=self.api_passphrase,
        )


def resolve_creds_path(path: str | None = None) -> Path:
    """Return the credentials file path (env override or default under cwd)."""
    if path:
        return Path(path).expanduser()
    return Path(DEFAULT_CREDS_PATH)


def cache_key(*, chain_id: int, signer_address: str, nonce: int) -> str:
    return f"{chain_id}:{signer_address.lower()}:{nonce}"


def load_cached_creds(
    path: Path,
    *,
    chain_id: int,
    signer_address: str,
    nonce: int,
) -> CachedApiCreds | None:
    """Load credentials for *signer_address* + *nonce*, or ``None`` if missing."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    entries = data.get("entries")
    if not isinstance(entries, dict):
        return None

    raw = entries.get(cache_key(chain_id=chain_id, signer_address=signer_address, nonce=nonce))
    if not isinstance(raw, dict):
        return None

    return _parse_entry(raw)


def save_cached_creds(
    path: Path,
    *,
    chain_id: int,
    signer_address: str,
    nonce: int,
    creds: CachedApiCreds,
) -> None:
    """Write credentials to *path*, merging with any existing entries."""
    path.parent.mkdir(parents=True, exist_ok=True)

    data: dict[str, Any]
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            data = loaded if isinstance(loaded, dict) else {}
        except (OSError, json.JSONDecodeError):
            data = {}
    else:
        data = {}

    entries = data.get("entries")
    if not isinstance(entries, dict):
        entries = {}
        data["entries"] = entries

    data["version"] = _CACHE_VERSION
    entries[cache_key(chain_id=chain_id, signer_address=signer_address, nonce=nonce)] = {
        "api_key": creds.api_key,
        "api_secret": creds.api_secret,
        "api_passphrase": creds.api_passphrase,
    }

    _atomic_write_json(path, data)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def creds_from_api_creds(creds: Any) -> CachedApiCreds:
    return CachedApiCreds(
        api_key=str(creds.api_key),
        api_secret=str(creds.api_secret),
        api_passphrase=str(creds.api_passphrase),
    )


def _parse_entry(raw: dict[str, Any]) -> CachedApiCreds | None:
    key = raw.get("api_key") or raw.get("apiKey")
    secret = raw.get("api_secret") or raw.get("secret")
    passphrase = raw.get("api_passphrase") or raw.get("passphrase")
    if not key or not secret or not passphrase:
        return None
    return CachedApiCreds(
        api_key=str(key),
        api_secret=str(secret),
        api_passphrase=str(passphrase),
    )


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    payload = json.dumps(data, indent=2, sort_keys=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.write("\n")
        tmp_path.replace(path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
