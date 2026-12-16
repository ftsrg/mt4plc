"""The typed report model (plan §3.8 item 4): data first; the renderers (console, JSON, HTML) are
separate (:mod:`mt4plc.report.render`, :mod:`mt4plc.report.html`).

A report holds, for the selected mutants (the filters of ``run``):

* scores per project and per target (plan §3.3a "Reports are per target and per project"). The
  project score uses each mutant's verdict in the report's scope (all targets that own it, or the
  ``--target`` ones); a target's score uses that target's own verdict on the mutants it owns;
* the scores of every test FB and plan that evaluated a target (``tests``), so that the plans
  given to ``run --plan`` can be compared with the configured tests;
* line scores (per source line, also per operator), the kill matrix (test x mutant), the mutants
  with their source line, the runs their verdicts come from and how old they are, and the
  PLCverif outcomes.

The mutation score is ``dead / (dead + live)``. ``compile_error``, ``equivalent``, ``excluded``,
``never-run`` and ``obsolete`` (provisional) mutants are counted but not scored. In ``current``
mode stale verdicts are left out of the score; in ``last-known`` mode they are scored like the
others (plan §3.3a).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

from mt4plc.model import MutantStatus

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from mt4plc.model import Mutant, Verdict

REPORT_SCHEMA = "mt4plc.report/1"  # docs/schemas/report-1.schema.json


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
class RunInfo:
    """A run a reported verdict comes from. ``age_s``: seconds from its start to the report
    (``None`` when its start is not known); ``override``: the plan of ``run --plan``, if any.
    """

    id: str
    started_at: str
    age_s: float | None = None
    override: str | None = None


@dataclass(frozen=True)
class AnalysisInfo:
    """The latest analysis of a mutant against one target (``None``: recorded by schema 1)."""

    id: str
    target: str | None
    outcome: str
    runtime_s: float | None = None


@dataclass(frozen=True)
class MutantEntry:
    """One mutant: its verdict in the report's scope (``verdict.targets``: per target), the
    targets that own it, the plan cases its killing tests trace back to, its latest analyses, and
    its original and mutated line (``None`` when the sources no longer have them).
    """

    mutant: Mutant
    verdict: Verdict
    targets: tuple[str, ...]
    plan_cases: tuple[str, ...] = ()  # "<plan id>#<case>" for each killing test from a plan
    analyses: tuple[AnalysisInfo, ...] = ()
    source: str | None = None
    mutated: str | None = None


@dataclass(frozen=True)
class TargetEntry:
    fb: str
    tests: str  # the test FB, or "plan:<path>"
    score: Score


@dataclass(frozen=True)
class TestsEntry:
    """The verdicts of one set of tests of a target: its test FB, or a plan rendered for it.

    ``tests`` is the test FB or the plan id; ``plan`` the plan id (``None`` for a test FB);
    ``origin`` the plan's origin; ``configured``: these are the target's configured tests now.
    """

    __test__ = False  # not a pytest test class

    target: str
    tests: str
    score: Score
    plan: str | None = None
    origin: Mapping[str, str] = field(default_factory=dict)
    configured: bool = False


@dataclass(frozen=True)
class LineScore:
    """The mutants of one source line: their score, per operator too, and the line as it is now."""

    file: str
    line: int
    pou: str
    child: str | None
    text: str | None
    score: Score
    operators: Mapping[str, Score]
    mutants: tuple[str, ...]


@dataclass(frozen=True)
class SourceView:
    """The text of one source (a POU or one of its METHODs/PROPERTYs), from ``first_line``."""

    file: str
    pou: str
    child: str | None
    first_line: int
    lines: tuple[str, ...]


@dataclass(frozen=True)
class KillMatrix:
    """Test x mutant. ``tests``: every test that killed a reported mutant; ``mutants``: every
    reported mutant with a run verdict; ``kills``: test -> the mutants it killed; ``evaluated``:
    test FB -> the mutants its tests evaluated (so a cell is a kill, a survival or not evaluated).
    """

    tests: tuple[str, ...] = ()
    mutants: tuple[str, ...] = ()
    kills: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    evaluated: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def cell(self, test: str, mutant_id: str) -> str:
        """``"killed"``, ``"survived"`` (evaluated by the test's FB) or ``""``."""
        if mutant_id in self.kills.get(test, ()):
            return "killed"
        test_fb = test.partition(".")[0]
        if mutant_id in self.evaluated.get(test_fb, ()):
            return "survived"
        return ""


@dataclass(frozen=True)
class Report:
    platform: str
    mode: ScoreMode
    project: Score
    targets: tuple[TargetEntry, ...]
    mutants: tuple[MutantEntry, ...]
    generated_at: str = ""
    scope: tuple[str, ...] = ()  # the --target names; empty: every target
    tests: tuple[TestsEntry, ...] = ()
    runs: tuple[RunInfo, ...] = ()
    lines: tuple[LineScore, ...] = ()
    sources: tuple[SourceView, ...] = ()
    kill_matrix: KillMatrix = field(default_factory=KillMatrix)
    plcverif: Mapping[str, int] = field(default_factory=dict)

    def run(self, run_id: str | None) -> RunInfo | None:
        return next((r for r in self.runs if r.id == run_id), None)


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


def own_verdict(entry: MutantEntry, target: str) -> Verdict:
    """``target``'s own verdict on the entry's mutant.

    An excluded or obsolete mutant has no target verdicts: its own verdict stands for every
    target, and so does a verdict that does not list ``target``.
    """
    return next(
        (
            v
            for v in entry.verdict.targets
            if v.target is not None and v.target.upper() == target.upper()
        ),
        entry.verdict,
    )


def owned_by(entry: MutantEntry, target: str) -> bool:
    return target.upper() in {t.upper() for t in entry.targets}


def line_scores(
    entries: Sequence[MutantEntry], mode: ScoreMode, texts: Mapping[tuple[str, int], str]
) -> tuple[LineScore, ...]:
    """One :class:`LineScore` per source line that has mutants, by file and line.

    ``texts`` maps (file, line) to the line's text now. A line is named by the POU (and child)
    of its first mutant.
    """
    groups: dict[tuple[str, int], list[MutantEntry]] = {}
    for entry in entries:
        groups.setdefault((entry.mutant.ref.file, entry.mutant.line), []).append(entry)
    lines = []
    for (file, line), group in sorted(groups.items()):
        operators = sorted({e.mutant.operator for e in group})
        first = group[0].mutant.ref
        lines.append(
            LineScore(
                file=file,
                line=line,
                pou=first.pou,
                child=first.child,
                text=texts.get((file, line)),
                score=tally((e.verdict for e in group), mode),
                operators={
                    op: tally((e.verdict for e in group if e.mutant.operator == op), mode)
                    for op in operators
                },
                mutants=tuple(e.mutant.id for e in group),
            )
        )
    return tuple(lines)


def kill_matrix(entries: Sequence[MutantEntry]) -> KillMatrix:
    """The kill matrix of the entries' verdicts (see :class:`KillMatrix`)."""
    kills: dict[str, list[str]] = {}
    evaluated: dict[str, list[str]] = {}
    mutants: list[str] = []
    for entry in entries:
        verdict = entry.verdict
        if verdict.run_id is None and not verdict.evaluated_by:
            continue
        mutants.append(entry.mutant.id)
        for test in verdict.killing_tests:
            kills.setdefault(test, []).append(entry.mutant.id)
        for test_fb in verdict.evaluated_by:
            evaluated.setdefault(test_fb, []).append(entry.mutant.id)
    return KillMatrix(
        tests=tuple(sorted(kills)),
        mutants=tuple(mutants),
        kills={test: tuple(ids) for test, ids in sorted(kills.items())},
        evaluated={test_fb: tuple(ids) for test_fb, ids in sorted(evaluated.items())},
    )


def outcome_counts(entries: Iterable[MutantEntry]) -> dict[str, int]:
    """The outcomes of the entries' latest analyses (one per mutant and target), by outcome."""
    counts = Counter(a.outcome for e in entries for a in e.analyses)
    return dict(sorted(counts.items()))


def build_report(
    platform: str,
    mode: ScoreMode,
    entries: Sequence[MutantEntry],
    targets: Sequence[tuple[str, str]],
    *,
    generated_at: str = "",
    scope: Sequence[str] = (),
    tests: Sequence[TestsEntry] = (),
    runs: Sequence[RunInfo] = (),
    sources: Sequence[SourceView] = (),
    texts: Mapping[tuple[str, int], str] | None = None,
) -> Report:
    """``targets``: (target FB, its tests) in config order, the selected ones only."""
    per_target = tuple(
        TargetEntry(
            fb=fb,
            tests=tests_of,
            score=tally((own_verdict(e, fb) for e in entries if owned_by(e, fb)), mode),
        )
        for fb, tests_of in targets
    )
    return Report(
        platform=platform,
        mode=mode,
        project=tally((e.verdict for e in entries), mode),
        targets=per_target,
        mutants=tuple(entries),
        generated_at=generated_at,
        scope=tuple(scope),
        tests=tuple(tests),
        runs=tuple(runs),
        lines=line_scores(entries, mode, texts or {}),
        sources=tuple(sources),
        kill_matrix=kill_matrix(entries),
        plcverif=outcome_counts(entries),
    )
