"""Reports of the reference projects R1-R6 (phase 6), built without CODESYS.

Phase 6 runs no CODESYS, and no recorded session of a real run is kept (the phase 4 acceptance
sessions were not committed). So each session is built here from recorded data:

* the mutants are mt4plc's own (``mutants generate``), after a check record of the current sources
  that stands in for ``mt4plc check``;
* R1-R5: one run whose verdicts are the campaign's (``expected.toml`` status per mutant; the
  campaign kept no killing test names), and the campaign's exclusions (R4, R5);
* R1: one PLCverif analysis with the campaign's outcomes (``latest_json_status``: 16 equivalent,
  the other live mutants a counterexample), each with the sources hash of its job now;
* R6: the run is the recorded xUnit report of the first real R6 run
  (``tests/fixtures/codesys_outputs/counit_r6_run_all.xml``), evaluated by the codesys outcomes
  module, plus B9's compile error; then the expected.toml scenario "recheck --target FB_Valve" as a
  second run of TS_Valve alone, evaluated from the same report.

Every expected count comes from the fixtures' ``expected.toml``. The console reports (all six) and
the HTML reports of R1 and R6 are snapshots, listed in the phase 6 report for review.
"""

from __future__ import annotations

import shutil
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from mt4plc import app
from mt4plc.app.jobs import JobHashes
from mt4plc.app.selection import Selection
from mt4plc.app.workspace import open_workspace
from mt4plc.model import (
    AnalysisRecord,
    AnalysisResult,
    CheckRecord,
    MutantResult,
    MutantStatus,
    RunRecord,
    TargetResult,
    split_by_target,
)
from mt4plc.platforms.base import PLATFORMS
from mt4plc.platforms.codesys.outcomes import RunTarget, evaluate
from mt4plc.report import Report, ScoreMode, report_to_html, report_to_text
from tests.support import HtmlSnapshot
from tests.unit.app.conftest import NOW, make_services

if TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

    from mt4plc.app import Services
    from mt4plc.model import Mutant, Session

FIXTURES = Path(__file__).parents[2] / "fixtures"
REFERENCE = FIXTURES / "reference"
R6_REPORT = FIXTURES / "codesys_outputs" / "counit_r6_run_all.xml"
CAMPAIGN = ["R1_g4ltl_ex4", "R2_gen_bit", "R3_ft_avg", "R4_gen_sin", "R5_dec_to_hex"]

type Key = tuple[str, str, int, int, str, str, str]


def _expected(fixture: str) -> dict[str, Any]:
    return tomllib.loads((REFERENCE / fixture / "expected.toml").read_text(encoding="utf-8"))


def _key(entry: dict[str, Any]) -> Key:
    """(pou, file, line, col, operator, original, replacement); file "" when not given."""
    return tuple(
        entry.get(k, "")
        for k in ("pou", "file", "line", "col", "operator", "original", "replacement")
    )


def _mutant_key(m: Mutant) -> Key:
    return (m.pou, m.ref.file, m.line, m.col, m.operator, m.original, m.replacement)


