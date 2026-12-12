"""``verify plcverif`` (plan §3.5, §3.6): PLCverif equivalence checks of a selection of mutants.

* ``--mutants`` takes only ``live`` (author, 2026-12-10): the mutants whose derived status is
  live, and also those whose verdict is a stale ``equivalent`` (author, 2026-12-12), so that a
  stale equivalence can be refreshed. Excluded, obsolete, never-run, dead and fresh equivalent
  mutants are not analysed. Mutants of POUs no configured target owns are not analysed. Mutants
  in a METHOD or PROPERTY are skipped, with a message naming how many: the harness compares POU
  bodies (STEP 7 SCL has no methods), so they could only be ``source_generation_error`` (and so
  they never get an ``equivalent`` verdict to go stale).
* Verdicts are scoped per target (phase 6, author 2026-12-10). ``--target`` (repeatable) selects
  the mutants whose verdict in the scope of those targets is live or a stale equivalent, and
  analyses them against them only; without it, the mutants whose overall verdict is
  (:mod:`mt4plc.model.status`). A stale equivalent in another target's scope only does not count.
* Each mutant is analysed against one target per command (provisional, TODO.md): among the
  selected targets that own its POU and in whose scope it is live (for a stale equivalent: whose
  own verdict is the stale equivalent), the target whose FB is the POU, else the first (config
  order) whose FB reaches the POU through its calls. A POU none of them reaches (for example a
  helper only a METHOD or the test FB calls) gets ``source_generation_error`` against the first,
  never a verdict. The result counts for that target only: a shared POU that is equivalent for
  one target stays live overall while another target's tests can still see it, and a second
  ``verify`` analyses it against that target. A new outcome other than ``equivalent`` ends the
  stale equivalence: the target's run verdict shows again.
  See :mod:`mt4plc.plcverif.sources` for the comparison.
* A PLCverif that is missing or does not start stops the command with ``ToolFailure`` (exit 4);
  the mutants analysed before it are saved first.
* The results are appended to the session as one ``analyses`` entry. Each names its target and
  holds one hash over the sources of its job (phase 6), so that an ``equivalent`` verdict goes
  stale when any of them changes. It overrides that target's run verdict
  (:func:`mt4plc.model.status.target_verdict`).
* The counterexamples of each target form one :class:`mt4plc.plans.TestPlan` (origin
  ``plcverif``). With ``--emit-plan`` it is written to ``.mt4plc/plans/`` and recorded in the
  session like ``plan import``, ready for ``plan render``.
* Files: ``.mt4plc/work/v<NNNN>/<mutant id>/`` holds each job's sources, PLCverif's log and
  report; ``.mt4plc/work/v<NNNN>/summary.json`` the outcomes with the classifier's details.
* The command holds the run lock (provisional: long-running work in ``.mt4plc/work`` is one at a
  time); PLCverif does not use CODESYS.
* Tool paths: ``MT4PLC_PLCVERIF`` and ``MT4PLC_NUSMV`` (plan §3.1, :mod:`mt4plc.config.env`).
"""

from __future__ import annotations

import dataclasses
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from mt4plc.app.events import MUTANT_RESULT, Event, log, stage
from mt4plc.app.jobs import JOB_ERRORS, comparison, resolver
from mt4plc.app.mutants import current_state, select_targets, verdicts
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import WORK_DIR, open_workspace
from mt4plc.config.env import NUSMV, PLCVERIF, lookup
from mt4plc.errors import ToolFailure, UsageError
from mt4plc.model import AnalysisRecord, AnalysisResult, MutantStatus, PlanRecord
from mt4plc.plans import write_csv
from mt4plc.plcverif.analyse import (
    TOOL,
    CliTool,
    MutantAnalysis,
    PlcverifTool,
    analyse,
    counterexample_plan,
    failed_to_build,
)
from mt4plc.plcverif.cli import PlcverifCliError
from mt4plc.plcverif.outcomes import summarize
from mt4plc.plcverif.sources import Resolver, reaches, source_set_hash
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.config import Target
    from mt4plc.model import Mutant, Session, Verdict
    from mt4plc.plans import TestPlan

