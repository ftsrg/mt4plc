"""The ``codesys`` runner: ``check``, ``prepare`` and ``execute`` (plan §3.3, §3.3a, §3.3b).

The steps are the old tool's, on the copied modules; the order, the files and the decisions are
the glue here. Every step that drives a tool goes through a :class:`Backend`, so that the glue is
tested with a fake one; :class:`ToolBackend` is the real one (c4-cli, CODESYS 3.5, the virtual PLC).

``check(suites)``:

1. *compile*: copy the project to a short work folder (the user's sources are never written),
   restore its libraries when the copy has no library cache, and compile it with c4-cli.
2. *build*: materialize it as a CODESYS 3.5 project in one Script Engine pass and build it; the
   object inventory comes from ``get_children`` there.
   Steps 1-2 depend only on the sources, so they run once per source hash and process: a later
   check reuses them (and does not count their time again).
3. *baseline* (unless ``baseline=False``): one harness with every suite and no mutants (each
   target's interface, wrapper and shadow suite, one ``MUT_RUNNER``, as in a run) is compiled with
   c4-cli, materialized and built (*harness*), the virtual PLC is restarted (*restart*) and the
   unmutated tests run once (*baseline*, for ``timeout_s`` rounded up to whole seconds;
   :data:`DEFAULT_RUN_S` without one: ``check --timeout``). This also shows, before any
   run, that the harness works for every target (phase 4b: one harness for all targets).
   A runtime fault of the PLC here (the exception state) is a failed baseline
   (``baseline_ok=False``), not a tool error; a PLC that did not answer in time is a
   :class:`ToolFailure` (no baseline result).

``check`` and ``prepare`` refuse a project with a GVL or a non-alias DUT
(:func:`refuse_unbuilt`, exit 5): the CODESYS 3.5 build does not carry them yet.

``prepare(run)``: copy, add the harness of every suite with its mutants, run the c4-cli gate; the
mutants it reports are ``compile_error`` and the harness is generated again without them, until it
compiles. A harness that cannot be generated (``Codesys4MutationError``, e.g. a function block
helper the target never declares) is a :class:`ToolFailure`. Then materialize and build.
``execute``: restart the virtual PLC, run ``MUT_RUNNER`` for ``run.timeout_s`` (rounded up to
whole seconds; :data:`DEFAULT_RUN_S` without one), read the xUnit report. A run in which a mutant
or a baseline suite has no complete result in the report fails as a whole (:class:`ToolFailure`,
plan: a run that cannot complete fails); the message names ``run --timeout``, as a check's
baseline without a result names ``check --timeout`` (phase 4b code review). A runtime fault of
the PLC (the exception state) is a :class:`ToolFailure` that names the state and says how to
exclude the faulting mutant (release 1: no bisection); a PLC that did not answer in time is a
:class:`ToolFailure` that blames no mutant.

Every CODESYS step holds the machine-wide CODESYS lock (:mod:`.lock`); while another process
holds it, one "waiting for the CODESYS lock" line goes to stderr. Work folders are short
(``%LOCALAPPDATA%\\mt4plc\\w\\<key>``) because CODESYS 3.5 does not take long paths; the
logs of a run replace the contents of the run's ``workdir`` when it ends.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
import os
import shutil
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from mt4plc.errors import PlatformNotSupported, ToolFailure, UsageError
from mt4plc.model import CheckRecord
from mt4plc.platforms.base import PreparedRun, RunResult, require_check
from mt4plc.platforms.codesys.harness import (
    Codesys4MutationError,
    copy_native_project,
    generate_native_artifacts,
    schedule_runner,
    write_runner,
)
from mt4plc.platforms.codesys.layout import discover_codesys4_project, to_extended_path
from mt4plc.platforms.codesys.lock import codesys_lock
from mt4plc.platforms.codesys.outcomes import (
    NO_BASELINE_RESULT,
    Evaluation,
    RunTarget,
    diagnostics,
    evaluate,
    gate_errors,
)
from mt4plc.platforms.codesys.project import CodesysProject
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from mt4plc.config.schema import Target
    from mt4plc.model import Mutant
    from mt4plc.platforms.base import (
        Project,
        RenderedTests,
        RunPlan,
        Suite,
    )

LOCK_WAIT_S = 3600.0
GATE_ATTEMPTS = 5
PROJECT_NAME = "p.fbsdev"
APPLICATION = "Application.iecapp^"
PROJECT35 = "p35/p.project"
RESULT = "counit.xml"
MESSAGES = "codesys_messages.log"
RUNTIME_FAULT = "RUNTIME ERROR"
OPERATING_STATE = "OperatingState:"
EXCEPTION_STATE = 32  # the bit of OperatingState that the run job reads as the exception state
DEFAULT_RUN_S = 60  # how long the PLC runs the tests without --timeout (the run job's old loop)
EXCLUDE_REASON = "PLC runtime fault"
# Objects the CODESYS 3.5 build does not carry yet (author decision 2026-12-10): check and run
# refuse a project that holds one (TODO.md, phase 4b). An alias (*.alias) is carried.
NOT_BUILT = (".gvl", ".enum", ".struct", ".union")
# What a message lists at most (the rest is in the log or report it names).
MAX_COMPILE_MESSAGES = 20  # c4-cli diagnostics in a check record
SHOWN_UNMAPPED = 5  # gate diagnostics that are in no mutant
SHOWN_MISSING = 10  # mutants without a complete result
TIMING_DECIMALS = 3  # stage timings are kept to the millisecond


@dataclass(frozen=True)
class Compiled:
    ok: bool
    output: str  # c4-cli stdout and stderr
    log: Path


class Backend(Protocol):
    """The tool steps (one implementation drives the real tools)."""

    def restore(self, project_root: Path, log: Path) -> None:
        """Restore the libraries of the project (c4-cli ``library restore``)."""
        ...

    def compile(self, project_root: Path, out: Path, log: Path) -> Compiled:
        """Compile the application with c4-cli."""
        ...

    def materialize(self, project_root: Path, project35: Path, logs: Path) -> tuple[str, ...]:
        """Materialize as CODESYS 3.5 and build; the object inventory. Raises ToolFailure."""
        ...

    def restart_plc(self) -> None:
        """Restart the virtual PLC service (plan §3.3b). Raises ToolFailure."""
        ...

    def execute(self, project35: Path, result: Path, messages: Path, run_s: int) -> None:
        """Download, run ``MUT_RUNNER`` for ``run_s`` seconds, upload the xUnit report.

        Raises ToolFailure.
        """
        ...

    def versions(self, compiled: Compiled) -> dict[str, str]:
        """Tool versions for the check record."""
        ...


@dataclass(frozen=True)
class _Original:
    """Steps 1-2 of ``check``, shared by the targets of one source state."""

    folder: Path  # holds PROJECT_NAME (the compiled copy, with its library cache)
    ok: bool
    messages: tuple[str, ...]
    inventory: tuple[str, ...]
    versions: Mapping[str, str]


@dataclass(frozen=True)
class _State:
    """What ``execute`` needs from ``prepare``."""

    folder: Path
    project35: Path
    targets: tuple[RunTarget, ...]
    timings_s: Mapping[str, float]


def work_root(environ: Mapping[str, str]) -> Path:
    """The short folder for build trees: ``%LOCALAPPDATA%\\mt4plc\\w``."""
    base = environ.get("LOCALAPPDATA")
    return (Path(base) if base else Path.home() / ".local" / "state") / "mt4plc" / "w"


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:10]


def _fresh(folder: Path) -> Path:
    if folder.exists():
        shutil.rmtree(to_extended_path(folder))
    folder.mkdir(parents=True)
    return folder


def _codesys_project(project: Project) -> CodesysProject:
    if not isinstance(project, CodesysProject):
        raise TypeError(f"the codesys runner needs a CODESYS project, not {type(project).__name__}")
    return project


def refuse_unbuilt(project: Project) -> None:
    """Raise :class:`PlatformNotSupported` (exit 5) if the project holds a GVL or a non-alias DUT.

    The CODESYS 3.5 build (materialize) does not carry these objects yet, so a check or run of
    such a project cannot work; reading it, its source hash and ``mutants generate`` can.
    ``verify`` refuses it too (``Platform.refuse_unsupported``, phase 4b code review,
    provisional): PLCverif would get the GVL and DUT texts with their CODESYS 4 attributes.
    """
    codesys = _codesys_project(project)
    found = [path for path in sorted(codesys.files) if path.lower().endswith(NOT_BUILT)]
    if found:
        raise PlatformNotSupported(
            f"{codesys.root} holds objects that the CODESYS 3.5 build does not carry yet: "
            f"{', '.join(found)} (GVLs *.gvl and DUTs *.enum, *.struct, *.union); check, run "
            "and verify refuse such a project for now, reading it and `mutants generate` do not"
        )


def _write_rendered(project_root: Path, rendered: RenderedTests | None) -> None:
    """Rendered test files, by their path relative to the project folder (provisional)."""
    if rendered is None:
        return
    for relative, text in rendered.files.items():
        path = to_extended_path(project_root / relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding=ENCODING)


def _suite_mutants(
    run: RunPlan, test_fb: str, target: Target, excluded: set[str]
) -> tuple[list[Mutant], list[tuple[str, list[Mutant]]]]:
    """The mutants a suite evaluates: in its FB, and per helper (in ``mutate_helpers`` order)."""
    own: list[Mutant] = []
    helpers: dict[str, list[Mutant]] = {}
    for mutant in run.mutants:
        if mutant.id in excluded or test_fb not in run.evaluators.get(mutant.id, ()):
            continue
        if mutant.pou.upper() == target.fb.upper():
            own.append(mutant)
        else:
            helpers.setdefault(mutant.pou, []).append(mutant)
    order = {name.upper(): index for index, name in enumerate(target.mutate_helpers)}
    grouped = sorted(helpers.items(), key=lambda item: order.get(item[0].upper(), len(order)))
    return own, grouped


class CodesysRunner:
    def __init__(
        self,
        backend: Callable[[CodesysProject], Backend],
        *,
        environ: Mapping[str, str] | None = None,
        lock: Callable[[str], AbstractContextManager[None]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._backend_for = backend
        self._environ = environ
        self._lock = lock or (
            lambda label: codesys_lock(label, wait_s=LOCK_WAIT_S, on_wait=tell_waiting)
        )
        self._clock = clock
        self._originals: dict[str, _Original] = {}

    # ------------------------------------------------------------------ helpers
    @property
    def _env(self) -> Mapping[str, str]:
        return os.environ if self._environ is None else self._environ

    def _timed(self, timings: dict[str, float], stage: str) -> _Timer:
        return _Timer(timings, stage, self._clock)

    def _copy(self, project: CodesysProject, dest: Path, backend: Backend, logs: Path) -> Path:
        """A copy of the user's project at ``dest`` with its libraries restored."""
        root = copy_native_project(discover_codesys4_project(project.root), dest)
        if not to_extended_path(root / ".library-cache").is_dir():
            backend.restore(root, logs / "c4cli_restore.log")
        return root

    def _original(
        self, project: CodesysProject, backend: Backend, timings: dict[str, float]
    ) -> _Original:
        source_hash = project.source_hash()
        if source_hash in self._originals:
            return self._originals[source_hash]
        folder = _fresh(work_root(self._env) / f"c{_key(source_hash)}")
        stages: dict[str, float] = {}
        with self._timed(stages, "compile"):
            root = self._copy(project, folder / PROJECT_NAME, backend, folder)
            compiled = backend.compile(root, folder / "out", folder / "c4cli_compile.log")
        versions = backend.versions(compiled)
        if not compiled.ok:
            original = _Original(folder, False, _compile_messages(compiled), (), versions)
        else:
            with self._timed(stages, "build"):
                inventory = backend.materialize(root, folder / PROJECT35, folder)
            original = _Original(folder, True, (), inventory, versions)
        self._originals[source_hash] = original
        timings.update(stages)
        return original

    # ------------------------------------------------------------------ Runner protocol
    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = True,
        timeout_s: float | None = None,
    ) -> CheckRecord:
        codesys = _codesys_project(project)
        refuse_unbuilt(codesys)
        backend = self._backend_for(codesys)
        timings: dict[str, float] = {}
        names = " ".join(suite.target.fb for suite in suites)
        with self._lock(f"mt4plc check {names}"):
            original = self._original(codesys, backend, timings)
            record = CheckRecord(
                source_hash=codesys.source_hash(),
                ok=original.ok,
                baseline_ok=None,
                inventory=original.inventory,
                timings_s=timings,
                versions=dict(original.versions),
                messages=original.messages,
            )
            if not original.ok or not baseline:
                return record
            run_s = run_seconds(timeout_s)
            return self._baseline(backend, suites, names, original, record, timings, run_s)

    def _baseline(
        self,
        backend: Backend,
        suites: Sequence[Suite],
        names: str,
        original: _Original,
        record: CheckRecord,
        timings: dict[str, float],
        run_s: int,
    ) -> CheckRecord:
        """One harness with every target's baseline suite: one build and one PLC run (phase 4b)."""
        folder = _fresh(original.folder / f"t{_key(names)}")
        with self._timed(timings, "harness"):
            root = copy_native_project(
                discover_codesys4_project(original.folder / PROJECT_NAME), folder / PROJECT_NAME
            )
            for suite in suites:
                _write_rendered(root, suite.tests.rendered)
            layout = discover_codesys4_project(root)
            generated = [
                generate_native_artifacts(layout, root, s.target.fb, s.tests.test_fb, [])
                for s in suites
            ]
            write_runner(root, generated)
            schedule_runner(root)
            compiled = backend.compile(root, folder / "out", folder / "c4cli_harness.log")
            if not compiled.ok:
                messages = ("the test harness does not compile:", *_compile_messages(compiled))
                return dataclasses.replace(record, ok=False, messages=messages)
            backend.materialize(root, folder / PROJECT35, folder)
        with self._timed(timings, "restart"):
            backend.restart_plc()
        with self._timed(timings, "baseline"):
            backend.execute(folder / PROJECT35, folder / RESULT, folder / MESSAGES, run_s)
        fault = _runtime_fault(folder / MESSAGES, folder / MESSAGES)
        if fault is not None:
            message = f"{fault}; see {folder / MESSAGES}"
            return dataclasses.replace(record, baseline_ok=False, messages=(message,))
        evaluation = evaluate(folder / RESULT, [RunTarget(s.tests.test_fb, ()) for s in suites])
        test_fbs = [s.tests.test_fb for s in suites]  # one per target (config rule 3)
        messages = tuple(
            _no_baseline_result(fb, run_s, "check")
            if fb in evaluation.no_baseline
            else f"{fb}: {', '.join(evaluation.failures[fb])}"
            for fb in test_fbs
            if not evaluation.baseline[fb]
        )
        passed = all(evaluation.baseline[fb] for fb in test_fbs)
        return dataclasses.replace(record, baseline_ok=passed, messages=messages)

    def prepare(self, run: RunPlan) -> PreparedRun:
        require_check(run)

        codesys = _codesys_project(run.project)
        refuse_unbuilt(codesys)
        backend = self._backend_for(codesys)
        timings: dict[str, float] = {}
        folder = _fresh(work_root(self._env) / f"r{_key(str(run.workdir.resolve()))}")
        compile_errors: dict[str, str] = {}
        known = {m.id for m in run.mutants}
        with self._lock(f"mt4plc prepare {run.workdir.name}"):
            with self._timed(timings, "copy"):
                pristine = self._copy(codesys, folder / "pristine.fbsdev", backend, folder)
                for suite in run.suites:
                    _write_rendered(pristine, suite.tests.rendered)
            for attempt in range(1, GATE_ATTEMPTS + 1):
                with self._timed(timings, "gate"):
                    root, targets = self._harness(run, pristine, folder, attempt, compile_errors)
                    compiled = backend.compile(
                        root, folder / "out", folder / f"c4cli_gate_{attempt}.log"
                    )
                if compiled.ok:
                    break
                failing, unmapped = gate_errors(compiled.output)
                if unmapped or not failing or not set(failing) <= known - set(compile_errors):
                    shown = "; ".join(unmapped[:SHOWN_UNMAPPED])
                    raise ToolFailure(
                        "the generated harness does not compile for reasons that are not "
                        f"mutants ({shown or 'no mutant diagnostics'}); see {compiled.log}"
                    )
                for mutant_id in sorted(failing):
                    compile_errors[mutant_id] = "; ".join(failing[mutant_id])
            else:
                raise ToolFailure(
                    f"the harness still does not compile after {GATE_ATTEMPTS} attempts; "
                    f"see {compiled.log}"
                )
            with self._timed(timings, "build"):
                backend.materialize(root, folder / PROJECT35, folder)
        state = _State(folder, folder / PROJECT35, targets, timings)
        return PreparedRun(run, compile_errors, state)

    def _harness(
        self,
        run: RunPlan,
        pristine: Path,
        folder: Path,
        attempt: int,
        excluded: Mapping[str, str],
    ) -> tuple[Path, tuple[RunTarget, ...]]:
        """A fresh copy of ``pristine`` with the harness of every suite (``excluded`` left out)."""
        dest = folder / f"g{attempt}.fbsdev"  # folder is fresh: attempts never share a copy
        root = copy_native_project(discover_codesys4_project(pristine), dest)
        layout = discover_codesys4_project(root)
        generated = []
        targets = []
        skip = set(excluded)
        for suite in run.suites:
            own, helpers = _suite_mutants(run, suite.tests.test_fb, suite.target, skip)
            try:
                generated.append(
                    generate_native_artifacts(
                        layout, root, suite.target.fb, suite.tests.test_fb, own, helpers
                    )
                )
            except Codesys4MutationError as error:
                raise ToolFailure(
                    f"the mutation harness for {suite.target.fb} cannot be generated: {error}"
                ) from None
            targets.append(RunTarget(suite.tests.test_fb, generated[-1].mutant_ids))
        write_runner(root, generated)
        schedule_runner(root)
        return root, tuple(targets)

    def execute(self, prepared: PreparedRun) -> RunResult:
        state = prepared.state
        if not isinstance(state, _State):
            raise UsageError("execute needs a run prepared by the codesys runner")
        run = prepared.run
        codesys = _codesys_project(run.project)
        backend = self._backend_for(codesys)
        timings = dict(state.timings_s)
        try:
            with self._lock(f"mt4plc execute {run.workdir.name}"):
                with self._timed(timings, "restart"):
                    backend.restart_plc()
                with self._timed(timings, "execute"):
                    backend.execute(
                        state.project35,
                        state.folder / RESULT,
                        state.folder / MESSAGES,
                        run_seconds(run.timeout_s),
                    )
            fault = _runtime_fault(state.folder / MESSAGES, run.workdir / MESSAGES)
            if fault is not None:  # the run job then reports no tests
                raise ToolFailure(_fault_advice(fault, prepared))
            evaluation = evaluate(state.folder / RESULT, state.targets)
        finally:
            _keep_logs(state.folder, run.workdir)
        if evaluation.missing or evaluation.no_baseline:
            raise ToolFailure(_incomplete(evaluation, run_seconds(run.timeout_s), run.workdir))
        return RunResult(evaluation.baseline, evaluation.results, timings)


