"""model/status.py: verdicts scoped per target, and the overall verdict over targets (phase 6).

Per target: the target's result in the latest run that evaluated the mutant with that target's
tests (``run --plan`` overrides left out), overridden by an ``equivalent`` analysis against that
target. Overall: dead if any target's verdict is dead; else live if any is live; else
compile_error if any; else equivalent if all are; else never-run (TODO.md "Decided" 2026-12-11,
provisional). Exclusion and obsolete override everything. Every expected value below is worked
out by hand from these rules (module docstring of ``mt4plc.model.status``).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from typing import Any

from mt4plc.model import (
    AnalysisRecord,
    AnalysisResult,
    Current,
    Exclusion,
    Mutant,
    MutantResult,
    MutantStatus,
    RunRecord,
    Session,
    SourceRef,
    TargetResult,
    Verdict,
    combine,
    derive,
    target_verdict,
)
from mt4plc.model.status import (
    ANY_TARGET,
    analysis_id,
    history_targets,
    recorded_tests,
    run_verdict_stale,
    verdict_of_tests,
)

S = MutantStatus
HELPER = Mutant("m_1", SourceRef("Fn_Helper", "h.st"), 3, 5, "AOR", "+", "-")
HASHES = {"Fn_Helper": "h1", "FB_A": "a1", "TS_A": "t1", "FB_B": "b1", "TS_B": "u1"}
# The test FB of each configured target now: the same as in the runs below.
TESTS: dict[str, str | None] = {"FB_A": "TS_A", "FB_B": "TS_B"}
BOTH = ("FB_A", "FB_B")
JOB = "sha256:job"  # the sources hash of every job now (see _current)


def _current(
    hashes: Mapping[str, str] = HASHES,
    tests: Mapping[str, str | None] = TESTS,
    job: str | None = JOB,
) -> Current:
    return Current(hashes, tests, lambda mutant, target: job)


CURRENT = _current()


def _part(target: str, status: MutantStatus, kills: tuple[str, ...] = ()) -> TargetResult:
    return TargetResult(target, status, {"FB_A": "TS_A", "FB_B": "TS_B"}[target], kills)


def _run(rid: str, *parts: TargetResult, **fields: Any) -> RunRecord:
    """A run of both targets in which ``parts`` are the per-target results of m_1."""
    status = S.DEAD if any(p.status is S.DEAD for p in parts) else parts[0].status
    result = MutantResult(
        status,
        tuple(p.test_fb for p in parts if p.test_fb),
        tuple(k for p in parts for k in p.killing_tests),
        parts,
    )
    run = RunRecord(
        id=rid,
        source_hash="s",
        targets={"FB_A": "TS_A", "FB_B": "TS_B"},
        pou_hashes={"Fn_Helper": "h1", "FB_A": "a1", "FB_B": "b1"},
        test_fb_hashes={"TS_A": "t1", "TS_B": "u1"},
        results={"m_1": result},
    )
    return dataclasses.replace(run, **fields)


def _session(*runs: RunRecord, analyses: tuple[AnalysisRecord, ...] = ()) -> Session:
    return Session("fake", "c", mutants=(HELPER,), runs=runs, analyses=analyses)


def _analysis(
    outcome: str, target: str | None = "FB_A", sources_hash: str | None = JOB
) -> AnalysisRecord:
    return AnalysisRecord(
        "plcverif",
        60.0,
        {"m_1": AnalysisResult(outcome, 1.0, None, target=target, sources_hash=sources_hash)},
    )


# ---------------------------------------------------------------------- one target


def test_never_run() -> None:
    verdict = derive(_session(), HELPER, CURRENT, BOTH)
    assert verdict.status is S.NEVER_RUN
    assert verdict.targets == (
        Verdict(S.NEVER_RUN, target="FB_A"),
        Verdict(S.NEVER_RUN, target="FB_B"),
    )


def test_a_target_takes_its_own_result_from_the_latest_run_that_evaluated_it() -> None:
    session = _session(
        _run("r1", _part("FB_A", S.DEAD, ("TS_A.T1",)), _part("FB_B", S.LIVE)),
        _run("r2", _part("FB_A", S.LIVE)),  # a recheck with --target FB_A
        RunRecord(id="r3", source_hash="s"),  # did not include m_1
    )
    assert target_verdict(session, HELPER, "FB_A", CURRENT) == Verdict(
        S.LIVE, run_id="r2", evaluated_by=("TS_A",), target="FB_A"
    )
    assert target_verdict(session, HELPER, "fb_b", CURRENT) == Verdict(
        S.LIVE, run_id="r1", evaluated_by=("TS_B",), target="fb_b"
    )


def test_a_recheck_through_one_target_keeps_the_kill_of_another() -> None:
    # Phase 4, R6: TS_Pump killed m_0a43bd53 in the full run; the --target FB_Valve recheck has
    # only TS_Valve, which does not kill it. The mutant stays dead overall.
    session = _session(
        _run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.DEAD, ("TS_B.T2",))),
        _run("r2", _part("FB_A", S.LIVE)),
    )
    overall = derive(session, HELPER, CURRENT, BOTH)
    assert overall.status is S.DEAD
    assert (overall.run_id, overall.killing_tests, overall.stale) == ("r1", ("TS_B.T2",), False)
    assert overall.evaluated_by == ("TS_A", "TS_B")
    only_a = derive(session, HELPER, CURRENT, ["FB_A"])
    assert only_a == Verdict(
        S.LIVE,
        run_id="r2",
        evaluated_by=("TS_A",),
        target="FB_A",
        targets=(Verdict(S.LIVE, run_id="r2", evaluated_by=("TS_A",), target="FB_A"),),
    )


def test_a_verdict_names_the_plan_its_tests_came_from() -> None:
    run = _run(
        "r1",
        _part("FB_A", S.LIVE),
        targets={"FB_A": "TS_A", "FB_B": "TS_B"},
        plans={"FB_A": "sha256:p"},
    )
    assert target_verdict(_session(run), HELPER, "FB_A", CURRENT).plan == "sha256:p"


# ---------------------------------------------------------------------- analyses


def test_equivalent_overrides_the_run_of_its_target_only() -> None:
    session = _session(
        _run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.LIVE)),
        analyses=(_analysis("equivalent", "FB_A"),),
    )
    assert target_verdict(session, HELPER, "FB_A", CURRENT) == Verdict(
        S.EQUIVALENT, target="FB_A", analysis="v0001"
    )
    assert target_verdict(session, HELPER, "FB_B", CURRENT).status is S.LIVE
    # Equivalent for FB_A only: FB_B's tests can still observe it.
    assert derive(session, HELPER, CURRENT, BOTH).status is S.LIVE
    both = (*session.analyses, _analysis("equivalent", "FB_B"))
    assert derive(_session(*session.runs, analyses=both), HELPER, CURRENT, BOTH).status is (
        S.EQUIVALENT
    )


def test_only_the_latest_analysis_against_the_target_counts() -> None:
    run = _run("r1", _part("FB_A", S.LIVE))
    later_not_equivalent = (_analysis("equivalent"), _analysis("counterexample"))
    session = _session(run, analyses=later_not_equivalent)
    assert target_verdict(session, HELPER, "FB_A", CURRENT).status is S.LIVE
    other_target = (_analysis("equivalent"), _analysis("counterexample", "FB_B"))
    session = _session(run, analyses=other_target)
    assert target_verdict(session, HELPER, "FB_A", CURRENT).status is S.EQUIVALENT
    unrelated = AnalysisRecord("plcverif", None, {"m_2": AnalysisResult("counterexample")})
    session = _session(run, analyses=(_analysis("equivalent"), unrelated))
    assert target_verdict(session, HELPER, "FB_A", CURRENT) == Verdict(
        S.EQUIVALENT, target="FB_A", analysis="v0001"
    )


def test_equivalent_goes_stale_with_the_sources_of_its_job() -> None:
    session = _session(analyses=(_analysis("equivalent"),))
    assert target_verdict(session, HELPER, "FB_A", _current(job="sha256:other")).stale
    assert target_verdict(session, HELPER, "FB_A", _current(job=None)).stale  # cannot be built
    assert not target_verdict(session, HELPER, "FB_A", CURRENT).stale
    unrecorded = _session(analyses=(_analysis("equivalent", sources_hash=None),))
    assert target_verdict(unrecorded, HELPER, "FB_A", CURRENT).stale


def test_the_job_hash_is_asked_for_the_analysed_target() -> None:
    asked: list[tuple[str, str]] = []

    def job(mutant: Mutant, target: str) -> str:
        asked.append((mutant.id, target))
        return JOB

    session = _session(analyses=(_analysis("equivalent", "FB_A"),))
    target_verdict(session, HELPER, "fb_a", Current(HASHES, TESTS, job))
    assert asked == [("m_1", "FB_A")]
    assert Current(HASHES, TESTS).sources_hash(HELPER, "FB_A") is None


def test_a_schema_1_analysis_counts_for_every_target_and_is_stale() -> None:
    session = _session(analyses=(_analysis("equivalent", target=None, sources_hash=JOB),))
    overall = derive(session, HELPER, CURRENT, BOTH)
    assert (overall.status, overall.stale) == (S.EQUIVALENT, True)
    assert [v.target for v in overall.targets] == ["FB_A", "FB_B"]


def test_analysis_ids_count_from_one() -> None:
    assert [analysis_id(i) for i in (0, 1, 41)] == ["v0001", "v0002", "v0042"]


# ---------------------------------------------------------------------- combining targets


def _v(status: MutantStatus, *, stale: bool = False, run: str | None = None) -> Verdict:
    return Verdict(status, stale=stale, run_id=run)


def test_combine_dead_wins_and_is_current_with_one_current_kill() -> None:
    fresh_kill = combine([_v(S.LIVE, stale=True), _v(S.DEAD)])
    assert (fresh_kill.status, fresh_kill.stale) == (S.DEAD, False)
    stale_kill = combine([_v(S.LIVE), _v(S.DEAD, stale=True)])
    assert (stale_kill.status, stale_kill.stale) == (S.DEAD, True)
    two = combine([_v(S.DEAD, stale=True), _v(S.DEAD)])
    assert (two.status, two.stale) == (S.DEAD, False)


def test_combine_precedence_without_a_kill() -> None:
    cases = [
        ([S.LIVE, S.COMPILE_ERROR], S.LIVE),
        ([S.COMPILE_ERROR, S.LIVE], S.LIVE),
        ([S.EQUIVALENT, S.LIVE], S.LIVE),
        ([S.COMPILE_ERROR, S.NEVER_RUN], S.COMPILE_ERROR),
        ([S.EQUIVALENT, S.COMPILE_ERROR], S.COMPILE_ERROR),
        ([S.EQUIVALENT, S.EQUIVALENT], S.EQUIVALENT),
        ([S.EQUIVALENT, S.NEVER_RUN], S.NEVER_RUN),
        ([S.NEVER_RUN, S.NEVER_RUN], S.NEVER_RUN),
        ([S.NEVER_RUN, S.LIVE], S.LIVE),
    ]
    for statuses, expected in cases:
        assert combine([_v(s) for s in statuses]).status is expected, statuses


def test_combine_without_a_kill_is_stale_if_any_verdict_is() -> None:
    assert combine([_v(S.LIVE), _v(S.LIVE, stale=True)]).stale
    assert combine([_v(S.EQUIVALENT, stale=True), _v(S.EQUIVALENT)]).stale
    assert combine([_v(S.LIVE, stale=True), _v(S.NEVER_RUN)]).stale
    assert not combine([_v(S.LIVE), _v(S.NEVER_RUN)]).stale


def test_combine_names_the_latest_deciding_run() -> None:
    order = ["r1", "r10", "r2"]  # recorded order, not text order
    assert combine([_v(S.LIVE, run="r10"), _v(S.LIVE, run="r2")], order).run_id == "r2"
    assert combine([_v(S.LIVE, run="r2"), _v(S.LIVE, run="r10")], order).run_id == "r2"
    # The run of a kill decides, not a later run in which the mutant survived.
    assert combine([_v(S.LIVE, run="r2"), _v(S.DEAD, run="r1")], order).run_id == "r1"
    assert combine([_v(S.NEVER_RUN), _v(S.NEVER_RUN)], order).run_id is None
    assert combine([_v(S.LIVE, run="rX"), _v(S.LIVE, run="r1")], order).run_id == "r1"


def test_combine_of_one_or_no_verdict() -> None:
    one = Verdict(S.DEAD, run_id="r1", killing_tests=("TS_A.T",), target="FB_A", plan="p")
    assert combine([one]) == Verdict(
        S.DEAD,
        run_id="r1",
        killing_tests=("TS_A.T",),
        target="FB_A",
        plan="p",
        targets=(one,),
    )
    assert combine([]) == Verdict(S.NEVER_RUN)


def test_combine_unites_evaluators_and_kills_in_target_order() -> None:
    a = Verdict(S.DEAD, evaluated_by=("TS_A",), killing_tests=("TS_A.T1",), target="FB_A")
    b = Verdict(S.DEAD, evaluated_by=("TS_B",), killing_tests=("TS_B.T2",), target="FB_B")
    c = Verdict(S.LIVE, evaluated_by=("TS_A",), target="FB_C")
    combined = combine([a, b, c])
    assert combined.evaluated_by == ("TS_A", "TS_B")
    assert combined.killing_tests == ("TS_A.T1", "TS_B.T2")
    assert (combined.target, combined.plan, combined.targets) == (None, None, (a, b, c))


# ---------------------------------------------------------------------- staleness of runs


def test_stale_when_the_mutated_pou_changed_or_is_gone() -> None:
    session = _session(_run("r1", _part("FB_A", S.LIVE)))
    assert target_verdict(session, HELPER, "FB_A", _current({**HASHES, "Fn_Helper": "x"})).stale
    gone = {k: v for k, v in HASHES.items() if k != "Fn_Helper"}
    assert target_verdict(session, HELPER, "FB_A", _current(gone)).stale
    assert not target_verdict(session, HELPER, "FB_A", CURRENT).stale


def test_only_the_target_whose_tests_or_fb_changed_goes_stale() -> None:
    session = _session(_run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.LIVE)))
    for changed in ({"TS_B": "u2"}, {"FB_B": "b2"}):
        current = _current({**HASHES, **changed})
        assert not target_verdict(session, HELPER, "FB_A", current).stale, changed
        assert target_verdict(session, HELPER, "FB_B", current).stale, changed


def test_stale_when_a_target_now_has_another_test_fb_or_is_gone() -> None:
    run = _run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.LIVE))
    part = run.results["m_1"].by_target[1]
    assert run_verdict_stale(run, part, HELPER, _current(tests={**TESTS, "FB_B": "TS_B2"}))
    assert run_verdict_stale(run, part, HELPER, _current(tests={**TESTS, "FB_B": None}))
    assert run_verdict_stale(run, part, HELPER, _current(tests={"FB_A": "TS_A"}))
    assert not run_verdict_stale(run, part, HELPER, _current(tests={"fb_b": "TS_B", "FB_A": "X"}))
    # Not for the verdicts of named tests (plans compared): the configured tests do not matter.
    other = _current(tests={**TESTS, "FB_B": "TS_B2"})
    assert not run_verdict_stale(run, part, HELPER, other, configured=False)


def test_a_result_without_a_target_checks_only_the_pou_and_its_test_fb() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        pou_hashes={"Fn_Helper": "h1"},
        test_fb_hashes={"TS_X": "x1"},
        results={
            "m_1": MutantResult(S.LIVE, ("TS_X",), by_target=(TargetResult(None, S.LIVE, "TS_X"),))
        },
    )
    part = run.results["m_1"].by_target[0]
    hashes = {"Fn_Helper": "h1", "TS_X": "x1"}
    assert not run_verdict_stale(run, part, HELPER, _current(hashes, {}))
    assert run_verdict_stale(run, part, HELPER, _current({**hashes, "TS_X": "x2"}, {}))
    untested = TargetResult(None, S.LIVE)
    assert not run_verdict_stale(run, untested, HELPER, _current(hashes, {}))


# ---------------------------------------------------------------------- run --plan overrides


def _override(rid: str, status: MutantStatus, kills: tuple[str, ...] = ()) -> RunRecord:
    """A ``run --plan sha256:p`` of FB_A: its tests were TS_FB_A_p, rendered from the plan."""
    part = TargetResult("FB_A", status, "TS_FB_A_p", kills)
    return _run(
        rid,
        part,
        targets={"FB_A": "TS_FB_A_p"},
        plans={"FB_A": "sha256:p"},
        override="sha256:p",
        test_fb_hashes={"TS_FB_A_p": "p1"},
    )


def test_an_override_run_is_not_the_targets_verdict() -> None:
    session = _session(
        _run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.LIVE)),
        _override("r2", S.DEAD, ("TS_FB_A_p.Test_case1",)),
    )
    current = _current({**HASHES, "TS_FB_A_p": "p1"})
    assert target_verdict(session, HELPER, "FB_A", current).run_id == "r1"
    assert derive(session, HELPER, current, BOTH).status is S.LIVE


def test_the_verdict_of_a_plan_comes_from_its_own_runs() -> None:
    session = _session(
        _override("r1", S.LIVE),
        _run("r2", _part("FB_A", S.LIVE)),
        _override("r3", S.DEAD, ("TS_FB_A_p.Test_case1",)),
        _run("r4", _part("FB_A", S.LIVE)),
    )
    current = _current({**HASHES, "TS_FB_A_p": "p1"})
    assert verdict_of_tests(session, HELPER, "FB_A", "sha256:p", current) == Verdict(
        S.DEAD,
        run_id="r3",
        evaluated_by=("TS_FB_A_p",),
        killing_tests=("TS_FB_A_p.Test_case1",),
        target="FB_A",
        plan="sha256:p",
    )
    assert verdict_of_tests(session, HELPER, "FB_A", "TS_A", current).run_id == "r4"
    assert verdict_of_tests(session, HELPER, "FB_A", "sha256:q", current).status is S.NEVER_RUN
    # The plan's rendered tests changed: its verdict is stale.
    changed = _current({**HASHES, "TS_FB_A_p": "p2"})
    assert verdict_of_tests(session, HELPER, "FB_A", "sha256:p", changed).stale


def test_tests_used_lists_each_target_and_tests_once() -> None:
    session = _session(
        _run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.LIVE)),
        _override("r2", S.LIVE),
        _run("r3", _part("FB_A", S.LIVE), targets={"fb_a": "TS_A"}),
    )
    assert recorded_tests(session) == (
        ("FB_A", "TS_A"),
        ("FB_B", "TS_B"),
        ("FB_A", "sha256:p"),
    )


# ---------------------------------------------------------------------- scope, exclusions


def test_without_configured_targets_the_history_decides() -> None:
    session = _session(
        _run("r1", _part("FB_B", S.DEAD, ("TS_B.T",))),
        analyses=(_analysis("counterexample", "FB_C"),),
    )
    assert history_targets(session, HELPER) == ("FB_B", "FB_C")
    verdict = derive(session, HELPER, CURRENT, ())
    assert [v.target for v in verdict.targets] == ["FB_B", "FB_C"]
    assert verdict.status is S.DEAD
    assert history_targets(_session(), HELPER) == ()


def test_results_without_a_target_are_read_when_nothing_else_names_one() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        pou_hashes={"Fn_Helper": "h1"},
        results={"m_1": MutantResult(S.LIVE, by_target=(TargetResult(None, S.LIVE),))},
    )
    verdict = derive(_session(run), HELPER, CURRENT, ())
    assert (verdict.status, verdict.run_id, verdict.stale) == (S.LIVE, "r1", False)
    assert verdict.target == ANY_TARGET
    # The result recorded no test FB: the verdict names no evaluator and no plan.
    assert (verdict.evaluated_by, verdict.plan) == ((), None)


# ---------------------------------------------------------------------- mutation triage (phase 6)


def test_history_targets_lists_each_target_once_in_first_seen_order() -> None:
    session = _session(
        _run("r1", _part("FB_A", S.LIVE), _part("FB_B", S.LIVE)),
        _run("r2", _part("FB_A", S.DEAD, ("TS_A.T",))),
        analyses=(
            _analysis("counterexample", "FB_C"),
            AnalysisRecord("plcverif", 60.0, {}),  # an analysis of other mutants
            _analysis("counterexample", "fb_b"),  # FB_B again
            _analysis("equivalent", None),  # schema 1: names no target
            _analysis("counterexample", "FB_D"),
        ),
    )
    assert history_targets(session, HELPER) == ("FB_A", "FB_B", "FB_C", "FB_D")


def test_history_targets_fold_names_with_upper_as_target_lookups_do() -> None:
    """``TargetResult.is_for`` and ``AnalysisResult.is_for`` match targets by ``str.upper()``.
    History names are folded the same way: ``"FB_Maß".upper() == "FB_MASS".upper()`` (while
    their ``lower()`` differ), so the two are one target, named as first seen.
    """
    result = MutantResult(
        S.LIVE,
        ("TS_A", "TS_B"),
        by_target=(
            TargetResult("FB_Maß", S.LIVE, "TS_A"),
            TargetResult("FB_MASS", S.LIVE, "TS_B"),
        ),
    )
    runs = _session(RunRecord(id="r1", source_hash="s", results={"m_1": result}))
    assert history_targets(runs, HELPER) == ("FB_Maß",)
    analysed = _session(analyses=(_analysis("x", "FB_Maß"), _analysis("x", "FB_MASS")))
    assert history_targets(analysed, HELPER) == ("FB_Maß",)


def test_recorded_tests_fold_target_names_with_upper() -> None:
    """As above: ``RunRecord.tests_of`` matches targets by ``str.upper()``."""
    session = _session(
        RunRecord(id="r1", source_hash="s", targets={"FB_Maß": "TS_A"}),
        RunRecord(id="r2", source_hash="s", targets={"FB_MASS": "TS_A"}),
    )
    assert recorded_tests(session) == (("FB_Maß", "TS_A"),)


def test_derive_names_the_latest_run_of_the_deciding_verdicts() -> None:
    """FB_A's kill is in r1, FB_B's in r2: the overall verdict names r2, the later one, though
    FB_A comes first in the scope."""
    session = _session(
        _run("r1", _part("FB_A", S.DEAD, ("TS_A.T",))),
        _run("r2", _part("FB_B", S.DEAD, ("TS_B.T",))),
    )
    verdict = derive(session, HELPER, CURRENT, BOTH)
    assert (verdict.status, verdict.run_id) == (S.DEAD, "r2")


def test_exclusion_and_obsolete_override_everything() -> None:
    excluded = Mutant("m_1", HELPER.ref, 3, 5, "AOR", "+", "-", Exclusion("hangs"))
    session = Session(
        "fake",
        "c",
        mutants=(excluded,),
        runs=(_run("r1", _part("FB_A", S.DEAD, ("TS_A.T",))),),
        analyses=(_analysis("equivalent"),),
    )
    assert derive(session, excluded, CURRENT, BOTH) == Verdict(S.EXCLUDED)
    assert derive(session, excluded, CURRENT, BOTH, obsolete=True) == Verdict(S.OBSOLETE)
    live = _session(_run("r1", _part("FB_A", S.LIVE)))
    assert derive(live, HELPER, CURRENT, BOTH, obsolete=True) == Verdict(S.OBSOLETE)
