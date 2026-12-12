"""app/verify.py: ``verify plcverif`` on the fake platform with a scripted PLCverif.

The scripted tool answers each job with a recorded campaign report (tests/fixtures/reference):
an ``equivalent`` one, a ``counterexample`` one (12 rows) or a NuSMV timeout. Expected counts,
statuses and plan rows follow by hand from that script, the sample project's mutants
(tests/unit/app/conftest.py) and the rules in the module docstring.
"""

from __future__ import annotations

import csv
import io
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from mt4plc import app
from mt4plc.app import jobs, verify
from mt4plc.app.events import MUTANT_RESULT, STAGE_FINISHED, STAGE_STARTED
from mt4plc.app.runlock import RunLockBusy
from mt4plc.app.selection import Selection
from mt4plc.app.verify import tool_from_env
from mt4plc.errors import ConfigError, ToolFailure, UsageError
from mt4plc.model import MutantStatus
from mt4plc.model.session import session_from_json
from mt4plc.mutation import MutationMismatch
from mt4plc.plans import PlanRow, TestPlan, read_csv
from mt4plc.plcverif.analyse import report_path
from mt4plc.plcverif.cli import PlcverifCliError, PlcverifRunResult
from mt4plc.plcverif.sources import comparison_set
from tests.platforms.fake import FakeProject
from tests.support import TWO_TARGETS_TOML, exact, mark_live
from tests.unit.app.conftest import HOST, LINE10, LINE11, PID, PUMP8, PUMP9, SCALE18, Env, ids

if TYPE_CHECKING:
    from collections.abc import Sequence

REFERENCE = Path(__file__).parents[2] / "fixtures" / "reference"
EQUIVALENT = REFERENCE / "R1_g4ltl_ex4" / "plcverif" / "8b98422a-5780-4e6b-bd48-7a4561fb5fcd"
CEX = REFERENCE / "R1_g4ltl_ex4" / "plcverif" / "0189c018-c4b5-454a-a0cb-191bdbe5b51f"
TIMEOUT = REFERENCE / "R2_gen_bit" / "plcverif" / "fb465ed5-fe03-418d-9153-e7c7abcdc92d"

EQUIVALENT_ID = ids(LINE10)[0]
PUMP_IDS = ids(PUMP8 + PUMP9)
CONVEYOR_CEX = ids(LINE10)[1:] + ids(LINE11) + ids(SCALE18)  # Fn_Scale: first owner FB_Conveyor


@dataclass
class Scripted:
    """PLCverif answering each job with a recorded report and log."""

    calls: list[tuple[str, list[str], int]] = field(default_factory=list)  # id, files, timeout

    def folder(self, job_id: str) -> Path:
        if job_id == EQUIVALENT_ID:
            return EQUIVALENT
        return TIMEOUT if job_id in PUMP_IDS else CEX

    def run(
        self,
        *,
        job_id: str,
        source_files: Sequence[Path],
        output_dir: Path,
        nusmv_timeout: int,
        log_path: Path,
    ) -> PlcverifRunResult:
        names = [Path(f).relative_to(output_dir).as_posix() for f in source_files]
        self.calls.append((job_id, names, nusmv_timeout))
        folder = self.folder(job_id)
        (log,) = folder.glob("*.cli.log")
        (report,) = folder.glob("*.report.html")
        shutil.copyfile(log, log_path)
        shutil.copyfile(report, report_path(output_dir, job_id))
        return PlcverifRunResult(True, 0, "", "", ("plcverif",), output_dir)


def _ready(env: Env, *, live: bool = True) -> None:
    """Init, check and generate; then, unless ``live`` is false, a run leaves every mutant live."""
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    if live:
        mark_live(env.root)


def _statuses(env: Env) -> dict[str, tuple[MutantStatus, bool]]:
    rows = app.list_mutants(env.config, env.services, selection=Selection())
    return {row.mutant.id: (row.verdict.status, row.verdict.stale) for row in rows}


