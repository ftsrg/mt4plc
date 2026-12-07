"""app/: POUs with child sources (METHODs, PROPERTYs) and the mutants' file hash (phase 2).

The fake platform makes a ``METHOD`` block a child of the ``FUNCTION_BLOCK`` before it
(tests/platforms/fake.py). Expected mutants are counted by hand as in tests/support.py.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from mt4plc import app
from mt4plc.app.selection import Selection
from mt4plc.app.workspace import open_workspace
from mt4plc.model import MutantStatus, SourceRef
from mt4plc.model.source import sha256_text
from mt4plc.platforms.base import UnknownName
from tests.platforms.fake import FakeFormatError, FakeProject
from tests.support import PUMP_ST
from tests.unit.app.conftest import LINE10, LINE11, PUMP, PUMP8, PUMP9, SCALE18, Env, ids

if TYPE_CHECKING:
    from pathlib import Path

# FB_Pump with a METHOD after it (lines 11-13); the test FBs move three lines down.
METHOD = "METHOD Reset\nSpare := Demand * 2;\nEND_METHOD\n"
PUMP_WITH_METHOD = PUMP_ST.replace("END_FUNCTION_BLOCK\n", "END_FUNCTION_BLOCK\n" + METHOD, 1)
RESET = SourceRef("FB_Pump", "pump.st", "Reset")
# Line 12 "Spare := Demand * 2;": '*' at column 17 -> '+', '-' with skip_division_mod.
RESET12 = [(RESET, 12, 17, "AOR", "*", "+"), (RESET, 12, 17, "AOR", "*", "-")]


def _with_method(env: Env) -> Path:
    pump = env.root / "src" / "pump.st"
    pump.write_text(PUMP_WITH_METHOD, encoding="utf-8", newline="\n")
    return pump


def _statuses(env: Env) -> dict[str, MutantStatus]:
    rows = app.list_mutants(env.config, env.services, selection=Selection())
    return {row.mutant.id: row.verdict.status for row in rows}


def test_the_fake_reads_a_method_as_a_child() -> None:
    project = FakeProject({"pump.st": PUMP_WITH_METHOD})
    assert project.children(PUMP) == (RESET,)
    assert project.children(RESET) == ()
    assert project.children(project.resolve("TS_Pump")) == ()
    with pytest.raises(UnknownName):
        project.resolve("Reset")  # a child is not a POU of its own
    with pytest.raises(UnknownName):
        project.children(SourceRef("FB_Gone", "pump.st"))
    source = project.read(RESET)
    assert [(s.start.line, s.end.line) for s in source.body] == [(12, 13)]
    with pytest.raises(FakeFormatError, match=r"^a.st: METHOD M is not after a FUNCTION_BLOCK$"):
        FakeProject({"a.st": "FUNCTION F : INT\nEND_FUNCTION\nMETHOD M\nEND_METHOD\n"})


def test_generate_includes_the_mutants_of_the_children(env: Env) -> None:
    _with_method(env)
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    result = app.generate_mutants(env.config, env.services)
    # FB_Pump: lines 8 and 9 (4), its METHOD (2) and Fn_Scale (2).
    assert result.per_target == {"FB_Conveyor": 8, "FB_Pump": 8}
    assert (result.added, result.total) == (14, 14)
    rows = app.list_mutants(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert [r.mutant.id for r in rows] == ids(PUMP8 + PUMP9 + RESET12)
    assert {r.mutant.pou for r in rows} == {"FB_Pump"}
    assert [r.mutant.ref.child for r in rows] == [None] * 4 + ["Reset"] * 2


def test_the_pou_hash_covers_the_children(env: Env) -> None:
    pump = _with_method(env)
    ws = open_workspace(env.config, env.services)
    own, child = (ws.project.read(ref).pou_hash() for ref in (PUMP, RESET))
    assert ws.pou_hash("FB_Pump") == sha256_text(f"{own} {child}")
    # A POU without children keeps its own hash.
    conveyor = ws.project.resolve("FB_Conveyor")
    assert ws.pou_hash("fb_conveyor") == ws.project.read(conveyor).pou_hash()
    # Changing only the METHOD changes the POU's hash.
    pump.write_text(
        PUMP_WITH_METHOD.replace("Demand * 2", "Demand * 3"), encoding="utf-8", newline="\n"
    )
    again = open_workspace(env.config, env.services)
    assert again.pou_hash("FB_Pump") not in (None, ws.pou_hash("FB_Pump"))


def test_verdicts_go_stale_when_a_method_changes(env: Env) -> None:
    pump = _with_method(env)
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    app.run(env.config, env.services, selection=Selection())
    rows = app.list_mutants(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert [r.verdict.stale for r in rows] == [False] * 6
    pump.write_text(PUMP_WITH_METHOD.replace("END_METHOD", "(* edited *)\nEND_METHOD"))
    rows = app.list_mutants(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert [r.verdict.stale for r in rows] == [True] * 6
    # Every mutant is still produced: the edit moved no token.
    assert MutantStatus.OBSOLETE not in {r.verdict.status for r in rows}


def test_a_test_fb_with_a_method_keeps_its_verdicts_until_the_method_changes(env: Env) -> None:
    # A CoUnit suite always has METHODs; the run must record the hash verdicts() compares with.
    suite_method = "METHOD Setup\nSpare := 0;\nEND_METHOD\n"
    pump = env.root / "src" / "pump.st"
    text = PUMP_ST + suite_method  # TS_Pump is the last FUNCTION_BLOCK: the METHOD is its child
    pump.write_text(text, encoding="utf-8", newline="\n")
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    app.run(env.config, env.services, selection=Selection())
    rows = app.list_mutants(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert [r.verdict.stale for r in rows] == [False] * 4
    pump.write_text(text.replace("Spare := 0;", "Spare := 1;"), encoding="utf-8", newline="\n")
    rows = app.list_mutants(env.config, env.services, selection=Selection(pous=("FB_Pump",)))
    assert [r.verdict.stale for r in rows] == [True] * 4
    # FB_Conveyor's verdicts come from TS_Conveyor, which has no METHOD: still current.
    rows = app.list_mutants(env.config, env.services, selection=Selection(pous=("FB_Conveyor",)))
    assert {r.verdict.stale for r in rows} == {False}


def test_an_unchanged_file_is_not_generated_again(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    calls: list[Any] = []

    def spy(*args: Any, **kwargs: Any) -> tuple[()]:
        calls.append(args)
        return ()

    monkeypatch.setattr("mt4plc.app.mutants.generate", spy)
    assert set(_statuses(env).values()) == {MutantStatus.NEVER_RUN}
    assert calls == []


def test_a_changed_file_is_generated_again_with_the_operators_its_mutants_use(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    (env.root / "src" / "pump.st").write_text(PUMP_ST + "(* edited *)\n")
    from mt4plc.mutation import generate as real

    calls: list[tuple[str, tuple[str, ...]]] = []

    def spy(source: Any, operators: Any, **kwargs: Any) -> Any:
        calls.append((source.ref.pou, tuple(operators)))
        return real(source, operators, **kwargs)

    monkeypatch.setattr("mt4plc.app.mutants.generate", spy)
    statuses = _statuses(env)
    # Only pump.st changed: FB_Pump is generated again (ROR on line 8, AOR on line 9), sorted.
    assert calls == [("FB_Pump", ("AOR", "ROR"))]
    assert {statuses[m] for m in ids(PUMP8 + PUMP9)} == {MutantStatus.NEVER_RUN}
    assert {statuses[m] for m in ids(LINE10 + LINE11 + SCALE18)} == {MutantStatus.NEVER_RUN}


def test_a_mutant_without_a_file_hash_is_checked_by_generating_again(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    app.init(env.config, env.services)
    app.check(env.config, env.services)
    app.generate_mutants(env.config, env.services)
    path = env.root / ".mt4plc" / "session.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for mutant in data["mutants"]:
        mutant["file_hash"] = ""  # unknown
    path.write_text(json.dumps(data), encoding="utf-8")
    assert set(_statuses(env).values()) == {MutantStatus.NEVER_RUN}
    monkeypatch.setattr("mt4plc.app.mutants.generate", lambda *a, **k: ())
    assert set(_statuses(env).values()) == {MutantStatus.OBSOLETE}
