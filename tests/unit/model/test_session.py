"""model/session.py: the mt4plc.session/2 schema (plan §3.5), its append-only updates, and the
migration of schema 1 sessions (phase 6, verdicts scoped per target)."""

from __future__ import annotations

import copy
import dataclasses
import json
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.model import (
    AnalysisRecord,
    AnalysisResult,
    CheckRecord,
    Exclusion,
    Mutant,
    MutantResult,
    MutantStatus,
    PlanRecord,
    RenderedRecord,
    RunRecord,
    Session,
    SessionFormatError,
    SourceRef,
    TargetResult,
    split_by_target,
)
from mt4plc.model.session import SCHEMA, qualified_by, session_from_json, session_to_json

# The example of plan §3.5, completed with the provisional fields of phases 1-6.
PLAN_EXAMPLE: dict[str, Any] = {
    "schema": "mt4plc.session/2",
    "platform": "codesys",
    "config_hash": "sha256:c0",
    "checks": [
        {
            "source_hash": "sha256:s1",
            "ok": True,
            "baseline_ok": True,
            "inventory": ["FB_Conveyor", "TS_Conveyor"],
            "timings_s": {"compile": 21.5},
            "versions": {"c4-cli": "3.5.22.30"},
            "messages": [],
            "started_at": "2026-12-07T10:00:00+00:00",
            "config_hash": "sha256:c0",
            "plan_ids": [],
        }
    ],
    "plans": [
        {
            "id": "sha256:p1",
            "path": "plans/conveyor.csv",
            "target": "FB_Conveyor",
            "origin": {"source": "llm", "model": "gpt-5.5", "prompt": "enhanced"},
            "rendered": {
                "renderer": "codesys/counit@1",
                "manifest": ".mt4plc/rendered/p1/manifest.json",
            },
        }
    ],
    "mutants": [
        {
            "id": "m_3f9a1c2e",
            "pou": "FB_Conveyor",
            "ref": {"file": "FB_Conveyor.fb.st", "child": None},
            "line": 12,
            "col": 9,
            "operator": "ROR",
            "original": ">",
            "replacement": ">=",
            "file_hash": "sha256:a1",
            "excluded": {"reason": "infinite loop", "by": "user"},
        }
    ],
    "runs": [
        {
            "id": "r0001",
            "started_at": "2026-12-07T10:05:00+00:00",
            "selection": {"target": ["FB_Conveyor"], "status": ["live"]},
            "targets": {"FB_Conveyor": "TS_Conveyor"},
            "source_hash": "sha256:s1",
            "pou_hashes": {"FB_Conveyor": "sha256:f1"},
            "test_fb_hashes": {"TS_Conveyor": "sha256:t1"},
            "baseline": {"TS_Conveyor": True},
            "timings_s": {},
            "plans": {},
            "override": None,
            "results": {
                "m_3f9a1c2e": {
                    "status": "dead",
                    "evaluated_by": ["TS_Conveyor"],
                    "killing_tests": ["TS_Conveyor.Test_StartStop"],
                    "by_target": [
                        {
                            "target": "FB_Conveyor",
                            "status": "dead",
                            "test_fb": "TS_Conveyor",
                            "killing_tests": ["TS_Conveyor.Test_StartStop"],
                        }
                    ],
                }
            },
        }
    ],
    "analyses": [
        {
            "tool": "plcverif",
            "nusmv_timeout_s": 60,
            "results": {
                "m_3f9a1c2e": {
                    "outcome": "equivalent",
                    "runtime_s": 3.1,
                    "plan": None,
                    "target": "FB_Conveyor",
                    "sources_hash": "sha256:j1",
                }
            },
        }
    ],
    "plan_checks": [],
}

KILLED = TargetResult(
    "FB_Conveyor", MutantStatus.DEAD, "TS_Conveyor", ("TS_Conveyor.Test_StartStop",)
)


