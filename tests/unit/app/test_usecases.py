"""app/ use cases on the fake platform: init, check, mutants generate/list/exclude, run, report.

Expected numbers are worked out by hand in tests/support.py and tests/unit/app/conftest.py.
"""

from __future__ import annotations

import dataclasses
import json
import os
from typing import TYPE_CHECKING, Any

import pytest

from mt4plc import app
from mt4plc.app.events import LOG, MUTANT_RESULT, STAGE_FINISHED, STAGE_STARTED, Event
from mt4plc.app.runlock import RunLock, RunLockBusy
from mt4plc.app.selection import Selection
from mt4plc.app.workspace import open_workspace
from mt4plc.errors import BaselineFailed, ConfigError, ToolFailure, UsageError
from mt4plc.model import CheckRecord, Mutant, MutantStatus, RunRecord
from mt4plc.model.session import session_from_json
from mt4plc.platforms.base import CheckRequired, PreparedRun, RunPlan, RunResult
from mt4plc.report import ScoreMode, report_to_json
from tests.platforms.fake import FAKE, FakeRunner
from tests.support import CONVEYOR_ST, PLAN_CSV, PUMP_ST, exact
from tests.unit.app.conftest import (
    HOST,
    LINE10,
    LINE11,
    NOW,
    PID,
    PUMP,
    PUMP8,
    PUMP9,
    SCALE18,
    Env,
    ids,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.platforms.base import Project, Runner, Suite

ALL = LINE10 + LINE11 + SCALE18 + PUMP8 + PUMP9


def _session(env: Env) -> dict[str, object]:
    data = json.loads((env.root / ".mt4plc" / "session.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _with_runner(env: Env, runner: Runner) -> Env:
    platforms = {**env.services.platforms, "fake": dataclasses.replace(FAKE, runner=runner)}
    return dataclasses.replace(env, services=dataclasses.replace(env.services, platforms=platforms))


def _ready(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)


def _statuses(env: Env) -> dict[str, MutantStatus]:
    rows = app.list_mutants(env.config, env.services, selection=Selection())
    return {row.mutant.id: row.verdict.status for row in rows}


# ====================================================================== init


def test_init_creates_the_session(env: Env) -> None:
    result = app.init(env.config, env.services)
    assert result.created
    assert result.platform == "fake"
    assert result.targets == ("FB_Conveyor", "FB_Pump")
    assert result.to_json()["targets"] == ["FB_Conveyor", "FB_Pump"]
    session = _session(env)
    assert session["schema"] == "mt4plc.session/2"
    assert session["platform"] == "fake"
    assert env.events[0] == Event(STAGE_STARTED, {"stage": "validate"})


def test_init_keeps_an_existing_session(env: Env) -> None:
    _ready(env)
    result = app.init(env.config, env.services)
    assert not result.created
    assert len(_session(env)["mutants"]) == 12  # type: ignore[arg-type]


def test_init_validates_against_the_project(env: Env) -> None:
    env.config.write_text(
        env.config.read_text(encoding="utf-8").replace("TS_Pump", "TS_Missing"), encoding="utf-8"
    )
    with pytest.raises(ConfigError, match="test TS_Missing does not exist in the project"):
        app.init(env.config, env.services)
    assert not (env.root / ".mt4plc" / "session.json").exists()


def test_init_with_a_missing_project_folder(env: Env) -> None:
    env.config.write_text(
        env.config.read_text(encoding="utf-8").replace('path = "src"', 'path = "nowhere"'),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="cannot open the project"):
        app.init(env.config, env.services)


# ====================================================================== check


def test_commands_before_init_ask_for_it(env: Env) -> None:
    with pytest.raises(UsageError, match="run `mt4plc init` first"):
        app.check(env.config, env.services)


def test_check_records_the_check(env: Env) -> None:
    app.init(env.config, env.services)
    outcome = app.check(env.config, env.services)
    assert not outcome.cached
    record = outcome.record
    assert record.ok
    assert record.baseline_ok is True
    assert record.inventory == ("FB_Conveyor", "FB_Pump", "Fn_Scale", "TS_Conveyor", "TS_Pump")
    assert record.started_at == NOW.isoformat(timespec="seconds")
    assert record.timings_s == {"compile": 0.0, "baseline": 0.0}  # the fake's one record
    assert record.versions == {"fake": "1"}
    assert record.plan_ids == ()
    assert record.config_hash == open_workspace(env.config, env.services).config.config_hash
    assert outcome.to_json()["baseline_ok"] is True
    stages = [e.data["stage"] for e in env.events if e.kind == STAGE_FINISHED]
    assert stages == ["validate", "validate", "check"]
    assert not (env.root / ".mt4plc" / "run.lock").exists()


def test_check_is_cached_on_the_sources_and_config(env: Env) -> None:
    app.init(env.config, env.services)
    first = app.check(env.config, env.services).record
    second = app.check(env.config, env.services)
    assert second.cached
    assert second.record == first
    assert Event(LOG, {"level": "info", "message": second_message()}) in env.events
    assert len(_session(env)["checks"]) == 1  # type: ignore[arg-type]


def second_message() -> str:
    return "the sources are unchanged since the last check; reusing it"


def test_a_check_without_baseline_is_not_reused_when_the_baseline_is_asked(env: Env) -> None:
    app.init(env.config, env.services)
    skipped = app.check(env.config, env.services, baseline=False)
    assert skipped.record.baseline_ok is None
    assert app.check(env.config, env.services, baseline=False).cached
    full = app.check(env.config, env.services)
    assert not full.cached
    assert full.record.baseline_ok is True


def test_changed_sources_need_a_new_check(env: Env) -> None:
    _ready(env)
    (env.root / "src" / "pump.st").write_text(PUMP_ST + "\n", encoding="utf-8")
    with pytest.raises(CheckRequired, match="run `mt4plc check` first"):
        app.generate_mutants(env.config, env.services)
    assert not app.check(env.config, env.services).cached


def test_a_changed_config_needs_a_new_check(env: Env) -> None:
    _ready(env)
    env.config.write_text(env.config.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(CheckRequired):
        app.run(env.config, env.services, selection=Selection())


def test_a_failing_baseline_ends_with_exit_3_and_blocks_mutation_work(env: Env) -> None:
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("TEST Test_On", "BASELINE FAIL;\nTEST Test_On"), "utf-8", newline="\n"
    )
    app.init(env.config, env.services)
    with pytest.raises(BaselineFailed, match="TS_Pump: the baseline failed") as info:
        app.check(env.config, env.services)
    assert info.value.exit_code == 3
    checks = _session(env)["checks"]
    assert isinstance(checks, list)
    assert checks[0]["baseline_ok"] is False
    with pytest.raises(BaselineFailed, match="unmutated tests failed in the last check"):
        app.generate_mutants(env.config, env.services)
    assert not app.check(env.config, env.services, baseline=False).cached


class _BrokenCheck(FakeRunner):
    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = True,
        timeout_s: float | None = None,
    ) -> CheckRecord:
        record = super().check(suites, project, baseline=baseline, timeout_s=timeout_s)
        return dataclasses.replace(record, ok=False, baseline_ok=None, messages=("no compiler",))


def test_a_failing_check_is_a_tool_failure(env: Env) -> None:
    broken = _with_runner(env, _BrokenCheck())
    app.init(broken.config, broken.services)
    with pytest.raises(ToolFailure, match=exact("check failed: no compiler")) as info:
        app.check(broken.config, broken.services)
    assert info.value.exit_code == 4
    with pytest.raises(ToolFailure, match="the last check of the current sources failed"):
        app.generate_mutants(broken.config, broken.services)
    # A failed check is never reused.
    with pytest.raises(ToolFailure):
        app.check(broken.config, broken.services)


def test_check_takes_the_run_lock(env: Env) -> None:
    app.init(env.config, env.services)
    lock = env.root / ".mt4plc" / "run.lock"
    lock.write_text(json.dumps({"pid": PID, "command": "run", "started_at": "t", "host": HOST}))
    with pytest.raises(RunLockBusy, match="another run holds"):
        app.check(env.config, env.services)


def test_covers() -> None:
    from mt4plc.app.check import covers

    record = CheckRecord("h", True, True, config_hash="c", plan_ids=("p",))
    assert covers(record, "h", "c", ["p"])
    assert not covers(record, "h2", "c", ["p"])
    assert not covers(record, "h", "c2", ["p"])
    assert not covers(record, "h", "c", [])


# ====================================================================== mutants


def test_generate(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    result = app.generate_mutants(env.config, env.services)
    # FB_Conveyor owns lines 10, 11 and 18 (6 + 2); FB_Pump owns lines 8, 9 and 18 (4 + 2).
    assert result.per_target == {"FB_Conveyor": 8, "FB_Pump": 6}
    assert (result.added, result.total) == (12, 12)
    assert result.to_json() == {
        "added": 12,
        "total": 12,
        "per_target": {"FB_Conveyor": 8, "FB_Pump": 6},
    }
    rows = app.list_mutants(env.config, env.services, selection=Selection())
    assert [r.mutant.id for r in rows] == ids(LINE10 + LINE11 + SCALE18 + PUMP8 + PUMP9)
    again = app.generate_mutants(env.config, env.services)
    assert (again.added, again.total) == (0, 12)


def test_generate_for_one_target(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    result = app.generate_mutants(env.config, env.services, targets=["fb_pump"])
    assert result.per_target == {"FB_Pump": 6}
    assert result.added == 6
    with pytest.raises(UsageError, match=r"FB_X is not a target in mt4plc.toml"):
        app.generate_mutants(env.config, env.services, targets=["FB_X"])


def test_generate_without_skip_division_mod(env: Env) -> None:
    text = env.config.read_text(encoding="utf-8") + "[mutation]\nskip_division_mod = false\n"
    env.config.write_text(text, encoding="utf-8")
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    # Each AOR candidate gets 4 replacements instead of 2: 12 + 2 * 3 = 18.
    assert app.generate_mutants(env.config, env.services).total == 18
    # The sources still produce the "/" and MOD mutants, so none of them is obsolete; neither
    # after skip_division_mod is switched back on (it decides what is generated, not what exists).
    assert set(_statuses(env).values()) == {MutantStatus.NEVER_RUN}
    env.config.write_text(text.replace("= false", "= true"), encoding="utf-8")
    assert set(_statuses(env).values()) == {MutantStatus.NEVER_RUN}


def test_generate_refuses_an_id_collision(env: Env) -> None:
    _ready(env)
    path = env.root / ".mt4plc" / "session.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["mutants"][0]["line"] = 99  # same id, different identity
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ToolFailure, match="is shared by two different mutants"):
        app.generate_mutants(env.config, env.services)


def test_generate_refuses_an_id_collision_between_two_pous(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review finding 3: two different mutants of different POUs with one id must be refused
    # (mutation/ids.py), not silently merged. Force the collision: the first Fn_Scale mutant gets
    # the id of the first FB_Pump mutant.
    from mt4plc.mutation import mutant_id as real

    scale, pump = ids(SCALE18)[0], ids(PUMP8)[0]

    def colliding(*args: Any) -> str:
        value = real(*args)
        return pump if value == scale else value

    app.init(env.config, env.services)
    app.check(env.config, env.services)
    monkeypatch.setattr("mt4plc.mutation.engine.mutant_id", colliding)
    with pytest.raises(
        ToolFailure, match=exact(f"mutant id {pump} is shared by two different mutants")
    ):
        app.generate_mutants(env.config, env.services)
    assert _session(env)["mutants"] == []


def test_generate_needs_a_check(env: Env) -> None:
    app.init(env.config, env.services)
    with pytest.raises(CheckRequired):
        app.generate_mutants(env.config, env.services)


def test_list_with_source_and_filters(env: Env) -> None:
    _ready(env)
    rows = app.list_mutants(
        env.config,
        env.services,
        selection=Selection(pous=("FB_Pump",), operators=("ROR",)),
        with_source=True,
    )
    assert [r.mutant.id for r in rows] == ids(PUMP8)
    assert rows[0].source == "On := Fn_Scale(Demand) >= 10;"
    assert rows[0].mutated == "On := Fn_Scale(Demand) > 10;"
    assert rows[0].owners == ("FB_Pump",)
    data = rows[0].to_json()
    assert data["status"] == "never-run"
    assert data["source"] == "On := Fn_Scale(Demand) >= 10;"
    assert data["excluded"] is None
    assert (
        "source"
        not in app.list_mutants(env.config, env.services, selection=Selection())[0].to_json()
    )
    shared = app.list_mutants(env.config, env.services, selection=Selection(pous=("Fn_Scale",)))
    assert shared[0].owners == ("FB_Conveyor", "FB_Pump")
    with pytest.raises(UsageError, match="is not a target"):
        app.list_mutants(env.config, env.services, selection=Selection(targets=("X",)))


def test_list_with_source_after_the_source_changed(env: Env) -> None:
    _ready(env)
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("Demand) >= 10", "Demand) <> 10"), encoding="utf-8", newline="\n"
    )
    rows = app.list_mutants(
        env.config, env.services, selection=Selection(mutants=(ids(PUMP8)[0],)), with_source=True
    )
    assert rows[0].source is None
    assert rows[0].mutated is None


def test_list_with_source_after_the_pou_is_gone(env: Env) -> None:
    # Review finding 9: Fn_Scale was removed from conveyor.st after its mutants were generated.
    _ready(env)
    without_scale = CONVEYOR_ST.split("\r\n\r\nFUNCTION Fn_Scale")[0] + "\r\n"
    (env.root / "src" / "conveyor.st").write_bytes(without_scale.encode("utf-8"))
    rows = app.list_mutants(
        env.config, env.services, selection=Selection(pous=("Fn_Scale",)), with_source=True
    )
    assert [r.mutant.id for r in rows] == ids(SCALE18)
    assert [(r.source, r.mutated) for r in rows] == [(None, None)] * 2
    assert rows[0].to_json()["source"] is None
    assert rows[0].to_json()["mutated"] is None


def test_exclude(env: Env) -> None:
    _ready(env)
    target = ids(PUMP9)[0]
    excluded = app.exclude(env.config, env.services, mutant_id=target, reason="  hangs the PLC ")
    assert excluded.excluded is not None
    assert excluded.excluded.reason == "hangs the PLC"
    assert excluded.excluded.by == "user"
    assert _statuses(env)[target] is MutantStatus.EXCLUDED
    with pytest.raises(UsageError, match="needs a reason"):
        app.exclude(env.config, env.services, mutant_id=target, reason=" ")
    with pytest.raises(UsageError, match="no mutant m_nope in the session"):
        app.exclude(env.config, env.services, mutant_id="m_nope", reason="x")
    outcome = app.run(env.config, env.services, selection=Selection())
    assert target not in outcome.mutants
    assert len(outcome.mutants) == 11


# ====================================================================== run


def test_run_everything(env: Env) -> None:
    _ready(env)
    env.events.clear()
    outcome = app.run(env.config, env.services, selection=Selection())
    assert outcome.run_id == "r0001"
    assert outcome.targets == {"FB_Conveyor": "TS_Conveyor", "FB_Pump": "TS_Pump"}
    assert outcome.counts == {"dead": 8, "compile_error": 2, "live": 2}
    assert outcome.mutants == tuple(ids(ALL))
    statuses = _statuses(env)
    for mid in ids(LINE10 + SCALE18 + PUMP8):
        assert statuses[mid] is MutantStatus.DEAD
    for mid in ids(LINE11):
        assert statuses[mid] is MutantStatus.COMPILE_ERROR
    for mid in ids(PUMP9):
        assert statuses[mid] is MutantStatus.LIVE
    results = [e for e in env.events if e.kind == MUTANT_RESULT]
    assert len(results) == 12
    assert results[0] == Event(
        MUTANT_RESULT,
        {"mutant": ids(LINE10)[0], "status": "dead", "killing_tests": ["TS_Conveyor.Test_Run"]},
    )


def test_run_record(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection(operators=("ROR",)))
    session = session_from_json(_session(env))
    (run,) = session.runs
    assert isinstance(run, RunRecord)
    assert run.selection == {"operator": ("ROR",)}
    assert run.targets == {"FB_Conveyor": "TS_Conveyor", "FB_Pump": "TS_Pump"}
    assert set(run.pou_hashes) == {"FB_Conveyor", "FB_Pump"}
    assert set(run.test_fb_hashes) == {"TS_Conveyor", "TS_Pump"}
    assert run.baseline == {"TS_Conveyor": True, "TS_Pump": True}
    assert run.started_at == NOW.isoformat(timespec="seconds")
    shared = run.results[ids(PUMP8)[0]]
    assert shared.evaluated_by == ("TS_Pump",)
    assert shared.killing_tests == ("TS_Pump.Test_On", "TS_Pump.Test_Scale")
    assert (env.root / ".mt4plc" / "work" / "r0001" / "pump.st").is_file()


def test_shared_helper_mutants_are_evaluated_by_both_suites(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection(pous=("Fn_Scale",)))
    (run,) = session_from_json(_session(env)).runs
    result = run.results[ids(SCALE18)[0]]
    assert result.status is MutantStatus.DEAD
    assert result.evaluated_by == ("TS_Conveyor", "TS_Pump")
    assert result.killing_tests == ("TS_Pump.Test_Scale",)


def test_rechecking_one_target_keeps_the_other_verdicts(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    outcome = app.run(env.config, env.services, selection=Selection(targets=("FB_Conveyor",)))
    assert outcome.targets == {"FB_Conveyor": "TS_Conveyor"}
    assert outcome.mutants == tuple(ids(LINE10 + LINE11 + SCALE18))
    statuses = _statuses(env)
    # Verdicts are scoped per target (phase 6, author 2026-12-10): TS_Conveyor does not kill the
    # Fn_Scale mutants, so they are live in FB_Conveyor's scope; FB_Pump's kill from r0001 still
    # stands, so they stay dead overall.
    assert [statuses[m] for m in ids(SCALE18)] == [MutantStatus.DEAD] * 2
    conveyor = app.list_mutants(
        env.config, env.services, selection=Selection(targets=("FB_Conveyor",))
    )
    scoped = {row.mutant.id: row.verdict for row in conveyor}
    assert [scoped[m].status for m in ids(SCALE18)] == [MutantStatus.LIVE] * 2
    assert [scoped[m].run_id for m in ids(SCALE18)] == ["r0002"] * 2
    # FB_Pump's mutants keep their verdicts from r0001.
    assert [statuses[m] for m in ids(PUMP8 + PUMP9)] == [MutantStatus.DEAD] * 2 + [
        MutantStatus.LIVE
    ] * 2
    # A single-mutant recheck (no --target) is evaluated by both suites again.
    single = app.run(env.config, env.services, selection=Selection(mutants=(ids(SCALE18)[0],)))
    assert single.run_id == "r0003"
    assert _statuses(env)[ids(SCALE18)[0]] is MutantStatus.DEAD


def test_status_selects_by_the_verdict_in_the_scope_of_the_targets(env: Env) -> None:
    """After r0001, Fn_Scale's mutants are dead overall (TS_Pump kills them) and live in
    FB_Conveyor's scope (TS_Conveyor does not check Fn_Scale): ``--target FB_Conveyor --status
    live`` selects them, and only them (LINE10 is dead for TS_Conveyor, LINE11 does not compile).
    """
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    selection = Selection(targets=("FB_Conveyor",), statuses=("live",))
    outcome = app.run(env.config, env.services, selection=selection, dry_run=True)
    assert outcome.mutants == tuple(ids(SCALE18))
    everywhere = app.run(
        env.config, env.services, selection=Selection(statuses=("live",)), dry_run=True
    )
    assert everywhere.mutants == tuple(ids(PUMP9))


def test_dry_run_records_nothing(env: Env) -> None:
    _ready(env)
    outcome = app.run(
        env.config, env.services, selection=Selection(targets=("FB_Pump",)), dry_run=True
    )
    assert outcome.dry_run
    assert outcome.run_id is None
    assert outcome.mutants == tuple(ids(SCALE18 + PUMP8 + PUMP9))
    assert outcome.targets == {"FB_Pump": "TS_Pump"}
    assert outcome.to_json()["mutant_count"] == 6
    assert _session(env)["runs"] == []


def test_an_empty_selection_runs_nothing(env: Env) -> None:
    _ready(env)
    outcome = app.run(env.config, env.services, selection=Selection(statuses=("dead",)))
    assert outcome.run_id is None
    assert outcome.mutants == ()
    assert (
        Event(LOG, {"level": "info", "message": "no mutant matches the selection; nothing to run"})
        in env.events
    )


def test_run_passes_the_timeout_and_the_check_to_the_runner(env: Env) -> None:
    seen: list[RunPlan] = []

    class Spy(FakeRunner):
        def prepare(self, run: RunPlan) -> PreparedRun:
            seen.append(run)
            return super().prepare(run)

    spy = _with_runner(env, Spy())
    _ready(spy)
    app.run(spy.config, spy.services, selection=Selection(), timeout_s=30.0)
    assert seen[0].timeout_s == 30.0
    assert seen[0].check is not None
    assert seen[0].evaluators[ids(SCALE18)[0]] == ("TS_Conveyor", "TS_Pump")
    assert seen[0].workdir == spy.root / ".mt4plc" / "work" / "r0001"


class _PumpBaselineFails(FakeRunner):
    def execute(self, prepared: PreparedRun) -> RunResult:
        result = super().execute(prepared)
        return RunResult({**result.baseline, "TS_Pump": False}, result.results, result.timings_s)


def test_a_failing_run_baseline_drops_the_verdicts_it_evaluates(env: Env) -> None:
    failing = _with_runner(env, _PumpBaselineFails())
    _ready(failing)
    with pytest.raises(BaselineFailed, match=r"run r0001 \(TS_Pump\)") as info:
        app.run(failing.config, failing.services, selection=Selection())
    assert info.value.exit_code == 3
    (run,) = session_from_json(_session(failing)).runs
    assert run.baseline == {"TS_Conveyor": True, "TS_Pump": False}
    # Mutants evaluated by TS_Pump (Fn_Scale's and FB_Pump's) got no verdict.
    assert set(run.results) == set(ids(LINE10 + LINE11))


class _ForgetsOne(FakeRunner):
    def execute(self, prepared: PreparedRun) -> RunResult:
        result = super().execute(prepared)
        kept = {k: v for k, v in result.results.items() if k != ids(PUMP9)[0]}
        return RunResult(result.baseline, kept, result.timings_s)


def test_a_missing_runner_verdict_is_logged_and_skipped(env: Env) -> None:
    forgetful = _with_runner(env, _ForgetsOne())
    _ready(forgetful)
    outcome = app.run(forgetful.config, forgetful.services, selection=Selection())
    assert outcome.counts == {"dead": 8, "compile_error": 2, "live": 1}
    warning = Event(
        LOG, {"level": "warning", "message": f"the runner gave no verdict for {ids(PUMP9)[0]}"}
    )
    assert warning in forgetful.events


def test_verdicts_go_stale_when_a_test_fb_changes(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("TEST Test_Scale CHECKS Fn_Scale;", ""), encoding="utf-8", newline="\n"
    )
    app.check(env.config, env.services)
    rows = app.list_mutants(env.config, env.services, selection=Selection(statuses=("stale",)))
    # TS_Pump changed: every mutant it evaluated is stale (Fn_Scale's and FB_Pump's).
    assert [r.mutant.id for r in rows] == ids(SCALE18 + PUMP8 + PUMP9)
    outcome = app.run(env.config, env.services, selection=Selection(statuses=("stale",)))
    assert outcome.mutants == tuple(ids(SCALE18 + PUMP8 + PUMP9))
    assert (
        app.list_mutants(env.config, env.services, selection=Selection(statuses=("stale",))) == ()
    )
    statuses = _statuses(env)
    assert [statuses[m] for m in ids(SCALE18)] == [MutantStatus.LIVE] * 2


def test_verdicts_go_stale_when_a_target_switches_to_another_test_fb(env: Env) -> None:
    # Review finding 8 (plan §3.3a): FB_Pump's tests are now TS_Conveyor. TS_Pump itself did not
    # change, but it no longer evaluates FB_Pump's mutants, so their verdicts are stale.
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    text = env.config.read_text(encoding="utf-8")
    env.config.write_text(
        text.replace('test = "TS_Pump"', 'test = "TS_Conveyor"'), encoding="utf-8", newline="\n"
    )
    app.check(env.config, env.services)
    rows = app.list_mutants(env.config, env.services, selection=Selection(statuses=("stale",)))
    # FB_Pump evaluated Fn_Scale's and its own mutants.
    assert [r.mutant.id for r in rows] == ids(SCALE18 + PUMP8 + PUMP9)


# ====================================================================== report


def test_report_scores(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    report = app.report(env.config, env.services, selection=Selection(), mode=ScoreMode.CURRENT)
    assert report.platform == "fake"
    project = report.project
    assert (project.total, project.dead, project.live, project.compile_error) == (12, 8, 2, 2)
    assert project.score == 0.8
    conveyor, pump = report.targets
    # A target is scored on its own verdicts (phase 6): TS_Conveyor kills LINE10's four mutants
    # but not Fn_Scale's two (TS_Pump does), and LINE11's two do not compile: 4 / (4 + 2).
    score = conveyor.score
    assert (conveyor.fb, conveyor.tests, score.total, score.dead, score.live) == (
        "FB_Conveyor",
        "TS_Conveyor",
        8,
        4,
        2,
    )
    assert score.compile_error == 2
    assert (pump.fb, pump.score.total, pump.score.dead, pump.score.live) == ("FB_Pump", 6, 4, 2)
    assert all(e.plan_cases == () for e in report.mutants)


def test_report_current_and_last_known(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("Spare := Demand - 1;", "Spare := Demand - 2;"), "utf-8", newline="\n"
    )
    current = app.report(env.config, env.services, selection=Selection(), mode=ScoreMode.CURRENT)
    # FB_Pump changed (plan §3.3a): its own 4 mutants are stale, and so are the 2 Fn_Scale mutants,
    # because TS_Pump evaluated them and its FB under test changed. Current score: only LINE10's
    # 4 dead verdicts are left (LINE11 is compile_error, not in the score): 4 / 4.
    assert (current.project.stale, current.project.dead, current.project.live) == (6, 4, 0)
    assert current.project.score == 1.0
    last = app.report(env.config, env.services, selection=Selection(), mode=ScoreMode.LAST_KNOWN)
    assert (last.project.stale, last.project.dead, last.project.live) == (6, 8, 2)
    assert last.project.score == 0.8


def test_report_filters(env: Env) -> None:
    _ready(env)
    report = app.report(
        env.config, env.services, selection=Selection(targets=("FB_Pump",)), mode=ScoreMode.CURRENT
    )
    assert [t.fb for t in report.targets] == ["FB_Pump"]
    assert [e.mutant.id for e in report.mutants] == ids(SCALE18 + PUMP8 + PUMP9)
    assert report.project.never_run == 6


# ====================================================================== workspace edge cases


def test_a_corrupt_session_is_a_usage_error(env: Env) -> None:
    app.init(env.config, env.services)
    session = env.root / ".mt4plc" / "session.json"
    session.write_text("{", encoding="utf-8")
    with pytest.raises(UsageError, match="is not a valid session"):
        app.check(env.config, env.services)
    session.write_text(json.dumps({"schema": "other"}), encoding="utf-8")
    with pytest.raises(UsageError, match="unsupported session schema"):
        app.check(env.config, env.services)


def test_a_session_of_another_platform_is_refused(env: Env, tmp_path: Path) -> None:
    app.init(env.config, env.services)
    session = env.root / ".mt4plc" / "session.json"
    data = json.loads(session.read_text(encoding="utf-8"))
    data["platform"] = "codesys"
    session.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(UsageError, match="the session is for platform 'codesys'"):
        app.check(env.config, env.services)


# ====================================================================== triage additions


def test_init_result_names_the_files(env: Env) -> None:
    result = app.init(env.config, env.services)
    assert result.config == str(env.config)
    assert result.project == str((env.root / "src").resolve())
    assert result.session == str(env.root / ".mt4plc" / "session.json")
    assert result.to_json() == {
        "config": str(env.config),
        "platform": "fake",
        "project": str((env.root / "src").resolve()),
        "targets": ["FB_Conveyor", "FB_Pump"],
        "session": str(env.root / ".mt4plc" / "session.json"),
        "created": True,
    }
    assert app.init(env.config, env.services).to_json()["created"] is False


def test_the_session_records_the_config_hash_of_init(env: Env) -> None:
    app.init(env.config, env.services)
    config_hash = open_workspace(env.config, env.services).config.config_hash
    assert _session(env)["config_hash"] == config_hash


def test_a_missing_check_message(env: Env) -> None:
    app.init(env.config, env.services)
    message = "no check of the current sources and config; run `mt4plc check` first"
    with pytest.raises(CheckRequired, match=exact(message)):
        app.generate_mutants(env.config, env.services)


def test_a_failed_check_message(env: Env) -> None:
    broken = _with_runner(env, _BrokenCheck())
    app.init(broken.config, broken.services)
    with pytest.raises(ToolFailure):
        app.check(broken.config, broken.services)
    message = "the last check of the current sources failed; fix it, then `mt4plc check`"
    with pytest.raises(ToolFailure, match=exact(message)):
        app.generate_mutants(broken.config, broken.services)


def test_a_failed_baseline_message(env: Env) -> None:
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("TEST Test_On", "BASELINE FAIL;\nTEST Test_On"), "utf-8", newline="\n"
    )
    app.init(env.config, env.services)
    with pytest.raises(BaselineFailed):
        app.check(env.config, env.services)
    message = "the unmutated tests failed in the last check; fix them, then `mt4plc check`"
    with pytest.raises(BaselineFailed, match=exact(message)):
        app.generate_mutants(env.config, env.services)


class _SilentCheck(FakeRunner):
    """A check that fails without saying why."""

    def __init__(self, *, ok: bool, baseline_ok: bool | None) -> None:
        self.ok = ok
        self.baseline_ok = baseline_ok

    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = True,
        timeout_s: float | None = None,
    ) -> CheckRecord:
        record = super().check(suites, project, baseline=baseline, timeout_s=timeout_s)
        return dataclasses.replace(record, ok=self.ok, baseline_ok=self.baseline_ok, messages=())


def test_a_failed_check_without_details(env: Env) -> None:
    silent = _with_runner(env, _SilentCheck(ok=False, baseline_ok=None))
    app.init(silent.config, silent.services)
    with pytest.raises(ToolFailure, match=exact("check failed: no details")):
        app.check(silent.config, silent.services)


def test_a_failed_baseline_without_details(env: Env) -> None:
    silent = _with_runner(env, _SilentCheck(ok=True, baseline_ok=False))
    app.init(silent.config, silent.services)
    with pytest.raises(BaselineFailed, match=exact("the unmutated tests failed: no details")):
        app.check(silent.config, silent.services)


def test_check_and_run_name_themselves_in_the_lock_file(env: Env) -> None:
    held: list[dict[str, object]] = []

    class Peek(FakeRunner):
        def _peek(self) -> None:
            lock = env.root / ".mt4plc" / "run.lock"
            held.append(json.loads(lock.read_text(encoding="utf-8")))

        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            self._peek()
            return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)

        def prepare(self, run: RunPlan) -> PreparedRun:
            self._peek()
            return super().prepare(run)

    peeking = _with_runner(env, Peek())
    _ready(peeking)
    app.run(peeking.config, peeking.services, selection=Selection())
    assert [h["command"] for h in held] == ["check", "run"]  # one check call for both targets
    assert held[-1] == {
        "pid": PID,
        "command": "run",
        "started_at": NOW.isoformat(timespec="seconds"),
        "host": HOST,
    }


def test_check_gives_the_runner_every_target_at_once(env: Env) -> None:
    # Phase 4b: one runner check with every target's suite (one harness, one baseline run).
    calls: list[tuple[tuple[str, str], ...]] = []

    class Spy(FakeRunner):
        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            calls.append(tuple((s.target.fb, s.tests.test_fb) for s in suites))
            return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)

    spy = _with_runner(env, Spy())
    app.init(spy.config, spy.services)
    app.check(spy.config, spy.services)
    assert calls == [(("FB_Conveyor", "TS_Conveyor"), ("FB_Pump", "TS_Pump"))]


def test_the_check_record_is_the_runners_stamped_with_sources_config_plans_and_time(
    env: Env,
) -> None:
    class Stamped(FakeRunner):
        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            record = super().check(suites, project, baseline=baseline, timeout_s=timeout_s)
            return dataclasses.replace(
                record,
                source_hash="sha256:runner",
                inventory=("Z", "A"),
                timings_s={"harness": 2.5},
                versions={"tool": "9"},
                messages=(),
                started_at="never",
                config_hash="sha256:other",
                plan_ids=("p",),
            )

    stamped = _with_runner(env, Stamped())
    app.init(stamped.config, stamped.services)
    record = app.check(stamped.config, stamped.services).record
    ws = open_workspace(stamped.config, stamped.services)
    assert record.source_hash == ws.project.source_hash()
    assert record.started_at == NOW.isoformat(timespec="seconds")
    assert record.config_hash == ws.config.config_hash
    assert record.plan_ids == ()
    # the rest as the runner gave it
    assert record.inventory == ("Z", "A")
    assert record.timings_s == {"harness": 2.5}
    assert record.versions == {"tool": "9"}
    assert record.ok is True
    assert record.baseline_ok is True


def test_a_failing_baseline_of_both_targets_names_both(env: Env) -> None:
    failing = PUMP_ST.replace("TEST Test_Run", "BASELINE FAIL;\nTEST Test_Run").replace(
        "TEST Test_On", "BASELINE FAIL;\nTEST Test_On"
    )
    (env.root / "src" / "pump.st").write_text(failing, "utf-8", newline="\n")
    app.init(env.config, env.services)
    with pytest.raises(BaselineFailed) as info:
        app.check(env.config, env.services)
    assert str(info.value) == (
        "the unmutated tests failed: TS_Conveyor: the baseline failed; TS_Pump: the baseline failed"
    )


@pytest.mark.parametrize("timeout_s", [0.0, -1.0, float("nan"), float("inf")])
def test_run_refuses_a_timeout_that_is_not_a_positive_number(env: Env, timeout_s: float) -> None:
    _ready(env)
    message = f"--timeout must be a positive number of seconds, not {timeout_s}"
    with pytest.raises(UsageError, match=exact(message)) as info:
        app.run(env.config, env.services, selection=Selection(), timeout_s=timeout_s)
    assert info.value.exit_code == 2


@pytest.mark.parametrize("timeout_s", [0.0, -1.0, float("nan"), float("inf")])
def test_check_refuses_a_timeout_that_is_not_a_positive_number(env: Env, timeout_s: float) -> None:
    # check --timeout (author decision 2026-12-11): the same rule as run --timeout.
    app.init(env.config, env.services)
    env.events.clear()
    message = f"--timeout must be a positive number of seconds, not {timeout_s}"
    with pytest.raises(UsageError, match=exact(message)) as info:
        app.check(env.config, env.services, timeout_s=timeout_s)
    assert info.value.exit_code == 2
    assert env.events == []  # refused before the project is validated


@pytest.mark.parametrize("timeout_s", [0.001, 0.5, 1.0])
def test_check_and_run_take_any_positive_timeout_also_up_to_one_second(
    env: Env, timeout_s: float
) -> None:
    # "a positive finite number" (decisions 2026-12-10/11): there is no lower bound above 0.
    seen: list[float | None] = []

    class Spy(FakeRunner):
        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            seen.append(timeout_s)
            return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)

        def prepare(self, run: RunPlan) -> PreparedRun:
            seen.append(run.timeout_s)
            return super().prepare(run)

    spy = _with_runner(env, Spy())
    app.init(spy.config, spy.services)
    app.check(spy.config, spy.services, timeout_s=timeout_s)
    app.generate_mutants(spy.config, spy.services)
    app.run(spy.config, spy.services, selection=Selection(), timeout_s=timeout_s)
    assert seen == [timeout_s, timeout_s]


