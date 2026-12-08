"""The codesys runner's glue (plan §3.3, §3.3a), on the R6 fixture with a fake tool backend.

The fake backend stands in for c4-cli, CODESYS 3.5 and the virtual PLC: it records the calls and
answers what the tools answer (compile output in c4-cli's format, an xUnit report in CoUnit's).
The harness files themselves are generated for real, from the R6 sources.
"""

from __future__ import annotations

import contextlib
import dataclasses
import itertools
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import load_config
from mt4plc.errors import ToolFailure, UsageError
from mt4plc.model import Mutant, MutantResult, MutantStatus, SourceRef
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

    def execute(self, project35: Path, result: Path, messages: Path) -> None:
        self.calls.append(("execute", project35))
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
    first = runner.check(valve, TestRef("TS_Valve"), project, baseline=False)
    second = runner.check(pump, TestRef("TS_Pump"), project, baseline=False)

    assert [step for step, _ in backend.calls] == ["restore", "compile", "materialize"]
    copy = backend.calls[0][1]
    assert copy.parent.parent == work_root({"LOCALAPPDATA": str(tmp_path / "local")})
    assert copy != project.root
    assert first.ok
    assert first.baseline_ok is None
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
    record = _runner(backend, tmp_path).check(r6.targets[0], TestRef("TS_Valve"), project)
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
    record = _runner(backend, tmp_path).check(r6.targets[0], TestRef("TS_Valve"), project)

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
        r6.targets[0], TestRef("TS_Valve"), project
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
    record = _runner(backend, tmp_path).check(r6.targets[0], TestRef("TS_Valve"), project)
    assert not record.ok
    assert record.baseline_ok is None
    assert record.messages[:2] == (
        "the test harness does not compile:",
        "TS_Valve_Shadow.fb.st line 3: 'Open' is no component of 'ITF_Valve'",
    )
    assert "restart" not in [step for step, _ in backend.calls]


def test_check_raises_on_a_runtime_fault(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    backend = FakeBackend('<testsuites tests="0" errors="0" />')
    backend.messages = "Captured at: x\nRUNTIME ERROR: exception state\nOperatingState: 32\n"
    with pytest.raises(ToolFailure, match=r"runtime fault \(exception state\)"):
        _runner(backend, tmp_path).check(r6.targets[0], TestRef("TS_Valve"), project)


def test_check_without_a_baseline_result_fails_the_baseline(
    r6: Config, project: CodesysProject, tmp_path: Path
) -> None:
    record = _runner(FakeBackend(_report()), tmp_path).check(
        r6.targets[0], TestRef("TS_Valve"), project
    )
    assert record.baseline_ok is False
    assert record.messages == ("TS_Valve: no result for the unmutated tests",)


def test_check_needs_a_codesys_project(r6: Config, tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="needs a CODESYS project"):
        _runner(FakeBackend(), tmp_path).check(r6.targets[0], TestRef("TS_Valve"), object())  # type: ignore[arg-type]


# ---------------------------------------------------------------------- prepare / execute
def _plan(r6: Config, project: CodesysProject, tmp_path: Path, runner: CodesysRunner) -> RunPlan:
    valve, pump = r6.targets
    check = runner.check(valve, TestRef("TS_Valve"), project, baseline=False)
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
    with pytest.raises(ToolFailure, match="runtime fault"):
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
    with pytest.raises(ToolFailure, match=r"runtime fault \(Value cannot be null\.\)"):
        runner.execute(prepared)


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
    record = _runner(backend, tmp_path).check(r6.targets[0], TestRef("TS_Gen", rendered), project)
    assert record.baseline_ok is True
    harness = _app(backend.compiled_roots[1])
    assert (harness / "TS_Gen.fb.st").is_file()
    assert (harness / "TS_Gen_Shadow.fb.st").is_file()
    assert not (project.root / APP / "TS_Gen.fb.st").exists()


def test_work_root_without_localappdata_is_under_home() -> None:
    assert work_root({}) == Path.home() / ".local" / "state" / "mt4plc" / "w"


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
    check = runner.check(valve, TestRef("TS_Valve"), project, baseline=False)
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
