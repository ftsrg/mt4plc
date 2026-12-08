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
from typing import TYPE_CHECKING

import pytest

from mt4plc import app
from mt4plc.app import verify
from mt4plc.app.events import MUTANT_RESULT
from mt4plc.app.runlock import RunLockBusy
from mt4plc.app.selection import Selection
from mt4plc.app.verify import tool_from_env
from mt4plc.errors import ToolFailure, UsageError
from mt4plc.model import MutantStatus
from mt4plc.model.session import session_from_json
from mt4plc.mutation import MutationMismatch
from mt4plc.plcverif.analyse import report_path
from mt4plc.plcverif.cli import PlcverifRunResult
from tests.support import exact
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


def _ready(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)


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


def test_verify_all_mutants(env: Env) -> None:
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, mutants="all", tool=tool)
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
    app.verify_plcverif(env.config, env.services, mutants="never-run", tool=Scripted())
    (analysis,) = session_from_json(_session(env)).analyses
    assert (analysis.tool, analysis.nusmv_timeout_s) == ("plcverif", 60.0)
    assert analysis.results[EQUIVALENT_ID].outcome == "equivalent"
    assert {analysis.results[i].outcome for i in PUMP_IDS} == {"nusmv_timeout"}
    assert all(r.pou_hash is not None and r.plan is None for r in analysis.results.values())
    statuses = _statuses(env)
    assert statuses[EQUIVALENT_ID] == (MutantStatus.EQUIVALENT, False)
    # an analysis without equivalent verdict leaves the status alone
    assert {statuses[i] for i in CONVEYOR_CEX + PUMP_IDS} == {(MutantStatus.NEVER_RUN, False)}
    summary = json.loads((env.root / ".mt4plc/work/v0001/summary.json").read_text("utf-8"))
    assert {item["mutant"]: item["status"] for item in summary}[EQUIVALENT_ID] == "equivalent"
    assert {item["outcome"] for item in summary if item["mutant"] in PUMP_IDS} == {"nusmv_timeout"}


def test_an_equivalent_verdict_goes_stale_when_its_pou_changes(env: Env) -> None:
    _ready(env)
    app.verify_plcverif(env.config, env.services, mutants="all", tool=Scripted())
    conveyor = env.root / "src" / "conveyor.st"
    text = conveyor.read_bytes().replace(b"Speed > 0;", b"Speed > 0; (* edited *)")
    conveyor.write_bytes(text)  # line 10 keeps its tokens where they were
    assert _statuses(env)[EQUIVALENT_ID] == (MutantStatus.EQUIVALENT, True)


def test_a_helper_mutant_is_judged_on_its_target(env: Env) -> None:
    _ready(env)
    tool = Scripted()
    app.verify_plcverif(env.config, env.services, mutants="all", tool=tool)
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


def test_emit_plan_writes_and_records_the_plan(env: Env) -> None:
    _ready(env)
    outcome = app.verify_plcverif(
        env.config, env.services, mutants="all", emit_plan=True, tool=Scripted()
    )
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
    app.verify_plcverif(env.config, env.services, mutants="all", tool=Scripted())
    second = app.verify_plcverif(
        env.config, env.services, mutants="equivalent", nusmv_timeout_s=300, tool=Scripted()
    )
    assert (second.analysis_id, second.counts) == ("v0002", {"equivalent": 1})
    analyses = session_from_json(_session(env)).analyses
    assert [(a.nusmv_timeout_s, len(a.results)) for a in analyses] == [(60.0, 12), (300.0, 1)]
    assert (env.root / ".mt4plc/work/v0001/summary.json").is_file()


def test_excluded_mutants_are_not_analysed(env: Env) -> None:
    _ready(env)
    for mutant_id in PUMP_IDS:
        app.exclude(env.config, env.services, mutant_id=mutant_id, reason="not interesting")
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, mutants="all", tool=tool)
    assert outcome.counts == {"equivalent": 1, "counterexample": 7}  # no inconclusive: 0
    assert not {job_id for job_id, _, _ in tool.calls} & set(PUMP_IDS)


def test_nothing_selected(env: Env) -> None:
    _ready(env)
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
        ({"mutants": "some"}, "--mutants: 'some' is not one of all, "),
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
        app.verify_plcverif(env.config, env.services, mutants="all", tool=Scripted())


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


def test_a_method_mutant_is_a_source_generation_error(env: Env) -> None:
    pump = env.root / "src" / "pump.st"
    text = pump.read_bytes().decode()
    # a METHOD of FB_Pump, between FB_Pump and TS_Conveyor (FB_Pump's lines do not move)
    pump.write_bytes(
        text.replace("FUNCTION_BLOCK TS_Conveyor", METHOD + "FUNCTION_BLOCK TS_Conveyor").encode()
    )
    _ready(env)
    tool = Scripted()
    outcome = app.verify_plcverif(env.config, env.services, mutants="all", tool=tool)
    methods = [r for r in outcome.results if r.outcome == "source_generation_error"]
    assert len(methods) == 2  # ROR on ">": ">=" and "<=", as for LINE10's ">"
    for result in methods:
        assert result.target == "FB_Pump"
        assert result.detail == (
            f"the PLCverif harness compares POU bodies only; {result.mutant_id} is in "
            "FB_Pump.M_Check"
        )
        assert result.runtime_s is None
    assert not {r.mutant_id for r in methods} & {job_id for job_id, _, _ in tool.calls}


def test_a_mutant_whose_source_cannot_be_built(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def mismatch(*_: object) -> str:
        raise MutationMismatch("expected '>' at 10:28")

    monkeypatch.setattr(verify, "mutated_pou_text", mismatch)
    _ready(env)
    outcome = app.verify_plcverif(env.config, env.services, mutants="all", tool=Scripted())
    assert outcome.counts == {"source_generation_error": 12, "inconclusive": 12}
    assert {r.detail for r in outcome.results} == {"expected '>' at 10:28"}
