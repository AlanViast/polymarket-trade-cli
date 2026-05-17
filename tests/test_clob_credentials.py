"""Tests for local CLOB credentials JSON cache."""

from __future__ import annotations

from pathlib import Path

from polymarket_trade.clob_credentials import (
    CachedApiCreds,
    cache_key,
    load_cached_creds,
    save_cached_creds,
)


def test_save_and_load_round_trip(tmp_path: Path):
    path = tmp_path / "clob_credentials.json"
    creds = CachedApiCreds(
        api_key="key-1",
        api_secret="secret-1",
        api_passphrase="pass-1",
    )
    save_cached_creds(
        path,
        chain_id=137,
        signer_address="0xAbC",
        nonce=0,
        creds=creds,
    )

    loaded = load_cached_creds(
        path,
        chain_id=137,
        signer_address="0xabc",
        nonce=0,
    )
    assert loaded == creds


def test_cache_key_is_case_insensitive_for_address():
    assert cache_key(chain_id=137, signer_address="0xABC", nonce=1) == cache_key(
        chain_id=137, signer_address="0xabc", nonce=1
    )


def test_load_missing_file_returns_none(tmp_path: Path):
    assert (
        load_cached_creds(
            tmp_path / "missing.json",
            chain_id=137,
            signer_address="0x1",
            nonce=0,
        )
        is None
    )


def test_merge_preserves_other_entries(tmp_path: Path):
    path = tmp_path / "clob_credentials.json"
    save_cached_creds(
        path,
        chain_id=137,
        signer_address="0xaaa",
        nonce=0,
        creds=CachedApiCreds("k1", "s1", "p1"),
    )
    save_cached_creds(
        path,
        chain_id=137,
        signer_address="0xbbb",
        nonce=0,
        creds=CachedApiCreds("k2", "s2", "p2"),
    )

    assert load_cached_creds(path, chain_id=137, signer_address="0xaaa", nonce=0)
    assert load_cached_creds(path, chain_id=137, signer_address="0xbbb", nonce=0)