MUTANT_CHOICES = (MutantStatus.LIVE.value,)
DEFAULT_NUSMV_TIMEOUT_S = 60
PLAN_DIR = "plans"
SUMMARY_FILE = "summary.json"


@dataclass(frozen=True)
class EmittedPlan:
    target: str
    id: str
    path: str | None  # relative to the config folder; None when the plan was not written
    cases: int
    rows: int

    def to_json(self) -> dict[str, object]:
        return {
            "target": self.target,
            "id": self.id,
            "path": self.path,
            "cases": self.cases,
            "rows": self.rows,
        }


@dataclass(frozen=True)
class VerifyOutcome:
    analysis_id: str | None  # ``v<NNNN>``; None when nothing was analysed
    nusmv_timeout_s: int
    results: tuple[MutantAnalysis, ...] = ()
    counts: dict[str, int] = field(default_factory=dict)
    plans: tuple[EmittedPlan, ...] = ()
    workdir: str | None = None

    def to_json(self) -> dict[str, object]:
        return {
            "analysis": self.analysis_id,
            "nusmv_timeout_s": self.nusmv_timeout_s,
            "workdir": self.workdir,
            "counts": dict(self.counts),
            "mutants": [r.to_json() for r in self.results],
            "plans": [p.to_json() for p in self.plans],
        }


def tool_from_env(project_dir: Path, environ: Mapping[str, str] | None = None) -> CliTool:
    """The real PLCverif tool, from ``MT4PLC_PLCVERIF`` and ``MT4PLC_NUSMV``."""
    paths: list[Path] = []
    for key in (PLCVERIF, NUSMV):
        value = lookup(key, project_dir, environ)
        if value is None:
            raise ToolFailure(
                f"{key} is not set: set it in the environment or in the dotenv file "
                "(see .env.example)"
            )
        path = Path(value)
        if not path.is_file():
            raise ToolFailure(f"{key} names {value}, which is not a file")
        paths.append(path)
    return CliTool(plcverif=paths[0], nusmv=paths[1])


def _select(
    ws: Workspace, session: Session, resolve: Resolver, targets: Sequence[str]
) -> tuple[list[tuple[Mutant, Target]], int]:
    """The mutants to analyse, each with its target (see :func:`_owner`), and how many of them in
    a METHOD or PROPERTY were skipped. ``targets``: the ``--target`` names (scope).

    A mutant is taken when its verdict in scope is live or a stale ``equivalent``
    (:func:`_wanted`). Its target is chosen among the owners whose own verdict is live, as before;
    when none is (a stale equivalent), among those whose own verdict is a stale equivalent.
    """
    current = verdicts(ws, session, targets, current_state(ws, session))
    selected = select_targets(ws, targets)
    chosen: list[tuple[Mutant, Target]] = []
    skipped = 0
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, selected)
        verdict = current[mutant.id]
        if not _wanted(verdict) or not owners:
            continue
        if mutant.ref.child is not None:
            skipped += 1
        else:
            live = [t for t in owners if _is(_own(verdict, t), MutantStatus.LIVE)]
            stale = [
                t for t in owners if _is(_own(verdict, t), MutantStatus.EQUIVALENT, stale=True)
            ]
            chosen.append((mutant, _owner(mutant.pou, live or stale or owners, resolve)))
    return chosen, skipped


def _wanted(verdict: Verdict) -> bool:
    """Whether ``verify`` analyses a mutant with this verdict: live, or a stale equivalent."""
    return _is(verdict, MutantStatus.LIVE) or _is(verdict, MutantStatus.EQUIVALENT, stale=True)


def _is(verdict: Verdict | None, status: MutantStatus, *, stale: bool = False) -> bool:
    """Whether ``verdict`` has ``status`` and, with ``stale``, is stale."""
    return verdict is not None and verdict.status is status and (verdict.stale or not stale)


def _own(verdict: Verdict, target: Target) -> Verdict | None:
    """``target``'s own verdict, one of those ``verdict`` combines (``None`` if not among them)."""
    return next(
        (
            v
            for v in verdict.targets
            if v.target is not None and v.target.upper() == target.fb.upper()
        ),
        None,
    )


