"""``run`` (plan §3.3, §3.3a): evaluate a selection of mutants in one run.

* With no filter, every mutant that is not excluded is selected. Obsolete mutants (the current
  sources no longer produce them; provisional) are never selected.
* A mutant in POU *P* is evaluated by the tests of every selected target that owns *P*; it is dead
  if any of them kills it.
* If a target's baseline fails, the run gives no verdict to the mutants that target evaluates
  (they keep their earlier verdict), the run is still recorded, and the command ends with exit
  code 3.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from mt4plc.app.check import require_valid_check
from mt4plc.app.events import MUTANT_RESULT, Event, log, stage
from mt4plc.app.mutants import select_targets, verdicts
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import WORK_DIR, open_workspace, rendered_hash
from mt4plc.errors import BaselineFailed, UsageError
from mt4plc.model import CheckRecord, MutantResult, MutantStatus, PlanRecord, RunRecord
from mt4plc.platforms.base import RunPlan, Suite

if TYPE_CHECKING:
    from pathlib import Path

    from mt4plc.app.selection import Selection
    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.model import Mutant, Session


@dataclass(frozen=True)
class RunOutcome:
    run_id: str | None
    dry_run: bool
    mutants: tuple[str, ...]
    targets: dict[str, str]  # target FB -> test FB
    counts: dict[str, int] = field(default_factory=dict)  # status -> number of mutants

    def to_json(self) -> dict[str, object]:
        return {
            "run": self.run_id,
            "dry_run": self.dry_run,
            "mutants": list(self.mutants),
            "mutant_count": len(self.mutants),
            "targets": dict(self.targets),
            "counts": dict(self.counts),
        }


def _test_fb_hash(ws: Workspace, suite: Suite) -> str:
    """The hash :func:`verdicts` compares against: a user test FB's covers its METHODs too."""
    if suite.tests.rendered is not None:
        return rendered_hash(suite.tests.rendered)
    value = ws.pou_hash(suite.tests.test_fb)
    assert value is not None  # check resolved the test FB (config rule 2)
    return value


@dataclass(frozen=True)
class _Planned:
    """What a run would evaluate, worked out from one state of the session."""

    check: CheckRecord
    chosen: tuple[Mutant, ...]
    suites: tuple[Suite, ...]
    plans: tuple[PlanRecord, ...]  # the plans the suites were rendered from

    @property
    def suite_targets(self) -> dict[str, str]:
        return {s.target.fb: s.tests.test_fb for s in self.suites}


def _plan(ws: Workspace, session: Session, selection: Selection) -> _Planned:
    check = require_valid_check(ws, session)
    targets = select_targets(ws, selection.targets)
    current = verdicts(ws, session)
    chosen: list[Mutant] = []
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, targets)
        if (
            mutant.excluded is None
            and current[mutant.id].status is not MutantStatus.OBSOLETE
            and owners
            and selection.matches(mutant, current[mutant.id], owners)
        ):
            chosen.append(mutant)
    involved = tuple(t for t in targets if any(t.owns(m.pou) for m in chosen))
    suites: list[Suite] = []
    for target in involved:
        tests, session = ws.test_ref(target, session)
        suites.append(Suite(target, tests))
    plans = ws.plan_records(session, (s.tests for s in suites))
    return _Planned(check, tuple(chosen), tuple(suites), plans)


