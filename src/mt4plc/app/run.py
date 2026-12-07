"""``run`` (plan §3.3, §3.3a): evaluate a selection of mutants in one run.

* With no filter, every mutant that is not excluded is selected.
* A mutant in POU *P* is evaluated by the tests of every selected target that owns *P*; it is dead
  if any of them kills it.
* If a target's baseline fails, the run gives no verdict to the mutants that target evaluates
  (they keep their earlier verdict), the run is still recorded, and the command ends with exit
  code 3.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from mt4plc.app.check import require_valid_check
from mt4plc.app.events import MUTANT_RESULT, Event, log, stage
from mt4plc.app.mutants import select_targets, verdicts
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import WORK_DIR, open_workspace, rendered_hash
from mt4plc.errors import BaselineFailed, UsageError
from mt4plc.model import MutantResult, MutantStatus, RunRecord
from mt4plc.platforms.base import RunPlan, Suite

if TYPE_CHECKING:
    from pathlib import Path

    from mt4plc.app.selection import Selection
    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.model import Mutant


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
    if suite.tests.rendered is not None:
        return rendered_hash(suite.tests.rendered)
    return ws.project.read(ws.project.resolve(suite.tests.test_fb)).pou_hash()


def run(
    config_path: Path,
    services: Services,
    *,
    selection: Selection,
    dry_run: bool = False,
    timeout_s: float | None = None,
    plan: str | None = None,
) -> RunOutcome:
    if plan is not None:
        raise UsageError("run --plan is not available yet (test plans arrive in phase 3)")
    ws = open_workspace(config_path, services)
    session = ws.load_session()
    check = require_valid_check(ws, session)
    targets = select_targets(ws, selection.targets)
    current = verdicts(ws, session)
    chosen: list[Mutant] = []
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, targets)
        if (
            mutant.excluded is None
            and owners
            and selection.matches(mutant, current[mutant.id], owners)
        ):
            chosen.append(mutant)
    involved = tuple(t for t in targets if any(t.owns(m.pou) for m in chosen))

    suites: list[Suite] = []
    for target in involved:
        tests, session = ws.test_ref(target, session)
        suites.append(Suite(target, tests))
    suite_targets = {s.target.fb: s.tests.test_fb for s in suites}
    ids = tuple(m.id for m in chosen)
    if dry_run or not chosen:
        if not chosen:
            log(ws.on_event, "no mutant matches the selection; nothing to run")
        return RunOutcome(run_id=None, dry_run=dry_run, mutants=ids, targets=suite_targets)

    run_id = f"r{len(session.runs) + 1:04d}"
    evaluators = {
        m.id: tuple(s.tests.test_fb for s in suites if s.target.owns(m.pou)) for m in chosen
    }
    with ws.run_lock("run"):
        started_at = ws.now_iso()
        run_plan = RunPlan(
            project=ws.project,
            workdir=ws.state_dir / WORK_DIR / run_id,
            check=check,
            suites=tuple(suites),
            mutants=tuple(chosen),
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
            targets=suite_targets,
            source_hash=ws.project.source_hash(),
            pou_hashes=ws.current_hashes(pous),
            test_fb_hashes={s.tests.test_fb: _test_fb_hash(ws, s) for s in suites},
            baseline=dict(result.baseline),
            timings_s=dict(result.timings_s),
            results=results,
        )
        ws.save_session(session.with_run(record))

    if failed:
        raise BaselineFailed(
            f"the unmutated tests failed in run {run_id} ({', '.join(sorted(failed))}); "
            "the mutants they evaluate got no verdict"
        )
    counts = Counter(r.status.value for r in results.values())
    return RunOutcome(
        run_id=run_id, dry_run=False, mutants=ids, targets=suite_targets, counts=dict(counts)
    )