def test_reads_the_plan_example() -> None:
    session = session_from_json(PLAN_EXAMPLE)
    assert session.platform == "codesys"
    assert session.config_hash == "sha256:c0"
    check = session.checks[0]
    assert check == CheckRecord(
        source_hash="sha256:s1",
        ok=True,
        baseline_ok=True,
        inventory=("FB_Conveyor", "TS_Conveyor"),
        timings_s={"compile": 21.5},
        versions={"c4-cli": "3.5.22.30"},
        started_at="2026-12-07T10:00:00+00:00",
        config_hash="sha256:c0",
    )
    assert session.plans[0].rendered == RenderedRecord(
        "codesys/counit@1", ".mt4plc/rendered/p1/manifest.json"
    )
    assert session.plans[0].origin == {"source": "llm", "model": "gpt-5.5", "prompt": "enhanced"}
    assert session.mutants[0] == Mutant(
        id="m_3f9a1c2e",
        ref=SourceRef("FB_Conveyor", "FB_Conveyor.fb.st", None),
        line=12,
        col=9,
        operator="ROR",
        original=">",
        replacement=">=",
        excluded=Exclusion("infinite loop", "user"),
        file_hash="sha256:a1",
    )
    run = session.runs[0]
    assert run.selection == {"target": ("FB_Conveyor",), "status": ("live",)}
    assert run.results["m_3f9a1c2e"] == MutantResult(
        MutantStatus.DEAD, ("TS_Conveyor",), ("TS_Conveyor.Test_StartStop",), (KILLED,)
    )
    assert run.baseline == {"TS_Conveyor": True}
    assert (run.plans, run.override) == ({}, None)
    analysis = session.analyses[0]
    assert analysis.nusmv_timeout_s == 60.0
    assert analysis.results["m_3f9a1c2e"] == AnalysisResult(
        "equivalent", 3.1, None, target="FB_Conveyor", sources_hash="sha256:j1"
    )
    assert session.plan_checks == ()


def test_writes_the_plan_example_back_unchanged() -> None:
    written = session_to_json(session_from_json(PLAN_EXAMPLE))
    assert json.loads(json.dumps(written)) == PLAN_EXAMPLE


def test_empty_session() -> None:
    assert session_to_json(Session("codesys", "sha256:c")) == {
        "schema": SCHEMA,
        "platform": "codesys",
        "config_hash": "sha256:c",
        "checks": [],
        "plans": [],
        "mutants": [],
        "runs": [],
        "analyses": [],
        "plan_checks": [],
    }
    assert SCHEMA == "mt4plc.session/2"


def _broken(path: list[str | int], value: object) -> dict[str, Any]:
    data = copy.deepcopy(PLAN_EXAMPLE)
    node: Any = data
    for key in path[:-1]:
        node = node[key]
    if value is _DELETE:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return data


_DELETE = object()


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (["schema"], "mt4plc.session/3", "unsupported session schema"),
        (["schema"], _DELETE, "unsupported session schema"),
        (["platform"], 1, r"session\.platform: expected a string"),
        (["checks"], {}, r"session\.checks: expected a list"),
        (["checks", 0], [], r"check: expected an object"),
        (["checks", 0, "ok"], "yes", r"check\.ok: expected a boolean"),
        (["checks", 0, "baseline_ok"], 1, r"check\.baseline_ok: expected a boolean"),
        (["checks", 0, "inventory"], ["a", 1], r"check\.inventory: expected a list of strings"),
        (["checks", 0, "inventory"], "a", r"check\.inventory: expected a list of strings"),
        (
            ["checks", 0, "timings_s", "compile"],
            "1",
            r"check\.timings_s\.compile: expected a number",
        ),
        (["checks", 0, "timings_s", "compile"], True, r"expected a number"),
        (["checks", 0, "versions", "x"], 3, r"check\.versions\.x: expected a string"),
        (["checks", 0, "versions"], [], r"check\.versions: expected an object"),
        (["plans", 0, "rendered"], "x", r"plan\.rendered: expected an object"),
        (
            ["plans", 0, "rendered", "manifest"],
            None,
            r"plan\.rendered\.manifest: expected a string",
        ),
        (["mutants", 0, "line"], "12", r"mutant\.line: expected an integer"),
        (["mutants", 0, "line"], True, r"mutant\.line: expected an integer"),
        (["mutants", 0, "ref"], None, r"mutant\.ref: expected an object"),
        (["mutants", 0, "ref", "child"], 3, r"mutant\.ref\.child: expected a string"),
        (["mutants", 0, "excluded", "by"], None, r"mutant\.excluded\.by: expected a string"),
        (["runs", 0, "selection", "target"], "FB", r"run\.selection\.target: expected a list"),
        (["runs", 0, "baseline", "TS_Conveyor"], "yes", r"run\.baseline\.TS_Conveyor"),
        (["runs", 0, "results", "m_3f9a1c2e", "status"], "equivalent", "is not a run status"),
        (["runs", 0, "results", "m_3f9a1c2e", "status"], "bogus", "is not a run status"),
        (["runs", 0, "results"], [], r"run\.results: expected an object"),
        (["analyses", 0, "nusmv_timeout_s"], "60", r"analysis\.nusmv_timeout_s: expected a number"),
        (["analyses", 0, "results", "m_3f9a1c2e", "runtime_s"], [], "expected a number"),
        (["analyses", 0, "results", "m_3f9a1c2e", "outcome"], None, "outcome: expected a string"),
    ],
)
def test_rejects_schema_violations(path: list[str | int], value: object, message: str) -> None:
    with pytest.raises(SessionFormatError, match=message):
        session_from_json(_broken(path, value))


