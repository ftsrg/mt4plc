"""``run --plan`` (author 2026-12-11) on the fake platform.

The sample project (tests/support.py) configures FB_Conveyor with TS_Conveyor. ``PLAN_CSV`` is a
plan for FB_Conveyor; the fake renderer turns it into ``TS_FB_Conveyor_<short id>`` whose tests
check ``Running`` (test1) and ``Level`` (test2). Worked out by hand from the fake kill rule (a test
kills a mutant whose line names a checked output): test1 kills LINE10's four mutants, nothing kills
Fn_Scale's two (line 18 names neither), and LINE11's two do not compile. The plan id is the one
the accepted e2e snapshot recorded for the same plan text.
"""

from __future__ import annotations

import dataclasses
import importlib
import json
from typing import TYPE_CHECKING

import pytest

from mt4plc import app
from mt4plc.app.events import LOG, STAGE_STARTED, Event
from mt4plc.app.selection import Selection
from mt4plc.errors import BaselineFailed, ToolFailure, UsageError
from mt4plc.model import CheckRecord, MutantStatus
from mt4plc.model.session import session_from_json
from mt4plc.report import ScoreMode
from tests.platforms.fake import FAKE, FakeRunner
from tests.support import PLAN_CSV, exact
from tests.unit.app.conftest import LINE10, LINE11, SCALE18, Env, ids

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.model import Session
    from mt4plc.platforms.base import Project, Suite

# The module: mt4plc.app.run is also the name of the use case function.
run_module = importlib.import_module("mt4plc.app.run")

PLAN_ID = "sha256:807e84cf8213fbc9be878ca9cf654f1877bff3eac7ffe32f8414be99cb46b5ee"
PLAN_FB = "TS_FB_Conveyor_807e84cf"
PLAN_FILE = "plans/conveyor.csv"
CONVEYOR_MUTANTS = tuple(ids(LINE10 + LINE11 + SCALE18))


def _ready(env: Env) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    (env.root / "plans").mkdir()
    (env.root / PLAN_FILE).write_text(PLAN_CSV, encoding="utf-8", newline="\n")


def _session(env: Env) -> Session:
    text = (env.root / ".mt4plc" / "session.json").read_text(encoding="utf-8")
    return session_from_json(json.loads(text))


def _with_check(env: Env, record: CheckRecord) -> Env:
    """``env`` whose runner's check of the plan's tests gives ``record``."""

    class Runner(FakeRunner):
        def check(
            self,
            suites: Sequence[Suite],
            project: Project,
            *,
            baseline: bool = True,
            timeout_s: float | None = None,
        ) -> CheckRecord:
            if any(suite.tests.test_fb == PLAN_FB for suite in suites):
                return record
            return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)

    return _with_runner(env, Runner())


def _with_runner(env: Env, runner: FakeRunner) -> Env:
    platforms = {**env.services.platforms, "fake": dataclasses.replace(FAKE, runner=runner)}
    return dataclasses.replace(env, services=dataclasses.replace(env.services, platforms=platforms))


def test_run_plan_evaluates_the_plans_target_with_its_tests(env: Env) -> None:
    _ready(env)
    outcome = app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    # Without --target only the plan's target is evaluated.
    assert outcome.targets == {"FB_Conveyor": PLAN_FB}
    assert outcome.mutants == CONVEYOR_MUTANTS
    assert outcome.override == PLAN_ID
    assert outcome.counts == {"dead": 4, "live": 2, "compile_error": 2}
    session = _session(env)
    (run,) = session.runs
    assert (run.override, dict(run.plans)) == (PLAN_ID, {"FB_Conveyor": PLAN_ID})
    assert run.selection == {"target": ("FB_Conveyor",)}
    killed = run.results[ids(LINE10)[0]]
    assert killed.killing_tests == (f"{PLAN_FB}.Test_test1",)
    (part,) = killed.by_target
    assert (part.target, part.status, part.test_fb) == ("FB_Conveyor", MutantStatus.DEAD, PLAN_FB)
    # The plan's tests were checked once, for these sources, this config and this plan.
    (plan_check,) = session.plan_checks
    assert (plan_check.ok, plan_check.baseline_ok) == (True, True)
    assert plan_check.plan_ids == (PLAN_ID,)
    assert plan_check.config_hash == session.checks[-1].config_hash
    assert plan_check.source_hash == session.checks[-1].source_hash
    assert session.plan(PLAN_ID) is not None
    # The config is unchanged: the project check still covers it (no new `check` needed).
    assert len(session.checks) == 1


