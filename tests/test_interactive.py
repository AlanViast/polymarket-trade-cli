"""Unit tests for terminal prompt helpers."""

from __future__ import annotations

from decimal import Decimal

import pytest

from polymarket_trade.interactive import confirm_yes, prompt_choice, prompt_decimal


def test_prompt_choice_valid_index():
    inputs = iter(["2"])
    result = prompt_choice(
        "Pick",
        ["a", "b", "c"],
        display=lambda i, x: f"{i}:{x}",
        input_fn=lambda _: next(inputs),
        print_fn=lambda _: None,
    )
    assert result == "b"


def test_prompt_choice_retries_on_invalid():
    inputs = iter(["0", "abc", "1"])
    result = prompt_choice(
        "Pick",
        ["only"],
        display=lambda i, x: str(x),
        input_fn=lambda _: next(inputs),
        print_fn=lambda _: None,
    )
    assert result == "only"


def test_prompt_decimal_enforces_minimum():
    inputs = iter(["0.5", "2"])
    result = prompt_decimal(
        "Size",
        min_value=Decimal("1"),
        input_fn=lambda _: next(inputs),
        print_fn=lambda _: None,
    )
    assert result == Decimal("2")


def test_confirm_yes():
    assert confirm_yes(input_fn=lambda _: "y") is True
    assert confirm_yes(input_fn=lambda _: "yes") is True
    assert confirm_yes(input_fn=lambda _: "n") is False
    assert confirm_yes(input_fn=lambda _: "") is False


def test_prompt_choice_empty_raises():
    with pytest.raises(ValueError, match="no options"):
        prompt_choice("Pick", [], display=lambda i, x: x, print_fn=lambda _: None)