# One entry per field the reader checks: where it is in PLAN_EXAMPLE, a value of the wrong type,
# and the message that names the record kind and the field (written by hand from the reader's
# documented format "<record>.<field>: expected <type>").
_TYPE_ERRORS: list[tuple[list[str | int], object, str]] = [
    (["platform"], 1, "session.platform: expected a string"),
    (["config_hash"], 1, "session.config_hash: expected a string"),
    (["checks"], 1, "session.checks: expected a list"),
    (["plans"], 1, "session.plans: expected a list"),
    (["mutants"], 1, "session.mutants: expected a list"),
    (["runs"], 1, "session.runs: expected a list"),
    (["analyses"], 1, "session.analyses: expected a list"),
    (["plan_checks"], 1, "session.plan_checks: expected a list"),
    (["plan_checks"], [1], "check: expected an object"),
    (["checks", 0], 1, "check: expected an object"),
    (["plans", 0], 1, "plan: expected an object"),
    (["mutants", 0], 1, "mutant: expected an object"),
    (["runs", 0], 1, "run: expected an object"),
    (["analyses", 0], 1, "analysis: expected an object"),
    # check
    (["checks", 0, "source_hash"], 1, "check.source_hash: expected a string"),
    (["checks", 0, "ok"], 1, "check.ok: expected a boolean"),
    (["checks", 0, "baseline_ok"], 1, "check.baseline_ok: expected a boolean"),
    (["checks", 0, "inventory"], 1, "check.inventory: expected a list of strings"),
    (["checks", 0, "timings_s"], 1, "check.timings_s: expected an object"),
    (["checks", 0, "timings_s", "compile"], "x", "check.timings_s.compile: expected a number"),
    (["checks", 0, "versions"], 1, "check.versions: expected an object"),
    (["checks", 0, "versions", "c4-cli"], 1, "check.versions.c4-cli: expected a string"),
    (["checks", 0, "messages"], 1, "check.messages: expected a list of strings"),
    (["checks", 0, "started_at"], 1, "check.started_at: expected a string"),
    (["checks", 0, "config_hash"], 1, "check.config_hash: expected a string"),
    (["checks", 0, "plan_ids"], 1, "check.plan_ids: expected a list of strings"),
    # plan
    (["plans", 0, "id"], 1, "plan.id: expected a string"),
    (["plans", 0, "path"], 1, "plan.path: expected a string"),
    (["plans", 0, "target"], 1, "plan.target: expected a string"),
    (["plans", 0, "origin"], 1, "plan.origin: expected an object"),
    (["plans", 0, "origin", "source"], 1, "plan.origin.source: expected a string"),
    (["plans", 0, "rendered"], 1, "plan.rendered: expected an object"),
    (["plans", 0, "rendered", "renderer"], 1, "plan.rendered.renderer: expected a string"),
    (["plans", 0, "rendered", "manifest"], 1, "plan.rendered.manifest: expected a string"),
    # mutant
    (["mutants", 0, "id"], 1, "mutant.id: expected a string"),
    (["mutants", 0, "pou"], 1, "mutant.pou: expected a string"),
    (["mutants", 0, "ref"], 1, "mutant.ref: expected an object"),
    (["mutants", 0, "ref", "file"], 1, "mutant.ref.file: expected a string"),
    (["mutants", 0, "ref", "child"], 1, "mutant.ref.child: expected a string"),
    (["mutants", 0, "line"], "1", "mutant.line: expected an integer"),
    (["mutants", 0, "col"], "1", "mutant.col: expected an integer"),
    (["mutants", 0, "operator"], 1, "mutant.operator: expected a string"),
    (["mutants", 0, "original"], 1, "mutant.original: expected a string"),
    (["mutants", 0, "replacement"], 1, "mutant.replacement: expected a string"),
    (["mutants", 0, "excluded"], 1, "mutant.excluded: expected an object"),
    (["mutants", 0, "excluded", "reason"], 1, "mutant.excluded.reason: expected a string"),
    (["mutants", 0, "excluded", "by"], 1, "mutant.excluded.by: expected a string"),
    # run
    (["runs", 0, "id"], 1, "run.id: expected a string"),
    (["runs", 0, "started_at"], 1, "run.started_at: expected a string"),
    (["runs", 0, "selection"], 1, "run.selection: expected an object"),
    (["runs", 0, "selection", "target"], 1, "run.selection.target: expected a list of strings"),
    (["runs", 0, "targets"], 1, "run.targets: expected an object"),
    (["runs", 0, "targets", "FB_Conveyor"], 1, "run.targets.FB_Conveyor: expected a string"),
    (["runs", 0, "source_hash"], 1, "run.source_hash: expected a string"),
    (["runs", 0, "pou_hashes"], 1, "run.pou_hashes: expected an object"),
    (["runs", 0, "test_fb_hashes"], 1, "run.test_fb_hashes: expected an object"),
    (["runs", 0, "baseline"], 1, "run.baseline: expected an object"),
    (["runs", 0, "baseline", "TS_Conveyor"], 1, "run.baseline.TS_Conveyor: expected a boolean"),
    (["runs", 0, "timings_s"], 1, "run.timings_s: expected an object"),
    (["runs", 0, "timings_s", "execute"], "x", "run.timings_s.execute: expected a number"),
    (["runs", 0, "results"], 1, "run.results: expected an object"),
    (["runs", 0, "results", "m_3f9a1c2e"], 1, "run.result: expected an object"),
    (["runs", 0, "results", "m_3f9a1c2e", "status"], 1, "run.result.status: expected a string"),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "status"],
        "bogus",
        "run.result: 'bogus' is not a run status",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "evaluated_by"],
        1,
        "run.result.evaluated_by: expected a list of strings",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "killing_tests"],
        1,
        "run.result.killing_tests: expected a list of strings",
    ),
    (["runs", 0, "plans"], 1, "run.plans: expected an object"),
    (["runs", 0, "plans"], {"FB_Conveyor": 1}, "run.plans.FB_Conveyor: expected a string"),
    (["runs", 0, "override"], 1, "run.override: expected a string"),
    (["runs", 0, "results", "m_3f9a1c2e", "by_target"], 1, "run.result.by_target: expected a list"),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "by_target", 0],
        1,
        "run.result.by_target: expected an object",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "by_target", 0, "target"],
        1,
        "run.result.by_target.target: expected a string",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "by_target", 0, "status"],
        1,
        "run.result.by_target.status: expected a string",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "by_target", 0, "status"],
        "equivalent",
        "run.result.by_target: 'equivalent' is not a run status",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "by_target", 0, "test_fb"],
        1,
        "run.result.by_target.test_fb: expected a string",
    ),
    (
        ["runs", 0, "results", "m_3f9a1c2e", "by_target", 0, "killing_tests"],
        "x",
        "run.result.by_target.killing_tests: expected a list of strings",
    ),
    # analysis
    (["analyses", 0, "tool"], 1, "analysis.tool: expected a string"),
    (["analyses", 0, "nusmv_timeout_s"], "x", "analysis.nusmv_timeout_s: expected a number"),
    (["analyses", 0, "results"], 1, "analysis.results: expected an object"),
    (["analyses", 0, "results", "m_3f9a1c2e"], 1, "analysis.result: expected an object"),
    (
        ["analyses", 0, "results", "m_3f9a1c2e", "outcome"],
        1,
        "analysis.result.outcome: expected a string",
    ),
    (
        ["analyses", 0, "results", "m_3f9a1c2e", "runtime_s"],
        "x",
        "analysis.result.runtime_s: expected a number",
    ),
    (
        ["analyses", 0, "results", "m_3f9a1c2e", "plan"],
        1,
        "analysis.result.plan: expected a string",
    ),
    (
        ["analyses", 0, "results", "m_3f9a1c2e", "target"],
        1,
        "analysis.result.target: expected a string",
    ),
    (
        ["analyses", 0, "results", "m_3f9a1c2e", "sources_hash"],
        1,
        "analysis.result.sources_hash: expected a string",
    ),
]


