"""Pretty-printed preview/report output for the CLI."""

from __future__ import annotations

from .types import Candidate, TradeAttempt


def render_preview(candidates: list[Candidate]) -> str:
    if not candidates:
        return "No candidates match the criteria."
    header = f"{'Market':<60} {'Outcome':<28} {'BestAsk':>8} {'Size':>5}"
    sep = "-" * len(header)
    lines = [
        f"Preview — {len(candidates)} order(s) to place:",
        "",
        header,
        sep,
    ]
    for c in candidates:
        lines.append(
            f"{_clip(c.market.question, 60):<60} "
            f"{_clip(c.outcome.name, 28):<28} "
            f"{c.best_ask!s:>8} "
            f"{'1':>5}"
        )
    return "\n".join(lines)


def render_report(attempts: list[TradeAttempt]) -> str:
    succ = sum(1 for a in attempts if a.success)
    fail = len(attempts) - succ
    lines = [
        "Execution report:",
        f"  Total attempts: {len(attempts)}",
        f"  Success:        {succ}",
        f"  Failed:         {fail}",
        "",
    ]
    for a in attempts:
        flag = "OK " if a.success else "ERR"
        price_label = "bid" if a.side == "SELL" else "ask"
        lines.append(
            f"  [{flag}] {_clip(a.question, 50):<50} "
            f"{_clip(a.outcome_name, 20):<20} "
            f"{price_label}={a.best_ask} size={a.size} -> {_format_result(a)}"
        )
        if a.success and a.transaction_hashes:
            for tx_hash in a.transaction_hashes:
                lines.append(f"         transactionsHashes: {tx_hash}")
    return "\n".join(lines)


def _format_result(attempt: TradeAttempt) -> str:
    if not attempt.success:
        return attempt.error or ""
    return attempt.order_id or ""


def _clip(text: str, n: int) -> str:
    text = text or ""
    if len(text) <= n:
        return text
    return text[: max(n - 1, 1)] + "…"
