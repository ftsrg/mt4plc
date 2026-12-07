"""Deterministic mutant ids (plan §3.5).

An id is ``m_`` plus the first 8 hex digits of the SHA-256 of the mutant's identity
``(pou, ref, line, col, operator, original, replacement)``, written as compact JSON. Regenerating
the mutants of unchanged sources gives the same ids. Two different mutants of one project with the
same id are refused (:class:`IdCollision`) instead of being merged.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from mt4plc.model import Mutant, SourceRef

ID_PREFIX = "m_"
ID_HEX_DIGITS = 8


class IdCollision(ValueError):
    """Two different mutants have the same id."""


def identity_key(
    ref: SourceRef, line: int, col: int, operator: str, original: str, replacement: str
) -> str:
    """The canonical text that is hashed into the id."""
    fields = [ref.pou, ref.file, ref.child, line, col, operator, original, replacement]
    return json.dumps(
        fields,
        separators=(
            ",",
            ":",  # pragma: no mutate - a JSON array has no key/value pairs: never used
        ),
        ensure_ascii=False,  # pragma: no mutate - None is falsy, so it equals False
    )


def mutant_id(
    ref: SourceRef, line: int, col: int, operator: str, original: str, replacement: str
) -> str:
    key = identity_key(ref, line, col, operator, original, replacement)
    data = key.encode("utf-8")  # pragma: no mutate - "UTF-8" is utf-8
    digest = hashlib.sha256(data).hexdigest()
    return ID_PREFIX + digest[:ID_HEX_DIGITS]


def check_unique(mutants: Iterable[Mutant]) -> None:
    """Raise :class:`IdCollision` if two different mutants share an id."""
    seen: dict[str, Mutant] = {}
    for mutant in mutants:
        other = seen.setdefault(mutant.id, mutant)
        if other is not mutant and _identity(other) != _identity(mutant):
            raise IdCollision(f"mutant id {mutant.id} is shared by two different mutants")


def _identity(m: Mutant) -> str:
    return identity_key(m.ref, m.line, m.col, m.operator, m.original, m.replacement)