@pytest.mark.parametrize(("path", "value", "message"), _TYPE_ERRORS, ids=lambda x: str(x)[:40])
def test_every_field_names_its_record_and_name_in_its_error(
    path: list[str | int], value: object, message: str
) -> None:
    with pytest.raises(SessionFormatError) as error:
        session_from_json(_broken(path, value))
    assert str(error.value) == message


def test_unsupported_schema_names_the_schemas_it_reads() -> None:
    with pytest.raises(SessionFormatError) as error:
        session_from_json(_broken(["schema"], "mt4plc.session/3"))
    assert str(error.value) == (
        "unsupported session schema 'mt4plc.session/3' "
        "(expected 'mt4plc.session/2' or 'mt4plc.session/1')"
    )


def test_optional_schema_2_values_may_be_null() -> None:
    data = _broken(["runs", 0, "override"], "sha256:p1")
    data["runs"][0]["plans"] = {"FB_Conveyor": "sha256:p1"}
    part = data["runs"][0]["results"]["m_3f9a1c2e"]["by_target"][0]
    part["target"] = None
    part["test_fb"] = None
    result = data["analyses"][0]["results"]["m_3f9a1c2e"]
    result["target"] = None
    result["sources_hash"] = None
    session = session_from_json(data)
    run = session.runs[0]
    assert (run.plans, run.override) == ({"FB_Conveyor": "sha256:p1"}, "sha256:p1")
    assert run.results["m_3f9a1c2e"].by_target == (
        TargetResult(None, MutantStatus.DEAD, None, ("TS_Conveyor.Test_StartStop",)),
    )
    assert session.analyses[0].results["m_3f9a1c2e"] == AnalysisResult("equivalent", 3.1)