def _session(env: Env) -> dict[str, object]:
    data = json.loads((env.root / ".mt4plc" / "session.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _recorded_rows(case: str) -> list[list[str]]:
    """The campaign's tests.csv of the counterexample report, for FB_Conveyor and ``case``."""
    with (CEX / "tests.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    return [
        [case, state, direction, variable.replace("sut.", "FB_Conveyor."), value]
        for _, state, direction, variable, value in rows
    ]


# ====================================================================== analyses


def test_verify_all_live_mutants(env: Env) -> None:
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)
    assert outcome.analysis_id == "v0001"
    assert outcome.nusmv_timeout_s == 60
    # inconclusive: neither equivalent nor a counterexample (plcverif/outcomes.summarize)
    assert outcome.counts == {
        "equivalent": 1,
        "counterexample": 7,
        "nusmv_timeout": 4,
        "inconclusive": 4,
    }
    assert outcome.workdir == ".mt4plc/work/v0001"
    every = ids(LINE10 + LINE11 + SCALE18 + PUMP8 + PUMP9)
    assert sorted(r.mutant_id for r in outcome.results) == sorted(every)
    assert {r.mutant_id: r.target for r in outcome.results} == {
        **dict.fromkeys(ids(LINE10 + LINE11 + SCALE18), "FB_Conveyor"),
        **dict.fromkeys(PUMP_IDS, "FB_Pump"),
    }
    assert {job_id for job_id, _, timeout in tool.calls if timeout == 60} == set(every)
    events = [e.data for e in env.events if e.kind == MUTANT_RESULT]
    assert sorted((e["mutant"], e["status"], e["tool"]) for e in events) == sorted(
        (r.mutant_id, r.outcome, "plcverif") for r in outcome.results
    )
    # one plan: FB_Conveyor's 7 counterexamples share one trace, so they merge into one case
    (plan,) = outcome.plans
    assert (plan.target, plan.cases, plan.rows, plan.path) == ("FB_Conveyor", 1, 12, None)
    assert outcome.to_json()["counts"] == outcome.counts


def test_the_analysis_is_recorded_and_equivalent_overrides_the_status(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, tool=Scripted())
    (analysis,) = session_from_json(_session(env)).analyses
    assert (analysis.tool, analysis.nusmv_timeout_s) == ("plcverif", 60.0)
    assert analysis.results[EQUIVALENT_ID].outcome == "equivalent"
    assert {analysis.results[i].outcome for i in PUMP_IDS} == {"nusmv_timeout"}
    assert all(r.plan is None for r in analysis.results.values())
    # Each result names its target and hashes its job's sources (phase 6).
    assert {i: r.target for i, r in analysis.results.items()} == {
        r.mutant_id: r.target for r in outcome.results
    }
    assert all(
        r.sources_hash is not None and r.sources_hash.startswith("sha256:")
        for r in analysis.results.values()
    )
    statuses = _statuses(env)
    assert statuses[EQUIVALENT_ID] == (MutantStatus.EQUIVALENT, False)
    # an analysis without equivalent verdict leaves the status alone
    assert {statuses[i][0] for i in CONVEYOR_CEX + PUMP_IDS} == {MutantStatus.LIVE}
    summary = json.loads((env.root / ".mt4plc/work/v0001/summary.json").read_text("utf-8"))
    assert {item["mutant"]: item["status"] for item in summary}[EQUIVALENT_ID] == "equivalent"
    assert {item["outcome"] for item in summary if item["mutant"] in PUMP_IDS} == {"nusmv_timeout"}


def test_an_equivalent_verdict_goes_stale_when_its_pou_changes(env: Env) -> None:
    _ready(env)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    conveyor = env.root / "src" / "conveyor.st"
    text = conveyor.read_bytes().replace(b"Speed > 0;", b"Speed > 0; (* edited *)")
    conveyor.write_bytes(text)  # line 10 keeps its tokens where they were
    assert _statuses(env)[EQUIVALENT_ID] == (MutantStatus.EQUIVALENT, True)


def test_a_helper_mutant_is_judged_on_its_target(env: Env) -> None:
    _ready(env)
    tool = Scripted()
    app.verify_plcverif(env.config, env.services, tool=tool)
    helper = ids(SCALE18)[0]
    files = {job_id: names for job_id, names, _ in tool.calls}
    assert files[helper] == [
        "FB_Conveyor.scl",
        f"FB_Conveyor_Mut_{helper}.scl",
        "test.scl",
        "dependencies/Fn_Scale.scl",
        f"dependencies/Fn_Scale_Mut_{helper}.scl",
    ]
    job = env.root / ".mt4plc" / "work" / "v0001" / helper
    copy = (job / f"FB_Conveyor_Mut_{helper}.scl").read_text(encoding="utf-8")
    assert f"Level := Fn_Scale_Mut_{helper}(Speed) + 1;" in copy
    mutated = (job / "dependencies" / f"Fn_Scale_Mut_{helper}.scl").read_text(encoding="utf-8")
    assert f"Fn_Scale_Mut_{helper} := X + 2;" in mutated  # SCALE18[0]: * -> +
    # a mutant of the target itself: the helper is a plain dependency
    assert files[EQUIVALENT_ID][3:] == ["dependencies/Fn_Scale.scl"]


def test_an_emitted_plan_reads_back_imports_and_renders(env: Env) -> None:
    """The --emit-plan file is a phase 3 plan: same id read back, accepted by import and render."""
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, emit_plan=True, tool=Scripted())
    (emitted,) = outcome.plans
    assert emitted.path is not None
    path = env.root / emitted.path
    plan = TestPlan(read_csv(path.read_text(encoding="utf-8")))
    assert plan.id == emitted.id
    # PLCverif names the FB under test "sut"; the plan names the target FB (plan §3.4)
    assert plan.target == "FB_Conveyor"
    assert {row.variable.split(".")[0] for row in plan.rows} == {"FB_Conveyor"}
    imported = app.plan_import(env.config, env.services, path=path, origin="plcverif:v0001")
    assert (imported.id, imported.path, imported.target) == (
        emitted.id,
        emitted.path,
        "FB_Conveyor",
    )
    assert dict(imported.origin) == {"source": "plcverif", "job": "v0001"}
    rendered = app.plan_render(env.config, env.services, plan=emitted.id)
    assert rendered.id == emitted.id
    assert rendered.rendered is not None


