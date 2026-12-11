"""``verify plcverif`` (plan §3.5, §3.6): PLCverif equivalence checks of a selection of mutants.

* ``--mutants`` takes only ``live`` (author, 2026-12-10): the mutants whose derived status is
  live (excluded, obsolete, equivalent and never-run mutants have other statuses). Mutants of POUs
  no configured target owns are not analysed. Mutants in a METHOD or PROPERTY are skipped, with a
  message naming how many: the harness compares POU bodies (STEP 7 SCL has no methods), so they
  could only be ``source_generation_error``.
* Each mutant is analysed against one target that owns its POU (provisional, TODO.md): the
  target whose FB is the POU, else the first owner whose FB reaches the POU through its calls.
  A POU no owner reaches (for example a helper only a METHOD or the test FB calls) gets
  ``source_generation_error``, never a verdict. A shared POU is judged on that one target only;
  see :mod:`mt4plc.plcverif.sources` for the comparison.
* A PLCverif that is missing or does not start stops the command with ``ToolFailure`` (exit 4);
  the mutants analysed before it are saved first.
* The results are appended to the session as one ``analyses`` entry, with the hash of each
  analysed POU so that the verdict goes stale when the POU changes. An ``equivalent`` verdict
  overrides the run verdict (:func:`mt4plc.model.status.derive`).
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
from mt4plc.app.mutants import verdicts
from mt4plc.app.selection import owners_of
from mt4plc.app.workspace import WORK_DIR, open_workspace
from mt4plc.config.env import NUSMV, PLCVERIF, lookup
from mt4plc.errors import ToolFailure, UsageError
from mt4plc.model import AnalysisRecord, AnalysisResult, MutantStatus, PlanRecord
from mt4plc.mutation import MutationMismatch
from mt4plc.plans import write_csv
from mt4plc.platforms.base import ResolveError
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
from mt4plc.plcverif.sources import (
    Resolver,
    SourceSetError,
    comparison_set,
    mutated_pou_text,
    reaches,
)
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.config import Target
    from mt4plc.model import Mutant, Session
    from mt4plc.plans import TestPlan
    from mt4plc.platforms.base import Project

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
    ws: Workspace, session: Session, resolve: Resolver
) -> tuple[list[tuple[Mutant, Target]], int]:
    """The live mutants to analyse, each with its target (see :func:`_owner`), and how many live
    mutants in a METHOD or PROPERTY were skipped.
    """
    current = verdicts(ws, session)
    chosen: list[tuple[Mutant, Target]] = []
    skipped = 0
    for mutant in session.mutants:
        owners = owners_of(mutant.pou, ws.config.targets)
        if current[mutant.id].status is not MutantStatus.LIVE or not owners:
            continue
        if mutant.ref.child is not None:
            skipped += 1
        else:
            chosen.append((mutant, _owner(mutant.pou, owners, resolve)))
    return chosen, skipped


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


def _resolver(project: Project) -> Resolver:
    cache: dict[str, tuple[str, str] | None] = {}  # by the name as asked (sources asks upper case)

    def resolve(name: str) -> tuple[str, str] | None:
        if name not in cache:
            try:
                ref = project.resolve(name)
            except ResolveError:
                cache[name] = None
            else:
                cache[name] = (ref.pou, project.read(ref).pou_text())
        return cache[name]

    return resolve


def _analyse_one(
    ws: Workspace,
    tool: PlcverifTool,
    mutant: Mutant,
    target: Target,
    job_dir: Path,
    nusmv_timeout_s: int,
    resolve: Resolver,
    declarations: Sequence[str],
) -> MutantAnalysis:
    try:
        source = ws.project.read(mutant.ref)
        source_set = comparison_set(
            target=target.fb,
            mutated_pou=mutant.pou,
            mutated_text=mutated_pou_text(source, mutant),
            mutant_id=mutant.id,
            resolve=resolve,
            declarations=declarations,
        )
    except (MutationMismatch, ResolveError, SourceSetError) as error:
        return failed_to_build(mutant.id, target.fb, str(error))
    return analyse(
        tool, source_set, mutant_id=mutant.id, job_dir=job_dir, nusmv_timeout=nusmv_timeout_s
    )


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
    tool: PlcverifTool | None = None,
) -> VerifyOutcome:
    """Analyse the selected mutants with PLCverif; ``tool`` replaces the real one (tests)."""
    if mutants not in MUTANT_CHOICES:
        raise UsageError(f"--mutants: {mutants!r}: verify analyses live mutants only")
    if nusmv_timeout_s <= 0:
        raise UsageError("--nusmv-timeout must be a positive number of seconds")
    ws = open_workspace(config_path, services)
    # Provisional (phase 4b code review): what check and run refuse, verify refuses too.
    ws.platform.refuse_unsupported(ws.project)
    found, skipped = _select(ws, ws.load_session(), _resolver(ws.project))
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
        resolve = _resolver(ws.project)
        chosen, _ = _select(ws, session, resolve)
        declarations = ws.project.declarations()  # read once: an error here loses no result
        analysis_id = f"v{len(session.analyses) + 1:04d}"
        workdir = ws.state_dir / WORK_DIR / analysis_id
        shutil.rmtree(workdir, ignore_errors=True)  # stale logs would mislead the classifier
        results: list[MutantAnalysis] = []
        failure: str | None = None
        with stage(ws.on_event, "plcverif"):
            for mutant, target in chosen:
                try:
                    result = _analyse_one(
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
        hashes = ws.current_hashes(m.pou for m, _ in chosen)
        pou_of = {m.id: m.pou for m, _ in chosen}
        record = AnalysisRecord(
            tool=TOOL,
            nusmv_timeout_s=float(nusmv_timeout_s),
            results={
                r.mutant_id: AnalysisResult(
                    outcome=r.outcome,
                    runtime_s=r.runtime_s,
                    plan=plan_of.get(r.mutant_id),
                    pou_hash=hashes.get(pou_of[r.mutant_id]),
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