# ---------------------------------------------------------------------- schema 1 migration


def _schema_1() -> dict[str, Any]:
    """PLAN_EXAMPLE as phase 1-5 wrote it (schema 1)."""
    data = copy.deepcopy(PLAN_EXAMPLE)
    data["schema"] = "mt4plc.session/1"
    del data["plan_checks"]
    run = data["runs"][0]
    del run["plans"], run["override"]
    del run["results"]["m_3f9a1c2e"]["by_target"]
    result = data["analyses"][0]["results"]["m_3f9a1c2e"]
    del result["target"], result["sources_hash"]
    result["pou_hash"] = "sha256:f1"
    return data


def test_a_schema_1_session_is_migrated() -> None:
    session = session_from_json(_schema_1())
    run = session.runs[0]
    # The kill is qualified by TS_Conveyor, the test FB of target FB_Conveyor in the run.
    assert run.results["m_3f9a1c2e"].by_target == (KILLED,)
    assert (run.plans, run.override) == ({}, None)
    # No target and no sources hash were recorded: the result counts for every target.
    assert session.analyses[0].results["m_3f9a1c2e"] == AnalysisResult("equivalent", 3.1)
    assert session.plan_checks == ()
    assert session.checks == session_from_json(PLAN_EXAMPLE).checks
    assert session.mutants == session_from_json(PLAN_EXAMPLE).mutants


def test_a_migrated_session_is_written_as_schema_2() -> None:
    written = session_to_json(session_from_json(_schema_1()))
    expected = copy.deepcopy(PLAN_EXAMPLE)
    expected["analyses"][0]["results"]["m_3f9a1c2e"]["target"] = None
    expected["analyses"][0]["results"]["m_3f9a1c2e"]["sources_hash"] = None
    assert json.loads(json.dumps(written)) == expected


def test_schema_1_results_split_by_the_tests_that_killed() -> None:
    data = _schema_1()
    run = data["runs"][0]
    run["targets"] = {"FB_A": "TS_A", "FB_B": "TS_B"}
    run["results"] = {
        "m_1": {"status": "dead", "evaluated_by": ["TS_A", "TS_B"], "killing_tests": ["TS_B.T"]},
        "m_2": {"status": "compile_error", "evaluated_by": ["TS_A"], "killing_tests": []},
        "m_3": {"status": "live", "evaluated_by": ["TS_X"], "killing_tests": []},
        "m_4": {"status": "live", "evaluated_by": [], "killing_tests": []},
    }
    results = session_from_json(data).runs[0].results
    assert results["m_1"].by_target == (
        TargetResult("FB_A", MutantStatus.LIVE, "TS_A", ()),
        TargetResult("FB_B", MutantStatus.DEAD, "TS_B", ("TS_B.T",)),
    )
    assert results["m_2"].by_target == (
        TargetResult("FB_A", MutantStatus.COMPILE_ERROR, "TS_A", ()),
    )
    # A test FB of no recorded target, and no test FB at all: no target.
    assert results["m_3"].by_target == (TargetResult(None, MutantStatus.LIVE, "TS_X", ()),)
    assert results["m_4"].by_target == (TargetResult(None, MutantStatus.LIVE, None, ()),)


def test_schema_1_pou_hash_is_still_type_checked() -> None:
    data = _schema_1()
    data["analyses"][0]["results"]["m_3f9a1c2e"]["pou_hash"] = 1
    with pytest.raises(SessionFormatError) as error:
        session_from_json(data)
    assert str(error.value) == "analysis.result.pou_hash: expected a string"
    data["analyses"][0]["results"]["m_3f9a1c2e"]["pou_hash"] = None
    assert session_from_json(data).analyses[0].results["m_3f9a1c2e"].outcome == "equivalent"


def test_schema_1_ignores_schema_2_fields() -> None:
    data = _schema_1()
    data["plan_checks"] = "not read"
    data["runs"][0]["plans"] = "not read"
    data["runs"][0]["override"] = 7
    data["analyses"][0]["results"]["m_3f9a1c2e"]["target"] = 7
    data["analyses"][0]["results"]["m_3f9a1c2e"]["sources_hash"] = "sha256:not-read"
    session = session_from_json(data)
    assert (session.plan_checks, session.runs[0].plans, session.runs[0].override) == ((), {}, None)
    # A schema 1 analysis is always stale: a sources hash found in it is not taken.
    result = session.analyses[0].results["m_3f9a1c2e"]
    assert (result.target, result.sources_hash) == (None, None)


# ---------------------------------------------------------------------- results per target


def test_qualified_by_needs_the_test_fb_and_a_dot() -> None:
    assert qualified_by("TS_A.Test_1", "TS_A")
    assert qualified_by("ts_a.Test_1", "TS_A")  # ST names are case-insensitive
    assert not qualified_by("TS_AB.Test_1", "TS_A")
    assert not qualified_by("TS_A", "TS_A")
    assert not qualified_by("X.TS_A.Test_1", "TS_A")