def test_emit_plan_writes_and_records_the_plan(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, emit_plan=True, tool=Scripted())
    (emitted,) = outcome.plans
    short = emitted.id.removeprefix("sha256:")[:8]
    assert emitted.path == f".mt4plc/plans/FB_Conveyor_plcverif_{short}.csv"
    session = session_from_json(_session(env))
    (record,) = session.plans
    assert (record.id, record.path, record.target) == (emitted.id, emitted.path, "FB_Conveyor")
    assert dict(record.origin) == {"source": "plcverif", "job": "v0001"}
    (analysis,) = session.analyses
    assert {i: analysis.results[i].plan for i in CONVEYOR_CEX} == dict.fromkeys(
        CONVEYOR_CEX, emitted.id
    )
    assert analysis.results[EQUIVALENT_ID].plan is None
    in_session_order = [m.id for m in session.mutants if m.id in CONVEYOR_CEX]
    case = "mutants_" + "__".join(in_session_order)
    written = (env.root / emitted.path).read_text(encoding="utf-8")
    assert list(csv.reader(io.StringIO(written))) == _recorded_rows(case)


def test_a_second_analysis_is_appended(env: Env) -> None:
    _ready(env)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    # the equivalent mutant is no longer live: the second analysis leaves it out
    second = app.verify_plcverif(env.config, env.services, nusmv_timeout_s=300, tool=Scripted())
    assert (second.analysis_id, second.counts) == (
        "v0002",
        {"counterexample": 7, "nusmv_timeout": 4, "inconclusive": 4},
    )
    analyses = session_from_json(_session(env)).analyses
    assert [(a.nusmv_timeout_s, len(a.results)) for a in analyses] == [(60.0, 12), (300.0, 11)]
    assert EQUIVALENT_ID not in analyses[1].results
    assert (env.root / ".mt4plc/work/v0001/summary.json").is_file()


def test_excluded_mutants_are_not_analysed(env: Env) -> None:
    _ready(env)
    for mutant_id in PUMP_IDS:
        app.exclude(env.config, env.services, mutant_id=mutant_id, reason="not interesting")
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)
    assert outcome.counts == {"equivalent": 1, "counterexample": 7}  # no inconclusive: 0
    assert not {job_id for job_id, _, _ in tool.calls} & set(PUMP_IDS)