def _owner(pou: str, owners: Sequence[Target], resolve: Resolver) -> Target:
    """The target a mutant of ``pou`` is judged on (provisional, TODO.md phase 5).

    The target whose FB is ``pou`` itself; else the first owner (config order) whose FB reaches
    ``pou``; else the first owner, for which the source set is refused (no owner can judge it).
    """
    for target in owners:
        if target.fb.upper() == pou.upper():
            return target
    for target in owners:
        if reaches(target.fb, pou, resolve):
            return target
    return owners[0]


def _analyse_one(
    ws: Workspace,
    tool: PlcverifTool,
    mutant: Mutant,
    target: Target,
    job_dir: Path,
    nusmv_timeout_s: int,
    resolve: Resolver,
    declarations: Sequence[str],
) -> tuple[MutantAnalysis, str | None]:
    """The analysis of ``mutant`` against ``target``, and the hash over its job's sources."""
    try:
        source_set = comparison(ws.project, mutant, target.fb, resolve, declarations)
    except JOB_ERRORS as error:
        return failed_to_build(mutant.id, target.fb, str(error)), None
    analysis = analyse(
        tool, source_set, mutant_id=mutant.id, job_dir=job_dir, nusmv_timeout=nusmv_timeout_s
    )
    return analysis, source_set_hash(source_set)