def test_split_by_target_gives_each_target_its_own_kills() -> None:
    result = MutantResult(
        MutantStatus.DEAD, ("TS_A", "TS_B", "TS_C"), ("TS_B.T2", "ts_c.T1", "TS_B.T3")
    )
    split = split_by_target(result, {"FB_A": "TS_A", "FB_B": "TS_B", "FB_C": "ts_C"})
    assert split.by_target == (
        TargetResult("FB_A", MutantStatus.LIVE, "TS_A", ()),
        TargetResult("FB_B", MutantStatus.DEAD, "TS_B", ("TS_B.T2", "TS_B.T3")),
        TargetResult("FB_C", MutantStatus.DEAD, "TS_C", ("ts_c.T1",)),
    )
    assert (split.status, split.evaluated_by, split.killing_tests) == (
        result.status,
        result.evaluated_by,
        result.killing_tests,
    )


def test_split_by_target_without_evaluating_test_fbs_keeps_the_kills() -> None:
    """A result with no evaluating test FB (schema 1 only) gives one part for every target, with
    the result's status and all its kills."""
    split = split_by_target(MutantResult(MutantStatus.DEAD, (), ("TS_A.T1",)), {"FB_A": "TS_A"})
    assert split.by_target == (TargetResult(None, MutantStatus.DEAD, None, ("TS_A.T1",)),)


def test_split_by_target_only_names_the_evaluating_targets() -> None:
    split = split_by_target(
        MutantResult(MutantStatus.LIVE, ("TS_B",)), {"FB_A": "TS_A", "FB_B": "TS_B"}
    )
    assert split.by_target == (TargetResult("FB_B", MutantStatus.LIVE, "TS_B", ()),)


def test_for_target_finds_the_target_case_insensitively() -> None:
    a = TargetResult("FB_A", MutantStatus.LIVE, "TS_A")
    b = TargetResult("FB_B", MutantStatus.DEAD, "TS_B", ("TS_B.T",))
    result = MutantResult(MutantStatus.DEAD, ("TS_A", "TS_B"), ("TS_B.T",), (a, b))
    assert result.for_target("fb_b") is b
    assert result.for_target("FB_A") is a
    assert result.for_target("FB_C") is None
    anyone = TargetResult(None, MutantStatus.LIVE)
    assert MutantResult(MutantStatus.LIVE, by_target=(anyone,)).for_target("FB_C") is anyone
    assert MutantResult(MutantStatus.LIVE).for_target("FB_A") is None


def test_analysis_result_is_for_its_target_or_every_target() -> None:
    assert AnalysisResult("equivalent", target="FB_A").is_for("fb_a")
    assert not AnalysisResult("equivalent", target="FB_A").is_for("FB_B")
    assert AnalysisResult("equivalent").is_for("FB_B")


def test_run_tests_of_and_overridden() -> None:
    run = RunRecord(
        id="r1",
        source_hash="s",
        targets={"FB_A": "TS_A", "FB_B": "TS_FB_B_p1", "FB_C": "TS_FB_C_q1"},
        plans={"FB_B": "sha256:p1", "FB_C": "sha256:q1"},
        override="sha256:p1",
    )
    assert run.tests_of("FB_A") == "TS_A"
    assert run.tests_of("fb_b") == "sha256:p1"
    assert run.tests_of("FB_X") is None
    assert run.overridden("FB_B")
    assert not run.overridden("FB_A")
    assert not run.overridden("FB_C")  # rendered from its configured plan
    plain = RunRecord(id="r2", source_hash="s", targets={"FB_A": "TS_A"})
    assert not plain.overridden("FB_A")
    assert not plain.overridden("FB_X")


def test_rejects_a_non_object() -> None:
    with pytest.raises(SessionFormatError, match="session: expected an object"):
        session_from_json([])


def test_optional_values_may_be_null() -> None:
    data = _broken(["checks", 0, "baseline_ok"], None)
    data["analyses"][0]["nusmv_timeout_s"] = None
    data["analyses"][0]["results"]["m_3f9a1c2e"]["runtime_s"] = None
    data["mutants"][0]["excluded"] = None
    data["plans"][0]["rendered"] = None
    session = session_from_json(data)
    assert session.checks[0].baseline_ok is None
    assert session.analyses[0].nusmv_timeout_s is None
    assert session.analyses[0].results["m_3f9a1c2e"].runtime_s is None
    assert session.mutants[0].excluded is None
    assert session.plans[0].rendered is None


# ---------------------------------------------------------------------- CheckRecord


