"""app/reporting.py edge cases on the fake platform (phase 6): analyses per target, a plan that is
gone, runs without a start time, a POU that is gone. Expected values by hand from the sample
project (tests/support.py, tests/unit/app/conftest.py).
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from mt4plc import app
from mt4plc.app.reporting import _analyses
from mt4plc.app.selection import Selection
from mt4plc.app.workspace import open_workspace
from mt4plc.model import (
    AnalysisRecord,
    AnalysisResult,
    Mutant,
    MutantStatus,
    Session,
    SourceRef,
)
from mt4plc.report import AnalysisInfo, Score, ScoreMode
from tests.support import CONVEYOR_ST, PLAN_TOML, mark_live, write_project
from tests.unit.app.conftest import LINE10, SCALE18, Env, ids, make_services
from tests.unit.app.test_run_plan import PLAN_ID
from tests.unit.app.test_verify import Scripted

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from mt4plc.app import Event
    from mt4plc.platforms.base import Platform
    from mt4plc.report import Report


def _ready(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)


def _report(env: Env, *targets: str) -> Report:
    selection = Selection(targets=targets)
    return app.report(env.config, env.services, selection=selection, mode=ScoreMode.CURRENT)


def test_a_report_shows_the_analyses_against_the_targets_in_scope(env: Env) -> None:
    _ready(env)
    mark_live(env.root)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    helper = ids(SCALE18)[0]  # analysed against FB_Conveyor, its first owner
    every = {e.mutant.id: e for e in _report(env).mutants}
    assert [(a.id, a.target) for a in every[helper].analyses] == [("v0001", "FB_Conveyor")]
    pump = {e.mutant.id: e for e in _report(env, "FB_Pump").mutants}
    assert pump[helper].analyses == ()


def test_the_latest_analysis_per_target_is_shown(env: Env) -> None:
    _ready(env)
    mark_live(env.root)
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    mark_live(env.root)  # live again for the run, so verify takes them again
    app.verify_plcverif(env.config, env.services, tool=Scripted())
    entries = {e.mutant.id: e for e in _report(env).mutants}
    # LINE10[1] got a counterexample twice: only v0002 is shown.
    assert [a.id for a in entries[ids(LINE10)[1]].analyses] == ["v0002"]


def test_a_run_without_a_start_time_has_no_age(env: Env) -> None:
    _ready(env)
    mark_live(env.root)  # its run records no start time
    (run,) = _report(env).runs
    assert (run.id, run.started_at, run.age_s) == ("r0001", "", None)


def test_a_configured_plan_that_is_gone(tmp_path: Path, platforms: Mapping[str, Platform]) -> None:
    events: list[Event] = []
    env = Env(write_project(tmp_path, PLAN_TOML, plan=True), make_services(platforms, events))
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    (env.root / "plans" / "conveyor.csv").unlink()
    report = _report(env)
    (tests,) = report.tests
    # The run's plan is still known, but no longer the configured one (it cannot be read).
    assert tests.plan is not None
    assert not tests.configured
    assert report.project.stale == report.project.total == 8


def test_a_pou_that_is_gone_has_no_source(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    conveyor = env.root / "src" / "conveyor.st"
    start = CONVEYOR_ST.index("FUNCTION Fn_Scale")
    conveyor.write_bytes(CONVEYOR_ST[:start].encode("utf-8"))
    report = _report(env)
    assert {s.pou for s in report.sources} == {"FB_Conveyor", "FB_Pump"}
    entries = {e.mutant.id: e for e in report.mutants}
    gone = entries[ids(SCALE18)[0]]
    assert (gone.source, gone.mutated) == (None, None)
    assert gone.verdict.status is MutantStatus.OBSOLETE
    (line,) = [x for x in report.lines if x.pou == "Fn_Scale"]
    assert line.text is None


# ====================================================================== code review, round 2


def test_a_schema_1_analysis_is_superseded_by_a_later_one_against_a_target(env: Env) -> None:
    """The session is written as schema 1 with one analysis of m1 (equivalent, no target), as
    phase 5 wrote it; it is migrated on read. A later analysis of m1 against FB_Conveyor
    replaces it in the report, and the outcome counts count m1 once.
    """
    _ready(env)
    m1 = ids(LINE10)[1]
    path = env.root / ".mt4plc" / "session.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["schema"] = "mt4plc.session/1"
    del data["plan_checks"]
    v1_result = {"outcome": "equivalent", "runtime_s": 1.0, "plan": None, "pou_hash": "sha256:x"}
    data["analyses"] = [{"tool": "plcverif", "nusmv_timeout_s": 60.0, "results": {m1: v1_result}}]
    path.write_text(json.dumps(data), encoding="utf-8")
    before = {e.mutant.id: e for e in _report(env).mutants}
    assert before[m1].analyses == (AnalysisInfo("v0001", None, "equivalent", 1.0),)
    later = AnalysisResult("counterexample", 2.0, target="FB_Conveyor")
    record = AnalysisRecord("plcverif", 60.0, {m1: later})
    open_workspace(env.config, env.services).update_session(lambda s: s.with_analysis(record))
    report = _report(env)
    entries = {e.mutant.id: e for e in report.mutants}
    assert entries[m1].analyses == (AnalysisInfo("v0002", "FB_Conveyor", "counterexample", 2.0),)
    assert dict(report.plcverif) == {"counterexample": 1}


@pytest.mark.parametrize("separator", ["\x0c", chr(0x2028), "\x85", "\r"])
def test_source_lines_are_numbered_as_mutant_lines_are(env: Env, separator: str) -> None:
    """Code review: only LF ends a line (``model.source.line_at``). A form feed, U+2028, NEL or a
    lone CR in a comment above a mutated line must not shift the report's line numbers.
    """
    comment = f"    Level : INT; (* a{separator}b *)"
    text = CONVEYOR_ST.replace("    Level : INT;", comment)
    (env.root / "src" / "conveyor.st").write_bytes(text.encode("utf-8"))
    _ready(env)
    report = _report(env)
    (line10,) = [x for x in report.lines if (x.file, x.line) == ("conveyor.st", 10)]
    assert line10.text == "Running := Start AND Speed > 0;"
    (conveyor,) = [s for s in report.sources if s.pou == "FB_Conveyor"]
    assert conveyor.first_line == 1
    assert conveyor.lines[7] == comment
    assert conveyor.lines[9] == "Running := Start AND Speed > 0;"
    assert len(conveyor.lines) == 12


# ====================================================================== mutation triage (phase 6)

ANALYSED = Mutant("m_1", SourceRef("Fn_S", "a.st"), 3, 7, "AOR", "*", "+")


def _analysed(*results: AnalysisResult | None) -> Session:
    """A session whose analyses v0001, v0002, ... hold ``results`` for ANALYSED (``None``: an
    analysis of other mutants only)."""
    analyses = tuple(
        AnalysisRecord("plcverif", 60.0, {} if r is None else {ANALYSED.id: r}) for r in results
    )
    return Session("fake", "c", mutants=(ANALYSED,), analyses=analyses)


def test_the_latest_analysis_per_target_in_the_order_of_the_latest_analyses() -> None:
    session = _analysed(
        None,
        AnalysisResult("counterexample", 1.0, target="FB_B"),
        AnalysisResult("equivalent", 2.0, target="FB_A"),
        AnalysisResult("timeout", 3.0, target="fb_b"),  # FB_B again, later
    )
    assert _analyses(session, ANALYSED, ()) == (
        AnalysisInfo("v0003", "FB_A", "equivalent", 2.0),
        AnalysisInfo("v0004", "fb_b", "timeout", 3.0),
    )
    # In FB_A's scope, FB_B's analyses are left out (also the one before FB_A's).
    assert _analyses(session, ANALYSED, ("fb_a",)) == (
        AnalysisInfo("v0003", "FB_A", "equivalent", 2.0),
    )


def test_analysis_targets_are_folded_with_upper() -> None:
    """As every target comparison (``AnalysisResult.is_for``): ``FB_Maß`` and ``FB_MASS`` are equal
    upper-cased (not lower-cased), so they are one target and the later analysis is shown."""
    session = _analysed(
        AnalysisResult("counterexample", 1.0, target="FB_Maß"),
        AnalysisResult("equivalent", 2.0, target="FB_MASS"),
    )
    assert _analyses(session, ANALYSED, ()) == (
        AnalysisInfo("v0002", "FB_MASS", "equivalent", 2.0),
    )


def test_tests_scores_leave_stale_verdicts_out_in_current_mode(env: Env) -> None:
    """After a run of both targets, FB_Pump's FB changes: every verdict of TS_Pump is stale (its
    target changed). FB_Pump owns its 4 mutants and Fn_Scale's 2."""
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    pump = env.root / "src" / "pump.st"
    pump.write_bytes(pump.read_bytes().replace(b"Demand - 1;", b"Demand - 2;"))
    _, pump_tests = _report(env).tests
    assert (pump_tests.target, pump_tests.tests) == ("FB_Pump", "TS_Pump")
    assert pump_tests.score == Score(total=6, stale=6)


def test_a_plan_without_a_session_record_is_still_a_plan(
    tmp_path: Path, platforms: Mapping[str, Platform]
) -> None:
    """The run names the plan its tests came from; with the plan's record gone from the session
    (a session edited by hand), the tests are still shown as that plan, without an origin."""
    events: list[Event] = []
    env = Env(write_project(tmp_path, PLAN_TOML, plan=True), make_services(platforms, events))
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    path = env.root / ".mt4plc" / "session.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["plans"] = []
    path.write_text(json.dumps(data), encoding="utf-8")
    (tests,) = _report(env).tests
    assert (tests.tests, tests.plan, dict(tests.origin), tests.configured) == (
        PLAN_ID,
        PLAN_ID,
        {},
        True,
    )
