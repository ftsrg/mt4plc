"""Selecting mutants (plan §3.3a): filters that combine with AND; no filter selects everything.

Used by ``run``, ``mutants list`` and ``report``. Names (targets, POUs, operators) are compared
case-insensitively; mutant ids exactly. ``--status stale`` selects verdicts flagged stale; every
other status value selects by the derived status, whether or not it is stale (provisional).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.model import MutantStatus

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.config import Target
    from mt4plc.model import Mutant, Verdict

STALE = "stale"
STATUS_VALUES = (*(s.value for s in MutantStatus), STALE)


def _upper(values: Sequence[str]) -> set[str]:
    return {v.upper() for v in values}


@dataclass(frozen=True)
class Selection:
    targets: tuple[str, ...] = ()
    pous: tuple[str, ...] = ()
    mutants: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()
    operators: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for status in self.statuses:
            if status not in STATUS_VALUES:
                raise ValueError(f"unknown status {status!r}; valid: {', '.join(STATUS_VALUES)}")

    def to_json(self) -> dict[str, tuple[str, ...]]:
        """The filters that are set (as recorded in a run's ``selection``)."""
        fields = {
            "target": self.targets,
            "pou": self.pous,
            "mutant": self.mutants,
            "status": self.statuses,
            "operator": self.operators,
        }
        return {key: value for key, value in fields.items() if value}

    def selected_targets(self, targets: Sequence[Target]) -> tuple[Target, ...]:
        """The targets whose suites evaluate selected mutants (all, without ``--target``)."""
        if not self.targets:
            return tuple(targets)
        wanted = _upper(self.targets)
        return tuple(t for t in targets if t.fb.upper() in wanted)

    def matches(self, mutant: Mutant, verdict: Verdict, owners: Sequence[Target]) -> bool:
        """Whether ``mutant`` is selected. ``owners``: the targets that own the mutant's POU."""
        if self.targets and not _upper([t.fb for t in owners]) & _upper(self.targets):
            return False
        if self.pous and mutant.pou.upper() not in _upper(self.pous):
            return False
        if self.mutants and mutant.id not in self.mutants:
            return False
        if self.operators and mutant.operator.upper() not in _upper(self.operators):
            return False
        return self.matches_status(verdict)

    def matches_status(self, verdict: Verdict) -> bool:
        """Whether ``verdict`` passes the status filter (the only filter ``verify`` uses)."""
        if self.statuses:
            stale_ok = STALE in self.statuses and verdict.stale
            if not stale_ok and verdict.status.value not in self.statuses:
                return False
        return True


def owners_of(pou: str, targets: Sequence[Target]) -> tuple[Target, ...]:
    """The targets that own ``pou`` (its ``fb`` or listed in ``mutate_helpers``)."""
    return tuple(t for t in targets if t.owns(pou))


def read_ids(text: str) -> tuple[str, ...]:
    """Mutant ids from a ``--mutants-from`` file: one per line; skips blanks and ``#`` comments."""
    ids = []
    for line in text.splitlines():
        value = line.partition("#")[0].strip()
        if value:
            ids.append(value)
    return tuple(ids)
