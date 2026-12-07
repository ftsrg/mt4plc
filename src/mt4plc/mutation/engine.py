"""Generating the mutants of one source (shared by every platform).

Candidates are the operator terminals of the parse trees of the source's body spans
(:mod:`mt4plc.analysis.candidates`); each candidate gets the replacements of every requested
operator (:mod:`mt4plc.mutation.operators`), in source order, then operator order, then the
table's replacement order.

``skip_division_mod`` drops every mutant whose *replacement* is ``/`` or ``MOD``; an original ``/``
or ``MOD`` is still mutated into the other operators. This is the old tool's rule
(``core/manager.py`` ``generate_mutant_definitions`` at the pinned commit), checked against R2's
campaign counts (25 with the flag, 29 without).

Every mutant records the hash of the whole source text it was generated from (``file_hash``);
it is not part of the mutant's id.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.analysis.candidates import find_candidates
from mt4plc.model import Mutant
from mt4plc.model.source import sha256_text
from mt4plc.mutation.ids import check_unique, mutant_id
from mt4plc.mutation.operators import OPERATOR_TEXTS, replacements

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.model import PouSource

DIVISION_MOD = frozenset({"/", "MOD"})


def generate(
    source: PouSource, operators: Sequence[str], *, skip_division_mod: bool = False
) -> tuple[Mutant, ...]:
    """The mutants of ``source`` for ``operators``, in source order, then operator order."""
    file_hash = sha256_text(source.text)
    mutants: list[Mutant] = []
    for candidate in find_candidates(source.text, source.body, OPERATOR_TEXTS):
        line, col, original = candidate.line, candidate.col, candidate.text
        for operator in operators:
            for replacement in replacements(operator, original):
                if skip_division_mod and replacement in DIVISION_MOD:
                    continue
                mutants.append(
                    Mutant(
                        id=mutant_id(source.ref, line, col, operator, original, replacement),
                        ref=source.ref,
                        line=line,
                        col=col,
                        operator=operator,
                        original=original,
                        replacement=replacement,
                        file_hash=file_hash,
                    )
                )
    check_unique(mutants)
    return tuple(mutants)