class Reference:
    """A reference project copied to a temporary folder, with its session."""

    def __init__(self, fixture: str, root: Path) -> None:
        self.fixture = fixture
        self.expected = _expected(fixture)
        source = REFERENCE / fixture
        project = self.expected["project"]["path"]
        shutil.copytree(source / project, root / project)
        shutil.copyfile(source / "mt4plc.toml", root / "mt4plc.toml")
        self.config = root / "mt4plc.toml"
        self.services: Services = make_services(PLATFORMS, [])
        app.init(self.config, self.services)
        ws = open_workspace(self.config, self.services)
        # Stands in for `mt4plc check` (phase 6 runs no CODESYS): a passed check of these sources.
        check = CheckRecord(
            source_hash=ws.project.source_hash(),
            ok=True,
            baseline_ok=True,
            started_at=NOW.isoformat(timespec="seconds"),
            config_hash=ws.config.config_hash,
            plan_ids=ws.plan_ids(),
        )
        ws.update_session(lambda s: s.with_check(check))
        app.generate_mutants(self.config, self.services)
        session = ws.load_session()
        by_key = {_key(e): e for e in self.expected["mutant"]}
        self.entry = {m.id: by_key[_mutant_key(m)] for m in session.mutants}
        self.mutants = {m.id: m for m in session.mutants}
        self.tests = {t.fb: t.test for t in ws.config.targets if t.test is not None}

    def session(self) -> Session:
        return open_workspace(self.config, self.services).load_session()

    def ids(self, status: str) -> list[str]:
        return [i for i, e in self.entry.items() if e["status"] == status]

    def add_run(
        self,
        results: dict[str, MutantResult],
        targets: dict[str, str],
        selection: dict[str, tuple[str, ...]] | None = None,
    ) -> None:
        """Record a run of ``targets`` (target FB -> test FB) that gave ``results``."""
        ws = open_workspace(self.config, self.services)
        session = ws.load_session()
        pous = [*(m.pou for m in session.mutants), *targets]
        record = RunRecord(
            id=f"r{len(session.runs) + 1:04d}",
            started_at=NOW.isoformat(timespec="seconds"),
            selection=selection or {},
            targets=targets,
            source_hash=ws.project.source_hash(),
            pou_hashes=ws.current_hashes(pous),
            test_fb_hashes={t: h for t in targets.values() if (h := ws.pou_hash(t)) is not None},
            baseline=dict.fromkeys(targets.values(), True),
            results={
                i: r if r.by_target else split_by_target(r, targets) for i, r in results.items()
            },
        )
        ws.update_session(lambda s: s.with_run(record))

    def report(self, *targets: str, mode: ScoreMode = ScoreMode.CURRENT) -> Report:
        selection = Selection(targets=targets)
        return app.report(self.config, self.services, selection=selection, mode=mode)


def _campaign(fixture: str, root: Path) -> Reference:
    """A campaign reference with its campaign run and exclusions recorded."""
    ref = Reference(fixture, root)
    ((fb, test),) = ref.tests.items()  # R1-R5 have one target
    results = {}
    for mutant_id, entry in ref.entry.items():
        if entry["status"] in ("dead", "live"):
            status = MutantStatus(entry["status"])
            # The campaign kept no killing test names: the verdict is given for the target.
            part = TargetResult(fb, status, test)
            results[mutant_id] = MutantResult(status, (test,), by_target=(part,))
    ref.add_run(results, {fb: test})
    reasons = {_key(e)[:1] + _key(e)[2:]: e["reason"] for e in ref.expected.get("excluded", [])}
    for mutant_id in ref.ids("excluded"):
        key = _key(ref.entry[mutant_id])
        reason = reasons[key[:1] + key[2:]]
        app.exclude(ref.config, ref.services, mutant_id=mutant_id, reason=reason)
    return ref


def _r1_analysis(ref: Reference) -> None:
    """The campaign's PLCverif outcomes for R1's live mutants, against its one target."""
    ws = open_workspace(ref.config, ref.services)
    ((fb, _),) = ref.tests.items()
    hashes = JobHashes(ws.project)
    results = {}
    for mutant_id in ref.ids("live"):
        equivalent = ref.entry[mutant_id].get("latest_json_status") == "equivalent"
        results[mutant_id] = AnalysisResult(
            outcome="equivalent" if equivalent else "counterexample",
            target=fb,
            sources_hash=hashes(ref.mutants[mutant_id], fb),
        )
    record = AnalysisRecord(tool="plcverif", nusmv_timeout_s=60.0, results=results)
    ws.update_session(lambda s: s.with_analysis(record))