def _no_baseline_result(test_fb: str, run_s: int, command: str) -> str:
    """Why ``test_fb`` has no baseline result, with the option that gives the tests more time."""
    return (
        f"{test_fb}: {NO_BASELINE_RESULT} within {run_s} s; if the tests need longer, raise it "
        f"with `mt4plc {command} --timeout SECONDS`"
    )


def _incomplete(evaluation: Evaluation, run_s: int, workdir: Path) -> str:
    """The message of a run whose report lacks suites: what is missing, and ``run --timeout``."""
    parts = []
    if evaluation.missing:
        shown = ", ".join(evaluation.missing[:SHOWN_MISSING])
        hidden = len(evaluation.missing) - SHOWN_MISSING
        more = f" and {hidden} more" if hidden > 0 else ""
        parts.append(f"no complete result for {len(evaluation.missing)} mutant(s) ({shown}{more})")
    if evaluation.no_baseline:
        parts.append(f"{NO_BASELINE_RESULT} of {', '.join(evaluation.no_baseline)}")
    return (
        f"the test report has {' and '.join(parts)}; the run cannot be completed within "
        f"{run_s} s; if the tests need longer, raise it with `mt4plc run --timeout SECONDS`; "
        f"see {workdir / RESULT}"
    )


def _compile_messages(compiled: Compiled) -> tuple[str, ...]:
    found = [str(diagnostic) for diagnostic in diagnostics(compiled.output)]
    return (*found[:MAX_COMPILE_MESSAGES], f"c4-cli log: {compiled.log}")


