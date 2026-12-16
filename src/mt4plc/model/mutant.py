"""Mutants and their statuses (plan §3.5)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from mt4plc.model.source import Position, SourceRef


class MutantStatus(StrEnum):
    """The derived status of a mutant (plan §3.5).

    ``stale`` is not a status: it is a flag shown on top of a run or analysis verdict whose recorded
    hashes no longer match the sources (see :class:`mt4plc.model.status.Verdict`).

    ``obsolete`` (provisional, review finding 7; the plan is silent): the current sources no longer
    produce the mutant (its token moved, changed or is gone). It is never run nor scored; its
    history stays in the session, and it is current again if the sources produce it again.
    """

    NEVER_RUN = "never-run"
    LIVE = "live"
    DEAD = "dead"
    COMPILE_ERROR = "compile_error"
    EQUIVALENT = "equivalent"
    EXCLUDED = "excluded"
    OBSOLETE = "obsolete"


# Statuses a run can give a mutant.
RUN_STATUSES = frozenset({MutantStatus.LIVE, MutantStatus.DEAD, MutantStatus.COMPILE_ERROR})


@dataclass(frozen=True)
class Exclusion:
    reason: str
    by: str = "user"


@dataclass(frozen=True)
class Mutant:
    """One mutant: replace ``original`` at (``line``, ``col``) of ``ref``'s file by ``replacement``.

    ``id`` is deterministic (see :func:`mt4plc.mutation.ids.mutant_id`).

    ``file_hash`` is the hash (``sha256:<hex>``) of the whole source text of ``ref``'s file when
    the mutant was generated. It is not part of the id. While the file still has this hash, the
    mutant is known to be current; once it differs, the mutant is checked by generating the
    current source again (``obsolete`` if that no longer gives its id). An empty ``file_hash``
    means "not known": the mutant is always checked that way.
    """

    id: str
    ref: SourceRef
    line: int
    col: int
    operator: str
    original: str
    replacement: str
    excluded: Exclusion | None = None
    file_hash: str = ""

    @property
    def pou(self) -> str:
        return self.ref.pou

    @property
    def position(self) -> Position:
        return Position(self.line, self.col)
