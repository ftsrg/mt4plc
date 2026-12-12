"""The codesys runner's glue (plan §3.3, §3.3a), on the R6 fixture with a fake tool backend.

The fake backend stands in for c4-cli, CODESYS 3.5 and the virtual PLC: it records the calls and
answers what the tools answer (compile output in c4-cli's format, an xUnit report in CoUnit's).
The harness files themselves are generated for real, from the R6 sources.
"""

from __future__ import annotations

import contextlib
import dataclasses
import itertools
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import load_config
from mt4plc.errors import PlatformNotSupported, ToolFailure, UsageError
from mt4plc.model import CheckRecord, Mutant, MutantResult, MutantStatus, SourceRef
from mt4plc.platforms.base import PLATFORMS, CheckRequired, PreparedRun, RunPlan, Suite, TestRef
from mt4plc.platforms.codesys.runner import (
    MESSAGES,
    PROJECT35,
    RESULT,
    CodesysRunner,
    Compiled,
    tell_waiting,
    work_root,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from mt4plc.config import Config
    from mt4plc.platforms.codesys.project import CodesysProject

R6 = Path(__file__).parents[3] / "fixtures" / "reference" / "R6_handmade" / "mt4plc.toml"
APP = "Application.iecapp^"
SUITE = "CODESYS_Control_Win_V3_x64_v3_5_21_5.Application.MUT_RUNNER."

# Three mutants on R6 (positions counted by hand in the fixture sources).
M_VALVE = Mutant("m_0000000a", SourceRef("FB_Valve", "FB_Valve.fb.st"), 19, 26, "ROR", ">", ">=")
M_CLAMP = Mutant("m_0000000b", SourceRef("Fn_Clamp", "Fn_Clamp.fn.st"), 10, 9, "ROR", ">", ">=")
M_OPEN = Mutant(
    "m_0000000c", SourceRef("FB_Valve", "FB_Valve.fb.st^/Open.meth.st", "Open"), 6, 14, "ROR",
    ">=", ">",
)  # fmt: skip


def _case(suite: str, name: str, failed: bool = False) -> str:
    body = f'<failure message="{name} failed" type="BOOL"/>' if failed else ""
    status = "FAIL" if failed else "PASS"
    return f'<testcase name="{name}" classname="{SUITE}{suite}" status="{status}">{body}</testcase>'


def _report(*cases: str) -> str:
    head = '<?xml version="1.0" encoding="UTF-8"?>'
    return f"{head}<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>"


class FakeBackend:
    """Records the tool steps; ``compile_outputs`` answer the compiles in turn (``""`` = ok)."""

    def __init__(self, report: str = "", compile_outputs: tuple[str, ...] = ()) -> None:
        self.report = report
        self.compile_outputs = list(compile_outputs)
        self.calls: list[tuple[str, Path]] = []
        self.compiled_roots: list[Path] = []
        self.messages = ""
        self.run_seconds: list[int] = []

    def restore(self, project_root: Path, log: Path) -> None:
        self.calls.append(("restore", project_root))
        (project_root / ".library-cache").mkdir()

    def compile(self, project_root: Path, out: Path, log: Path) -> Compiled:
        self.calls.append(("compile", project_root))
        self.compiled_roots.append(project_root)
        output = self.compile_outputs.pop(0) if self.compile_outputs else ""
        return Compiled(not output, output, log)

    def materialize(self, project_root: Path, project35: Path, logs: Path) -> tuple[str, ...]:
        self.calls.append(("materialize", project_root))
        assert project35 == project35.parent.parent / PROJECT35
        return ("Application", "FB_Valve", "Open")

    def restart_plc(self) -> None:
        self.calls.append(("restart", Path()))

    def execute(self, project35: Path, result: Path, messages: Path, run_s: int) -> None:
        self.calls.append(("execute", project35))
        self.run_seconds.append(run_s)
        result.write_text(self.report, encoding="utf-8")
        messages.write_text(self.messages, encoding="utf-8")

    def versions(self, compiled: Compiled) -> dict[str, str]:
        return {"c4cli_code_generator": "Codex 3.5.22.30"}


@contextlib.contextmanager
def _no_lock(label: str) -> Iterator[None]:
    yield


class Steps:
    """A clock that advances one second per reading: every stage lasts one second."""

    def __init__(self) -> None:
        self.ticks = itertools.count()

    def __call__(self) -> float:
        return float(next(self.ticks))


@pytest.fixture
def r6() -> Config:
    return load_config(R6, PLATFORMS)


@pytest.fixture
def project(r6: Config) -> CodesysProject:
    opened = r6.platform.open_project(r6.project_path, r6.settings)
    assert type(opened).__name__ == "CodesysProject"
    return opened  # type: ignore[return-value]


def _runner(backend: FakeBackend, tmp_path: Path) -> CodesysRunner:
    return CodesysRunner(
        lambda project: backend,
        environ={"LOCALAPPDATA": str(tmp_path / "local")},
        lock=_no_lock,
        clock=Steps(),
    )


def _app(root: Path) -> Path:
    return root / APP


# ---------------------------------------------------------------------- check
def test_check_without_baseline_compiles_and_builds_a_copy_once_per_source_state(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    runner = _runner(backend, tmp_path)
    valve, pump = r6.targets
    first = runner.check((Suite(valve, TestRef("TS_Valve")),), project, baseline=False)
    second = runner.check((Suite(pump, TestRef("TS_Pump")),), project, baseline=False)

    assert [step for step, _ in backend.calls] == ["restore", "compile", "materialize"]
    copy = backend.calls[0][1]
    assert copy.parent.parent == work_root({"LOCALAPPDATA": str(tmp_path / "local")})
    assert copy != project.root
    assert first.ok
    assert first.baseline_ok is None
    assert first.messages == ()
    assert first.source_hash == project.source_hash()
    assert first.inventory == ("Application", "FB_Valve", "Open")
    assert first.versions == {"c4cli_code_generator": "Codex 3.5.22.30"}
    # One clock reading at each stage start and end: compile 0->1, build 2->3.
    assert first.timings_s == {"compile": 1.0, "build": 1.0}
    # The second target reuses steps 1-2 and does not count their time again.
    assert second.ok
    assert second.inventory == first.inventory
    assert second.timings_s == {}


def test_check_reports_c4cli_errors_without_building(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    output = (
        "------ Build started: Application: R6.Application -------\n"
        "Typify code...\n"
        "Identifier 'G1' not defined \n"
        "C:\\x\\R6.fbsdev\\Application.iecapp^\\PLC_PRG.prg.st (11, 0, length: 2)\n"
        "Build complete -- 1 errors, 0 warnings : No download possible\n"
    )
    backend = FakeBackend(compile_outputs=(output,))
    record = _runner(backend, tmp_path).check((Suite(r6.targets[0], TestRef("TS_Valve")),), project)
    assert not record.ok
    assert record.baseline_ok is None
    assert record.messages[0] == "PLC_PRG.prg.st line 11: Identifier 'G1' not defined"
    assert record.messages[-1].startswith("c4-cli log: ")
    assert len(record.messages) == 2
    assert [step for step, _ in backend.calls] == ["restore", "compile"]


def test_check_runs_the_baseline_on_the_targets_harness_with_no_mutants(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    report = _report(
        _case("fbTestSuiteReal_T1", "Test_Open"), _case("fbTestSuiteReal_T1", "Test_Ramp")
    )
    backend = FakeBackend(report)
    record = _runner(backend, tmp_path).check((Suite(r6.targets[0], TestRef("TS_Valve")),), project)

    steps = [step for step, _ in backend.calls]
    assert steps == [
        "restore",
        "compile",
        "materialize",
        "compile",
        "materialize",
        "restart",
        "execute",
    ]
    harness = backend.compiled_roots[1]
    assert (_app(harness) / "ITF_Valve.itf").is_file()
    assert (_app(harness) / "TS_Valve_Shadow.fb.st").is_file()
    runner_text = (_app(harness) / "MUT_RUNNER.prg.st").read_text(encoding="utf-8")
    assert "fbTestSuiteReal_T1 : TS_Valve_Shadow;" in runner_text
    assert "fbTestSuiteMutant_" not in runner_text
    assert not (_app(harness) / "Mutants").exists() or not any(
        (_app(harness) / "Mutants").iterdir()
    )
    assert record.ok
    assert record.baseline_ok is True
    assert record.messages == ()
    # compile 0-1, build 2-3, harness 4-5, restart 6-7, baseline 8-9
    assert record.timings_s == {
        "compile": 1.0, "build": 1.0, "harness": 1.0, "restart": 1.0, "baseline": 1.0,
    }  # fmt: skip


def test_check_reports_the_failing_baseline_tests(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    report = _report(
        _case("fbTestSuiteReal_T1", "Test_Open", failed=True),
        _case("fbTestSuiteReal_T1", "Test_Ramp"),
        _case("fbTestSuiteReal_T1", "Test_Alarm", failed=True),
    )
    record = _runner(FakeBackend(report), tmp_path).check(
        (Suite(r6.targets[0], TestRef("TS_Valve")),), project
    )
    assert record.ok
    assert record.baseline_ok is False
    assert record.messages == ("TS_Valve: Test_Open, Test_Alarm",)


def test_check_reports_a_harness_that_does_not_compile(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    bad = (
        "Generate code...\n"
        "'Open' is no component of 'ITF_Valve' \n"
        "C:\\w\\TS_Valve_Shadow.fb.st (3, 4, length: 4)\n"
        "Build complete -- 1 errors, 0 warnings : No download possible\n"
    )
    backend = FakeBackend(compile_outputs=("", bad))
    record = _runner(backend, tmp_path).check((Suite(r6.targets[0], TestRef("TS_Valve")),), project)
    assert not record.ok
    assert record.baseline_ok is None
    assert record.messages[:2] == (
        "the test harness does not compile:",
        "TS_Valve_Shadow.fb.st line 3: 'Open' is no component of 'ITF_Valve'",
    )
    assert "restart" not in [step for step, _ in backend.calls]


def test_check_without_a_baseline_result_fails_the_baseline(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    record = _runner(FakeBackend(_report()), tmp_path).check(
        (Suite(r6.targets[0], TestRef("TS_Valve")),), project
    )
    assert record.baseline_ok is False
    assert record.messages == (
        "TS_Valve: no result for the unmutated tests within 60 s; if the tests need longer, "
        "raise it with `mt4plc check --timeout SECONDS`",
    )


def test_check_needs_a_codesys_project(r6: Config, tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="needs a CODESYS project"):
        _runner(FakeBackend(), tmp_path).check(
            (Suite(r6.targets[0], TestRef("TS_Valve")),),
            object(),  # type: ignore[arg-type]
        )


# ---------------------------------------------------------------------- prepare / execute
def _plan(r6: Config, project: CodesysProject, tmp_path: Path, runner: CodesysRunner) -> RunPlan:
    valve, pump = r6.targets
    check = runner.check((Suite(valve, TestRef("TS_Valve")),), project, baseline=False)
    suites = (Suite(valve, TestRef("TS_Valve")), Suite(pump, TestRef("TS_Pump")))
    evaluators = {
        M_VALVE.id: ("TS_Valve",),
        M_CLAMP.id: ("TS_Valve", "TS_Pump"),
        M_OPEN.id: ("TS_Valve",),
    }
    return RunPlan(
        project, tmp_path / "state" / "work" / "r0001", check, suites,
        (M_VALVE, M_CLAMP, M_OPEN), evaluators,
    )  # fmt: skip


def test_prepare_requires_a_valid_check(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    run = RunPlan(project, tmp_path / "w", None, (), (), {})
    with pytest.raises(CheckRequired):
        _runner(backend, tmp_path).prepare(run)
    assert backend.calls == []


def test_prepare_generates_one_runner_for_both_targets(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    backend.calls.clear()
    prepared = runner.prepare(run)

    assert prepared.compile_errors == {}
    assert [step for step, _ in backend.calls] == ["restore", "compile", "materialize"]
    app = _app(backend.compiled_roots[-1])
    text = (app / "MUT_RUNNER.prg.st").read_text(encoding="utf-8")
    for line in [
        "fbTestSuiteReal_T1 : TS_Valve_Shadow;",
        "fbTestSuiteReal_T2 : TS_Pump_Shadow;",
        "fbMutant_m_0000000a_T1 : FB_Valve_Mut_m_0000000a;",
        "fbMutant_m_0000000b_T1 : FB_Valve_Mut_m_0000000b;",
        "fbMutant_m_0000000c_T1 : FB_Valve_Mut_m_0000000c;",
        "fbMutant_m_0000000b_T2 : FB_Pump_Mut_m_0000000b;",
    ]:
        assert line in text
    assert "m_0000000a_T2" not in text
    assert "m_0000000c_T2" not in text
    assert (app / "Mutants" / "Fn_Clamp_HMut_m_0000000b.fn.st").is_file()
    open_copy = app / "Mutants" / "FB_Valve_Mut_m_0000000c.fb.st^" / "Open.meth.st"
    assert "(Pct > 0)" in open_copy.read_text(encoding="utf-8")
    tasks = (app / "TaskConfiguration.json").read_text(encoding="utf-8")
    assert '"MUT_RUNNER"' in tasks
    assert '"PLC_PRG"' not in tasks
    # The user's project is untouched.
    assert not (project.root / APP / "MUT_RUNNER.prg.st").exists()


def _gate_error(object_name: str) -> str:
    """A c4-cli type error in a generated object, in the layout recorded on R4.

    c4-cli wraps the location at exactly 80 columns; the message has no word like "error".
    """
    path = (
        "C:\\Users\\someone\\AppData\\Local\\mt4plc\\w\\r0123456789\\g1.fbsdev\\"
        f"Application.iecapp^\\Mutants\\{object_name}.fb.st^\\Call.meth.st (3, 4, length: 2)"
    )
    wrapped = "\n".join(path[i : i + 80] for i in range(0, len(path), 80))
    return (
        "Typify code...\nGenerate code...\n"
        f"Cannot convert type 'UDINT' to type 'TIME' \n{wrapped}\n"
        "Build complete -- 1 errors, 0 warnings : No download possible\n"
    )


def test_prepare_retries_the_gate_without_the_mutants_that_do_not_compile(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    backend.compile_outputs = [_gate_error("FB_Valve_Mut_m_0000000a"), ""]
    backend.calls.clear()
    prepared = runner.prepare(run)

    assert prepared.compile_errors == {"m_0000000a": "Cannot convert type 'UDINT' to type 'TIME'"}
    assert [step for step, _ in backend.calls] == ["restore", "compile", "compile", "materialize"]
    second = (_app(backend.compiled_roots[-1]) / "MUT_RUNNER.prg.st").read_text(encoding="utf-8")
    assert "m_0000000a" not in second
    assert "fbMutant_m_0000000b_T2" in second
    assert (tmp_path / "state" / "work" / "r0001").is_dir() is False  # logs are kept by execute


def test_prepare_fails_on_errors_that_are_not_in_mutants(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    backend.compile_outputs = [
        "Identifier 'X' not defined\nC:\\p\\MUT_RUNNER.prg.st (1, 0, length: 1)\n"
    ]
    with pytest.raises(ToolFailure, match="not mutants"):
        runner.prepare(run)


def test_prepare_gives_up_after_repeated_gate_failures(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    # Each attempt reports the mutant that the previous one already left out: not a mutant error.
    backend.compile_outputs = [_gate_error("FB_Valve_Mut_m_0000000a")] * 2
    with pytest.raises(ToolFailure, match="not mutants"):
        runner.prepare(run)


def test_execute_gives_per_target_baselines_and_per_test_verdicts(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    report = _report(
        _case("fbTestSuiteReal_T1", "Test_Open"),
        _case("fbTestSuiteReal_T2", "Test_Run"),
        _case("fbTestSuiteMutant_m_0000000a_T1", "Test_Open", failed=True),
        _case("fbTestSuiteMutant_m_0000000b_T1", "Test_Open"),
        _case("fbTestSuiteMutant_m_0000000b_T2", "Test_Run", failed=True),
        _case("fbTestSuiteMutant_m_0000000c_T1", "Test_Open"),
    )
    backend = FakeBackend(report)
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    prepared = runner.prepare(run)
    backend.calls.clear()
    result = runner.execute(prepared)

    assert [step for step, _ in backend.calls] == ["restart", "execute"]
    assert result.baseline == {"TS_Valve": True, "TS_Pump": True}
    assert result.results == {
        "m_0000000a": MutantResult(MutantStatus.DEAD, ("TS_Valve",), ("TS_Valve.Test_Open",)),
        "m_0000000b": MutantResult(
            MutantStatus.DEAD, ("TS_Valve", "TS_Pump"), ("TS_Pump.Test_Run",)
        ),
        "m_0000000c": MutantResult(MutantStatus.LIVE, ("TS_Valve",), ()),
    }
    assert {"copy", "gate", "build", "restart", "execute"} <= set(result.timings_s)
    kept = {p.name for p in run.workdir.iterdir()}
    assert {RESULT, MESSAGES} <= kept


def test_execute_needs_a_run_prepared_by_this_runner(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    runner = _runner(FakeBackend(), tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    with pytest.raises(UsageError):
        runner.execute(PreparedRun(run, {}, state=None))


def test_execute_keeps_the_logs_when_the_plc_faults(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = "RUNTIME ERROR: Operation has timed out\n"
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    prepared = runner.prepare(run)
    with pytest.raises(ToolFailure, match="no readable operating state"):
        runner.execute(prepared)
    assert (run.workdir / MESSAGES).is_file()


def test_execute_reports_the_recorded_r5_runtime_fault(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # The messages file the run job wrote for R5's mutant m_f8e678e9 (codesys_outputs/SOURCE.md):
    # its first RUNTIME ERROR line is "Value cannot be null.", the report has no tests.
    recorded = R6.parents[2] / "codesys_outputs" / "codesys_messages_r5_runtime_fault.log"
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = recorded.read_text(encoding="utf-8")
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_plan(r6, project, tmp_path, runner))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    # 4129 = 4096 + 32 + 1: bit 32 is set, the exception state
    assert str(failure.value) == (
        "the PLC application went into the exception state (OperatingState 4129): "
        "Value cannot be null.; one of the 3 mutants in this run causes it; find it with runs of "
        "single mutants (`mt4plc run --mutant ID`), then exclude it with "
        '`mt4plc mutants exclude ID --reason "PLC runtime fault"`; '
        f"see {prepared.run.workdir / MESSAGES}"
    )


def test_rendered_tests_are_written_into_the_harness_copy(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    from mt4plc.plans import Manifest
    from mt4plc.platforms.base import RenderedTests

    source = (project.root / APP / "TS_Valve.fb.st").read_text(encoding="utf-8")
    rendered = RenderedTests(
        {f"{APP}/TS_Gen.fb.st": source.replace("TS_Valve", "TS_Gen")},
        Manifest("p1", "counit", "TS_Gen", {}),
    )
    report = _report(_case("fbTestSuiteReal_T1", "Test_Open"))
    backend = FakeBackend(report)
    record = _runner(backend, tmp_path).check(
        (Suite(r6.targets[0], TestRef("TS_Gen", rendered)),), project
    )
    assert record.baseline_ok is True
    harness = _app(backend.compiled_roots[1])
    assert (harness / "TS_Gen.fb.st").is_file()
    assert (harness / "TS_Gen_Shadow.fb.st").is_file()
    assert not (project.root / APP / "TS_Gen.fb.st").exists()


def test_work_root_without_localappdata_is_under_home() -> None:
    assert work_root({}) == Path.home() / ".local" / "state" / "mt4plc" / "w"


def test_work_root_is_under_localappdata_when_it_is_set(tmp_path: Path) -> None:
    local = tmp_path / "local"
    assert work_root({"LOCALAPPDATA": str(local)}) == local / "mt4plc" / "w"
    assert work_root({"LOCALAPPDATA": ""}) == Path.home() / ".local" / "state" / "mt4plc" / "w"


# ---------------------------------------------------------------------- review fixes (phase 4)
def _all_suites_report(*, without: str = "") -> str:
    """A report with every suite of the R6 plan, all passing (``without`` one mutant's suite)."""
    cases = [
        _case("fbTestSuiteReal_T1", "Test_Open"),
        _case("fbTestSuiteReal_T2", "Test_Run"),
        _case("fbTestSuiteMutant_m_0000000a_T1", "Test_Open"),
        _case("fbTestSuiteMutant_m_0000000b_T1", "Test_Open"),
        _case("fbTestSuiteMutant_m_0000000b_T2", "Test_Run"),
        _case("fbTestSuiteMutant_m_0000000c_T1", "Test_Open"),
    ]
    return _report(*(case for case in cases if not without or without not in case))


def test_execute_fails_the_run_when_a_mutant_has_no_result(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # Review L1: m_0000000c (evaluated by TS_Valve, target 1) has no suite in the report.
    runner = _runner(FakeBackend(_all_suites_report(without="m_0000000c")), tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    prepared = runner.prepare(run)
    with pytest.raises(ToolFailure, match=r"no complete result for 1 mutant\(s\) \(m_0000000c\)"):
        runner.execute(prepared)
    assert (run.workdir / RESULT).is_file()  # the logs are kept for the failed run


def test_execute_replaces_the_logs_of_an_earlier_attempt(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # Review L5: a gate log of an earlier, failed attempt of the same run must not stay.
    runner = _runner(FakeBackend(_all_suites_report()), tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    run.workdir.mkdir(parents=True)
    (run.workdir / "c4cli_gate_3.log").write_text("old attempt\n", encoding="utf-8")
    runner.execute(runner.prepare(run))
    kept = {p.name for p in run.workdir.iterdir()}
    assert "c4cli_gate_3.log" not in kept
    assert {RESULT, MESSAGES} <= kept


def test_prepare_fails_when_a_function_block_helper_is_not_declared_in_the_target(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # Review M2: FB_Valve declares no FB_Pump instance, so FB_Pump's mutants could never be
    # evaluated by TS_Valve; the run stops instead of reporting them live. The mutant is R6's
    # FB_Pump line 16 `Valve.IsOpen AND (...)`, AND at column 25 (counted by hand).
    m_pump = Mutant("m_0000000d", SourceRef("FB_Pump", "FB_Pump.fb.st"), 16, 25, "LCR", "AND", "OR")
    runner = _runner(FakeBackend(), tmp_path)
    valve = dataclasses.replace(r6.targets[0], mutate_helpers=("FB_Pump",))
    check = runner.check((Suite(valve, TestRef("TS_Valve")),), project, baseline=False)
    run = RunPlan(
        project, tmp_path / "state" / "work" / "r0002", check,
        (Suite(valve, TestRef("TS_Valve")),), (m_pump,), {m_pump.id: ("TS_Valve",)},
    )  # fmt: skip
    with pytest.raises(ToolFailure, match=r"harness for FB_Valve cannot be generated: .*FB_Pump"):
        runner.prepare(run)


def test_waiting_for_the_lock_is_told_on_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    # Review L7: the default lock tells once who holds it.
    tell_waiting("waiting for the CODESYS lock (held by pid 42: check R6)")
    err = capsys.readouterr().err
    assert err == "mt4plc: waiting for the CODESYS lock (held by pid 42: check R6)\n"


# ---------------------------------------------------------------------- mutation triage (phase 4)
# Each test below kills mutants that survived the phase 4 mutation run (docs/phase-reports/
# phase-4.md, "Mutation gate"). The work-folder layout and the log names are what a user sees:
# messages name the logs, `run` keeps them in the run's workdir, and the gate log of a real run is
# recorded as `c4cli_gate_1.log` (tests/fixtures/codesys_outputs/SOURCE.md). The work folders are
# `<work root>\<letter><10 hex>`, 11 characters (phase 4 report, change 7: short work roots).


class RecordingBackend(FakeBackend):
    """A fake backend that records every argument and, like the real tools, writes its logs."""

    def __init__(self, report: str = "", compile_outputs: tuple[str, ...] = ()) -> None:
        super().__init__(report, compile_outputs)
        self.args: list[tuple[str, tuple[Path, ...]]] = []
        self.compiled: list[Compiled] = []
        self.versions_of: list[Compiled] = []

    def restore(self, project_root: Path, log: Path) -> None:
        self.args.append(("restore", (project_root, log)))
        log.write_text("restore\n", encoding="utf-8")
        super().restore(project_root, log)

    def compile(self, project_root: Path, out: Path, log: Path) -> Compiled:
        self.args.append(("compile", (project_root, out, log)))
        log.write_text("compile\n", encoding="utf-8")
        compiled = super().compile(project_root, out, log)
        self.compiled.append(compiled)
        return compiled

    def materialize(self, project_root: Path, project35: Path, logs: Path) -> tuple[str, ...]:
        self.args.append(("materialize", (project_root, project35, logs)))
        (logs / "p35_inventory.txt").write_text("Application\n", encoding="utf-8")
        return super().materialize(project_root, project35, logs)

    def execute(self, project35: Path, result: Path, messages: Path, run_s: int) -> None:
        self.args.append(("execute", (project35, result, messages)))
        super().execute(project35, result, messages, run_s)
        (result.parent / "plc_dump.bin").write_bytes(b"\x00\x01")

    def versions(self, compiled: Compiled) -> dict[str, str]:
        self.versions_of.append(compiled)
        return super().versions(compiled)


def _work_folder(path: Path, letter: str, parent: Path) -> None:
    assert path.parent == parent
    assert path.name[0] == letter
    assert len(path.name) == 11
    int(path.name[1:], 16)  # 10 hex digits


def test_check_gives_each_tool_step_its_folder_and_log(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    report = _report(_case("fbTestSuiteReal_T1", "Test_Open"))
    backend = RecordingBackend(report)
    record = _runner(backend, tmp_path).check((Suite(r6.targets[0], TestRef("TS_Valve")),), project)

    assert record.ok is True
    assert record.messages == ()
    steps = [step for step, _ in backend.args]
    assert steps == ["restore", "compile", "materialize", "compile", "materialize", "execute"]
    copy = backend.args[0][1][0]
    c_folder = copy.parent
    _work_folder(c_folder, "c", work_root({"LOCALAPPDATA": str(tmp_path / "local")}))
    assert copy == c_folder / "p.fbsdev"
    assert backend.args[0][1] == (copy, c_folder / "c4cli_restore.log")
    assert backend.args[1][1] == (copy, c_folder / "out", c_folder / "c4cli_compile.log")
    assert backend.versions_of == [backend.compiled[0]]
    assert backend.args[2][1] == (copy, c_folder / PROJECT35, c_folder)
    harness = backend.args[3][1][0]
    t_folder = harness.parent
    _work_folder(t_folder, "t", c_folder)
    assert harness == t_folder / "p.fbsdev"
    assert backend.args[3][1] == (harness, t_folder / "out", t_folder / "c4cli_harness.log")
    assert backend.args[4][1] == (harness, t_folder / PROJECT35, t_folder)
    assert backend.args[5][1] == (t_folder / PROJECT35, t_folder / RESULT, t_folder / MESSAGES)
    assert backend.run_seconds == [60]  # a check runs the PLC for the default time


def test_check_failures_are_false_not_just_falsy_and_name_the_log(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    output = "Identifier 'G1' not defined \nC:\\x\\PLC_PRG.prg.st (11, 0, length: 2)\n"
    backend = RecordingBackend(compile_outputs=(output,))
    record = _runner(backend, tmp_path).check((Suite(r6.targets[0], TestRef("TS_Valve")),), project)
    assert record.ok is False
    assert record.inventory == ()
    compile_log = backend.args[1][1][2]
    assert record.messages[-1] == f"c4-cli log: {compile_log}"

    bad_harness = "'Open' is no component \nC:\\w\\TS_Valve_Shadow.fb.st (3, 4, length: 4)\n"
    backend = RecordingBackend(compile_outputs=("", bad_harness))
    record = _runner(backend, tmp_path / "2").check(
        (Suite(r6.targets[0], TestRef("TS_Valve")),), project
    )
    assert record.ok is False
    assert record.messages[-1] == f"c4-cli log: {backend.args[3][1][2]}"


def test_check_lists_at_most_max_compile_messages_diagnostics(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    from mt4plc.platforms.codesys.runner import MAX_COMPILE_MESSAGES

    count = MAX_COMPILE_MESSAGES + 3
    output = "".join(
        f"Identifier 'G{i}' not defined \nC:\\x\\PLC_PRG.prg.st ({i + 1}, 0, length: 2)\n"
        for i in range(count)
    )
    record = _runner(RecordingBackend(compile_outputs=(output,)), tmp_path).check(
        (Suite(r6.targets[0], TestRef("TS_Valve")),), project
    )
    assert len(record.messages) == MAX_COMPILE_MESSAGES + 1
    assert record.messages[MAX_COMPILE_MESSAGES - 1].endswith(
        f"'G{MAX_COMPILE_MESSAGES - 1}' not defined"
    )
    assert record.messages[-1].startswith("c4-cli log: ")


def test_a_copy_with_a_library_cache_is_not_restored(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # Module docstring, check step 1: libraries are restored only when the copy has no cache.
    import shutil

    from mt4plc.platforms.codesys.project import open_project

    root = tmp_path / "R6.fbsdev"
    shutil.copytree(project.root, root)
    (root / ".library-cache" / "lib").mkdir(parents=True)
    (root / ".library-cache" / "lib" / "a.library").write_bytes(b"LIB")
    cached = open_project(root, project.settings)
    backend = RecordingBackend()
    _runner(backend, tmp_path).check(
        (Suite(r6.targets[0], TestRef("TS_Valve")),), cached, baseline=False
    )
    assert [step for step, _ in backend.args] == ["compile", "materialize"]


def test_the_backend_factory_gets_the_project_and_the_lock_labels_name_the_step(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend(_all_suites_report())
    opened: list[object] = []
    labels: list[str] = []

    @contextlib.contextmanager
    def lock(label: str) -> Iterator[None]:
        labels.append(label)
        yield

    def factory(codesys: CodesysProject) -> FakeBackend:
        opened.append(codesys)
        return backend

    runner = CodesysRunner(
        factory, environ={"LOCALAPPDATA": str(tmp_path / "local")}, lock=lock, clock=Steps()
    )
    run = _plan(r6, project, tmp_path, runner)
    runner.execute(runner.prepare(run))
    assert opened == [project, project, project]
    assert labels == ["mt4plc check FB_Valve", "mt4plc prepare r0001", "mt4plc execute r0001"]


def test_the_default_lock_is_the_machine_lock_with_its_wait_and_message(
    r6: Config, project: CodesysProject, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mt4plc.platforms.codesys import runner as runner_module

    taken: list[tuple[str, dict[str, object]]] = []

    @contextlib.contextmanager
    def machine_lock(label: str, **kwargs: object) -> Iterator[None]:
        taken.append((label, kwargs))
        yield

    monkeypatch.setattr(runner_module, "codesys_lock", machine_lock)
    runner = CodesysRunner(
        lambda codesys: FakeBackend(), environ={"LOCALAPPDATA": str(tmp_path)}, clock=Steps()
    )
    runner.check((Suite(r6.targets[0], TestRef("TS_Valve")),), project, baseline=False)
    assert taken == [
        (
            "mt4plc check FB_Valve",
            {"wait_s": runner_module.LOCK_WAIT_S, "on_wait": runner_module.tell_waiting},
        )
    ]


def test_tell_waiting_flushes_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    # The line must show while mt4plc waits, also when stderr is a buffered stream.
    import io

    class Buffered(io.StringIO):
        flushed = 0

        def flush(self) -> None:
            Buffered.flushed += 1
            super().flush()

    stream = Buffered()
    monkeypatch.setattr("sys.stderr", stream)
    tell_waiting("waiting")
    assert stream.getvalue() == "mt4plc: waiting\n"
    assert Buffered.flushed >= 1


def test_execute_needs_a_codesys_project_and_its_own_state_messages(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    runner = _runner(FakeBackend(), tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    with pytest.raises(UsageError, match=r"^execute needs a run prepared by the codesys runner$"):
        runner.execute(PreparedRun(run, {}, state=None))
    with pytest.raises(TypeError, match=r"needs a CODESYS project, not object$"):
        runner.check((Suite(r6.targets[0], TestRef("TS_Valve")),), object())  # type: ignore[arg-type]


# ---- prepare


def test_prepare_gives_the_gate_and_the_build_their_folders_and_logs(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend(_all_suites_report())
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    backend.args.clear()
    prepared = runner.prepare(run)

    assert [step for step, _ in backend.args] == ["restore", "compile", "materialize"]
    pristine = backend.args[0][1][0]
    r_folder = pristine.parent
    _work_folder(r_folder, "r", work_root({"LOCALAPPDATA": str(tmp_path / "local")}))
    assert pristine == r_folder / "pristine.fbsdev"
    assert backend.args[0][1] == (pristine, r_folder / "c4cli_restore.log")
    gate = r_folder / "g1.fbsdev"
    assert backend.args[1][1] == (gate, r_folder / "out", r_folder / "c4cli_gate_1.log")
    assert backend.args[2][1] == (gate, r_folder / PROJECT35, r_folder)

    backend.args.clear()
    runner.execute(prepared)
    assert backend.args[-1] == (
        "execute", (r_folder / PROJECT35, r_folder / RESULT, r_folder / MESSAGES),
    )  # fmt: skip
    # The logs and the report are kept in the run's workdir; other files are not.
    kept = {p.name for p in run.workdir.iterdir()}
    assert kept == {
        "c4cli_restore.log", "c4cli_gate_1.log", "p35_inventory.txt", RESULT, MESSAGES,
    }  # fmt: skip


def test_each_run_has_its_own_work_folder_and_a_rerun_starts_fresh(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend(_all_suites_report())
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    other = dataclasses.replace(run, workdir=tmp_path / "state" / "work" / "r0002")
    backend.args.clear()
    runner.prepare(run)
    first = backend.args[0][1][0].parent
    (first / "leftover.log").write_text("old\n", encoding="utf-8")
    runner.prepare(other)
    second = backend.args[3][1][0].parent
    assert second != first
    runner.prepare(run)
    assert backend.args[6][1][0].parent == first
    assert not (first / "leftover.log").exists()


def test_prepare_writes_rendered_tests_into_new_folders_as_utf8(
    r6: Config,
    project: CodesysProject,
    tmp_path: Path,
    windows_text_defaults: None,
) -> None:
    from mt4plc.plans import Manifest
    from mt4plc.platforms.base import RenderedTests

    source = (project.root / APP / "TS_Valve.fb.st").read_text(encoding="utf-8")
    text = source.replace("TS_Valve", "TS_Gen") + "// Prüfung\n"
    relative = f"{APP}/Generated/Tests/TS_Gen.fb.st"
    rendered = RenderedTests({relative: text}, Manifest("p1", "counit", "TS_Gen", {}))
    backend = RecordingBackend()
    runner = _runner(backend, tmp_path)
    valve, _ = r6.targets
    check = runner.check((Suite(valve, TestRef("TS_Valve")),), project, baseline=False)
    run = RunPlan(
        project, tmp_path / "state" / "work" / "r0003", check,
        (Suite(valve, TestRef("TS_Gen", rendered)),), (M_VALVE,), {M_VALVE.id: ("TS_Gen",)},
    )  # fmt: skip
    runner.prepare(run)
    gate = backend.compiled_roots[-1]
    written = (gate / relative).read_bytes().decode("utf-8")
    assert written.replace("\r\n", "\n") == text
    assert (gate / APP / "TS_Gen_Shadow.fb.st").is_file()


def _gate_report(*errors: tuple[str, str]) -> str:
    """c4-cli output with one error per (object, message); objects under the gate's Mutants."""
    lines = ["Typify code...", "Generate code..."]
    for object_name, message in errors:
        lines.append(f"{message} ")
        lines.append(
            f"C:\\w\\r0123456789\\g1.fbsdev\\Application.iecapp^\\Mutants\\{object_name}.fb.st^"
            "\\Call.meth.st (3, 4, length: 2)"
        )
    lines.append(f"Build complete -- {len(errors)} errors, 0 warnings : No download possible")
    return "\n".join(lines) + "\n"


def _extra_valve_mutants(count: int) -> tuple[Mutant, ...]:
    """More mutants at M_VALVE's position (R6 FB_Valve line 19, column 26), distinct ids."""
    return tuple(
        dataclasses.replace(M_VALVE, id=f"m_000000{0xD0 + i:02x}", replacement=op)
        for i, op in zip(range(count), itertools.cycle(["<", "<=", "=", "<>"]), strict=False)
    )


def test_prepare_drops_every_mutant_of_one_gate_at_once_and_joins_their_messages(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    backend.compile_outputs = [
        _gate_report(
            ("FB_Valve_Mut_m_0000000a", "Cannot convert type 'UDINT' to type 'TIME'"),
            ("FB_Valve_Mut_m_0000000a", "Type mismatch"),
            ("FB_Valve_Mut_m_0000000b", "Type mismatch"),
            ("FB_Valve_Mut_m_0000000c", "Type mismatch"),
        ),
        "",
    ]
    prepared = runner.prepare(run)
    assert prepared.compile_errors == {
        "m_0000000a": "Cannot convert type 'UDINT' to type 'TIME'; Type mismatch",
        "m_0000000b": "Type mismatch",
        "m_0000000c": "Type mismatch",
    }


def test_prepare_fails_when_the_gate_has_errors_in_mutants_and_outside_them(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    output = _gate_report(("FB_Valve_Mut_m_0000000a", "Type mismatch")).replace(
        "Build complete -- 1 errors",
        "Identifier 'X' not defined \nC:\\w\\MUT_RUNNER.prg.st (1, 0, length: 1)\n"
        "Build complete -- 2 errors",
    )
    backend.compile_outputs = [output]
    with pytest.raises(ToolFailure, match=r"not mutants \(MUT_RUNNER\.prg\.st line 1: Identifier"):
        runner.prepare(run)


def test_prepare_names_at_most_shown_unmapped_errors_and_the_gate_log(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    from mt4plc.platforms.codesys.runner import SHOWN_UNMAPPED

    backend = RecordingBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    output = "".join(
        f"Identifier 'X{i}' not defined \nC:\\w\\MUT_RUNNER.prg.st ({i + 1}, 0, length: 1)\n"
        for i in range(SHOWN_UNMAPPED + 1)
    )
    backend.compile_outputs = [output]
    with pytest.raises(ToolFailure) as failure:
        runner.prepare(run)
    shown = "; ".join(
        f"MUT_RUNNER.prg.st line {i + 1}: Identifier 'X{i}' not defined"
        for i in range(SHOWN_UNMAPPED)
    )
    gate_log = backend.args[-1][1][2]
    assert str(failure.value) == (
        "the generated harness does not compile for reasons that are not mutants "
        f"({shown}); see {gate_log}"
    )


def test_prepare_says_so_when_a_failed_gate_has_no_diagnostics(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    backend.compile_outputs = ["c4-cli: internal error\n"]
    with pytest.raises(ToolFailure, match=r"not mutants \(no mutant diagnostics\); see "):
        runner.prepare(run)


def test_prepare_gives_up_after_gate_attempts_each_with_its_own_copy_and_log(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    from mt4plc.platforms.codesys.runner import GATE_ATTEMPTS

    backend = RecordingBackend()
    runner = _runner(backend, tmp_path)
    run = _plan(r6, project, tmp_path, runner)
    extra = _extra_valve_mutants(GATE_ATTEMPTS + 1)
    run = dataclasses.replace(
        run,
        mutants=run.mutants + extra,
        evaluators={**run.evaluators, **{m.id: ("TS_Valve",) for m in extra}},
    )
    # Every attempt reports a new mutant; the attempt after the last would compile.
    backend.compile_outputs = [
        _gate_report((f"FB_Valve_Mut_{m.id}", "Type mismatch")) for m in extra[:GATE_ATTEMPTS]
    ] + [""]
    backend.args.clear()
    with pytest.raises(ToolFailure) as failure:
        runner.prepare(run)
    compiles = [args for step, args in backend.args if step == "compile"]
    r_folder = compiles[0][0].parent
    assert [args[0].name for args in compiles] == [
        f"g{n}.fbsdev" for n in range(1, GATE_ATTEMPTS + 1)
    ]
    assert [args[2] for args in compiles] == [
        r_folder / f"c4cli_gate_{n}.log" for n in range(1, GATE_ATTEMPTS + 1)
    ]
    assert str(failure.value) == (
        f"the harness still does not compile after {GATE_ATTEMPTS} attempts; "
        f"see {r_folder / f'c4cli_gate_{GATE_ATTEMPTS}.log'}"
    )


def test_stage_timings_add_up_over_attempts_to_the_millisecond(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    class Ticks:
        def __init__(self) -> None:
            self.n = 0

        def __call__(self) -> float:
            self.n += 1
            return self.n * 1.2344

    backend = RecordingBackend(_all_suites_report())
    runner = CodesysRunner(
        lambda codesys: backend,
        environ={"LOCALAPPDATA": str(tmp_path / "local")},
        lock=_no_lock,
        clock=Ticks(),
    )
    run = _plan(r6, project, tmp_path, runner)
    backend.compile_outputs = [_gate_report(("FB_Valve_Mut_m_0000000a", "Type mismatch")), ""]
    result = runner.execute(runner.prepare(run))
    # Each stage lasts one tick (1.2344 s), kept to the millisecond; "gate" ran twice.
    assert result.timings_s["copy"] == 1.234
    assert result.timings_s["gate"] == 2.468


# ---- execute


def _prepared_with_missing(
    r6: Config, project: CodesysProject, tmp_path: Path, runner: CodesysRunner, count: int
) -> PreparedRun:
    from mt4plc.platforms.codesys.outcomes import RunTarget
    from mt4plc.platforms.codesys.runner import _State

    run = _plan(r6, project, tmp_path, runner)
    folder = tmp_path / "w" / "r0123456789"
    folder.mkdir(parents=True)
    ids = tuple(f"m_{n:08x}" for n in range(1, count + 1))
    return PreparedRun(
        run, {}, _State(folder, folder / PROJECT35, (RunTarget("TS_Valve", ids),), {})
    )


@pytest.mark.parametrize(
    ("count", "listed"),
    [
        (10, "m_00000001, m_00000002, m_00000003, m_00000004, m_00000005, m_00000006, "
             "m_00000007, m_00000008, m_00000009, m_0000000a"),
        (11, "m_00000001, m_00000002, m_00000003, m_00000004, m_00000005, m_00000006, "
             "m_00000007, m_00000008, m_00000009, m_0000000a and 1 more"),
        (13, "m_00000001, m_00000002, m_00000003, m_00000004, m_00000005, m_00000006, "
             "m_00000007, m_00000008, m_00000009, m_0000000a and 3 more"),
    ],
)  # fmt: skip
def test_execute_lists_at_most_ten_mutants_without_a_result(
    r6: Config, project: CodesysProject, tmp_path: Path, count: int, listed: str
) -> None:
    runner = _runner(FakeBackend(_report(_case("fbTestSuiteReal_T1", "Test_Open"))), tmp_path)
    prepared = _prepared_with_missing(r6, project, tmp_path, runner, count)
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    assert str(failure.value) == (
        f"the test report has no complete result for {count} mutant(s) ({listed}); the run "
        "cannot be completed within 60 s; if the tests need longer, raise it with "
        f"`mt4plc run --timeout SECONDS`; see {prepared.run.workdir / RESULT}"
    )


def test_a_runtime_fault_message_is_read_as_utf8_with_replacement(
    r6: Config, project: CodesysProject, tmp_path: Path, windows_text_defaults: None
) -> None:
    backend = RecordingBackend('<testsuites tests="0" errors="0" />')
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_plan(r6, project, tmp_path, runner))
    # The detail follows the colon directly and starts with X (so a strip of other characters
    # than ":" shows), and the line has a UTF-8 "é" and a byte that is no UTF-8 at all.
    backend.messages = ""
    original_execute = backend.execute

    def execute(project35: Path, result: Path, messages: Path, run_s: int) -> None:
        original_execute(project35, result, messages, run_s)
        messages.write_bytes(b"RUNTIME ERROR:Xml \xc3\xa9 \xff\n")

    backend.execute = execute  # type: ignore[method-assign]
    with pytest.raises(
        ToolFailure,
        match=r"^the PLC run job reported an error and recorded no readable operating state "
        r"\(Xml \u00e9 \ufffd\); ",
    ):
        runner.execute(prepared)


# ---- which mutants a suite evaluates


def test_a_suite_takes_its_mutants_by_evaluator_and_orders_helpers_as_configured(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    from mt4plc.platforms.codesys.runner import _suite_mutants

    def mutant(n: int, pou: str) -> Mutant:
        return Mutant(f"m_{n:08x}", SourceRef(pou, f"{pou}.fn.st"), 1, 1, "ROR", ">", ">=")

    own = mutant(1, "fb_valve")
    z, b, c, a = mutant(2, "Fn_Z"), mutant(3, "Fn_B"), mutant(4, "Fn_C"), mutant(5, "Fn_A")
    unevaluated = mutant(6, "Fn_A")
    target = dataclasses.replace(r6.targets[0], mutate_helpers=("fn_c", "Fn_A", "FN_B"))
    run = RunPlan(
        project, tmp_path, None, (), (z, b, own, c, unevaluated, a),
        {m.id: ("TS_Valve",) for m in (own, z, b, c, a)},
    )  # fmt: skip
    mine, helpers = _suite_mutants(run, "TS_Valve", target, set())
    assert mine == [own]
    # configured order (case-insensitive), then helpers that are not configured
    assert helpers == [("Fn_C", [c]), ("Fn_A", [a]), ("Fn_B", [b]), ("Fn_Z", [z])]


# ---------------------------------------------------------------------- phase 4b
# One check runs one harness with every target's baseline suite (author decision 2026-12-10); a
# runtime fault names the state and the mutant to exclude; `run --timeout` bounds the PLC run.
# Suite names: the harness numbers the targets T1, T2, ... in suite order (as in a run).
R5_FAULT = R6.parents[2] / "codesys_outputs" / "codesys_messages_r5_runtime_fault.log"
EXCLUDE = '`mt4plc mutants exclude {} --reason "PLC runtime fault"`'


def _both(r6: Config) -> tuple[Suite, Suite]:
    valve, pump = r6.targets
    return Suite(valve, TestRef("TS_Valve")), Suite(pump, TestRef("TS_Pump"))


def test_check_runs_one_harness_with_the_baseline_suite_of_every_target(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    report = _report(
        _case("fbTestSuiteReal_T1", "Test_Open"), _case("fbTestSuiteReal_T2", "Test_Run")
    )
    backend = FakeBackend(report)
    record = _runner(backend, tmp_path).check(_both(r6), project)

    assert [step for step, _ in backend.calls] == [
        "restore", "compile", "materialize", "compile", "materialize", "restart", "execute",
    ]  # fmt: skip
    harness = _app(backend.compiled_roots[1])
    runner_text = (harness / "MUT_RUNNER.prg.st").read_text(encoding="utf-8")
    assert "fbTestSuiteReal_T1 : TS_Valve_Shadow;" in runner_text
    assert "fbTestSuiteReal_T2 : TS_Pump_Shadow;" in runner_text
    assert "fbTestSuiteMutant_" not in runner_text
    assert (harness / "TS_Valve_Shadow.fb.st").is_file()
    assert (harness / "TS_Pump_Shadow.fb.st").is_file()
    assert record.ok is True
    assert record.baseline_ok is True
    assert record.messages == ()
    assert backend.run_seconds == [60]
    # one harness, one restart, one baseline run: each stage once, one tick each
    assert record.timings_s == {
        "compile": 1.0, "build": 1.0, "harness": 1.0, "restart": 1.0, "baseline": 1.0,
    }  # fmt: skip


@pytest.mark.parametrize(
    ("cases", "messages"),
    [
        (
            [_case("fbTestSuiteReal_T1", "Test_Open"),
             _case("fbTestSuiteReal_T2", "Test_Run", failed=True)],
            ("TS_Pump: Test_Run",),
        ),
        (
            [_case("fbTestSuiteReal_T2", "Test_Run", failed=True),
             _case("fbTestSuiteReal_T1", "Test_Open", failed=True)],
            ("TS_Valve: Test_Open", "TS_Pump: Test_Run"),  # in suite order
        ),
        (
            [_case("fbTestSuiteReal_T1", "Test_Open")],
            ("TS_Pump: no result for the unmutated tests within 60 s; if the tests need "
             "longer, raise it with `mt4plc check --timeout SECONDS`",),
        ),
    ],
)  # fmt: skip
def test_check_names_each_target_whose_baseline_fails(
    r6: Config,
    project: CodesysProject,
    tmp_path: Path,
    cases: list[str],
    messages: tuple[str, ...],
) -> None:
    record = _runner(FakeBackend(_report(*cases)), tmp_path).check(_both(r6), project)
    assert record.ok is True
    assert record.baseline_ok is False
    assert record.messages == messages


def test_check_takes_the_lock_once_and_names_every_target(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    labels: list[str] = []

    @contextlib.contextmanager
    def lock(label: str) -> Iterator[None]:
        labels.append(label)
        yield

    backend = FakeBackend(
        _report(_case("fbTestSuiteReal_T1", "Test_Open"), _case("fbTestSuiteReal_T2", "Test_Run"))
    )
    runner = CodesysRunner(
        lambda codesys: backend, environ={"LOCALAPPDATA": str(tmp_path)}, lock=lock, clock=Steps()
    )
    runner.check(_both(r6), project)
    assert labels == ["mt4plc check FB_Valve FB_Pump"]


def test_a_check_for_other_targets_builds_its_harness_in_its_own_folder(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend(_report(_case("fbTestSuiteReal_T1", "Test_Open")))
    runner = _runner(backend, tmp_path)
    valve, pump = _both(r6)
    runner.check((valve,), project)
    runner.check((pump,), project)
    harnesses = [args[0] for step, args in backend.args if step == "compile"][1:]
    assert len(harnesses) == 2
    assert harnesses[0].parent != harnesses[1].parent
    assert harnesses[0].parent.parent == harnesses[1].parent.parent  # both in the check's folder


def test_a_runtime_fault_in_check_is_a_failed_baseline(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend('<testsuites tests="0" errors="0" />')
    backend.messages = R5_FAULT.read_text(encoding="utf-8")
    record = _runner(backend, tmp_path).check(_both(r6), project)
    messages = backend.args[-1][1][2]
    assert record.ok is True
    assert record.baseline_ok is False
    assert record.inventory == ("Application", "FB_Valve", "Open")
    assert record.messages == (
        "the PLC application went into the exception state (OperatingState 4129): "
        f"Value cannot be null.; see {messages}",
    )


def _valve_report() -> str:
    """TS_Valve's baseline suite and M_VALVE's suite, both passing."""
    return _report(
        _case("fbTestSuiteReal_T1", "Test_Open"),
        _case("fbTestSuiteMutant_m_0000000a_T1", "Test_Open"),
    )


def _single(
    r6: Config,
    project: CodesysProject,
    tmp_path: Path,
    runner: CodesysRunner,
    timeout_s: float | None = None,
) -> RunPlan:
    valve = r6.targets[0]
    check = runner.check((Suite(valve, TestRef("TS_Valve")),), project, baseline=False)
    return RunPlan(
        project, tmp_path / "state" / "work" / "r0004", check,
        (Suite(valve, TestRef("TS_Valve")),), (M_VALVE,), {M_VALVE.id: ("TS_Valve",)},
        timeout_s,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("messages", "fault"),
    [
        ("RUNTIME ERROR: boom\nOperatingState: 32\n",
         "the PLC application went into the exception state (OperatingState 32): boom"),
        ("OperatingState: 33\nRUNTIME ERROR: boom\n",
         "the PLC application went into the exception state (OperatingState 33): boom"),
        ("RUNTIME ERROR: boom\nOperatingState:  4129 \n",
         "the PLC application went into the exception state (OperatingState 4129): boom"),
        ("RUNTIME ERROR: first\nRUNTIME ERROR: second\nOperatingState: 32\nOperatingState: 1\n",
         "the PLC application went into the exception state (OperatingState 32): first"),
    ],
)  # fmt: skip
def test_a_runtime_fault_of_one_mutant_names_the_state_and_how_to_exclude_it(
    r6: Config, project: CodesysProject, tmp_path: Path, messages: str, fault: str
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = messages
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_single(r6, project, tmp_path, runner))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    assert str(failure.value) == (
        f"{fault}; mutant m_0000000a causes it; exclude it with "
        f"{EXCLUDE.format('m_0000000a')}; see {prepared.run.workdir / MESSAGES}"
    )
    assert (prepared.run.workdir / MESSAGES).is_file()


def test_a_runtime_fault_with_no_mutant_left_points_at_the_unmutated_tests(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = "RUNTIME ERROR: boom\nOperatingState: 32\n"
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_single(r6, project, tmp_path, runner))
    prepared = dataclasses.replace(prepared, compile_errors={M_VALVE.id: "Type mismatch"})
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    assert str(failure.value) == (
        "the PLC application went into the exception state (OperatingState 32): boom; "
        "no mutant ran, so the unmutated tests fault; fix them, then `mt4plc check`; "
        f"see {prepared.run.workdir / MESSAGES}"
    )


def test_a_runtime_fault_counts_only_the_mutants_that_ran(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = "RUNTIME ERROR: boom\nOperatingState: 4129\n"
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_plan(r6, project, tmp_path, runner))
    prepared = dataclasses.replace(prepared, compile_errors={M_VALVE.id: "Type mismatch"})
    with pytest.raises(ToolFailure, match=r"; one of the 2 mutants in this run causes it; "):
        runner.execute(prepared)


def test_an_operating_state_without_a_runtime_error_is_no_fault(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend(_valve_report())
    backend.messages = "Captured at: x\nOperatingState: 32\nruntime error: lower case\n"
    runner = _runner(backend, tmp_path)
    result = runner.execute(runner.prepare(_single(r6, project, tmp_path, runner)))
    assert result.baseline == {"TS_Valve": True}


@pytest.mark.parametrize(
    ("timeout_s", "seconds"), [(None, 60), (90.5, 91), (60.0, 60), (60.01, 61), (0.2, 1), (1, 1)]
)
def test_run_bounds_the_plc_run_by_its_timeout_rounded_up(
    r6: Config, project: CodesysProject, tmp_path: Path, timeout_s: float | None, seconds: int
) -> None:
    from mt4plc.platforms.codesys.runner import run_seconds

    assert run_seconds(timeout_s) == seconds
    backend = FakeBackend(_valve_report())
    runner = _runner(backend, tmp_path)
    run = _single(r6, project, tmp_path, runner, timeout_s)
    runner.execute(runner.prepare(run))
    assert backend.run_seconds == [seconds]


def test_a_run_without_a_messages_log_has_no_fault(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    class NoLog(FakeBackend):
        def execute(self, project35: Path, result: Path, messages: Path, run_s: int) -> None:
            result.write_text(self.report, encoding="utf-8")

    runner = _runner(NoLog(_valve_report()), tmp_path)
    run = _single(r6, project, tmp_path, runner)
    result = runner.execute(runner.prepare(run))
    assert result.baseline == {"TS_Valve": True}
    assert not (run.workdir / MESSAGES).exists()


# ---------------------------------------------------------------------- phase 4b, round 2
@pytest.mark.parametrize(("timeout_s", "seconds"), [(None, 60), (90.5, 91), (0.2, 1), (120, 120)])
def test_check_bounds_the_baseline_run_by_its_timeout_rounded_up(
    r6: Config, project: CodesysProject, tmp_path: Path, timeout_s: float | None, seconds: int
) -> None:
    # check --timeout (author decision 2026-12-11): the same meaning and default as run --timeout.
    report = _report(
        _case("fbTestSuiteReal_T1", "Test_Open"), _case("fbTestSuiteReal_T2", "Test_Run")
    )
    backend = FakeBackend(report)
    record = _runner(backend, tmp_path).check(_both(r6), project, timeout_s=timeout_s)
    assert record.baseline_ok is True
    assert backend.run_seconds == [seconds]


def test_a_check_without_a_baseline_runs_no_plc_whatever_the_timeout(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend()
    record = _runner(backend, tmp_path).check(_both(r6), project, baseline=False, timeout_s=5)
    assert record.baseline_ok is None
    assert backend.run_seconds == []


ADDED = "(* an object added by the test; its text is not read here *)\n"


def _with_objects(r6: Config, tmp_path: Path, *names: str) -> CodesysProject:
    """A copy of R6 with the named files added to its application folder."""
    root = Path(shutil.copytree(r6.project_path, tmp_path / "copy" / r6.project_path.name))
    for name in names:
        (root / APP / name).write_bytes(ADDED.encode())
    return r6.platform.open_project(root, r6.settings)  # type: ignore[return-value]


class _NoBackend:
    """A backend factory that must not be called: a refused project reaches no tool."""

    def __init__(self) -> None:
        self.called = False

    def __call__(self, project: CodesysProject) -> FakeBackend:
        self.called = True
        return FakeBackend()


def _refusing_runner(tmp_path: Path, factory: _NoBackend) -> CodesysRunner:
    return CodesysRunner(
        factory, environ={"LOCALAPPDATA": str(tmp_path / "local")}, lock=_no_lock, clock=Steps()
    )


@pytest.mark.parametrize("name", ["G.gvl", "E.enum", "S.struct", "U.union", "LOUD.GVL"])
def test_check_refuses_a_project_with_a_gvl_or_a_dut_other_than_an_alias(
    r6: Config, tmp_path: Path, name: str
) -> None:
    # Author decision 2026-12-10: the CODESYS 3.5 build does not carry GVLs and non-alias DUTs
    # yet, so check and run refuse such a project (exit 5) before any tool step.
    copy = _with_objects(r6, tmp_path, name)
    factory = _NoBackend()
    with pytest.raises(PlatformNotSupported) as error:
        _refusing_runner(tmp_path, factory).check(_both(r6), copy)
    assert str(error.value) == (
        f"{copy.root} holds objects that the CODESYS 3.5 build does not carry yet: "
        f"Application.iecapp^/{name} (GVLs *.gvl and DUTs *.enum, *.struct, *.union); check, "
        "run and verify refuse such a project for now, reading it and `mutants generate` do not"
    )
    assert factory.called is False
    assert not (tmp_path / "local").exists()


def test_the_refusal_names_every_such_object_in_path_order(r6: Config, tmp_path: Path) -> None:
    copy = _with_objects(r6, tmp_path, "Z.union", "A.gvl", "M.alias", "C.enum")
    with pytest.raises(
        PlatformNotSupported,
        match=re.escape(
            "carry yet: Application.iecapp^/A.gvl, Application.iecapp^/C.enum, "
            "Application.iecapp^/Z.union (GVLs"
        ),
    ):
        _refusing_runner(tmp_path, _NoBackend()).check(_both(r6), copy, baseline=False)


def test_an_alias_is_carried_so_a_project_with_one_is_checked(r6: Config, tmp_path: Path) -> None:
    copy = _with_objects(r6, tmp_path, "Speed.alias")
    assert copy.declarations() == (ADDED,)  # read as a declaration, and not refused
    backend = FakeBackend()
    record = _runner(backend, tmp_path).check(_both(r6), copy, baseline=False)
    assert record.ok is True
    assert [step for step, _ in backend.calls] == ["restore", "compile", "materialize"]


def test_prepare_refuses_a_project_with_a_gvl_even_with_a_valid_check(
    r6: Config, tmp_path: Path
) -> None:
    copy = _with_objects(r6, tmp_path, "G.gvl")
    check = CheckRecord(copy.source_hash(), ok=True, baseline_ok=True)
    valve = r6.targets[0]
    run = RunPlan(
        copy, tmp_path / "w", check, (Suite(valve, TestRef("TS_Valve")),), (M_VALVE,),
        {M_VALVE.id: ("TS_Valve",)},
    )  # fmt: skip
    factory = _NoBackend()
    with pytest.raises(PlatformNotSupported, match=re.escape("Application.iecapp^/G.gvl (GVLs")):
        _refusing_runner(tmp_path, factory).prepare(run)
    assert factory.called is False
    assert not (tmp_path / "local").exists()


def test_prepare_asks_for_a_check_before_it_refuses_the_objects(r6: Config, tmp_path: Path) -> None:
    copy = _with_objects(r6, tmp_path, "G.gvl")
    run = RunPlan(copy, tmp_path / "w", None, (), (), {})
    with pytest.raises(CheckRequired):
        _refusing_runner(tmp_path, _NoBackend()).prepare(run)


# Finding 1 (provisional): verify refuses what check and run refuse, through the platform.
def test_the_codesys_platform_refuses_a_gvl_for_verify_with_the_same_message(
    r6: Config, tmp_path: Path
) -> None:
    from mt4plc.platforms.codesys import CODESYS

    copy = _with_objects(r6, tmp_path, "Limits.gvl", "Speed.alias")
    with pytest.raises(PlatformNotSupported) as error:
        CODESYS.refuse_unsupported(copy)
    assert str(error.value) == (
        f"{copy.root} holds objects that the CODESYS 3.5 build does not carry yet: "
        "Application.iecapp^/Limits.gvl (GVLs *.gvl and DUTs *.enum, *.struct, *.union); check, "
        "run and verify refuse such a project for now, reading it and `mutants generate` do not"
    )


def test_the_codesys_platform_refuses_nothing_in_a_project_without_them(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    from mt4plc.platforms.codesys import CODESYS

    CODESYS.refuse_unsupported(project)  # R6: POUs only
    CODESYS.refuse_unsupported(_with_objects(r6, tmp_path, "Speed.alias"))  # an alias is carried


def test_the_refusal_needs_a_codesys_project(r6: Config, tmp_path: Path) -> None:
    from mt4plc.platforms.codesys import CODESYS
    from tests.platforms.fake import FakeProject

    with pytest.raises(TypeError, match="needs a CODESYS project, not FakeProject"):
        CODESYS.refuse_unsupported(FakeProject({}))


# Finding 3: one harness runs every suite in DEFAULT_RUN_S unless --timeout says otherwise; a suite
# that did not finish has no result, and the message says how to give the tests more time.
def test_a_check_whose_baseline_suite_did_not_finish_names_its_timeout(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend(_report(_case("fbTestSuiteReal_T1", "Test_Open")))
    record = _runner(backend, tmp_path).check(_both(r6), project, timeout_s=89.2)
    assert record.baseline_ok is False
    assert record.messages == (
        "TS_Pump: no result for the unmutated tests within 90 s; if the tests need longer, "
        "raise it with `mt4plc check --timeout SECONDS`",
    )


def test_a_failing_suite_next_to_an_unfinished_one_keeps_its_own_message(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend(_report(_case("fbTestSuiteReal_T1", "Test_Open", failed=True)))
    record = _runner(backend, tmp_path).check(_both(r6), project)
    assert record.messages == (
        "TS_Valve: Test_Open",
        "TS_Pump: no result for the unmutated tests within 60 s; if the tests need longer, "
        "raise it with `mt4plc check --timeout SECONDS`",
    )


def test_a_run_whose_baseline_suite_did_not_finish_is_incomplete_and_names_run_timeout(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # The mutant's suite ran, the baseline suite did not: the run cannot be completed (exit 4),
    # rather than "the unmutated tests failed".
    backend = FakeBackend(_report(_case("fbTestSuiteMutant_m_0000000a_T1", "Test_Open")))
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_single(r6, project, tmp_path, runner, timeout_s=120))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    assert str(failure.value) == (
        "the test report has no result for the unmutated tests of TS_Valve; the run cannot be "
        "completed within 120 s; if the tests need longer, raise it with "
        f"`mt4plc run --timeout SECONDS`; see {prepared.run.workdir / RESULT}"
    )


def test_a_run_missing_both_mutant_and_baseline_suites_names_both(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    runner = _runner(FakeBackend(_report()), tmp_path)
    prepared = runner.prepare(_single(r6, project, tmp_path, runner, timeout_s=0.5))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    assert str(failure.value) == (
        "the test report has no complete result for 1 mutant(s) (m_0000000a) and no result for "
        "the unmutated tests of TS_Valve; the run cannot be completed within 1 s; if the tests "
        f"need longer, raise it with `mt4plc run --timeout SECONDS`; see "
        f"{prepared.run.workdir / RESULT}"
    )


def test_a_run_without_both_baseline_suites_names_both_test_fbs_in_target_order(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    # Every mutant suite ran, neither baseline suite did (finding 3, both R6 targets).
    report = _all_suites_report(without="fbTestSuiteReal_")
    runner = _runner(FakeBackend(report), tmp_path)
    prepared = runner.prepare(_plan(r6, project, tmp_path, runner))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    assert str(failure.value) == (
        "the test report has no result for the unmutated tests of TS_Valve, TS_Pump; the run "
        "cannot be completed within 60 s; if the tests need longer, raise it with "
        f"`mt4plc run --timeout SECONDS`; see {prepared.run.workdir / RESULT}"
    )


# ---------------------------------------------------------------------- phase 4b code review
# Finding 5: the run job also writes RUNTIME ERROR when an online call timed out while the PLC
# was in a normal (nonzero) state. Only bit 32 (0x20) of the recorded state is a runtime fault.
NOT_ANSWERED = (
    "the PLC did not answer in time (OperatingState {state}): Operation has timed out; this is "
    "not caused by the tests or a mutant; run again; see {log}"
)
NO_STATE = (
    "the PLC run job reported an error and recorded no readable operating state ({detail}); "
    "mt4plc cannot tell a runtime fault of the tests or a mutant from a PLC that did not answer "
    "in time; run again; see {log}"
)


@pytest.mark.parametrize(
    "state",
    [
        "4097",  # a normal run's state (bit 12 and bit 0; 0x1001): no bit 32
        "1",
        "64",  # bit 64 is not bit 32
        "4063",  # 0xFDF: every bit up to 2048 except 32
        "0",
    ],
)
def test_a_timeout_in_a_normal_state_is_a_tool_failure_that_blames_no_mutant(
    r6: Config, project: CodesysProject, tmp_path: Path, state: str
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = f"RUNTIME ERROR: Operation has timed out\nOperatingState: {state}\n"
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_single(r6, project, tmp_path, runner))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    log = prepared.run.workdir / MESSAGES
    assert str(failure.value) == NOT_ANSWERED.format(state=state, log=log)
    assert log.is_file()  # the logs are kept


@pytest.mark.parametrize(
    ("messages", "detail"),
    [
        ("RUNTIME ERROR: boom\n", "boom"),
        ("RUNTIME ERROR: boom\nOperatingState: unknown\n", "boom"),
        ("RUNTIME ERROR: boom\nOperatingState: -32\n", "boom"),
    ],
)
def test_a_runtime_error_without_a_readable_state_blames_no_mutant_either(
    r6: Config, project: CodesysProject, tmp_path: Path, messages: str, detail: str
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = messages
    runner = _runner(backend, tmp_path)
    prepared = runner.prepare(_single(r6, project, tmp_path, runner))
    with pytest.raises(ToolFailure) as failure:
        runner.execute(prepared)
    log = prepared.run.workdir / MESSAGES
    assert str(failure.value) == NO_STATE.format(detail=detail, log=log)


def test_a_timeout_in_a_normal_state_during_check_is_a_tool_failure_not_a_failed_baseline(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend('<testsuites tests="0" errors="0" />')
    backend.messages = "RUNTIME ERROR: Operation has timed out\nOperatingState: 4097\n"
    with pytest.raises(ToolFailure) as failure:
        _runner(backend, tmp_path).check(_both(r6), project)
    log = backend.args[-1][1][2]  # the messages log the baseline run wrote
    assert str(failure.value) == NOT_ANSWERED.format(state="4097", log=log)


def test_check_without_a_readable_state_is_a_tool_failure_too(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = RecordingBackend('<testsuites tests="0" errors="0" />')
    backend.messages = "RUNTIME ERROR: boom\n"
    with pytest.raises(ToolFailure) as failure:
        _runner(backend, tmp_path).check(_both(r6), project)
    log = backend.args[-1][1][2]
    assert str(failure.value) == NO_STATE.format(detail="boom", log=log)