def test_run_plan_verdicts_are_not_the_targets_own(env: Env) -> None:
    """Provisional (TODO.md): an override run's verdicts are compared, not counted as the
    target's verdicts; the target's configured tests have not evaluated anything yet.
    """
    _ready(env)
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    rows = app.list_mutants(env.config, env.services, selection=Selection(targets=("FB_Conveyor",)))
    assert {r.verdict.status for r in rows} == {MutantStatus.NEVER_RUN}


def test_run_plan_scores_are_compared_with_the_configured_tests(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    report = app.report(
        env.config,
        env.services,
        selection=Selection(targets=("FB_Conveyor",)),
        mode=ScoreMode.CURRENT,
    )
    configured, plan = report.tests
    assert (configured.target, configured.tests, configured.plan) == (
        "FB_Conveyor",
        "TS_Conveyor",
        None,
    )
    assert configured.configured
    assert (plan.target, plan.tests, plan.plan, plan.configured) == (
        "FB_Conveyor",
        PLAN_ID,
        PLAN_ID,
        False,
    )
    # TS_Conveyor checks Running too: both kill LINE10 and miss Fn_Scale.
    for entry in (configured, plan):
        assert (entry.score.total, entry.score.dead, entry.score.live) == (8, 4, 2)
        assert entry.score.compile_error == 2
    (override_run,) = [r for r in report.runs if r.override is not None]
    assert override_run.id == "r0002"


def test_run_plan_with_other_targets_keeps_their_tests(env: Env) -> None:
    _ready(env)
    selection = Selection(targets=("FB_Conveyor", "FB_Pump"))
    outcome = app.run(env.config, env.services, selection=selection, plan=PLAN_FILE)
    assert outcome.targets == {"FB_Conveyor": PLAN_FB, "FB_Pump": "TS_Pump"}
    (run,) = _session(env).runs
    assert dict(run.plans) == {"FB_Conveyor": PLAN_ID}
    assert run.tests_of("FB_Pump") == "TS_Pump"
    # TS_Pump's verdicts are FB_Pump's own: the run overrides FB_Conveyor only.
    assert not run.overridden("FB_Pump")
    assert run.overridden("FB_Conveyor")


def test_run_plan_needs_the_plans_target_among_the_selected(env: Env) -> None:
    _ready(env)
    message = (
        "--plan: the plan is for FB_Conveyor, which is not among the --target targets (FB_Pump)"
    )
    with pytest.raises(UsageError, match=exact(message)):
        app.run(env.config, env.services, selection=Selection(targets=("FB_Pump",)), plan=PLAN_FILE)


def test_run_plan_by_id_prefix(env: Env) -> None:
    _ready(env)
    app.plan_import(env.config, env.services, path=env.root / PLAN_FILE, origin="human")
    outcome = app.run(env.config, env.services, selection=Selection(), plan="807e84cf")
    assert outcome.override == PLAN_ID


NOTHING_FOR_THE_PLAN = Event(
    LOG,
    {
        "level": "info",
        "message": "no selected mutant is owned by FB_Conveyor, the target of the plan; "
        "nothing to run",
    },
)


@pytest.mark.parametrize("dry_run", [False, True])
def test_run_plan_without_a_mutant_of_the_plans_target_runs_nothing(
    env: Env, dry_run: bool
) -> None:
    """Code review (phase 6 round 2): this was a bare StopIteration. FB_Pump's own POU is not
    FB_Conveyor's, so the filters leave no mutant for the plan: nothing is run, not even FB_Pump's.
    """
    _ready(env)
    selection = Selection(targets=("FB_Conveyor", "FB_Pump"), pous=("FB_Pump",))
    outcome = app.run(
        env.config, env.services, selection=selection, plan=PLAN_FILE, dry_run=dry_run
    )
    assert (outcome.run_id, outcome.dry_run, outcome.mutants) == (None, dry_run, ())
    assert (outcome.targets, outcome.override) == ({}, PLAN_ID)
    assert NOTHING_FOR_THE_PLAN in env.events
    session = _session(env)
    assert (session.runs, session.plan_checks) == ((), ())


def test_run_plan_when_the_status_filter_leaves_no_mutant_of_the_plans_target(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection())
    # Live in the scope of both targets after r0001: FB_Pump's line 9 only (Fn_Scale's mutants
    # are dead overall, killed by TS_Pump).
    selection = Selection(targets=("FB_Conveyor", "FB_Pump"), statuses=("live",))
    outcome = app.run(env.config, env.services, selection=selection, plan=PLAN_FILE)
    assert (outcome.run_id, outcome.mutants) == (None, ())
    assert NOTHING_FOR_THE_PLAN in env.events
    assert len(_session(env).runs) == 1


def test_run_plan_unknown(env: Env) -> None:
    _ready(env)
    message = "nothing.csv is neither a plan file nor the id of exactly one known plan"
    with pytest.raises(UsageError, match=exact(message)):
        app.run(env.config, env.services, selection=Selection(), plan="nothing.csv")


def test_run_plan_dry_run_checks_and_records_nothing(env: Env) -> None:
    _ready(env)
    outcome = app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE, dry_run=True)
    assert (outcome.run_id, outcome.override) == (None, PLAN_ID)
    assert outcome.targets == {"FB_Conveyor": PLAN_FB}
    session = _session(env)
    assert (session.runs, session.plan_checks) == ((), ())