def run_seconds(timeout_s: float | None) -> int:
    """How long the PLC runs the tests: ``--timeout`` rounded up, :data:`DEFAULT_RUN_S` without."""
    return DEFAULT_RUN_S if timeout_s is None else math.ceil(timeout_s)


def _operating_state(lines: Sequence[str]) -> int | None:
    """The PLC's operating state the run job recorded, if it is a number."""
    for line in lines:
        if line.startswith(OPERATING_STATE):
            value = line.removeprefix(OPERATING_STATE).strip()
            return int(value) if value.isdigit() else None
    return None


def _runtime_fault(messages: Path, shown: Path) -> str | None:
    """The runtime fault the run job recorded in ``messages``, or ``None`` if there was none.

    The run job writes a ``RUNTIME ERROR`` line (and reports no tests) when the application went
    into the exception state, and also when an online call timed out while the PLC was in any
    other nonzero state. Only the first is a runtime fault, caused by the tests or a mutant: bit
    32 of the recorded ``OperatingState`` is set (author decision 2026-12-10; phase 4b code
    review). Otherwise the PLC did not answer in time, which blames neither: a
    :class:`ToolFailure` that records nothing. Without a readable state mt4plc cannot tell the
    two apart and fails the same way (provisional). ``shown`` is the log the messages name.
    """
    if not messages.is_file():
        return None
    lines = messages.read_text(encoding=ENCODING, errors="replace").splitlines()
    details = [line for line in lines if line.startswith(RUNTIME_FAULT)]
    if not details:
        return None
    detail = details[0].removeprefix(RUNTIME_FAULT).lstrip(":").strip()
    state = _operating_state(lines)
    if state is None:
        raise ToolFailure(
            f"the PLC run job reported an error and recorded no readable operating state "
            f"({detail}); mt4plc cannot tell a runtime fault of the tests or a mutant from a PLC "
            f"that did not answer in time; run again; see {shown}"
        )
    if not state & EXCEPTION_STATE:
        raise ToolFailure(
            f"the PLC did not answer in time (OperatingState {state}): {detail}; this is not "
            f"caused by the tests or a mutant; run again; see {shown}"
        )
    return f"the PLC application went into the exception state (OperatingState {state}): {detail}"


