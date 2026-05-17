"""Stdlib terminal prompts for interactive CLI flows."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Callable, Sequence, TypeVar

T = TypeVar("T")

InputFn = Callable[[str], str]
PrintFn = Callable[[str], None]


def _default_input(prompt: str) -> str:
    return input(prompt)


def _default_print(text: str) -> None:
    print(text)


def prompt_choice(
    label: str,
    options: Sequence[T],
    *,
    display: Callable[[int, T], str],
    input_fn: InputFn = _default_input,
    print_fn: PrintFn = _default_print,
) -> T:
    """Show numbered options and return the selected item (1-based index)."""
    if not options:
        raise ValueError("no options to choose from")

    print_fn("")
    for i, item in enumerate(options, start=1):
        print_fn(display(i, item))
    print_fn("")

    while True:
        raw = input_fn(f"{label} (1-{len(options)}): ").strip()
        try:
            idx = int(raw)
        except ValueError:
            print_fn(f"  Invalid input {raw!r}; enter a number from 1 to {len(options)}.")
            continue
        if 1 <= idx <= len(options):
            return options[idx - 1]
        print_fn(f"  Out of range; enter a number from 1 to {len(options)}.")


def prompt_decimal(
    label: str,
    *,
    min_value: Decimal | None = None,
    max_value: Decimal | None = None,
    input_fn: InputFn = _default_input,
    print_fn: PrintFn = _default_print,
) -> Decimal:
    """Read a positive Decimal from the terminal."""
    hint = label
    if min_value is not None and max_value is not None:
        hint = f"{label} (min {min_value}, max {max_value})"
    elif min_value is not None:
        hint = f"{label} (min {min_value})"
    elif max_value is not None:
        hint = f"{label} (max {max_value})"

    while True:
        raw = input_fn(f"{hint}: ").strip()
        try:
            value = Decimal(raw)
        except InvalidOperation:
            print_fn(f"  Invalid number {raw!r}.")
            continue
        if value <= 0:
            print_fn("  Size must be greater than 0.")
            continue
        if min_value is not None and value < min_value:
            print_fn(f"  Size must be at least {min_value}.")
            continue
        if max_value is not None and value > max_value:
            print_fn(f"  Size must be at most {max_value}.")
            continue
        return value


def confirm_yes(
    prompt: str = "Confirm order? [y/N]: ",
    *,
    input_fn: InputFn = _default_input,
) -> bool:
    """Return True only for y/yes (case-insensitive)."""
    raw = input_fn(prompt).strip().lower()
    return raw in ("y", "yes")