def test_run_plan_reuses_the_check_of_the_plans_tests(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    session = _session(env)
    assert len(session.runs) == 2
    assert len(session.plan_checks) == 1
    reused = Event(
        LOG,
        {
            "level": "info",
            "message": "the plan's tests are unchanged since their last check; reusing it",
        },
    )
    assert env.events.count(reused) == 1


def test_run_plan_checks_again_when_the_sources_change(env: Env) -> None:
    _ready(env)
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    pump = env.root / "src" / "pump.st"
    pump.write_text(pump.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
    app.check(env.config, env.services)
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    first, second = _session(env).plan_checks
    assert first.source_hash != second.source_hash


def _failed(*, ok: bool, baseline_ok: bool | None) -> CheckRecord:
    return CheckRecord(
        source_hash="sha256:ignored", ok=ok, baseline_ok=baseline_ok, messages=("it broke",)
    )


def test_run_plan_whose_tests_do_not_compile(env: Env) -> None:
    _ready(env)
    broken = _with_check(env, _failed(ok=False, baseline_ok=None))
    message = "run --plan: the plan's tests do not compile: it broke"
    with pytest.raises(ToolFailure, match=exact(message)):
        app.run(broken.config, broken.services, selection=Selection(), plan=PLAN_FILE)
    session = _session(env)
    assert session.runs == ()
    (record,) = session.plan_checks
    assert (record.ok, record.plan_ids) == (False, (PLAN_ID,))
    # A failed check is not reused: the next run --plan checks again.
    with pytest.raises(ToolFailure):
        app.run(broken.config, broken.services, selection=Selection(), plan=PLAN_FILE)
    assert len(_session(env).plan_checks) == 2


def test_run_plan_whose_baseline_fails(env: Env) -> None:
    _ready(env)
    broken = _with_check(env, _failed(ok=True, baseline_ok=False))
    message = "run --plan: the unmutated plan's tests failed: it broke"
    with pytest.raises(BaselineFailed, match=exact(message)):
        app.run(broken.config, broken.services, selection=Selection(), plan=PLAN_FILE)
    session = _session(env)
    assert session.runs == ()
    (record,) = session.plan_checks
    assert record.baseline_ok is False


# ====================================================================== mutation triage (phase 6)


def test_the_report_scores_a_plan_on_the_runs_of_the_plan(env: Env) -> None:
    """Only a run --plan evaluated FB_Conveyor: the plan's entry has its verdicts (see the module
    docstring), the target's own score has none (its configured tests never ran)."""
    _ready(env)
    app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    report = app.report(
        env.config,
        env.services,
        selection=Selection(targets=("FB_Conveyor",)),
        mode=ScoreMode.CURRENT,
    )
    (plan,) = report.tests
    assert (plan.tests, plan.configured) == (PLAN_ID, False)
    assert (plan.score.total, plan.score.dead, plan.score.live) == (8, 4, 2)
    assert plan.score.compile_error == 2
    (target,) = report.targets
    assert (target.score.total, target.score.never_run) == (8, 8)


def test_run_plan_names_every_target_it_was_not_among(env: Env) -> None:
    _ready(env)
    message = (
        "--plan: the plan is for FB_Conveyor, which is not among the --target targets "
        "(FB_Pump, fb_pump)"
    )
    selection = Selection(targets=("FB_Pump", "fb_pump"))
    with pytest.raises(UsageError, match=exact(message)):
        app.run(env.config, env.services, selection=selection, plan=PLAN_FILE)


class _AskedRunner(FakeRunner):
    """Records each check of the plan's tests: (baseline, (target, test FB) per suite, timeout).

    Its defaults (no baseline, 99 s) differ from what ``run --plan`` must pass, so a dropped
    argument shows.
    """

    def __init__(self) -> None:
        self.asked: list[tuple[bool, tuple[tuple[str, str], ...], float | None]] = []

    def check(
        self,
        suites: Sequence[Suite],
        project: Project,
        *,
        baseline: bool = False,
        timeout_s: float | None = 99.0,
    ) -> CheckRecord:
        if any(suite.tests.test_fb == PLAN_FB for suite in suites):
            names = tuple((suite.target.fb, suite.tests.test_fb) for suite in suites)
            self.asked.append((baseline, names, timeout_s))
            return _failed(ok=True, baseline_ok=True)  # recorded under its own source hash
        return super().check(suites, project, baseline=baseline, timeout_s=timeout_s)


def test_the_plan_check_is_one_harness_of_the_plans_suite_with_the_run_timeout(env: Env) -> None:
    """Phase 4b's ``Runner.check`` takes suites and a timeout. ``run --plan --timeout 12.5`` with
    FB_Pump also selected checks one harness holding the plan's suite only (TS_Pump is covered by
    the project's check), with the baseline and the run's 12.5 s; the run then evaluates both."""
    _ready(env)
    runner = _AskedRunner()
    services = _with_runner(env, runner).services
    selection = Selection(targets=("FB_Conveyor", "FB_Pump"))
    outcome = app.run(env.config, services, selection=selection, plan=PLAN_FILE, timeout_s=12.5)
    assert runner.asked == [(True, (("FB_Conveyor", PLAN_FB),), 12.5)]
    assert outcome.targets == {"FB_Conveyor": PLAN_FB, "FB_Pump": "TS_Pump"}


def test_a_plan_baseline_that_faults_on_the_plc_is_a_failed_baseline(env: Env) -> None:
    """Phase 4b: a baseline that faults (the runner's ``baseline_ok`` False with the fault) ends
    ``check`` with exit 3; ``run --plan`` ends the same way, with the runner's message."""
    _ready(env)
    fault = "TS_FB_Conveyor_807e84cf: the PLC stopped on a runtime fault (exception state)"
    record = dataclasses.replace(_failed(ok=True, baseline_ok=False), messages=(fault,))
    broken = _with_check(env, record)
    message = f"run --plan: the unmutated plan's tests failed: {fault}"
    with pytest.raises(BaselineFailed, match=exact(message)) as raised:
        app.run(broken.config, broken.services, selection=Selection(), plan=PLAN_FILE)
    assert raised.value.exit_code == 3
    assert _session(env).runs == ()


def test_the_check_of_a_plan_is_a_stage_with_the_baseline_and_is_recorded(env: Env) -> None:
    """The check asks the runner for the baseline run explicitly (here a runner whose default is
    no baseline), runs as the stage ``check <target> (--plan)``, and is recorded with the sources
    hash of the check of the same sources and the time of the run (NOW of the test services)."""
    _ready(env)
    runner = _AskedRunner()
    services = _with_runner(env, runner).services
    app.run(env.config, services, selection=Selection(), plan=PLAN_FILE)
    # No --timeout: the plan check gets None (the platform's default), not the fake's 99.0.
    assert runner.asked == [(True, (("FB_Conveyor", PLAN_FB),), None)]
    assert Event(STAGE_STARTED, {"stage": "check FB_Conveyor (--plan)"}) in env.events
    session = _session(env)
    (record,) = session.plan_checks
    assert record.source_hash == session.checks[-1].source_hash != "sha256:ignored"
    assert record.started_at == "2026-12-07T10:00:00+00:00"


@pytest.mark.parametrize(
    ("messages", "details"), [(("first", "second"), "first; second"), ((), "no details")]
)
def test_a_failed_plan_check_gives_its_messages(
    env: Env, messages: tuple[str, ...], details: str
) -> None:
    _ready(env)
    record = dataclasses.replace(_failed(ok=False, baseline_ok=None), messages=messages)
    broken = _with_check(env, record)
    message = f"run --plan: the plan's tests do not compile: {details}"
    with pytest.raises(ToolFailure, match=exact(message)):
        app.run(broken.config, broken.services, selection=Selection(), plan=PLAN_FILE)


def test_run_plan_when_the_selection_is_gone_under_the_run_lock(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The selection is worked out again under the run lock (``run``'s docstring). Here every
    mutant is excluded in between, as a concurrent ``mutants exclude`` would: nothing is run, and
    the outcome still names the plan."""
    _ready(env)
    planned: list[object] = []
    real_plan = run_module._plan

    def plan_then_exclude(*args: object, **kwargs: object) -> object:
        result = real_plan(*args, **kwargs)
        if not planned:
            for mutant_id in CONVEYOR_MUTANTS:
                app.exclude(env.config, env.services, mutant_id=mutant_id, reason="concurrent")
        planned.append(result)
        return result

    monkeypatch.setattr(run_module, "_plan", plan_then_exclude)
    outcome = app.run(env.config, env.services, selection=Selection(), plan=PLAN_FILE)
    assert len(planned) == 2
    assert (outcome.run_id, outcome.dry_run, outcome.mutants) == (None, False, ())
    assert outcome.override == PLAN_ID
    assert _session(env).runs == ()