@pytest.mark.parametrize("fixture", CAMPAIGN)
def test_campaign_reference_report(
    fixture: str, tmp_path: Path, snapshot: SnapshotAssertion
) -> None:
    ref = _campaign(fixture, tmp_path)
    counts = ref.expected["counts"]
    report = ref.report()
    project = report.project
    assert (project.total, project.dead, project.live) == (
        counts["total"],
        counts["dead"],
        counts["live"],
    )
    assert project.excluded == counts["excluded"]
    assert project.stale == 0
    assert project.score is not None
    assert round(project.score * 100, 2) == pytest.approx(counts["score_percent_computed"])
    (target,) = report.targets
    assert target.score == project  # one target: its own verdicts are the project's
    for operator, entry in counts["by_operator"].items():
        mutants = [e for e in report.mutants if e.mutant.operator == operator]
        assert len(mutants) == entry["total"], operator
        if "dead" in entry:
            assert sum(e.verdict.status is MutantStatus.DEAD for e in mutants) == entry["dead"]
    # Every mutant has its source line, and every line its score.
    assert all(e.source is not None and e.mutated is not None for e in report.mutants)
    assert sum(len(line.mutants) for line in report.lines) == counts["total"]
    assert report_to_text(report) == snapshot(name="text")


def test_r1_report_with_the_plcverif_analysis(tmp_path: Path, snapshot: SnapshotAssertion) -> None:
    ref = _campaign("R1_g4ltl_ex4", tmp_path)
    _r1_analysis(ref)
    report = ref.report()
    project = report.project
    # expected.toml: 26 dead, 55 live, 16 of them equivalent (latest_json_status).
    assert (project.dead, project.live, project.equivalent, project.stale) == (26, 39, 16, 0)
    assert project.score == pytest.approx(26 / 65)  # 40.0 %
    assert dict(report.plcverif) == {"counterexample": 39, "equivalent": 16}
    assert report_to_text(report) == snapshot(name="text")
    assert report_to_html(report) == snapshot(name="html", extension_class=HtmlSnapshot)


def test_r1_equivalent_verdicts_go_stale_when_the_target_changes(tmp_path: Path) -> None:
    ref = _campaign("R1_g4ltl_ex4", tmp_path)
    _r1_analysis(ref)
    (fb,) = ref.tests
    path = next(tmp_path.rglob(f"{fb}.fb.st"))
    text = path.read_bytes()
    path.write_bytes(text.replace(b"END_FUNCTION_BLOCK", b"(* edited *)\r\nEND_FUNCTION_BLOCK", 1))
    current = ref.report().project
    # Every verdict rests on the target's text: all 81 are stale now and none is scored.
    assert (current.total, current.stale, current.score) == (81, 81, None)
    last = ref.report(mode=ScoreMode.LAST_KNOWN).project
    assert (last.dead, last.live, last.equivalent) == (26, 39, 16)


# ====================================================================== R6


def _r6(root: Path) -> Reference:
    """R6 with its recorded run of both targets, and B9's compile error."""
    ref = Reference("R6_handmade", root)
    session = ref.session()
    owned = {fb: [m.id for m in session.mutants if m.pou in (fb, "Fn_Clamp")] for fb in ref.tests}
    targets = [
        RunTarget(test, tuple(i for i in owned[fb] if ref.entry[i]["status"] != "compile_error"))
        for fb, test in ref.tests.items()
    ]
    result = evaluate(R6_REPORT, targets)
    results = dict(result.results)
    for mutant_id in ref.ids("compile_error"):
        evaluated_by = tuple(ref.entry[mutant_id]["evaluated_by"])
        results[mutant_id] = MutantResult(MutantStatus.COMPILE_ERROR, evaluated_by)
    ref.add_run(results, dict(ref.tests))
    return ref


def _recheck_valve(ref: Reference) -> None:
    """expected.toml scenario "recheck --target FB_Valve": TS_Valve alone, same recorded report."""
    session = ref.session()
    ids = [
        m.id
        for m in session.mutants
        if m.pou in ("FB_Valve", "Fn_Clamp") and ref.entry[m.id]["status"] != "compile_error"
    ]
    result = evaluate(R6_REPORT, [RunTarget("TS_Valve", tuple(ids))])
    ref.add_run(dict(result.results), {"FB_Valve": "TS_Valve"}, {"target": ("FB_Valve",)})