def run(
    config_path: Path,
    services: Services,
    *,
    selection: Selection,
    dry_run: bool = False,
    timeout_s: float | None = None,
    plan: str | None = None,
) -> RunOutcome:
    """Evaluate the selected mutants.

    The selection is worked out once without the run lock (``--dry-run``, or nothing to run), and
    again under it, from the session as it is then: runs are only added under the run lock, so the
    run id taken there is unique. Other commands may save the session while the run executes
    (``mutants exclude``, ``plan import``); the run record is added to the session as it is at the
    end (``Workspace.update_session``), so their saves are kept.
    """
    if plan is not None:
        raise UsageError("run --plan is not available yet (test plans arrive in phase 3)")
    if timeout_s is not None and not 0 < timeout_s < math.inf:
        raise UsageError(f"--timeout must be a positive number of seconds, not {timeout_s}")
    ws = open_workspace(config_path, services)
    planned = _plan(ws, ws.load_session(), selection)
    if dry_run or not planned.chosen:
        return _nothing_run(ws, planned, dry_run=dry_run)
    with ws.run_lock("run"):
        session = ws.load_session()
        planned = _plan(ws, session, selection)
        if not planned.chosen:
            return _nothing_run(ws, planned, dry_run=False)
        run_id = f"r{len(session.runs) + 1:04d}"
        record, failed = _execute(ws, planned, run_id, selection, timeout_s)
        plans = planned.plans
        ws.update_session(lambda current: _with_plans(current, plans).with_run(record))

    if failed:
        raise BaselineFailed(
            f"the unmutated tests failed in run {run_id} ({', '.join(sorted(failed))}); "
            "the mutants they evaluate got no verdict"
        )
    counts = Counter(r.status.value for r in record.results.values())
    return RunOutcome(
        run_id=run_id,
        dry_run=False,
        mutants=tuple(m.id for m in planned.chosen),
        targets=planned.suite_targets,
        counts=dict(counts),
    )


def _nothing_run(ws: Workspace, planned: _Planned, *, dry_run: bool) -> RunOutcome:
    if not planned.chosen:
        log(ws.on_event, "no mutant matches the selection; nothing to run")
    return RunOutcome(
        run_id=None,
        dry_run=dry_run,
        mutants=tuple(m.id for m in planned.chosen),
        targets=planned.suite_targets,
    )


def _with_plans(session: Session, plans: tuple[PlanRecord, ...]) -> Session:
    for plan in plans:
        session = session.with_plan(plan)
    return session


def _execute(
    ws: Workspace,
    planned: _Planned,
    run_id: str,
    selection: Selection,
    timeout_s: float | None,
) -> tuple[RunRecord, set[str]]:
    """Prepare and execute the run; its record and the test FBs whose baseline failed."""
    chosen, suites = planned.chosen, planned.suites
    evaluators = {
        m.id: tuple(s.tests.test_fb for s in suites if s.target.owns(m.pou)) for m in chosen
    }
    started_at = ws.now_iso()
    run_plan = RunPlan(
        project=ws.project,
        workdir=ws.state_dir / WORK_DIR / run_id,
        check=planned.check,
        suites=suites,
        mutants=chosen,
        evaluators=evaluators,
        timeout_s=timeout_s,
    )
    with stage(ws.on_event, "prepare"):
        prepared = ws.platform.runner.prepare(run_plan)
    with stage(ws.on_event, "execute"):
        result = ws.platform.runner.execute(prepared)

    failed = {test_fb for test_fb, ok in result.baseline.items() if not ok}
    results: dict[str, MutantResult] = {}
    for mutant in chosen:
        evaluated_by = evaluators[mutant.id]
        if failed.intersection(evaluated_by):
            continue
        if mutant.id in prepared.compile_errors:
            verdict = MutantResult(MutantStatus.COMPILE_ERROR, evaluated_by)
        elif mutant.id in result.results:
            verdict = result.results[mutant.id]
        else:
            log(ws.on_event, f"the runner gave no verdict for {mutant.id}", level="warning")
            continue
        results[mutant.id] = verdict
        ws.on_event(
            Event(
                MUTANT_RESULT,
                {
                    "mutant": mutant.id,
                    "status": verdict.status.value,
                    "killing_tests": list(verdict.killing_tests),
                },
            )
        )

    pous = dict.fromkeys([*(m.pou for m in chosen), *(s.target.fb for s in suites)])
    record = RunRecord(
        id=run_id,
        started_at=started_at,
        selection=selection.to_json(),
        targets=planned.suite_targets,
        source_hash=ws.project.source_hash(),
        pou_hashes=ws.current_hashes(pous),
        test_fb_hashes={s.tests.test_fb: _test_fb_hash(ws, s) for s in suites},
        baseline=dict(result.baseline),
        timings_s=dict(result.timings_s),
        results=results,
    )
    return record, failed
