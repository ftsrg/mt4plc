"""model/session.py: the mt4plc.session/1 schema (plan §3.5) and its append-only updates."""

from __future__ import annotations

import copy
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
)
from mt4plc.model.session import SCHEMA, session_from_json, session_to_json

# The example of plan §3.5, completed with the provisional fields this phase adds.
PLAN_EXAMPLE: dict[str, Any] = {
    "schema": "mt4plc.session/1",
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
            "results": {
                "m_3f9a1c2e": {
                    "status": "dead",
                    "evaluated_by": ["TS_Conveyor"],
                    "killing_tests": ["TS_Conveyor.Test_StartStop"],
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
                    "pou_hash": "sha256:f1",
                }
            },
        }
    ],
}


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
    )
    run = session.runs[0]
    assert run.selection == {"target": ("FB_Conveyor",), "status": ("live",)}
    assert run.results["m_3f9a1c2e"] == MutantResult(
        MutantStatus.DEAD, ("TS_Conveyor",), ("TS_Conveyor.Test_StartStop",)
    )
    assert run.baseline == {"TS_Conveyor": True}
    analysis = session.analyses[0]
    assert analysis.nusmv_timeout_s == 60.0
    assert analysis.results["m_3f9a1c2e"] == AnalysisResult("equivalent", 3.1, None, "sha256:f1")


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
    }
    assert SCHEMA == "mt4plc.session/1"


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
        (["schema"], "mt4plc.session/2", "unsupported session schema"),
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


def test_with_exclusion() -> None:
    session = Session("f", "c").with_mutants([_mutant("m_1"), _mutant("m_2")])
    session = session.with_exclusion("m_2", Exclusion("hangs", "user"))
    assert session.mutants[0].excluded is None
    assert session.mutants[1].excluded == Exclusion("hangs", "user")
    with pytest.raises(KeyError):
        session.with_exclusion("m_9", Exclusion("x"))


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
_results = st.builds(
    MutantResult,
    status=st.sampled_from([MutantStatus.LIVE, MutantStatus.DEAD, MutantStatus.COMPILE_ERROR]),
    evaluated_by=st.lists(_names, max_size=2).map(tuple),
    killing_tests=st.lists(_names, max_size=2).map(tuple),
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
            pou_hash=st.none() | _hashes,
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
)


@given(_sessions)
def test_json_round_trip(session: Session) -> None:
    text = json.dumps(session_to_json(session))
    assert session_from_json(json.loads(text)) == session
