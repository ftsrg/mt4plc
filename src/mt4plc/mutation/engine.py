"""Generating the mutants of one POU (shared by every platform).

*Provisional (phase 1):* candidates are the operator tokens inside the POU's body spans (see
:mod:`mt4plc.analysis.tokens`). Phase 2 brings the parser-based candidate finder and the full
operator rules; the mutant identity and ids stay as they are.

``skip_division_mod`` drops every mutant whose *replacement* is ``/`` or ``MOD``: the old tool's
rule as written down in R6's ``expected.toml`` (provisional until phase 2 confirms it).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.analysis.tokens import tokenize
from mt4plc.model import Mutant, Position
from mt4plc.mutation.ids import check_unique, mutant_id
from mt4plc.mutation.operators import replacements

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.model import PouSource

DIVISION_MOD = frozenset({"/", "MOD"})


def generate(
    source: PouSource, operators: Sequence[str], *, skip_division_mod: bool = False
) -> tuple[Mutant, ...]:
    """The mutants of ``source`` for ``operators``, in source order, then operator order."""
    mutants: list[Mutant] = []
    for token in tokenize(source.text):
        if not source.in_body(Position(token.line, token.col)):
            continue
        for operator in operators:
            for replacement in replacements(operator, token.text):
                if skip_division_mod and replacement in DIVISION_MOD:
                    continue
                mutants.append(
                    Mutant(
                        id=mutant_id(
                            source.ref, token.line, token.col, operator, token.text, replacement
                        ),
                        ref=source.ref,
                        line=token.line,
                        col=token.col,
                        operator=operator,
                        original=token.text,
                        replacement=replacement,
                    )
                )
    check_unique(mutants)
    return tuple(mutants)