def _own_counts(ref: Reference, fb: str) -> tuple[int, int, int, int]:
    """(total, dead, live, compile_error) of ``fb``'s own verdicts, from expected.toml: a mutant
    of a POU the target owns is dead for it when one of its test FB's tests kills it.
    """
    test = ref.tests[fb]
    owned = [e for e in ref.entry.values() if e["pou"] in (fb, "Fn_Clamp")]
    errors = [e for e in owned if e["status"] == "compile_error"]
    dead = [
        e
        for e in owned
        if e["status"] != "compile_error" and any(k.startswith(f"{test}.") for k in e["killed_by"])
    ]
    return len(owned), len(dead), len(owned) - len(dead) - len(errors), len(errors)


def test_r6_report(tmp_path: Path, snapshot: SnapshotAssertion) -> None:
    ref = _r6(tmp_path)
    counts = ref.expected["counts"]
    report = ref.report()
    project = report.project
    assert (project.total, project.dead, project.live, project.compile_error) == (
        counts["total"],
        counts["dead"],
        counts["live"],
        counts["compile_error"],
    )
    assert project.stale == 0
    for target in report.targets:
        score = target.score
        assert (score.total, score.dead, score.live, score.compile_error) == _own_counts(
            ref, target.fb
        ), target.fb
    # The kill matrix lists every killing test of expected.toml.
    killing = {k for e in ref.entry.values() for k in e["killed_by"]}
    assert set(report.kill_matrix.tests) == killing
    for test in killing:
        killed = {ref.mutants[i].id for i, e in ref.entry.items() if test in e["killed_by"]}
        assert set(report.kill_matrix.kills[test]) == killed, test
    assert report_to_text(report) == snapshot(name="text")
    assert report_to_html(report) == snapshot(name="html", extension_class=HtmlSnapshot)


def test_r6_recheck_of_one_target_keeps_the_kill_of_the_other(
    tmp_path: Path, snapshot: SnapshotAssertion
) -> None:
    """expected.toml scenario "recheck --target FB_Valve" with verdicts scoped per target (author
    2026-12-10): C3 is live for FB_Valve (TS_Valve cannot kill it) but stays dead overall, as
    TS_Pump's kill from the first run still stands.
    """
    ref = _r6(tmp_path)
    _recheck_valve(ref)
    c3 = next(i for i, e in ref.entry.items() if e.get("label") == "C3")
    overall = {e.mutant.id: e.verdict for e in ref.report().mutants}
    assert (overall[c3].status, overall[c3].run_id) == (MutantStatus.DEAD, "r0001")
    assert overall[c3].killing_tests == ("TS_Pump.Test_LowDemand",)
    valve = {e.mutant.id: e.verdict for e in ref.report("FB_Valve").mutants}
    assert (valve[c3].status, valve[c3].run_id) == (MutantStatus.LIVE, "r0002")
    # Every other FB_Valve verdict is the same as in the first run.
    first = {i: e["status"] for i, e in ref.entry.items() if e["pou"] in ("FB_Valve", "Fn_Clamp")}
    first[c3] = "live"
    assert {i: v.status.value for i, v in valve.items()} == first
    assert report_to_text(ref.report("FB_Valve")) == snapshot(name="text")


def test_r6_by_target_results_of_the_recorded_run(tmp_path: Path) -> None:
    ref = _r6(tmp_path)
    (run,) = ref.session().runs
    c3 = next(i for i, e in ref.entry.items() if e.get("label") == "C3")
    assert run.results[c3].by_target == (
        TargetResult("FB_Valve", MutantStatus.LIVE, "TS_Valve"),
        TargetResult("FB_Pump", MutantStatus.DEAD, "TS_Pump", ("TS_Pump.Test_LowDemand",)),
    )
    b9 = next(i for i, e in ref.entry.items() if e.get("label") == "B9")
    assert run.results[b9].by_target == (
        TargetResult("FB_Valve", MutantStatus.COMPILE_ERROR, "TS_Valve"),
    )
