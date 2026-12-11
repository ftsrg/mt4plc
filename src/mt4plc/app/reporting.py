"""``report`` (plan §3.6): build the report model from the session; the CLI picks a renderer.

The filters are those of ``run``. With ``--target`` the verdicts are those of the named targets
(their scope, :mod:`mt4plc.model.status`), and only those targets get a score. ``--status``
selects by the verdict in that scope.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from mt4plc.app.mutants import current_state, select_targets, source_lines, verdicts
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import open_workspace
from mt4plc.errors import UsageError
from mt4plc.model import MutantStatus
from mt4plc.model.status import analysis_id, recorded_tests, verdict_of_tests
from mt4plc.platforms.base import ResolveError
from mt4plc.report import (
    AnalysisInfo,
    MutantEntry,
    Report,
    RunInfo,
    ScoreMode,
    SourceView,
    TestsEntry,
    build_report,
    tally,
)
from mt4plc.report.model import owned_by

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.app.selection import Selection
    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.config import Target
    from mt4plc.model import Current, Mutant, Session, SourceRef, Verdict
    from mt4plc.plans import Manifest

# Mutant-level statuses: they stand for every target and every set of tests.
_MUTANT_LEVEL = (MutantStatus.EXCLUDED, MutantStatus.OBSOLETE)


def report(
    config_path: Path, services: Services, *, selection: Selection, mode: ScoreMode
) -> Report:
    ws = open_workspace(config_path, services)
    session = ws.load_session()
    targets = select_targets(ws, selection.targets)
    current = current_state(ws, session)
    scoped = verdicts(ws, session, selection.targets, current)
    manifests = [r.manifest for r in ws.all_rendered()]
    entries: list[MutantEntry] = []
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, ws.config.targets)
        verdict = scoped[mutant.id]
        if not selection.matches(mutant, verdict, owners):
            continue
        source, mutated = source_lines(ws, mutant)
        entries.append(
            MutantEntry(
                mutant,
                verdict,
                tuple(t.fb for t in owners),
                plan_cases=_plan_cases(verdict, manifests),
                analyses=_analyses(session, mutant, [t.fb for t in owners_of(mutant.pou, targets)]),
                source=source,
                mutated=mutated,
            )
        )
    views, texts = _sources(ws, entries)
    described = [(t.fb, t.test if t.test is not None else f"plan:{t.plan}") for t in targets]
    now = services.now()
    return build_report(
        ws.platform.name,
        mode,
        entries,
        described,
        generated_at=now.isoformat(timespec="seconds"),
        scope=tuple(t.fb for t in targets) if selection.targets else (),
        tests=_tests(ws, session, entries, targets, current, mode),
        runs=_runs(session, entries, now),
        sources=views,
        texts=texts,
    )


def _plan_cases(verdict: Verdict, manifests: Sequence[Manifest]) -> tuple[str, ...]:
    cases = []
    for test in verdict.killing_tests:
        for manifest in manifests:
            case = manifest.case_of(test)
            if case is not None:
                cases.append(f"{manifest.plan_id}#{case}")
    return tuple(cases)


def _analyses(session: Session, mutant: Mutant, scope: Sequence[str]) -> tuple[AnalysisInfo, ...]:
    """The latest analysis of ``mutant`` per target, for the targets in ``scope`` (all if empty).

    A schema 1 analysis (no target) is shown as long as no later one (in scope) is.
    """
    wanted = {name.upper() for name in scope}
    latest: dict[str | None, AnalysisInfo] = {}
    for index, analysis in enumerate(session.analyses):
        result = analysis.results.get(mutant.id)
        if result is None:
            continue
        if result.target is not None and wanted and result.target.upper() not in wanted:
            continue
        key = None if result.target is None else result.target.upper()
        latest.pop(key, None)  # re-inserted last: the order is that of the latest analyses
        latest.pop(None, None)  # a later analysis supersedes a schema 1 one (no target)
        latest[key] = AnalysisInfo(
            analysis_id(index), result.target, result.outcome, result.runtime_s
        )
    return tuple(latest.values())


def configured_tests(ws: Workspace, target: Target) -> str | None:
    """The tests ``target`` has now: its plan's id, else its test FB (``None``: not known)."""
    if target.plan is not None:
        try:
            return ws.read_plan(ws.config.root / target.plan).id
        except UsageError:
            return None
    return ws.current_test_fbs().get(target.fb)


def _tests(
    ws: Workspace,
    session: Session,
    entries: Sequence[MutantEntry],
    targets: Sequence[Target],
    current: Current,
    mode: ScoreMode,
) -> tuple[TestsEntry, ...]:
    """The score of every set of tests that evaluated a selected target, in config order."""
    recorded = recorded_tests(session)
    found: list[TestsEntry] = []
    for target in targets:
        configured = configured_tests(ws, target)
        for fb, tests in recorded:
            if fb.upper() != target.fb.upper():
                continue
            owned = [e for e in entries if owned_by(e, target.fb)]
            verdicts_ = [
                e.verdict
                if e.verdict.status in _MUTANT_LEVEL
                else verdict_of_tests(session, e.mutant, target.fb, tests, current)
                for e in owned
            ]
            plan = session.plan(tests)
            is_plan = plan is not None or tests.startswith("sha256:")
            found.append(
                TestsEntry(
                    target=target.fb,
                    tests=tests,
                    score=tally(verdicts_, mode),
                    plan=tests if is_plan else None,
                    origin={} if plan is None else dict(plan.origin),
                    configured=configured is not None and configured.upper() == tests.upper(),
                )
            )
    return tuple(found)


def _runs(session: Session, entries: Sequence[MutantEntry], now: datetime) -> tuple[RunInfo, ...]:
    """The runs that evaluated a reported mutant (``run --plan`` ones too), in recorded order."""
    reported = {entry.mutant.id for entry in entries}
    infos = []
    for run in session.runs:
        if reported.intersection(run.results):
            infos.append(RunInfo(run.id, run.started_at, _age(run.started_at, now), run.override))
    return tuple(infos)


def _age(started_at: str, now: datetime) -> float | None:
    try:
        started = datetime.fromisoformat(started_at)
        return (now - started).total_seconds()
    except (ValueError, TypeError):  # not recorded, or without a time zone
        return None


def _sources(
    ws: Workspace, entries: Sequence[MutantEntry]
) -> tuple[list[SourceView], dict[tuple[str, int], str]]:
    """The text of every source with reported mutants (by file and first line), and its lines."""
    refs: dict[SourceRef, None] = dict.fromkeys(e.mutant.ref for e in entries)
    views: list[SourceView] = []
    texts: dict[tuple[str, int], str] = {}
    for ref in refs:
        try:
            source = ws.project.read(ref)
        except ResolveError:  # the POU is gone from the project
            continue
        # Lines as mutant line numbers count them (model.source.line_at): split at LF only, so a
        # form feed or U+2028 in a comment does not shift the numbering.
        all_lines = [line.removesuffix("\r") for line in source.text.split("\n")]
        first, last = source.extent.start.line, source.extent.end.line
        lines = tuple(all_lines[first - 1 : last])
        views.append(SourceView(ref.file, ref.pou, ref.child, first, lines))
        for offset, text in enumerate(lines):
            texts[(ref.file, first + offset)] = text
    views.sort(key=lambda v: (v.file, v.first_line))
    return views, texts