def test_nothing_selected(env: Env) -> None:
    _ready(env, live=False)  # no run: every mutant is never-run
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)  # default: live
    assert outcome.analysis_id is None
    assert outcome.to_json() == {
        "analysis": None,
        "nusmv_timeout_s": 60,
        "workdir": None,
        "counts": {},
        "mutants": [],
        "plans": [],
    }
    assert tool.calls == []
    assert session_from_json(_session(env)).analyses == ()
    assert "no mutant matches --mutants live; nothing to analyse" in [
        e.data.get("message") for e in env.events
    ]


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        (
            {"mutants": "some"},
            "--mutants: 'some': verify analyses live mutants and stale equivalents only$",
        ),
        (
            {"mutants": "all"},
            "--mutants: 'all': verify analyses live mutants and stale equivalents only$",
        ),
        (
            {"mutants": "never-run"},
            "--mutants: 'never-run': verify analyses live mutants and stale equivalents only$",
        ),
        ({"nusmv_timeout_s": 0}, "--nusmv-timeout must be a positive number of seconds"),
    ],
)
def test_usage_errors(env: Env, kwargs: dict[str, object], message: str) -> None:
    _ready(env)
    with pytest.raises(UsageError, match=f"^{message}"):
        app.verify_plcverif(env.config, env.services, tool=Scripted(), **kwargs)  # type: ignore[arg-type]


def test_verify_takes_the_run_lock(env: Env) -> None:
    _ready(env)
    lock = env.root / ".mt4plc" / "run.lock"
    lock.write_text(json.dumps({"pid": PID, "command": "run", "started_at": "t", "host": HOST}))
    with pytest.raises(RunLockBusy, match="another run holds"):
        app.verify_plcverif(env.config, env.services, tool=Scripted())


# ====================================================================== tool paths


def test_tool_from_env(tmp_path: Path) -> None:
    plcverif, nusmv = tmp_path / "plcverif-clic.exe", tmp_path / "NuSMV.exe"
    plcverif.write_bytes(b"")
    nusmv.write_bytes(b"")
    environ = {"MT4PLC_PLCVERIF": str(plcverif), "MT4PLC_NUSMV": str(nusmv)}
    tool = tool_from_env(tmp_path, environ)
    assert (tool.plcverif, tool.nusmv) == (plcverif, nusmv)


def test_tool_from_env_needs_both_keys(tmp_path: Path) -> None:
    plcverif = tmp_path / "plcverif-clic.exe"
    plcverif.write_bytes(b"")
    message = (
        "MT4PLC_NUSMV is not set: set it in the environment or in the dotenv file "
        "(see .env.example)"
    )
    with pytest.raises(ToolFailure, match=exact(message)) as info:
        tool_from_env(tmp_path, {"MT4PLC_PLCVERIF": str(plcverif)})
    assert info.value.exit_code == 4


def test_tool_from_env_needs_files(tmp_path: Path) -> None:
    missing = tmp_path / "nowhere.exe"
    environ = {"MT4PLC_PLCVERIF": str(missing), "MT4PLC_NUSMV": str(missing)}
    with pytest.raises(
        ToolFailure, match=exact(f"MT4PLC_PLCVERIF names {missing}, which is not a file")
    ):
        tool_from_env(tmp_path, environ)


# ====================================================================== mutants it cannot compare

METHOD = "METHOD M_Check : BOOL\nM_Check := Demand > 3;\nEND_METHOD\n\n"