@pytest.mark.parametrize(
    ("ok", "baseline_ok", "source_hash", "valid"),
    [
        (True, True, "h", True),
        (True, None, "h", True),  # --no-baseline still allows mutation work
        (True, False, "h", False),
        (False, None, "h", False),
        (True, True, "other", False),
    ],
)
def test_check_valid_for(ok: bool, baseline_ok: bool | None, source_hash: str, valid: bool) -> None:
    assert CheckRecord(source_hash, ok, baseline_ok).valid_for("h") is valid


# ---------------------------------------------------------------------- updates


def _mutant(mid: str, excluded: Exclusion | None = None) -> Mutant:
    return Mutant(mid, SourceRef("P", "p.st"), 1, 1, "ROR", ">", ">=", excluded)


def test_updates_return_new_sessions() -> None:
    empty = Session("fake", "sha256:c")
    check = CheckRecord("h", True, True)
    run = RunRecord(id="r0001", source_hash="h")
    session = empty.with_check(check).with_run(run).with_config_hash("sha256:d")
    assert empty.checks == ()
    assert empty.runs == ()
    assert session.checks == (check,)
    assert session.runs == (run,)
    assert session.config_hash == "sha256:d"
    assert session.latest_check() is check
    assert empty.latest_check() is None


def test_with_analysis_appends() -> None:
    empty = Session("fake", "sha256:c")
    first = AnalysisRecord("plcverif", 60.0, {"m_1": AnalysisResult("equivalent")})
    second = AnalysisRecord("plcverif", 300.0)
    session = empty.with_analysis(first).with_analysis(second)
    assert empty.analyses == ()
    assert session.analyses == (first, second)


def test_with_plan_check_appends() -> None:
    empty = Session("fake", "sha256:c")
    first = CheckRecord("h", True, True, plan_ids=("sha256:p",))
    second = CheckRecord("h2", True, False, plan_ids=("sha256:p",))
    session = empty.with_plan_check(first).with_plan_check(second)
    assert empty.plan_checks == ()
    assert session.plan_checks == (first, second)
    assert session.checks == ()


def test_latest_check_is_the_last_one() -> None:
    first, second = CheckRecord("a", True, True), CheckRecord("b", False, None)
    assert Session("f", "c").with_check(first).with_check(second).latest_check() is second


def test_with_mutants_keeps_existing_ids_and_their_exclusions() -> None:
    excluded = _mutant("m_1", Exclusion("hangs"))
    session = Session("f", "c").with_mutants([excluded])
    session = session.with_mutants([_mutant("m_1"), _mutant("m_2"), _mutant("m_2")])
    assert [m.id for m in session.mutants] == ["m_1", "m_2"]
    assert session.mutants[0].excluded == Exclusion("hangs")
    assert session.mutant("m_2") == _mutant("m_2")
    assert session.mutant("m_3") is None


def test_with_mutants_takes_the_file_hash_of_a_reproduced_mutant() -> None:
    old = dataclasses.replace(_mutant("m_1", Exclusion("hangs")), file_hash="sha256:old")
    other = dataclasses.replace(_mutant("m_2"), file_hash="sha256:old")
    session = Session("f", "c").with_mutants([old, other])
    again = dataclasses.replace(_mutant("m_1"), file_hash="sha256:new")
    new = dataclasses.replace(_mutant("m_3"), file_hash="sha256:new")
    session = session.with_mutants([again, new])
    assert [(m.id, m.file_hash) for m in session.mutants] == [
        ("m_1", "sha256:new"),
        ("m_2", "sha256:old"),  # not generated again: unchanged
        ("m_3", "sha256:new"),
    ]
    assert session.mutants[0].excluded == Exclusion("hangs")  # the exclusion stays


def test_mutant_file_hash_round_trips_and_is_required() -> None:
    mutant = dataclasses.replace(_mutant("m_1"), file_hash="sha256:f")
    data = session_to_json(Session("f", "c").with_mutants([mutant]))
    assert data["mutants"] == [
        {
            "id": "m_1",
            "pou": "P",
            "ref": {"file": "p.st", "child": None},
            "line": 1,
            "col": 1,
            "operator": "ROR",
            "original": ">",
            "replacement": ">=",
            "file_hash": "sha256:f",
            "excluded": None,
        }
    ]
    assert session_from_json(data).mutants == (mutant,)
    del data["mutants"][0]["file_hash"]
    with pytest.raises(SessionFormatError, match=r"^mutant\.file_hash: expected a string$"):
        session_from_json(data)


def test_with_exclusion() -> None:
    session = Session("f", "c").with_mutants([_mutant("m_1"), _mutant("m_2")])
    session = session.with_exclusion("m_2", Exclusion("hangs", "user"))
    assert session.mutants[0].excluded is None
    assert session.mutants[1].excluded == Exclusion("hangs", "user")
    with pytest.raises(KeyError) as error:
        session.with_exclusion("m_9", Exclusion("x"))
    assert error.value.args == ("m_9",)  # the unknown id, so the caller can name it


