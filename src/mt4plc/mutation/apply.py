"""Applying a mutant to source text, and undoing it (plan §6.1 property layer).

``apply`` replaces exactly one token: ``mutant.original`` at the mutant's position by
``mutant.replacement``. Nothing else in the text changes; ``undo`` restores the original text.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.model.source import line_at, offset_of

if TYPE_CHECKING:
    from mt4plc.model import Mutant


class MutationMismatch(ValueError):
    """The text at the mutant's position is not the token the mutant expects."""


def _replace(text: str, mutant: Mutant, old: str, new: str) -> str:
    try:
        start = offset_of(text, mutant.position)
    except ValueError as error:
        raise MutationMismatch(f"{mutant.id}: {error}") from None
    found = text[start : start + len(old)]
    if found != old:
        raise MutationMismatch(
            f"{mutant.id}: expected {old!r} at {mutant.line}:{mutant.col}, found {found!r}"
        )
    return text[:start] + new + text[start + len(old) :]


def apply(text: str, mutant: Mutant) -> str:
    """``text`` with the mutant applied."""
    return _replace(text, mutant, mutant.original, mutant.replacement)


def undo(mutated: str, mutant: Mutant) -> str:
    """The original text, from text the mutant was applied to."""
    return _replace(mutated, mutant, mutant.replacement, mutant.original)


def mutated_line(text: str, mutant: Mutant) -> str:
    """The mutant's line after applying it (without line ending)."""
    return line_at(apply(text, mutant), mutant.line)