def test_a_method_mutant_is_skipped_with_a_message(env: Env) -> None:
    pump = env.root / "src" / "pump.st"
    text = pump.read_bytes().decode()
    # a METHOD of FB_Pump, between FB_Pump and TS_Conveyor (FB_Pump's lines do not move)
    pump.write_bytes(
        text.replace("FUNCTION_BLOCK TS_Conveyor", METHOD + "FUNCTION_BLOCK TS_Conveyor").encode()
    )
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)
    session = session_from_json(_session(env))
    methods = {m.id for m in session.mutants if m.ref.child is not None}
    assert len(methods) == 2  # ROR on ">": ">=" and "<=", as for LINE10's ">"
    assert {m.ref.child for m in session.mutants if m.id in methods} == {"M_Check"}
    # no result and no job: the other 12 live mutants are analysed as before
    assert len(outcome.results) == 12
    assert not methods & {r.mutant_id for r in outcome.results}
    assert not methods & {job_id for job_id, _, _ in tool.calls}
    message = (
        "2 live mutants in a METHOD or PROPERTY skipped: the PLCverif harness compares POU "
        "bodies only"
    )
    assert message in [e.data.get("message") for e in env.events]
    _statuses_after = _statuses(env)
    assert {_statuses_after[i][0] for i in methods} == {MutantStatus.LIVE}


def test_only_method_mutants_live_means_nothing_to_analyse(env: Env) -> None:
    pump = env.root / "src" / "pump.st"
    text = pump.read_bytes().decode()
    pump.write_bytes(
        text.replace("FUNCTION_BLOCK TS_Conveyor", METHOD + "FUNCTION_BLOCK TS_Conveyor").encode()
    )
    _ready(env, live=False)
    session = session_from_json(_session(env))
    mark_live(env.root, [m.id for m in session.mutants if m.ref.child is not None])
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)
    assert (outcome.analysis_id, tool.calls) == (None, [])
    messages = [e.data.get("message") for e in env.events]
    assert "no mutant matches --mutants live; nothing to analyse" in messages
    assert any(str(m).startswith("2 live mutants in a METHOD or PROPERTY") for m in messages)


def test_a_mutant_whose_source_cannot_be_built(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def mismatch(*_: object) -> str:
        raise MutationMismatch("expected '>' at 10:28")

    monkeypatch.setattr(jobs, "mutated_pou_text", mismatch)
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, tool=Scripted())
    assert outcome.counts == {"source_generation_error": 12, "inconclusive": 12}
    assert {r.detail for r in outcome.results} == {"expected '>' at 10:28"}
    # the mutant is still analysed against its target (FB_Conveyor or FB_Pump)
    assert {r.target for r in outcome.results} == {"FB_Conveyor", "FB_Pump"}


def test_the_project_declarations_are_given_to_the_source_set(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    (env.root / "src" / "types.st").write_bytes(b"TYPE T_Level : INT;\nEND_TYPE\n")
    seen: list[object] = []
    real = comparison_set

    def spy(**kwargs: Any) -> Any:
        seen.append(kwargs["declarations"])
        return real(**kwargs)

    monkeypatch.setattr(jobs, "comparison_set", spy)
    _ready(env)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    assert seen
    # the fake platform's declarations: the TYPE blocks of its files
    assert set(seen) == {("TYPE T_Level : INT;\nEND_TYPE",)}


# ====================================================================== what is written and kept


def test_the_summary_file(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, tool=Scripted())
    data = (env.root / ".mt4plc" / "work" / "v0001" / "summary.json").read_bytes()
    # json with indent 2 and LF line endings (the app tests run with Windows text defaults)
    assert data.startswith(b'[\n  {\n    "mutant": ')
    assert data.endswith(b"}\n]\n")
    assert b"\r" not in data
    items = json.loads(data)
    by_id = {item["mutant"]: item for item in items}
    assert {i: (by_id[i]["status"], by_id[i]["nusmv_timeout_s"]) for i in by_id} == {
        r.mutant_id: ("equivalent" if r.mutant_id == EQUIVALENT_ID else "live", 60)
        for r in outcome.results
    }


def test_the_runtimes_are_recorded(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, tool=Scripted())
    (analysis,) = session_from_json(_session(env)).analyses
    assert all(r.runtime_s is not None for r in outcome.results)
    assert {i: r.runtime_s for i, r in analysis.results.items()} == {
        r.mutant_id: r.runtime_s for r in outcome.results
    }


def test_a_stale_work_folder_is_removed_first(env: Env) -> None:
    _ready(env)
    stale = env.root / ".mt4plc" / "work" / "v0001" / "old" / "old.cli.log"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"Error: from an earlier attempt")
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    assert not stale.parent.exists()


