"""``to_json()`` of the use-case results: exactly what ``--json`` prints (plan §3.8, item 4).

Each result is built by hand, so the expected dictionaries do not depend on running a pipeline.
"""

from __future__ import annotations

from mt4plc.app.check import CheckOutcome, InitResult
from mt4plc.app.mutants import GenerateResult, MutantRow
from mt4plc.app.run import RunOutcome
from mt4plc.model import CheckRecord, Exclusion, Mutant, MutantStatus, SourceRef, Verdict


def test_init_result() -> None:
    result = InitResult(
        config="/p/mt4plc.toml",
        platform="fake",
        project="/p/src",
        targets=("FB_A", "FB_B"),
        session="/p/.mt4plc/session.json",
        created=True,
    )
    assert result.to_json() == {
        "config": "/p/mt4plc.toml",
        "platform": "fake",
        "project": "/p/src",
        "targets": ["FB_A", "FB_B"],
        "session": "/p/.mt4plc/session.json",
        "created": True,
    }


def test_check_outcome() -> None:
    record = CheckRecord(
        source_hash="sha256:s",
        ok=True,
        baseline_ok=None,
        inventory=("FB_A", "TS_A"),
        timings_s={"compile": 1.5},
        versions={"c4-cli": "3.5"},
        messages=("one", "two"),
        started_at="2026-12-07T10:00:00+00:00",
        config_hash="sha256:c",
        plan_ids=("sha256:p",),
    )
    assert CheckOutcome(record, cached=True).to_json() == {
        "cached": True,
        "ok": True,
        "baseline_ok": None,
        "source_hash": "sha256:s",
        "inventory": ["FB_A", "TS_A"],
        "timings_s": {"compile": 1.5},
        "versions": {"c4-cli": "3.5"},
        "messages": ["one", "two"],
        "started_at": "2026-12-07T10:00:00+00:00",
    }


def test_generate_result() -> None:
    assert GenerateResult(added=2, total=5, per_target={"FB_A": 3}).to_json() == {
        "added": 2,
        "total": 5,
        "per_target": {"FB_A": 3},
    }


MUTANT = Mutant("m_1", SourceRef("FB_A", "a.st", "Open"), 12, 9, "ROR", ">", ">=")


def test_mutant_row_without_source() -> None:
    dead_a = Verdict(
        MutantStatus.DEAD,
        stale=True,
        run_id="r0002",
        killing_tests=("TS_A.T1",),
        target="FB_A",
        plan="sha256:p1",
    )
    live_b = Verdict(MutantStatus.EQUIVALENT, target="FB_B", analysis="v0001")
    verdict = Verdict(
        MutantStatus.DEAD,
        stale=True,
        run_id="r0002",
        killing_tests=("TS_A.T1",),
        targets=(dead_a, live_b),
    )
    assert MutantRow(MUTANT, verdict, ("FB_A", "FB_B")).to_json() == {
        "id": "m_1",
        "pou": "FB_A",
        "ref": {"file": "a.st", "child": "Open"},
        "line": 12,
        "col": 9,
        "operator": "ROR",
        "original": ">",
        "replacement": ">=",
        "status": "dead",
        "stale": True,
        "run": "r0002",
        "killing_tests": ["TS_A.T1"],
        "targets": ["FB_A", "FB_B"],
        "by_target": [
            {
                "target": "FB_A",
                "status": "dead",
                "stale": True,
                "run": "r0002",
                "plan": "sha256:p1",
                "analysis": None,
                "killing_tests": ["TS_A.T1"],
            },
            {
                "target": "FB_B",
                "status": "equivalent",
                "stale": False,
                "run": None,
                "plan": None,
                "analysis": "v0001",
                "killing_tests": [],
            },
        ],
        "excluded": None,
    }


def test_mutant_row_with_source_and_exclusion() -> None:
    mutant = Mutant(
        "m_2", SourceRef("FB_A", "a.st"), 3, 4, "AOR", "+", "-", Exclusion("hangs", "me")
    )
    row = MutantRow(mutant, Verdict(MutantStatus.EXCLUDED), ("FB_A",), "x := a + b;", "x := a - b;")
    assert row.to_json() == {
        "id": "m_2",
        "pou": "FB_A",
        "ref": {"file": "a.st", "child": None},
        "line": 3,
        "col": 4,
        "operator": "AOR",
        "original": "+",
        "replacement": "-",
        "status": "excluded",
        "stale": False,
        "run": None,
        "killing_tests": [],
        "targets": ["FB_A"],
        "by_target": [],
        "excluded": {"reason": "hangs", "by": "me"},
        "source": "x := a + b;",
        "mutated": "x := a - b;",
    }


def test_mutant_row_with_source_that_is_gone() -> None:
    """``--with-source`` after the source changed: the keys are there, the values are null."""
    row = MutantRow(MUTANT, Verdict(MutantStatus.NEVER_RUN), (), None, None)
    assert "source" not in row.to_json()
    with_none = MutantRow(MUTANT, Verdict(MutantStatus.NEVER_RUN), (), "a", None)
    assert with_none.to_json()["mutated"] is None


def test_run_outcome() -> None:
    outcome = RunOutcome(
        run_id="r0003",
        dry_run=False,
        mutants=("m_1", "m_2"),
        targets={"FB_A": "TS_A"},
        counts={"dead": 1, "live": 1},
        override="sha256:p1",
    )
    assert outcome.to_json() == {
        "run": "r0003",
        "dry_run": False,
        "mutants": ["m_1", "m_2"],
        "mutant_count": 2,
        "targets": {"FB_A": "TS_A"},
        "counts": {"dead": 1, "live": 1},
        "override": "sha256:p1",
    }
    dry = RunOutcome(run_id=None, dry_run=True, mutants=(), targets={})
    assert dry.to_json() == {
        "run": None,
        "dry_run": True,
        "mutants": [],
        "mutant_count": 0,
        "targets": {},
        "counts": {},
        "override": None,
    }
