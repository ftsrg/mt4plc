"""The typed report model (plan §3.8 item 4): data first, renderers (console, JSON) separate.

*Phase 1 scope:* scores per target and per project, and one entry per mutant with its verdict,
killing tests and the plan cases they trace back to. Line scores, the kill matrix and HTML arrive
in phase 6, together with the versioned schema in ``docs/schemas/``.

The mutation score is ``dead / (dead + live)``. ``compile_error``, ``equivalent``, ``excluded``,
``never-run`` and ``obsolete`` (provisional) mutants are counted but not scored. In ``current``
mode stale verdicts are left out of the score; in ``last-known`` mode they are scored like the
others (plan §3.3a).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from mt4plc.model import MutantStatus

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from mt4plc.model import Mutant, Verdict

REPORT_SCHEMA = "mt4plc.report/0"  # provisional until phase 6 publishes docs/schemas/


class ScoreMode(StrEnum):
    CURRENT = "current"
    LAST_KNOWN = "last-known"


@dataclass(frozen=True)
class Score:
    total: int = 0
    dead: int = 0
    live: int = 0
    compile_error: int = 0
    equivalent: int = 0
    excluded: int = 0
    never_run: int = 0
    obsolete: int = 0
    stale: int = 0

    @property
    def score(self) -> float | None:
        """``dead / (dead + live)``, or ``None`` when nothing is scored."""
        scored = self.dead + self.live
        return self.dead / scored if scored else None


@dataclass(frozen=True)
class MutantEntry:
    mutant: Mutant
    verdict: Verdict
    targets: tuple[str, ...]
    plan_cases: tuple[str, ...] = ()  # "<plan id>#<case>" for each killing test from a plan


@dataclass(frozen=True)
class TargetEntry:
    fb: str
    tests: str  # the test FB, or "plan:<path>"
    score: Score


@dataclass(frozen=True)
class Report:
    platform: str
    mode: ScoreMode
    project: Score
    targets: tuple[TargetEntry, ...]
    mutants: tuple[MutantEntry, ...]


def tally(verdicts: Iterable[Verdict], mode: ScoreMode) -> Score:
    counts: Counter[str] = Counter()
    for verdict in verdicts:
        counts["total"] += 1
        if verdict.stale:
            counts["stale"] += 1
            if mode is ScoreMode.CURRENT:
                continue
        counts[verdict.status.value] += 1
    return Score(
        total=counts["total"],
        dead=counts[MutantStatus.DEAD],
        live=counts[MutantStatus.LIVE],
        compile_error=counts[MutantStatus.COMPILE_ERROR],
        equivalent=counts[MutantStatus.EQUIVALENT],
        excluded=counts[MutantStatus.EXCLUDED],
        never_run=counts[MutantStatus.NEVER_RUN],
        obsolete=counts[MutantStatus.OBSOLETE],
        stale=counts["stale"],
    )


def build_report(
    platform: str,
    mode: ScoreMode,
    entries: Sequence[MutantEntry],
    targets: Sequence[tuple[str, str]],
) -> Report:
    """``targets``: (target FB, its tests) in config order."""
    per_target = tuple(
        TargetEntry(
            fb=fb,
            tests=tests,
            score=tally((e.verdict for e in entries if fb.upper() in _upper(e.targets)), mode),
        )
        for fb, tests in targets
    )
    return Report(
        platform=platform,
        mode=mode,
        project=tally((e.verdict for e in entries), mode),
        targets=per_target,
        mutants=tuple(entries),
    )


def _upper(names: Iterable[str]) -> set[str]:
    return {n.upper() for n in names}