@dataclass
class LockReader(Scripted):
    """Scripted, and reads the run lock while a job runs."""

    commands: list[str] = field(default_factory=list)
    lock: Path = Path()

    def run(self, **kwargs: Any) -> PlcverifRunResult:
        self.commands.append(json.loads(self.lock.read_text(encoding="utf-8"))["command"])
        return super().run(**kwargs)


def test_the_run_lock_names_the_command(env: Env) -> None:
    _ready(env)
    tool = LockReader(lock=env.root / ".mt4plc" / "run.lock")
    app.verify_plcverif(env.config, env.services, tool=tool)
    assert set(tool.commands) == {"verify plcverif"}


def test_the_analyses_run_in_a_plcverif_stage(env: Env) -> None:
    _ready(env)
    env.events.clear()
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    kinds = [(e.kind, e.data.get("stage")) for e in env.events if e.kind != MUTANT_RESULT]
    assert (STAGE_STARTED, "plcverif") in kinds
    assert (STAGE_FINISHED, "plcverif") in kinds
    started = kinds.index((STAGE_STARTED, "plcverif"))
    results = [i for i, e in enumerate(env.events) if e.kind == MUTANT_RESULT]
    assert min(results) > started


def test_a_one_second_nusmv_timeout_is_allowed(env: Env) -> None:
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, nusmv_timeout_s=1, tool=tool)
    assert outcome.nusmv_timeout_s == 1
    assert {timeout for _, _, timeout in tool.calls} == {1}


@dataclass
class PumpCounterexamples(Scripted):
    """FB_Conveyor's mutants are equivalent, FB_Pump's have the counterexample."""

    def folder(self, job_id: str) -> Path:
        return CEX if job_id in PUMP_IDS else EQUIVALENT


def test_a_target_without_counterexamples_does_not_stop_the_plans(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, tool=PumpCounterexamples())
    # FB_Conveyor comes first in the config and has no plan; FB_Pump's plan follows
    assert [(p.target, p.cases) for p in outcome.plans] == [("FB_Pump", 1)]


def test_emitted_plan_json_and_file_bytes(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, emit_plan=True, tool=Scripted())
    (emitted,) = outcome.plans
    assert outcome.to_json()["plans"] == [
        {"target": "FB_Conveyor", "id": emitted.id, "path": emitted.path, "cases": 1, "rows": 12}
    ]
    assert emitted.path is not None
    data = (env.root / emitted.path).read_bytes()
    assert b"\r" not in data
    assert data.count(b"\n") == 12  # one line per row, LF


def test_emitting_the_same_plan_again_keeps_its_rendering(env: Env) -> None:
    _ready(env)
    first = app.verify_plcverif(env.config, env.services, emit_plan=True, tool=Scripted())
    (emitted,) = first.plans
    data = _session(env)
    plans = data["plans"]
    assert isinstance(plans, list)
    manifest = ".mt4plc/rendered/x/manifest.json"
    plans[0]["rendered"] = {"renderer": "fake/trivial@1", "manifest": manifest}
    session_file = env.root / ".mt4plc" / "session.json"
    session_file.write_text(json.dumps(data), encoding="utf-8", newline="\n")
    second = app.verify_plcverif(env.config, env.services, emit_plan=True, tool=Scripted())
    assert [p.id for p in second.plans] == [emitted.id]  # same traces, same plan
    (record,) = session_from_json(_session(env)).plans
    assert record.rendered is not None
    assert (record.rendered.renderer, record.rendered.manifest) == ("fake/trivial@1", manifest)


def test_write_plan_makes_folders_and_writes_utf8_with_lf(tmp_path: Path) -> None:
    rows = (
        PlanRow("caseé", "state0", "i", "FB_A.x", "1"),
        PlanRow("caseé", "state0", "o", "FB_A.y", "TRUE"),
    )
    path = tmp_path / "a" / "b" / "plan.csv"
    verify.write_plan(TestPlan(rows, origin={"source": "plcverif"}), path)
    verify.write_plan(TestPlan(rows, origin={"source": "plcverif"}), path)  # folder exists
    expected = "caseé,state0,i,FB_A.x,1\ncaseé,state0,o,FB_A.y,TRUE\n"
    assert path.read_bytes() == expected.encode("utf-8")


