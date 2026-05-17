"""Polygon trading contract addresses for Deposit Wallet approval batches."""

from __future__ import annotations

from dataclasses import dataclass

from eth_utils import to_checksum_address


@dataclass(frozen=True)
class TradingContracts:
    pusd: str
    ctf: str
    ctf_exchange: str
    neg_risk_ctf_exchange: str
    neg_risk_adapter: str
    ctf_collateral_adapter: str
    neg_risk_ctf_collateral_adapter: str


CHAIN_TRADING: dict[int, TradingContracts] = {
    137: TradingContracts(
        pusd=to_checksum_address("0xC011a7E12a19f7B1f670d46F03B03f3342E82DFB"),
        ctf=to_checksum_address("0x4D97DCd97eC945f40cF65F87097ACe5EA0476045"),
        ctf_exchange=to_checksum_address(
            "0xE111180000d2663C0091e4f400237545B87B996B"
        ),
        neg_risk_ctf_exchange=to_checksum_address(
            "0xe2222d279d744050d28e00520010520000310F59"
        ),
        neg_risk_adapter=to_checksum_address(
            "0xd91E80cF2E7be2e162c6513ceD06f1dD0dA35296"
        ),
        ctf_collateral_adapter=to_checksum_address(
            "0xAdA100Db00Ca00073811820692005400218FcE1f"
        ),
        neg_risk_ctf_collateral_adapter=to_checksum_address(
            "0xadA2005600Dec949baf300f4C6120000bDB6eAab"
        ),
    ),
}


def get_trading_contracts(chain_id: int) -> TradingContracts | None:
    """Return trading contracts for *chain_id*, or ``None`` if approvals are unsupported."""
    return CHAIN_TRADING.get(chain_id)