def test_check_gives_its_timeout_to_the_runner_and_a_reused_check_ignores_it(env: Env) -> None:
    seen: list[tuple[bool, float | None]] = []

    class Spy(FakeRunner):
        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            seen.append((baseline, timeout_s))
            return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)

    spy = _with_runner(env, Spy())
    app.init(spy.config, spy.services)
    app.check(spy.config, spy.services, baseline=False, timeout_s=90.5)
    app.check(spy.config, spy.services, timeout_s=30)  # a baseline is asked for: checked again
    reused = app.check(spy.config, spy.services, timeout_s=5)
    app.check(spy.config, spy.services)
    assert seen == [(False, 90.5), (True, 30)]
    assert reused.cached is True


def test_generate_and_run_report_their_stages(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    env.events.clear()
    app.generate_mutants(env.config, env.services)
    assert [e.data["stage"] for e in env.events if e.kind == STAGE_STARTED] == ["generate"]
    env.events.clear()
    app.run(env.config, env.services, selection=Selection())
    started = [e.data["stage"] for e in env.events if e.kind == STAGE_STARTED]
    finished = [e.data["stage"] for e in env.events if e.kind == STAGE_FINISHED]
    assert started == finished == ["prepare", "execute"]


def test_select_targets_message_lists_the_configured_targets(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    message = "FB_X is not a target in mt4plc.toml (targets: FB_Conveyor, FB_Pump)"
    with pytest.raises(UsageError, match=exact(message)):
        app.generate_mutants(env.config, env.services, targets=["FB_X"])


def test_a_configured_pou_that_disappeared_is_a_config_error(env: Env) -> None:
    _ready(env)
    conveyor = env.root / "src" / "conveyor.st"
    text = conveyor.read_bytes().decode("utf-8")
    conveyor.write_bytes(text[: text.index("FUNCTION Fn_Scale")].encode("utf-8"))
    ws = open_workspace(env.config, env.services)
    # A check record that covers the edited sources, so that the missing POU is what fails.
    covering = CheckRecord(ws.project.source_hash(), True, True, config_hash=ws.config.config_hash)
    ws.save_session(ws.load_session().with_check(covering))
    with pytest.raises(ConfigError, match=exact("POU Fn_Scale does not exist in the project")):
        app.generate_mutants(env.config, env.services)


def test_list_filters_by_target_owner(env: Env) -> None:
    _ready(env)
    rows = app.list_mutants(env.config, env.services, selection=Selection(targets=("FB_Pump",)))
    assert [r.mutant.id for r in rows] == ids(SCALE18 + PUMP8 + PUMP9)
    assert rows[0].owners == ("FB_Conveyor", "FB_Pump")


def test_exclude_messages(env: Env) -> None:
    _ready(env)
    target = ids(PUMP9)[0]
    with pytest.raises(UsageError, match=exact("an exclusion needs a reason (--reason)")):
        app.exclude(env.config, env.services, mutant_id=target, reason="  ")
    excluded = app.exclude(env.config, env.services, mutant_id=target, reason="hangs")
    assert excluded.excluded is not None
    assert excluded.excluded.by == "user"


def test_run_outcome_flags(env: Env) -> None:
    _ready(env)
    outcome = app.run(env.config, env.services, selection=Selection())
    assert outcome.dry_run is False
    assert outcome.to_json()["dry_run"] is False
    assert outcome.to_json()["run"] == "r0001"


def test_run_record_keeps_the_runner_timings(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    (run,) = session_from_json(_session(env)).runs
    assert run.timings_s == {"execute": 0.0}


class _ConveyorBaselineFails(FakeRunner):
    def execute(self, prepared: PreparedRun) -> RunResult:
        result = super().execute(prepared)
        return RunResult(
            {**result.baseline, "TS_Conveyor": False}, result.results, result.timings_s
        )


def test_a_failing_suite_does_not_stop_the_verdicts_of_the_other_suites(env: Env) -> None:
    failing = _with_runner(env, _ConveyorBaselineFails())
    _ready(failing)
    with pytest.raises(BaselineFailed):
        app.run(failing.config, failing.services, selection=Selection())
    (run,) = session_from_json(_session(failing)).runs
    # The conveyor's mutants and the shared helper's come first; FB_Pump's are still judged.
    assert set(run.results) == set(ids(PUMP8 + PUMP9))


class _BothBaselinesFail(FakeRunner):
    def execute(self, prepared: PreparedRun) -> RunResult:
        result = super().execute(prepared)
        baseline = dict.fromkeys(result.baseline, False)
        return RunResult(baseline, result.results, result.timings_s)


def test_a_failing_run_baseline_message_names_every_failing_test_fb(env: Env) -> None:
    failing = _with_runner(env, _BothBaselinesFail())
    _ready(failing)
    message = (
        "the unmutated tests failed in run r0001 (TS_Conveyor, TS_Pump); "
        "the mutants they evaluate got no verdict"
    )
    with pytest.raises(BaselineFailed, match=exact(message)):
        app.run(failing.config, failing.services, selection=Selection())


def test_report_applies_every_filter_to_the_mutant_entries(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())

    def listed(selection: Selection) -> list[str]:
        report = app.report(env.config, env.services, selection=selection, mode=ScoreMode.CURRENT)
        return [e.mutant.id for e in report.mutants]

    assert listed(Selection(statuses=("dead",))) == ids(LINE10 + SCALE18 + PUMP8)
    assert listed(Selection(statuses=("compile_error",))) == ids(LINE11)
    assert listed(Selection(pous=("FB_Pump",))) == ids(PUMP8 + PUMP9)
    assert listed(Selection(operators=("ror",))) == ids(LINE10[2:] + PUMP8)
    assert listed(Selection(mutants=(ids(PUMP9)[1],))) == [ids(PUMP9)[1]]
    assert listed(Selection(pous=("FB_Pump",), statuses=("live",))) == ids(PUMP9)


# ====================================================================== concurrent saves
#
# Review finding 1: a command that saves the session must not lose what another command saved
# meanwhile, and run ids stay unique. The other command is run from inside a hook, at the point
# where it would overlap in real life.


def _exclude_meanwhile(env: Env, mutant_id: str) -> None:
    app.exclude(env.config, env.services, mutant_id=mutant_id, reason="saved meanwhile")


def _excluded(env: Env) -> dict[str, object]:
    mutants: list[dict[str, object]] = _session(env)["mutants"]  # type: ignore[assignment]
    return {str(m["id"]): m["excluded"] for m in mutants if m["excluded"] is not None}


def test_an_exclusion_saved_during_a_run_is_kept(env: Env) -> None:
    target = ids(PUMP9)[0]

    class ExcludesWhileRunning(FakeRunner):
        def execute(self, prepared: PreparedRun) -> RunResult:
            _exclude_meanwhile(env, target)  # `mutants exclude` while the PLC runs
            return super().execute(prepared)

    running = _with_runner(env, ExcludesWhileRunning())
    _ready(running)
    outcome = app.run(running.config, running.services, selection=Selection())
    assert outcome.run_id == "r0001"
    assert _excluded(env) == {target: {"reason": "saved meanwhile", "by": "user"}}
    assert [r["id"] for r in _session(env)["runs"]] == ["r0001"]  # type: ignore[attr-defined]
    assert _statuses(env)[target] is MutantStatus.EXCLUDED


def test_a_run_that_started_before_another_one_finished_keeps_it_and_gets_the_next_id(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mt4plc.app.workspace import Workspace

    _ready(env)
    real = Workspace.run_lock
    other: list[app.RunOutcome] = []
    started: list[bool] = []

    def run_lock(self: Workspace, command: str) -> RunLock:
        if not started:  # another run starts and finishes before this one takes the lock
            started.append(True)
            pump = Selection(pous=("FB_Pump",))
            other.append(app.run(env.config, env.services, selection=pump))
        return real(self, command)

    monkeypatch.setattr(Workspace, "run_lock", run_lock)
    outcome = app.run(env.config, env.services, selection=Selection(pous=("FB_Conveyor",)))
    assert other[0].run_id == "r0001"
    assert outcome.run_id == "r0002"
    runs = session_from_json(_session(env)).runs
    assert [r.id for r in runs] == ["r0001", "r0002"]
    assert set(runs[0].results) == set(ids(PUMP8 + PUMP9))
    assert set(runs[1].results) == set(ids(LINE10 + LINE11))


def test_an_exclusion_saved_during_a_check_is_kept(env: Env) -> None:
    target = ids(PUMP9)[0]
    calls: list[str] = []

    class ExcludesWhileChecking(FakeRunner):
        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            if baseline and not calls:
                calls.append(suites[0].target.fb)
                _exclude_meanwhile(env, target)
            return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)

    checking = _with_runner(env, ExcludesWhileChecking())
    app.init(checking.config, checking.services)
    app.check(checking.config, checking.services, baseline=False)
    app.generate_mutants(checking.config, checking.services)
    app.check(checking.config, checking.services)  # with the baseline: not the cached check
    assert calls == ["FB_Conveyor"]
    assert _excluded(env) == {target: {"reason": "saved meanwhile", "by": "user"}}
    assert [c["baseline_ok"] for c in _session(env)["checks"]] == [None, True]  # type: ignore[attr-defined]


def test_an_exclusion_saved_during_generate_is_kept(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mt4plc.mutation import generate as real

    _ready(env)
    target = ids(PUMP9)[0]
    calls: list[bool] = []

    def generate(*args: Any, **kwargs: Any) -> tuple[Mutant, ...]:
        if not calls:
            calls.append(True)
            _exclude_meanwhile(env, target)
        return real(*args, **kwargs)

    monkeypatch.setattr("mt4plc.app.mutants.generate", generate)
    result = app.generate_mutants(env.config, env.services)
    assert (result.added, result.total) == (0, 12)
    assert _excluded(env) == {target: {"reason": "saved meanwhile", "by": "user"}}


def test_a_mutant_excluded_before_the_run_takes_its_lock_is_not_run(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The selection is worked out again under the run lock, from the session as it is then.
    from mt4plc.app.workspace import Workspace

    _ready(env)
    real = Workspace.run_lock
    target = ids(PUMP9)[0]

    def run_lock(self: Workspace, command: str) -> RunLock:
        _exclude_meanwhile(env, target)
        return real(self, command)

    monkeypatch.setattr(Workspace, "run_lock", run_lock)
    outcome = app.run(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert outcome.mutants == tuple(ids(PUMP8) + ids(PUMP9)[1:])
    (run,) = session_from_json(_session(env)).runs
    assert target not in run.results


def test_a_selection_that_is_empty_once_the_run_lock_is_taken_runs_nothing(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mt4plc.app.workspace import Workspace

    _ready(env)
    real = Workspace.run_lock

    def run_lock(self: Workspace, command: str) -> RunLock:
        for mid in ids(PUMP9):
            _exclude_meanwhile(env, mid)
        return real(self, command)

    monkeypatch.setattr(Workspace, "run_lock", run_lock)
    env.events.clear()
    outcome = app.run(env.config, env.services, selection=Selection(mutants=tuple(ids(PUMP9))))
    assert (outcome.run_id, outcome.dry_run, outcome.mutants) == (None, False, ())
    assert outcome.targets == {}
    assert _session(env)["runs"] == []
    nothing = Event(
        LOG, {"level": "info", "message": "no mutant matches the selection; nothing to run"}
    )
    assert env.events.count(nothing) == 1
    assert not (env.root / ".mt4plc" / "work").exists()


def test_commands_that_save_before_init_create_nothing(env: Env) -> None:
    with pytest.raises(UsageError, match="run `mt4plc init` first"):
        app.exclude(env.config, env.services, mutant_id="m_1", reason="a reason")
    (env.root / "p.csv").write_text(PLAN_CSV, encoding="utf-8")
    with pytest.raises(UsageError, match="run `mt4plc init` first"):
        app.plan_import(env.config, env.services, path=env.root / "p.csv", origin="human")
    assert not (env.root / ".mt4plc").exists()


def test_a_session_lock_that_is_never_released_is_a_tool_failure(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mt4plc.app import workspace
    from mt4plc.sysinfo import try_lock_file, unlock_file

    _ready(env)
    monkeypatch.setattr(workspace, "SESSION_LOCK_WAIT_S", 0.2)
    path = env.root / ".mt4plc" / "session.lock"
    fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        assert try_lock_file(fd)  # another command, hung while saving
        with pytest.raises(ToolFailure) as info:
            app.exclude(env.config, env.services, mutant_id=ids(PUMP9)[0], reason="a reason")
        assert str(info.value) == (
            f"{path} stayed locked for 0.2 s: another mt4plc command is saving the session "
            "and does not finish"
        )
        assert info.value.exit_code == 4
        unlock_file(fd)
    finally:
        os.close(fd)
    assert _excluded(env) == {}
    # Every command lets go of the session lock: it can be taken right after.
    app.exclude(env.config, env.services, mutant_id=ids(PUMP9)[0], reason="a reason")
    fd = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    try:
        assert try_lock_file(fd)
        unlock_file(fd)
    finally:
        os.close(fd)


# ====================================================================== obsolete mutants
#
# Review finding 7, provisional: a mutant that the current sources no longer produce (its token
# moved, changed or is gone) is "obsolete". It is not selected by run, not scored, listed with that
# status, and kept in the session's history.

MOVED = "On := Fn_Scale(Demand) >= 10;\n(* a new line *)\n"
# PUMP9's token after MOVED: one line further down, same column.
PUMP10 = [(PUMP, 10, 17, "AOR", "-", "+"), (PUMP, 10, 17, "AOR", "-", "*")]


def test_mutants_the_current_sources_no_longer_produce_are_obsolete(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("On := Fn_Scale(Demand) >= 10;\n", MOVED), encoding="utf-8", newline="\n"
    )
    app.check(env.config, env.services)
    statuses = {mid: status.value for mid, status in _statuses(env).items()}
    assert [statuses[m] for m in ids(PUMP9)] == ["obsolete"] * 2
    assert [statuses[m] for m in ids(PUMP8)] == ["dead"] * 2  # line 8 did not move
    # Without regenerating, run leaves them out instead of failing to apply them.
    first = app.run(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert first.mutants == tuple(ids(PUMP8))
    # Regenerating adds the moved mutants; the obsolete ones stay in the session.
    generated = app.generate_mutants(env.config, env.services)
    assert (generated.added, generated.total) == (2, 14)
    outcome = app.run(env.config, env.services, selection=Selection())
    assert outcome.mutants == tuple(ids(LINE10 + LINE11 + SCALE18 + PUMP8 + PUMP10))
    assert outcome.counts == {"dead": 8, "compile_error": 2, "live": 2}
    obsolete = app.list_mutants(
        env.config, env.services, selection=Selection(statuses=("obsolete",))
    )
    assert [r.mutant.id for r in obsolete] == ids(PUMP9)
    assert [r.verdict.stale for r in obsolete] == [False, False]
    # Not even an explicit selection runs them.
    none = app.run(env.config, env.services, selection=Selection(mutants=tuple(ids(PUMP9))))
    assert (none.run_id, none.mutants) == (None, ())
    report = report_to_json(
        app.report(env.config, env.services, selection=Selection(), mode=ScoreMode.CURRENT)
    )
    project = report["project"]
    assert isinstance(project, dict)
    assert (project["total"], project["obsolete"]) == (14, 2)
    assert (project["dead"], project["live"], project["compile_error"]) == (8, 2, 2)
    assert project["score"] == pytest.approx(8 / 10)


def test_a_mutant_whose_pou_is_gone_is_obsolete(env: Env) -> None:
    _ready(env)
    without_scale = CONVEYOR_ST.split("\r\n\r\nFUNCTION Fn_Scale")[0] + "\r\n"
    (env.root / "src" / "conveyor.st").write_bytes(without_scale.encode("utf-8"))
    statuses = {mid: status.value for mid, status in _statuses(env).items()}
    assert [statuses[m] for m in ids(SCALE18)] == ["obsolete"] * 2
    # The POUs before and after it in the session are still there.
    assert [statuses[m] for m in ids(LINE10)] == ["never-run"] * 4
    assert [statuses[m] for m in ids(PUMP8 + PUMP9)] == ["never-run"] * 4


def test_an_obsolete_mutant_comes_back_with_its_source(env: Env) -> None:
    # Reversible: the history is kept, so undoing the edit restores the verdict and the exclusion.
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    app.exclude(env.config, env.services, mutant_id=ids(PUMP9)[1], reason="kept in history")
    pump = env.root / "src" / "pump.st"
    pump.write_text(
        PUMP_ST.replace("On := Fn_Scale(Demand) >= 10;\n", MOVED), encoding="utf-8", newline="\n"
    )
    assert [_statuses(env)[m].value for m in ids(PUMP9)] == ["obsolete"] * 2
    pump.write_text(PUMP_ST, encoding="utf-8", newline="\n")
    assert [_statuses(env)[m].value for m in ids(PUMP9)] == ["live", "excluded"]
