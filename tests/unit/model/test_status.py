"""model/status.py: latest run verdict, overridden by equivalent, overridden by exclusion;
stale when the mutated POU, the FB under test or an evaluating test FB changed (plan §3.5, §3.3a).
"""

from __future__ import annotations

from mt4plc.model import (
    AnalysisRecord,
    AnalysisResult,
    Exclusion,
    Mutant,
    MutantResult,
    MutantStatus,
    RunRecord,
    Session,
    SourceRef,
    Verdict,
    derive,
)
from mt4plc.model.status import latest_result, run_verdict_stale

HELPER = Mutant("m_1", SourceRef("Fn_Helper", "h.st"), 3, 5, "AOR", "+", "-")
HASHES = {"Fn_Helper": "h1", "FB_A": "a1", "TS_A": "t1", "FB_B": "b1", "TS_B": "u1"}
# The test FB of each configured target now: the same as in the runs below.
TESTS = {"FB_A": "TS_A", "FB_B": "TS_B"}


def _run(rid: str, status: MutantStatus, *, kills: tuple[str, ...] = ()) -> RunRecord:
    return RunRecord(
        id=rid,
        source_hash="s",
        targets={"FB_A": "TS_A", "FB_B": "TS_B"},
        pou_hashes={"Fn_Helper": "h1", "FB_A": "a1", "FB_B": "b1"},
        test_fb_hashes={"TS_A": "t1", "TS_B": "u1"},
        results={"m_1": MutantResult(status, ("TS_A", "TS_B"), kills)},
    )


def _session(*runs: RunRecord, analyses: tuple[AnalysisRecord, ...] = ()) -> Session:
    return Session("fake", "c", mutants=(HELPER,), runs=runs, analyses=analyses)


def test_never_run() -> None:
    assert derive(_session(), HELPER, HASHES, TESTS) == Verdict(MutantStatus.NEVER_RUN)


def test_latest_run_wins() -> None:
    session = _session(
        _run("r1", MutantStatus.DEAD, kills=("TS_A.T1",)),
        _run("r2", MutantStatus.LIVE),
        RunRecord(id="r3", source_hash="s"),  # did not include m_1
    )
    assert derive(session, HELPER, HASHES, TESTS) == Verdict(
        MutantStatus.LIVE, stale=False, run_id="r2", evaluated_by=("TS_A", "TS_B")
    )
    found = latest_result(session, "m_1")
    assert found is not None
    assert found[0].id == "r2"
    assert latest_result(session, "m_9") is None


def test_killing_tests_come_from_the_run() -> None:
    verdict = derive(
        _session(_run("r1", MutantStatus.DEAD, kills=("TS_B.T2",))), HELPER, HASHES, TESTS
    )
    assert verdict.status is MutantStatus.DEAD
    assert verdict.killing_tests == ("TS_B.T2",)


def _analysis(outcome: str, pou_hash: str | None = "h1") -> AnalysisRecord:
    return AnalysisRecord("plcverif", 60.0, {"m_1": AnalysisResult(outcome, 1.0, None, pou_hash)})


def test_equivalent_overrides_the_run() -> None:
    session = _session(_run("r1", MutantStatus.LIVE), analyses=(_analysis("equivalent"),))
    assert derive(session, HELPER, HASHES, TESTS) == Verdict(MutantStatus.EQUIVALENT)


def test_only_the_latest_analysis_of_the_mutant_counts() -> None:
    later_not_equivalent = (_analysis("equivalent"), _analysis("counterexample"))
    session = _session(_run("r1", MutantStatus.LIVE), analyses=later_not_equivalent)
    assert derive(session, HELPER, HASHES, TESTS).status is MutantStatus.LIVE
    unrelated = AnalysisRecord("plcverif", None, {"m_2": AnalysisResult("counterexample")})
    session = _session(_run("r1", MutantStatus.LIVE), analyses=(_analysis("equivalent"), unrelated))
    assert derive(session, HELPER, HASHES, TESTS).status is MutantStatus.EQUIVALENT


def test_equivalent_goes_stale_with_the_pou() -> None:
    session = _session(analyses=(_analysis("equivalent"),))
    assert derive(session, HELPER, {**HASHES, "Fn_Helper": "h2"}, TESTS) == Verdict(
        MutantStatus.EQUIVALENT, stale=True
    )


def test_exclusion_overrides_everything() -> None:
    excluded = Mutant("m_1", HELPER.ref, 3, 5, "AOR", "+", "-", Exclusion("hangs"))
    session = Session(
        "fake",
        "c",
        mutants=(excluded,),
        runs=(_run("r1", MutantStatus.DEAD),),
        analyses=(_analysis("equivalent"),),
    )
    assert derive(session, excluded, {}, TESTS) == Verdict(MutantStatus.EXCLUDED)


def test_stale_when_the_mutated_pou_changed() -> None:
    verdict = derive(
        _session(_run("r1", MutantStatus.LIVE)), HELPER, {**HASHES, "Fn_Helper": "x"}, TESTS
    )
    assert verdict.stale


def test_stale_when_the_mutated_pou_is_gone() -> None:
    hashes = {k: v for k, v in HASHES.items() if k != "Fn_Helper"}
    assert derive(_session(_run("r1", MutantStatus.LIVE)), HELPER, hashes, TESTS).stale


