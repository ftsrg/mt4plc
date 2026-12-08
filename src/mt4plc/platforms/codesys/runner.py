"""The ``codesys`` runner: ``check``, ``prepare`` and ``execute`` (plan §3.3, §3.3a, §3.3b).

The steps are the old tool's, on the copied modules; the order, the files and the decisions are
the glue here. Every step that drives a tool goes through a :class:`Backend`, so that the glue is
tested with a fake one; :class:`ToolBackend` is the real one (c4-cli, CODESYS 3.5, the virtual PLC).

``check(target)``:

1. *compile*: copy the project to a short work folder (the user's sources are never written),
   restore its libraries when the copy has no library cache, and compile it with c4-cli.
2. *build*: materialize it as a CODESYS 3.5 project in one Script Engine pass and build it; the
   object inventory comes from ``get_children`` there.
   Steps 1-2 depend only on the sources, so they run once per source hash and process: the next
   target's check reuses them (and does not count their time again).
3. *baseline* (unless ``baseline=False``): the harness of this target with no mutants (interface,
   wrapper, shadow suite and ``MUT_RUNNER``, as in a run) is compiled with c4-cli, materialized and
   built (*harness*), the virtual PLC is restarted (*restart*) and the unmutated tests run
   (*baseline*). This also shows, before any run, that the harness works for the target.

``prepare(run)``: copy, add the harness of every suite with its mutants, run the c4-cli gate; the
mutants it reports are ``compile_error`` and the harness is generated again without them, until it
compiles. Then materialize and build. ``execute``: restart the virtual PLC, run ``MUT_RUNNER``,
read the xUnit report.

Every CODESYS step holds the machine-wide CODESYS lock (:mod:`.lock`). Work folders are short
(``%LOCALAPPDATA%\\mt4plc\\w\\<key>``) because CODESYS 3.5 does not take long paths; the
logs of a run are copied into the run's ``workdir`` when it ends.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from mt4plc.config.env import load_env
from mt4plc.errors import ToolFailure, UsageError
from mt4plc.model import CheckRecord
from mt4plc.platforms.base import PreparedRun, RunResult, require_check
from mt4plc.platforms.codesys.c4cli import Codesys4Cli, Codesys4CliError
from mt4plc.platforms.codesys.harness import (
    copy_native_project,
    generate_native_artifacts,
    schedule_runner,
    write_runner,
)
from mt4plc.platforms.codesys.layout import discover_codesys4_project, to_extended_path
from mt4plc.platforms.codesys.lock import codesys_lock
from mt4plc.platforms.codesys.materializer import Codesys4Materializer
from mt4plc.platforms.codesys.outcomes import (
    RunTarget,
    code_generator,
    diagnostics,
    evaluate,
    gate_errors,
    inventory,
)
from mt4plc.platforms.codesys.plcservice import PlcService
from mt4plc.platforms.codesys.project import CodesysProject
from mt4plc.platforms.codesys.scriptengine import Codesys35Adapter
from mt4plc.platforms.codesys.tools import codesys_tools

if TYPE_CHECKING:
    from mt4plc.config.schema import Target
    from mt4plc.model import Mutant
    from mt4plc.platforms.base import (
        Project,
        RenderedTests,
        RunPlan,
        TestRef,
    )

LOCK_WAIT_S = 3600.0
GATE_ATTEMPTS = 5
PROJECT_NAME = "p.fbsdev"
APPLICATION = "Application.iecapp^"
PROJECT35 = "p35/p.project"
RESULT = "counit.xml"
MESSAGES = "codesys_messages.log"
RUNTIME_FAULT = "RUNTIME ERROR"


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

    def execute(self, project35: Path, result: Path, messages: Path) -> None:
        """Download, run ``MUT_RUNNER`` and upload the xUnit report. Raises ToolFailure."""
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
    timings_s: Mapping[str, float]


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


def _write_rendered(project_root: Path, rendered: RenderedTests | None) -> None:
    """Rendered test files, by their path relative to the project folder (provisional)."""
    if rendered is None:
        return
    for relative, text in rendered.files.items():
        path = to_extended_path(project_root / relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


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
        backend: Callable[[CodesysProject], Backend] | None = None,
        *,
        environ: Mapping[str, str] | None = None,
        lock: Callable[[str], AbstractContextManager[None]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._backend_for = backend or tool_backend
        self._environ = environ
        self._lock = lock or (lambda label: codesys_lock(label, wait_s=LOCK_WAIT_S))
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
            original = _Original(folder, False, _compile_messages(compiled), (), versions, stages)
        else:
            with self._timed(stages, "build"):
                inventory = backend.materialize(root, folder / PROJECT35, folder)
            original = _Original(folder, True, (), inventory, versions, stages)
        self._originals[source_hash] = original
        timings.update(stages)
        return original

    # ------------------------------------------------------------------ Runner protocol
    def check(
        self, target: Target, tests: TestRef, project: Project, *, baseline: bool = True
    ) -> CheckRecord:
        codesys = _codesys_project(project)
        backend = self._backend_for(codesys)
        timings: dict[str, float] = {}
        with self._lock(f"mt4plc check {target.fb}"):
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
            return self._baseline(codesys, backend, target, tests, original, record, timings)

    def _baseline(
        self,
        project: CodesysProject,
        backend: Backend,
        target: Target,
        tests: TestRef,
        original: _Original,
        record: CheckRecord,
        timings: dict[str, float],
    ) -> CheckRecord:
        folder = _fresh(original.folder / f"t{_key(target.fb.upper())}")
        with self._timed(timings, "harness"):
            root = copy_native_project(
                discover_codesys4_project(original.folder / PROJECT_NAME), folder / PROJECT_NAME
            )
            _write_rendered(root, tests.rendered)
            runner_target = generate_native_artifacts(
                discover_codesys4_project(root), root, target.fb, tests.test_fb, []
            )
            write_runner(root, [runner_target])
            schedule_runner(root)
            compiled = backend.compile(root, folder / "out", folder / "c4cli_harness.log")
            if not compiled.ok:
                messages = ("the test harness does not compile:", *_compile_messages(compiled))
                return dataclasses.replace(record, ok=False, messages=messages)
            backend.materialize(root, folder / PROJECT35, folder)
        with self._timed(timings, "restart"):
            backend.restart_plc()
        with self._timed(timings, "baseline"):
            backend.execute(folder / PROJECT35, folder / RESULT, folder / MESSAGES)
        _runtime_fault(folder)
        evaluation = evaluate(folder / RESULT, [RunTarget(tests.test_fb, ())])
        passed = evaluation.baseline[tests.test_fb]
        failed = evaluation.failures[tests.test_fb]
        messages = () if passed else (f"{tests.test_fb}: {', '.join(failed)}",)
        return dataclasses.replace(record, baseline_ok=passed, messages=messages)

    def prepare(self, run: RunPlan) -> PreparedRun:
        require_check(run)

        codesys = _codesys_project(run.project)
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
                    shown = "; ".join(unmapped[:5])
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
        dest = folder / f"g{attempt}.fbsdev"
        if dest.exists():
            shutil.rmtree(to_extended_path(dest))
        root = copy_native_project(discover_codesys4_project(pristine), dest)
        layout = discover_codesys4_project(root)
        generated = []
        targets = []
        skip = set(excluded)
        for suite in run.suites:
            own, helpers = _suite_mutants(run, suite.tests.test_fb, suite.target, skip)
            generated.append(
                generate_native_artifacts(
                    layout, root, suite.target.fb, suite.tests.test_fb, own, helpers
                )
            )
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
                    backend.execute(state.project35, state.folder / RESULT, state.folder / MESSAGES)
            _runtime_fault(state.folder)
            evaluation = evaluate(state.folder / RESULT, state.targets)
        finally:
            _keep_logs(state.folder, run.workdir)
        return RunResult(evaluation.baseline, evaluation.results, timings)


def _compile_messages(compiled: Compiled) -> tuple[str, ...]:
    found = [str(diagnostic) for diagnostic in diagnostics(compiled.output)]
    return (*found[:20], f"c4-cli log: {compiled.log}")


def _runtime_fault(folder: Path) -> None:
    """Raise when the PLC stopped on a runtime exception (the run script then reports no tests)."""
    messages = folder / MESSAGES
    if not messages.is_file():
        return
    text = messages.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        if line.startswith(RUNTIME_FAULT):
            detail = line.removeprefix(RUNTIME_FAULT).lstrip(":").strip()
            raise ToolFailure(f"the PLC stopped on a runtime fault ({detail}); see {messages}")


def _keep_logs(folder: Path, workdir: Path) -> None:
    """Copy the logs and the xUnit report of a run into its ``workdir``."""
    workdir.mkdir(parents=True, exist_ok=True)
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
        self.timings[self.stage] = round(self.timings.get(self.stage, 0.0) + elapsed, 3)


# ---------------------------------------------------------------------- the real tools
class ToolBackend:  # pragma: no cover - drives the real tools; exercised by `pytest -m codesys`
    """c4-cli, CODESYS 3.5 and the virtual PLC, as configured in the environment and ``.env``."""

    def __init__(self, project: CodesysProject, environ: Mapping[str, str]) -> None:
        self.gateway: str = getattr(project.settings, "gateway")  # noqa: B009 - CodesysSettings
        self.device: str = getattr(project.settings, "device")  # noqa: B009 - CodesysSettings
        self.tools = codesys_tools(load_env(project.root.parent, environ), environ)

    def _adapter(self) -> Codesys35Adapter:
        return Codesys35Adapter(
            str(self.tools.codesys35), env=self.tools.child_env, secrets=self.tools.secrets
        )

    def restore(self, project_root: Path, log: Path) -> None:
        command = [
            str(self.tools.c4cli),
            "library",
            "restore",
            str(project_root / "Application.iecapp"),
        ]
        completed = subprocess.run(
            command, capture_output=True, text=True, errors="replace", check=False, timeout=900
        )
        log.write_text(completed.stdout + completed.stderr, encoding="utf-8")
        if completed.returncode != 0:
            raise ToolFailure(f"c4-cli library restore failed ({completed.returncode}); see {log}")

    def compile(self, project_root: Path, out: Path, log: Path) -> Compiled:
        try:
            result = Codesys4Cli(self.tools.c4cli, timeout_seconds=900).compile(
                project_root / APPLICATION, out, log
            )
        except Codesys4CliError as error:
            raise ToolFailure(str(error)) from None
        return Compiled(result.success, result.stdout + "\n" + result.stderr, log)

    def materialize(self, project_root: Path, project35: Path, logs: Path) -> tuple[str, ...]:
        adapter = self._adapter()
        stem = project35.parent.name
        inventory_path = logs / f"{stem}_inventory.txt"
        try:
            Codesys4Materializer().materialize(
                adapter,
                discover_codesys4_project(project_root),
                project35,
                logs / f"{stem}_conversion.log",
                logs / f"{stem}_build.log",
                inventory_path,
            )
        except (RuntimeError, ValueError, OSError) as error:
            raise ToolFailure(self.tools.redact(f"CODESYS 3.5 build failed: {error}")) from None
        return inventory(inventory_path) if inventory_path.is_file() else ()

    def restart_plc(self) -> None:
        service = PlcService(self.tools.plc_service, self.tools.plc_systray)
        if not service.restart_codesys_control_service():
            raise ToolFailure(f"the virtual PLC service {self.tools.plc_service} did not start")

    def execute(self, project35: Path, result: Path, messages: Path) -> None:
        adapter = self._adapter()
        try:
            adapter.run_campaign_in_project(
                str(project35),
                ["MUT_RUNNER"],
                self.gateway,
                self.device,
                str(result),
                with_credentials=self.tools.login,
                messages_path=str(messages),
            )
        except (RuntimeError, ValueError, OSError) as error:
            raise ToolFailure(self.tools.redact(f"the PLC run failed: {error}")) from None

    def versions(self, compiled: Compiled) -> dict[str, str]:
        found = {"codesys35": self.tools.codesys35.parents[2].name}
        generator = code_generator(compiled.output)
        if generator:
            found["c4cli_code_generator"] = generator
        profiles = sorted(
            p.name.removesuffix(".profile.xml")
            for p in (self.tools.codesys35.parents[1] / "Profiles").glob("*.profile.xml")
        )
        if len(profiles) == 1:
            found["codesys35_profile"] = profiles[0]
        return found


def tool_backend(project: CodesysProject) -> Backend:  # pragma: no cover - the real tools
    return ToolBackend(project, os.environ)
