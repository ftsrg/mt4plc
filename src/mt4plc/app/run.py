"""``run`` (plan §3.3, §3.3a): evaluate a selection of mutants in one run.

* With no filter, every mutant that is not excluded is selected. Obsolete mutants (the current
  sources no longer produce them; provisional) are never selected.
* A mutant in POU *P* is evaluated by the tests of every selected target that owns *P*. The run
  records each target's verdict on it (schema 2): verdicts are scoped per target, and a mutant is
  dead overall if any target's tests kill it (:mod:`mt4plc.model.status`). ``--status`` selects
  by the verdict in the scope of the ``--target`` targets (of all owners without it).
* If a target's baseline fails, the run gives no verdict to the mutants that target evaluates
  (they keep their earlier verdict), the run is still recorded, and the command ends with exit
  code 3.
* ``run --plan <id|path>`` (author 2026-12-11) evaluates the plan's target with the tests rendered
  from that plan, for this run only; the config is not changed. Without ``--target`` the run
  evaluates the plan's target only; with ``--target`` the plan's target must be one of them, and
  the others keep their configured tests. When the filters leave no mutant of the plan's target,
  nothing is run (exit 0, with a message naming the target; provisional, TODO.md), not even the
  other targets' mutants. The plan's tests are checked first (compiled, baseline
  run) as ``check`` does, and that check is kept in the session (``plan_checks``) for the same
  sources, config and plan. The run records the plan id per target (``plans``) and as
  ``override``, so that plans can be compared (``report``); its verdicts do not count as the
  target's own verdicts (provisional, TODO.md).
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from mt4plc.app.check import covers, require_timeout, require_valid_check
from mt4plc.app.events import MUTANT_RESULT, Event, log, stage
from mt4plc.app.mutants import current_state, select_targets, verdicts
from mt4plc.app.plans import find_plan
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import WORK_DIR, open_workspace, rendered_hash
from mt4plc.errors import BaselineFailed, ToolFailure, UsageError
from mt4plc.model import (
    CheckRecord,
    MutantResult,
    MutantStatus,
    PlanRecord,
    RunRecord,
    split_by_target,
)
from mt4plc.platforms.base import RunPlan, Suite, TestRef

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.app.selection import Selection
    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.config import Target
    from mt4plc.model import Mutant, Session
    from mt4plc.plans import TestPlan


@dataclass(frozen=True)
class RunOutcome:
    run_id: str | None
    dry_run: bool
    mutants: tuple[str, ...]
    targets: dict[str, str]  # target FB -> test FB
    counts: dict[str, int] = field(default_factory=dict)  # status -> number of mutants
    override: str | None = None  # run --plan: the plan id

    def to_json(self) -> dict[str, object]:
        return {
            "run": self.run_id,
            "dry_run": self.dry_run,
            "mutants": list(self.mutants),
            "mutant_count": len(self.mutants),
            "targets": dict(self.targets),
            "counts": dict(self.counts),
            "override": self.override,
        }


@dataclass(frozen=True)
class Override:
    """``run --plan``: the plan, the path recorded for it, and its target."""

    plan: TestPlan
    path: str
    target: Target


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
    session: Session  # the session with the plans rendered for this run recorded
    note: str  # logged when nothing is chosen

    @property
    def suite_targets(self) -> dict[str, str]:
        return {s.target.fb: s.tests.test_fb for s in self.suites}

    @property
    def suite_plans(self) -> dict[str, str]:
        """Target FB -> the id of the plan its tests were rendered from."""
        return {
            s.target.fb: s.tests.rendered.manifest.plan_id
            for s in self.suites
            if s.tests.rendered is not None
        }


def _is_involved(target: Target, involved: Sequence[Target]) -> bool:
    return target.fb.upper() in {t.fb.upper() for t in involved}


def _plan(
    ws: Workspace, session: Session, selection: Selection, override: Override | None = None
) -> _Planned:
    check = require_valid_check(ws, session)
    targets = select_targets(ws, selection.targets)
    current = verdicts(ws, session, selection.targets, current_state(ws, session))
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
    note = "no mutant matches the selection; nothing to run"  # logged when nothing is chosen
    if override is not None and chosen and not _is_involved(override.target, involved):
        # run --plan with no selected mutant of the plan's target: nothing to run with the plan,
        # so nothing is run (the other targets' mutants are not run without it; provisional).
        note = (
            f"no selected mutant is owned by {override.target.fb}, the target of the plan; "
            "nothing to run"
        )
        chosen, involved = [], ()
    suites: list[Suite] = []
    for target in involved:
        if override is not None and target.fb.upper() == override.target.fb.upper():
            rendered, session = ws.render(override.plan, target, session, path=override.path)
            tests = TestRef(test_fb=rendered.manifest.test_fb, rendered=rendered)
        else:
            tests, session = ws.test_ref(target, session)
        suites.append(Suite(target, tests))
    plans = ws.plan_records(session, (s.tests for s in suites))
    return _Planned(check, tuple(chosen), tuple(suites), plans, session, note)


def _override(ws: Workspace, selection: Selection, plan: str) -> tuple[Override, Selection]:
    """The ``--plan`` override, and the selection it runs with (see the module docstring)."""
    test_plan, path, target = find_plan(ws, ws.load_session(), plan)
    if not selection.targets:
        return Override(test_plan, path, target), dataclasses.replace(
            selection, targets=(target.fb,)
        )
    if target.fb.upper() not in {name.upper() for name in selection.targets}:
        raise UsageError(
            f"--plan: the plan is for {target.fb}, which is not among the --target targets "
            f"({', '.join(selection.targets)})"
        )
    return Override(test_plan, path, target), selection


def check_override(
    ws: Workspace, session: Session, suite: Suite, *, timeout_s: float | None
) -> tuple[CheckRecord, bool]:
    """The check of the tests ``run --plan`` gives ``suite``'s target (compile, baseline), and
    whether it is new (``False``: a check kept in ``session`` is reused).

    It is the check ``check`` makes (``Runner.check``: one harness, one baseline run), with the
    plan's suite only (provisional, TODO.md): the other targets' configured suites are covered by
    the project's check. ``timeout_s`` (``run --timeout``) bounds its baseline run as it bounds
    ``check``'s; a baseline that faults on the PLC is a failed baseline, as in ``check``. The
    caller keeps a new one in the session's ``plan_checks``, for these sources, this config and
    this plan. A failed check raises :class:`ToolFailure`, a failed baseline
    :class:`BaselineFailed`; neither is reused, so the next ``run --plan`` tries again.
    """
    assert suite.tests.rendered is not None  # the override always renders a plan
    key = (
        ws.project.source_hash(),
        ws.config.config_hash,
        (suite.tests.rendered.manifest.plan_id,),
    )
    known = next((c for c in reversed(session.plan_checks) if covers(c, *key)), None)
    if known is not None and known.ok and known.baseline_ok is True:
        log(ws.on_event, "the plan's tests are unchanged since their last check; reusing it")
        return known, False
    with stage(ws.on_event, f"check {suite.target.fb} (--plan)"):
        result = ws.platform.runner.check((suite,), ws.project, baseline=True, timeout_s=timeout_s)
    record = dataclasses.replace(
        result, started_at=ws.now_iso(), config_hash=key[1], plan_ids=key[2], source_hash=key[0]
    )
    return record, True


def _require_override_ok(record: CheckRecord) -> None:
    details = "; ".join(record.messages) or "no details"
    if not record.ok:
        raise ToolFailure(f"run --plan: the plan's tests do not compile: {details}")
    if record.baseline_ok is False:
        raise BaselineFailed(f"run --plan: the unmutated plan's tests failed: {details}")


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
    require_timeout(timeout_s)
    ws = open_workspace(config_path, services)
    override = None
    if plan is not None:
        override, selection = _override(ws, selection, plan)
    override_id = None if override is None else override.plan.id
    planned = _plan(ws, ws.load_session(), selection, override)
    if dry_run or not planned.chosen:
        return _nothing_run(ws, planned, dry_run=dry_run, override=override_id)
    with ws.run_lock("run"):
        session = ws.load_session()
        planned = _plan(ws, session, selection, override)
        if not planned.chosen:
            return _nothing_run(ws, planned, dry_run=False, override=override_id)
        plan_checks: list[CheckRecord] = []
        if override is not None:
            (suite,) = [s for s in planned.suites if _is_involved(override.target, [s.target])]
            record_check, new = check_override(ws, planned.session, suite, timeout_s=timeout_s)
            if new:
                plan_checks.append(record_check)
            if not record_check.ok or record_check.baseline_ok is False:
                ws.update_session(lambda current: _with_checks(current, plan_checks))
                _require_override_ok(record_check)
        run_id = f"r{len(session.runs) + 1:04d}"
        record, failed = _execute(ws, planned, run_id, selection, timeout_s, override_id)
        plans = planned.plans
        ws.update_session(
            lambda current: _with_checks(_with_plans(current, plans), plan_checks).with_run(record)
        )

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
        override=override_id,
    )


def _nothing_run(
    ws: Workspace, planned: _Planned, *, dry_run: bool, override: str | None
) -> RunOutcome:
    if not planned.chosen:
        log(ws.on_event, planned.note)
    return RunOutcome(
        run_id=None,
        dry_run=dry_run,
        mutants=tuple(m.id for m in planned.chosen),
        targets=planned.suite_targets,
        override=override,
    )


def _with_plans(session: Session, plans: tuple[PlanRecord, ...]) -> Session:
    for plan in plans:
        session = session.with_plan(plan)
    return session


def _with_checks(session: Session, checks: list[CheckRecord]) -> Session:
    for check in checks:
        session = session.with_plan_check(check)
    return session


def _execute(
    ws: Workspace,
    planned: _Planned,
    run_id: str,
    selection: Selection,
    timeout_s: float | None,
    override: str | None = None,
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
        results[mutant.id] = split_by_target(verdict, planned.suite_targets)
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
        plans=planned.suite_plans,
        override=override,
    )
    return record, failed