def test_stale_when_an_evaluating_test_fb_changed() -> None:
    run = _run("r1", MutantStatus.LIVE)
    result = run.results["m_1"]
    assert run_verdict_stale(run, result, HELPER, {**HASHES, "TS_B": "u2"}, TESTS)
    assert not run_verdict_stale(run, result, HELPER, HASHES, TESTS)


def test_stale_when_the_fb_under_test_of_an_evaluator_changed() -> None:
    run = _run("r1", MutantStatus.LIVE)
    assert run_verdict_stale(run, run.results["m_1"], HELPER, {**HASHES, "FB_B": "b2"}, TESTS)


def test_not_stale_when_an_unrelated_test_fb_changed() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        targets={"FB_A": "TS_A", "FB_B": "TS_B"},
        pou_hashes={"Fn_Helper": "h1", "FB_A": "a1", "FB_B": "b1"},
        test_fb_hashes={"TS_A": "t1", "TS_B": "u1"},
        results={"m_1": MutantResult(MutantStatus.LIVE, ("TS_A",))},
    )
    assert not run_verdict_stale(run, run.results["m_1"], HELPER, {**HASHES, "TS_B": "u2"}, TESTS)
    assert not run_verdict_stale(run, run.results["m_1"], HELPER, {**HASHES, "FB_B": "b2"}, TESTS)


def test_an_evaluator_without_a_recorded_target_checks_only_its_own_hash() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        pou_hashes={"Fn_Helper": "h1"},
        test_fb_hashes={"TS_X": "x1"},
        results={"m_1": MutantResult(MutantStatus.LIVE, ("TS_X",))},
    )
    assert not run_verdict_stale(
        run, run.results["m_1"], HELPER, {"Fn_Helper": "h1", "TS_X": "x1"}, TESTS
    )
    assert run_verdict_stale(
        run, run.results["m_1"], HELPER, {"Fn_Helper": "h1", "TS_X": "x2"}, TESTS
    )


def test_stale_when_an_evaluating_target_now_has_another_test_fb() -> None:
    # Review finding 8: FB_B is now evaluated by TS_B2 (a new plan, or another test FB), while
    # TS_B itself is unchanged.
    run = _run("r1", MutantStatus.LIVE)
    result = run.results["m_1"]
    assert run_verdict_stale(run, result, HELPER, HASHES, {**TESTS, "FB_B": "TS_B2"})
    assert run_verdict_stale(run, result, HELPER, HASHES, {**TESTS, "FB_B": None})
    assert run_verdict_stale(run, result, HELPER, HASHES, {"FB_A": "TS_A"})  # FB_B is gone
    session = _session(run)
    assert derive(session, HELPER, HASHES, {**TESTS, "FB_A": "TS_A2"}).stale
    assert not derive(session, HELPER, HASHES, TESTS).stale


def test_a_new_test_fb_of_a_target_that_did_not_evaluate_the_mutant_does_not_matter() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        targets={"FB_A": "TS_A", "FB_B": "TS_B"},
        pou_hashes={"Fn_Helper": "h1", "FB_A": "a1", "FB_B": "b1"},
        test_fb_hashes={"TS_A": "t1", "TS_B": "u1"},
        results={"m_1": MutantResult(MutantStatus.LIVE, ("TS_A",))},
    )
    assert not run_verdict_stale(
        run, run.results["m_1"], HELPER, HASHES, {**TESTS, "FB_B": "TS_B2"}
    )


def test_obsolete_overrides_everything() -> None:
    # Provisional (review finding 7): the current sources no longer produce the mutant.
    excluded = Mutant("m_1", HELPER.ref, 3, 5, "AOR", "+", "-", Exclusion("hangs"))
    session = Session(
        "fake",
        "c",
        mutants=(excluded,),
        runs=(_run("r1", MutantStatus.DEAD),),
        analyses=(_analysis("equivalent"),),
    )
    assert derive(session, excluded, HASHES, TESTS, obsolete=True) == Verdict(MutantStatus.OBSOLETE)
    assert derive(session, excluded, HASHES, TESTS) == Verdict(MutantStatus.EXCLUDED)
    live = _session(_run("r1", MutantStatus.LIVE))
    assert derive(live, HELPER, {}, {}, obsolete=True) == Verdict(MutantStatus.OBSOLETE)


def test_an_evaluator_without_a_recorded_target_does_not_hide_the_next_one() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        targets={"FB_A": "TS_A"},
        pou_hashes={"Fn_Helper": "h1", "FB_A": "a1"},
        test_fb_hashes={"TS_X": "x1", "TS_A": "t1"},
        results={"m_1": MutantResult(MutantStatus.LIVE, ("TS_X", "TS_A"))},
    )
    hashes = {"Fn_Helper": "h1", "FB_A": "a1", "TS_X": "x1", "TS_A": "t1"}
    assert not run_verdict_stale(run, run.results["m_1"], HELPER, hashes, {"FB_A": "TS_A"})
    assert run_verdict_stale(run, run.results["m_1"], HELPER, hashes, {"FB_A": "TS_A2"})