def write_plan(plan: TestPlan, path: Path) -> None:
    """Write ``plan`` as a Koziolek CSV.

    SEAM (phase 5 -> phase 3): phase 3 owns the plan CSV reader/writer. This calls the writer
    ``mt4plc.plans`` has now; when phase 3's writer is merged, this is the one place to switch
    to it (TODO.md, phase 5).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(write_csv(plan.rows), encoding=ENCODING, newline="\n")


def verify_plcverif(
    config_path: Path,
    services: Services,
    *,
    mutants: str = MutantStatus.LIVE.value,
    nusmv_timeout_s: int = DEFAULT_NUSMV_TIMEOUT_S,
    emit_plan: bool = False,
    targets: Sequence[str] = (),
    tool: PlcverifTool | None = None,
) -> VerifyOutcome:
    """Analyse the selected mutants with PLCverif; ``tool`` replaces the real one (tests).

    ``targets``: the ``--target`` names (all targets when empty).
    """
    if mutants not in MUTANT_CHOICES:
        raise UsageError(
            f"--mutants: {mutants!r}: verify analyses live mutants and stale equivalents only"
        )
    if nusmv_timeout_s <= 0:
        raise UsageError("--nusmv-timeout must be a positive number of seconds")
    ws = open_workspace(config_path, services)
    # Provisional (phase 4b code review): what check and run refuse, verify refuses too.
    ws.platform.refuse_unsupported(ws.project)
    found, skipped = _select(ws, ws.load_session(), resolver(ws.project), targets)
    if skipped:
        log(
            ws.on_event,
            f"{skipped} live mutants in a METHOD or PROPERTY skipped: the PLCverif harness "
            "compares POU bodies only",
        )
    if not found:
        log(ws.on_event, f"no mutant matches --mutants {mutants}; nothing to analyse")
        return VerifyOutcome(analysis_id=None, nusmv_timeout_s=nusmv_timeout_s)
    tool = tool if tool is not None else tool_from_env(ws.config.root)
    with ws.run_lock("verify plcverif"):
        session = ws.load_session()
        resolve = resolver(ws.project)
        chosen, _ = _select(ws, session, resolve, targets)
        declarations = ws.project.declarations()  # read once: an error here loses no result
        analysis_id = f"v{len(session.analyses) + 1:04d}"
        workdir = ws.state_dir / WORK_DIR / analysis_id
        shutil.rmtree(workdir, ignore_errors=True)  # stale logs would mislead the classifier
        results: list[MutantAnalysis] = []
        sources_hash: dict[str, str | None] = {}
        failure: str | None = None
        with stage(ws.on_event, "plcverif"):
            for mutant, target in chosen:
                try:
                    result, sources_hash[mutant.id] = _analyse_one(
                        ws,
                        tool,
                        mutant,
                        target,
                        workdir / mutant.id,
                        nusmv_timeout_s,
                        resolve,
                        declarations,
                    )
                except PlcverifCliError as error:  # PLCverif missing or not starting: stop
                    failure = f"PLCverif failed on mutant {mutant.id}: {error}"
                    break
                results.append(result)
                ws.on_event(
                    Event(
                        MUTANT_RESULT,
                        {"mutant": mutant.id, "status": result.outcome, "tool": TOOL},
                    )
                )
        if not results:
            assert failure is not None  # chosen is never empty here
            raise ToolFailure(f"{failure}; nothing was analysed")
        plans, emitted = _plans(ws, results, analysis_id, emit_plan=emit_plan)
        # Without --emit-plan the plans are reported but not kept, so no analysis names them.
        plan_of = (
            {r.mutant_id: plans[r.target.upper()].id for r in results if r.rows}
            if emit_plan
            else {}
        )
        target_of = {m.id: t.fb for m, t in chosen}
        record = AnalysisRecord(
            tool=TOOL,
            nusmv_timeout_s=float(nusmv_timeout_s),
            results={
                r.mutant_id: AnalysisResult(
                    outcome=r.outcome,
                    runtime_s=r.runtime_s,
                    plan=plan_of.get(r.mutant_id),
                    target=target_of[r.mutant_id],
                    sources_hash=sources_hash[r.mutant_id],
                )
                for r in results
            },
        )
        records = [_plan_record(e, plans) for e in emitted if e.path is not None]

        def add(current: Session) -> Session:
            for plan_record in records:
                known = current.plan(plan_record.id)
                rendered = None if known is None else known.rendered
                current = current.with_plan(dataclasses.replace(plan_record, rendered=rendered))
            return current.with_analysis(record)

        ws.update_session(add)
        items = [
            {
                **r.to_json(),
                "status": "equivalent" if r.outcome == "equivalent" else "live",
                "nusmv_timeout_s": nusmv_timeout_s,
            }
            for r in results
        ]
        workdir.mkdir(parents=True, exist_ok=True)
        (workdir / SUMMARY_FILE).write_text(
            json.dumps(items, indent=2) + "\n",
            encoding=ENCODING,  # pragma: no mutate - json.dumps escapes non-ASCII: text is ASCII
            newline="\n",
        )
    if failure is not None:
        raise ToolFailure(
            f"{failure}; the {len(results)} mutants analysed before it are saved as {analysis_id}"
        )
    counts = {k: v for k, v in summarize(items).items() if v}
    return VerifyOutcome(
        analysis_id=analysis_id,
        nusmv_timeout_s=nusmv_timeout_s,
        results=tuple(results),
        counts=counts,
        plans=tuple(emitted),
        workdir=workdir.relative_to(ws.config.root).as_posix(),
    )


def _plans(
    ws: Workspace, results: Sequence[MutantAnalysis], analysis_id: str, *, emit_plan: bool
) -> tuple[dict[str, TestPlan], list[EmittedPlan]]:
    """The counterexample plan of each target (in config order); written with ``emit_plan``.

    The plans are keyed by the upper-case FB name: a result names its target as the project
    spells it, the config may spell it in another case (ST names are case-insensitive).
    """
    plans: dict[str, TestPlan] = {}
    emitted: list[EmittedPlan] = []
    for target in ws.config.targets:
        key = target.fb.upper()
        mine = [r for r in results if r.target.upper() == key]
        plan = counterexample_plan(mine, {"source": TOOL, "job": analysis_id})
        if plan is None:
            continue
        plans[key] = plan
        path: str | None = None
        if emit_plan:
            file = ws.state_dir / PLAN_DIR / f"{target.fb}_plcverif_{plan.short_id}.csv"
            write_plan(plan, file)
            path = file.relative_to(ws.config.root).as_posix()
        emitted.append(EmittedPlan(target.fb, plan.id, path, len(plan.cases), len(plan.rows)))
    return plans, emitted


def _plan_record(emitted: EmittedPlan, plans: Mapping[str, TestPlan]) -> PlanRecord:
    assert emitted.path is not None  # only written plans are recorded
    plan = plans[emitted.target.upper()]
    return PlanRecord(id=plan.id, path=emitted.path, target=plan.target, origin=dict(plan.origin))