def test_with_plan_adds_then_replaces_by_id() -> None:
    first = PlanRecord("sha256:p", "a.csv", "FB", {"source": "human"})
    other = PlanRecord("sha256:q", "b.csv", "FB", {"source": "human"})
    rendered = PlanRecord("sha256:p", "a.csv", "FB", {"source": "human"}, RenderedRecord("r", "m"))
    session = Session("f", "c").with_plan(first).with_plan(other).with_plan(rendered)
    assert session.plans == (rendered, other)
    assert session.plan("sha256:q") is other
    assert session.plan("sha256:z") is None


def test_exclusion_defaults_to_the_user() -> None:
    assert Exclusion("x").by == "user"


# ---------------------------------------------------------------------- round trip

_names = st.text(alphabet="ABCabc_123", min_size=1, max_size=8)
_hashes = st.text(alphabet="0123456789abcdef", min_size=1, max_size=8).map(lambda h: "sha256:" + h)
_seconds = st.floats(min_value=0, max_value=1e6, allow_nan=False)

_checks = st.builds(
    CheckRecord,
    source_hash=_hashes,
    ok=st.booleans(),
    baseline_ok=st.none() | st.booleans(),
    inventory=st.tuples(_names, _names),
    timings_s=st.dictionaries(_names, _seconds, max_size=3),
    versions=st.dictionaries(_names, _names, max_size=2),
    messages=st.lists(_names, max_size=2).map(tuple),
    started_at=_names,
    config_hash=_hashes,
    plan_ids=st.lists(_hashes, max_size=2).map(tuple),
)
_mutants = st.builds(
    Mutant,
    id=_names,
    ref=st.builds(SourceRef, pou=_names, file=_names, child=st.none() | _names),
    line=st.integers(1, 10_000),
    col=st.integers(1, 500),
    operator=st.sampled_from(["AOR", "ROR", "LCR"]),
    original=_names,
    replacement=_names,
    excluded=st.none() | st.builds(Exclusion, reason=_names, by=_names),
)
_run_statuses = st.sampled_from([MutantStatus.LIVE, MutantStatus.DEAD, MutantStatus.COMPILE_ERROR])
_results = st.builds(
    MutantResult,
    status=_run_statuses,
    evaluated_by=st.lists(_names, max_size=2).map(tuple),
    killing_tests=st.lists(_names, max_size=2).map(tuple),
    by_target=st.lists(
        st.builds(
            TargetResult,
            target=st.none() | _names,
            status=_run_statuses,
            test_fb=st.none() | _names,
            killing_tests=st.lists(_names, max_size=2).map(tuple),
        ),
        max_size=2,
    ).map(tuple),
)
_runs = st.builds(
    RunRecord,
    id=_names,
    source_hash=_hashes,
    selection=st.dictionaries(_names, st.lists(_names, max_size=2).map(tuple), max_size=2),
    targets=st.dictionaries(_names, _names, max_size=2),
    pou_hashes=st.dictionaries(_names, _hashes, max_size=2),
    test_fb_hashes=st.dictionaries(_names, _hashes, max_size=2),
    baseline=st.dictionaries(_names, st.booleans(), max_size=2),
    timings_s=st.dictionaries(_names, _seconds, max_size=2),
    results=st.dictionaries(_names, _results, max_size=3),
    started_at=_names,
    plans=st.dictionaries(_names, _hashes, max_size=2),
    override=st.none() | _hashes,
)
_analyses = st.builds(
    AnalysisRecord,
    tool=_names,
    nusmv_timeout_s=st.none() | _seconds,
    results=st.dictionaries(
        _names,
        st.builds(
            AnalysisResult,
            outcome=_names,
            runtime_s=st.none() | _seconds,
            plan=st.none() | _names,
            target=st.none() | _names,
            sources_hash=st.none() | _hashes,
        ),
        max_size=2,
    ),
)
_plans = st.builds(
    PlanRecord,
    id=_hashes,
    path=_names,
    target=_names,
    origin=st.dictionaries(_names, _names, max_size=2),
    rendered=st.none() | st.builds(RenderedRecord, renderer=_names, manifest=_names),
)
_sessions = st.builds(
    Session,
    platform=_names,
    config_hash=_hashes,
    checks=st.lists(_checks, max_size=2).map(tuple),
    plans=st.lists(_plans, max_size=2).map(tuple),
    mutants=st.lists(_mutants, max_size=3).map(tuple),
    runs=st.lists(_runs, max_size=2).map(tuple),
    analyses=st.lists(_analyses, max_size=2).map(tuple),
    plan_checks=st.lists(_checks, max_size=2).map(tuple),
)


@given(_sessions)
def test_json_round_trip(session: Session) -> None:
    text = json.dumps(session_to_json(session))
    assert session_from_json(json.loads(text)) == session