# ====================================================================== review fixes


def _write_config(env: Env, text: str) -> None:
    env.config.write_text(text, encoding="utf-8", newline="\n")


def test_a_target_spelt_in_another_case_keeps_its_plan(env: Env) -> None:
    # The config says fb_conveyor; the project (and so each result) says FB_Conveyor.
    _write_config(env, TWO_TARGETS_TOML.replace('fb = "FB_Conveyor"', 'fb = "fb_conveyor"'))
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, emit_plan=True, tool=Scripted())
    (emitted,) = outcome.plans  # the 7 counterexamples of FB_Conveyor (test_verify_all_mutants)
    assert (emitted.target, emitted.cases, emitted.rows) == ("fb_conveyor", 1, 12)
    short = emitted.id.removeprefix("sha256:")[:8]
    assert emitted.path == f".mt4plc/plans/fb_conveyor_plcverif_{short}.csv"
    session = session_from_json(_session(env))
    (analysis,) = session.analyses
    assert len(analysis.results) == 12
    assert {i: analysis.results[i].plan for i in CONVEYOR_CEX} == dict.fromkeys(
        CONVEYOR_CEX, emitted.id
    )
    (record,) = session.plans
    assert record.id == emitted.id


# Fn_Scale is a helper of both targets; FB_Conveyor (listed first) no longer calls it.
NOT_CALLED = "Level := Speed + 1; (* fake: no-compile *)"


def _conveyor_without_fn_scale(env: Env) -> None:
    conveyor = env.root / "src" / "conveyor.st"
    text = conveyor.read_bytes().replace(
        b"Level := Fn_Scale(Speed) + 1; (* fake: no-compile *)", NOT_CALLED.encode()
    )
    conveyor.write_bytes(text)  # Fn_Scale stays on line 18, column 15


def test_a_shared_helper_is_judged_on_an_owner_that_calls_it(env: Env) -> None:
    _conveyor_without_fn_scale(env)
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)
    targets = {r.mutant_id: r.target for r in outcome.results}
    assert {targets[i] for i in ids(SCALE18)} == {"FB_Pump"}  # FB_Pump calls Fn_Scale
    assert {targets[i] for i in ids(LINE10)} == {"FB_Conveyor"}  # its own target first
    files = {job_id: names for job_id, names, _ in tool.calls}
    helper = ids(SCALE18)[0]
    assert files[helper][:2] == ["FB_Pump.scl", f"FB_Pump_Mut_{helper}.scl"]


def test_a_helper_no_owner_reaches_gets_no_verdict(env: Env) -> None:
    single = (
        '[project]\nplatform = "fake"\npath = "src"\n\n[[target]]\nfb = "FB_Conveyor"\n'
        'mutate_helpers = ["Fn_Scale"]\ntest = "TS_Conveyor"\n'
    )
    _write_config(env, single)
    _conveyor_without_fn_scale(env)
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, tool=tool)
    helpers = [r for r in outcome.results if r.mutant_id in ids(SCALE18)]
    assert [r.outcome for r in helpers] == ["source_generation_error"] * 2
    for r in helpers:
        assert r.detail == (
            "Fn_Scale is not reached from the body of FB_Conveyor: "
            f"PLCverif cannot judge mutant {r.mutant_id} on FB_Conveyor"
        )
    assert not set(ids(SCALE18)) & {job_id for job_id, _, _ in tool.calls}
    statuses = _statuses(env)
    assert {statuses[i][0] for i in ids(SCALE18)} == {MutantStatus.LIVE}  # not equivalent


@dataclass
class Breaking(Scripted):
    """Scripted, but PLCverif stops starting at call number ``fail_at`` (1-based)."""

    fail_at: int = 1

    def run(self, **kwargs: Any) -> PlcverifRunResult:
        if len(self.calls) + 1 == self.fail_at:
            self.calls.append((kwargs["job_id"], [], kwargs["nusmv_timeout"]))
            raise PlcverifCliError("Unable to start PLCverif CLI: [WinError 2] not found")
        return super().run(**kwargs)


