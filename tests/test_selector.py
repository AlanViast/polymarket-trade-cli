"""Unit tests for selector — covers all branches of requirements §3.3–§3.6."""

from __future__ import annotations

from decimal import Decimal

from polymarket_trade.selector import select_event, select_for_market
from polymarket_trade.types import Market, Outcome

MIN, MAX = Decimal("0.80"), Decimal("0.95")


def _market(*outcomes: tuple[str, str], market_id: str = "m") -> Market:
    return Market(
        market_id=market_id,
        condition_id="c-" + market_id,
        question=f"question for {market_id}",
        outcomes=[Outcome(name=n, token_id=t) for n, t in outcomes],
    )


def _asks(mapping: dict[str, str | None]) -> callable:
    def fn(token_id: str):
        v = mapping.get(token_id)
        return None if v is None else Decimal(v)

    return fn


def test_binary_one_side_in_range_picks_that_side():
    market = _market(("Yes", "t1"), ("No", "t2"))
    pick = select_for_market(market, _asks({"t1": "0.85", "t2": "0.18"}), MIN, MAX)
    assert pick is not None
    assert pick.outcome.token_id == "t1"
    assert pick.best_ask == Decimal("0.85")


def test_binary_no_side_in_range_returns_none():
    market = _market(("Yes", "t1"), ("No", "t2"))
    pick = select_for_market(market, _asks({"t1": "0.50", "t2": "0.50"}), MIN, MAX)
    assert pick is None


def test_binary_both_sides_in_range_picks_higher_ask():
    market = _market(("Yes", "t1"), ("No", "t2"))
    pick = select_for_market(market, _asks({"t1": "0.85", "t2": "0.92"}), MIN, MAX)
    assert pick is not None
    assert pick.outcome.token_id == "t2"


def test_boundaries_are_inclusive():
    m_lo = _market(("Yes", "t1"), market_id="lo")
    m_hi = _market(("Yes", "t2"), market_id="hi")
    assert select_for_market(m_lo, _asks({"t1": "0.80"}), MIN, MAX) is not None
    assert select_for_market(m_hi, _asks({"t2": "0.95"}), MIN, MAX) is not None


def test_outside_boundaries_returns_none():
    m_low = _market(("Yes", "t1"), market_id="low")
    m_high = _market(("Yes", "t2"), market_id="high")
    assert select_for_market(m_low, _asks({"t1": "0.7999"}), MIN, MAX) is None
    assert select_for_market(m_high, _asks({"t2": "0.9501"}), MIN, MAX) is None


def test_missing_ask_skipped():
    market = _market(("Yes", "t1"), ("No", "t2"))
    pick = select_for_market(market, _asks({"t1": None, "t2": "0.85"}), MIN, MAX)
    assert pick is not None and pick.outcome.token_id == "t2"


def test_multi_outcome_picks_highest_in_range():
    market = _market(("A", "t1"), ("B", "t2"), ("C", "t3"))
    pick = select_for_market(
        market,
        _asks({"t1": "0.81", "t2": "0.93", "t3": "0.05"}),
        MIN,
        MAX,
    )
    assert pick is not None and pick.outcome.token_id == "t2"


def test_tie_broken_deterministically_by_token_id():
    market = _market(("A", "tA"), ("B", "tB"))
    pick = select_for_market(market, _asks({"tA": "0.90", "tB": "0.90"}), MIN, MAX)
    assert pick is not None and pick.outcome.token_id == "tA"


def test_closed_or_archived_or_inactive_market_skipped():
    base = _market(("Yes", "t1"))
    asks = _asks({"t1": "0.85"})

    closed = _market(("Yes", "t1"), market_id="cl")
    closed.closed = True
    archived = _market(("Yes", "t1"), market_id="ar")
    archived.archived = True
    inactive = _market(("Yes", "t1"), market_id="in")
    inactive.active = False

    assert select_for_market(base, asks, MIN, MAX) is not None
    assert select_for_market(closed, asks, MIN, MAX) is None
    assert select_for_market(archived, asks, MIN, MAX) is None
    assert select_for_market(inactive, asks, MIN, MAX) is None


def test_select_event_filters_and_orders():
    m1 = _market(("Yes", "a1"), ("No", "a2"), market_id="m1")  # one side hits
    m2 = _market(("Yes", "b1"), ("No", "b2"), market_id="m2")  # neither hits
    m3 = _market(("X", "c1"), ("Y", "c2"), ("Z", "c3"), market_id="m3")  # multi
    asks = _asks(
        {
            "a1": "0.88",
            "a2": "0.10",
            "b1": "0.50",
            "b2": "0.50",
            "c1": "0.81",
            "c2": "0.94",
            "c3": "0.04",
        }
    )
    out = select_event([m1, m2, m3], asks, MIN, MAX)
    assert [c.outcome.token_id for c in out] == ["a1", "c2"]