def _fault_advice(fault: str, prepared: PreparedRun) -> str:
    """The message of a run that faulted: the fault, the mutant to exclude, the log."""
    run = prepared.run
    ran = [m.id for m in run.mutants if m.id not in prepared.compile_errors]
    command = 'mt4plc mutants exclude {} --reason "' + EXCLUDE_REASON + '"'
    if not ran:
        advice = "no mutant ran, so the unmutated tests fault; fix them, then `mt4plc check`"
    elif len(ran) == 1:
        advice = f"mutant {ran[0]} causes it; exclude it with `{command.format(ran[0])}`"
    else:
        advice = (
            f"one of the {len(ran)} mutants in this run causes it; find it with runs of single "
            f"mutants (`mt4plc run --mutant ID`), then exclude it with `{command.format('ID')}`"
        )
    return f"{fault}; {advice}; see {run.workdir / MESSAGES}"


def tell_waiting(message: str) -> None:
    """Say once on stderr that mt4plc waits for the CODESYS lock (``message`` names the holder)."""
    print(f"mt4plc: {message}", file=sys.stderr, flush=True)


def _keep_logs(folder: Path, workdir: Path) -> None:
    """Copy the logs and the xUnit report of a run into its ``workdir``, replacing what it held.

    An earlier attempt of the same run may have left logs there; they would mix with these.
    """
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix in {".log", ".xml", ".txt"}:
            shutil.copy2(path, workdir / path.name)


@dataclass
class _Timer(AbstractContextManager["_Timer"]):
    timings: dict[str, float]
    stage: str
    clock: Callable[[], float]
    started: float = field(default=0.0)

    def __enter__(self) -> _Timer:
        self.started = self.clock()
        return self

    def __exit__(self, *exc: object) -> None:
        elapsed = self.clock() - self.started
        total = self.timings.get(self.stage, 0.0) + elapsed
        self.timings[self.stage] = round(total, TIMING_DECIMALS)