def test_a_tool_failure_mid_run_keeps_the_finished_analyses(env: Env) -> None:
    _ready(env)
    tool = Breaking(fail_at=3)
    with pytest.raises(ToolFailure) as info:
        app.verify_plcverif(env.config, env.services, tool=tool)
    third = tool.calls[2][0]
    assert str(info.value) == (
        f"PLCverif failed on mutant {third}: Unable to start PLCverif CLI: [WinError 2] not "
        "found; the 2 mutants analysed before it are saved as v0001"
    )
    assert info.value.exit_code == 4
    (analysis,) = session_from_json(_session(env)).analyses
    assert sorted(analysis.results) == sorted(call[0] for call in tool.calls[:2])
    assert (env.root / ".mt4plc/work/v0001/summary.json").is_file()


def test_a_tool_failure_on_the_first_mutant_saves_nothing(env: Env) -> None:
    _ready(env)
    tool = Breaking(fail_at=1)
    with pytest.raises(ToolFailure, match=r"; nothing was analysed$"):
        app.verify_plcverif(env.config, env.services, tool=tool)
    assert session_from_json(_session(env)).analyses == ()


def test_declarations_are_read_before_any_job(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    _ready(env)

    def unreadable(self: object) -> tuple[str, ...]:
        raise ConfigError("types.alias: not UTF-8")

    monkeypatch.setattr(FakeProject, "declarations", unreadable)
    tool = Scripted()
    with pytest.raises(ConfigError, match="not UTF-8"):
        app.verify_plcverif(env.config, env.services, tool=tool)
    assert tool.calls == []  # no job was run, so no result was lost


def test_a_target_fb_is_judged_on_its_own_target_before_an_owner_that_reaches_it(
    env: Env,
) -> None:
    # FB_Conveyor (first in the config) lists FB_Pump as a helper and reaches it; FB_Pump's own
    # mutants are still judged on the FB_Pump target (the target whose FB is the POU comes
    # first), whatever the case the config spells it in.
    config = TWO_TARGETS_TOML.replace(
        'mutate_helpers = ["Fn_Scale"]\ntest = "TS_Conveyor"',
        'mutate_helpers = ["Fn_Scale", "FB_Pump"]\ntest = "TS_Conveyor"',
    ).replace('fb = "FB_Pump"', 'fb = "fb_pump"')
    assert config.count("FB_Pump") == 1
    _write_config(env, config)
    conveyor = env.root / "src" / "conveyor.st"
    line = b"Level := Fn_Scale(Speed) + 1; (* fake: no-compile *)"
    conveyor.write_bytes(conveyor.read_bytes().replace(line, line + b" Spare := FB_Pump;"))
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, tool=Scripted())
    targets = {r.mutant_id: r.target for r in outcome.results}
    assert {targets[i] for i in PUMP_IDS} == {"FB_Pump"}  # the declared spelling


# ====================================================================== refused projects


def test_verify_refuses_what_the_platform_refuses_before_any_analysis(env: Env) -> None:
    # Phase 4b code review (provisional): verify asks the platform first, as check and run do.
    import dataclasses

    from mt4plc.errors import PlatformNotSupported
    from tests.platforms.fake import FAKE

    _ready(env)
    seen: list[object] = []

    def refuse(project: object) -> None:
        seen.append(project)
        raise PlatformNotSupported("not for verify")

    platforms = {
        **env.services.platforms,
        "fake": dataclasses.replace(FAKE, refuse_unsupported=refuse),
    }
    refusing = dataclasses.replace(env.services, platforms=platforms)
    tool = Scripted()
    with pytest.raises(PlatformNotSupported, match=exact("not for verify")) as error:
        app.verify_plcverif(env.config, refusing, tool=tool)
    assert error.value.exit_code == 5
    assert len(seen) == 1
    assert isinstance(seen[0], FakeProject)
    assert tool.calls == []
    assert session_from_json(_session(env)).analyses == ()


def test_the_default_platform_hook_refuses_nothing(env: Env) -> None:
    from mt4plc.platforms.base import refuses_nothing
    from tests.platforms.fake import FAKE

    assert FAKE.refuse_unsupported is refuses_nothing
    assert refuses_nothing(FakeProject({})) is None  # type: ignore[func-returns-value]
