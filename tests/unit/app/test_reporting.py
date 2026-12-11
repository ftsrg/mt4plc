"""app/reporting.py edge cases on the fake platform (phase 6): analyses per target, a plan that is
gone, runs without a start time, a POU that is gone. Expected values by hand from the sample
project (tests/support.py, tests/unit/app/conftest.py).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc import app
from mt4plc.app.selection import Selection
from mt4plc.model import MutantStatus
from mt4plc.report import ScoreMode
from tests.support import CONVEYOR_ST, PLAN_TOML, mark_live, write_project
from tests.unit.app.conftest import LINE10, SCALE18, Env, ids, make_services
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
