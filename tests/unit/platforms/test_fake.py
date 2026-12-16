"""The fake platform's own rules (tests/platforms/fake.py), so the pipeline tests rest on them."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from mt4plc.model import Position, PouKind, Span, Variable
from mt4plc.platforms.base import AmbiguousName, UnknownName
from tests.platforms.fake import FakeFormatError, FakeProject, parse_file
from tests.support import CONVEYOR_ST, PUMP_ST, write_project

if TYPE_CHECKING:
    from pathlib import Path


def test_several_pous_per_file_with_crlf() -> None:
    pous = parse_file("conveyor.st", CONVEYOR_ST)
    assert [(p.ref.pou, p.kind) for p in pous] == [
        ("FB_Conveyor", PouKind.FUNCTION_BLOCK),
        ("Fn_Scale", PouKind.FUNCTION),
    ]
    conveyor, scale = pous
    # FB_Conveyor: header line 1, last END_VAR line 9, body lines 10-11, END line 12.
    assert conveyor.extent == Span(Position(1, 1), Position(12, 19))
    assert conveyor.body == Span(Position(10, 1), Position(12, 1))
    assert conveyor.interface.inputs == (Variable("Start", "BOOL"), Variable("Speed", "INT"))
    assert conveyor.interface.outputs == (Variable("Running", "BOOL"), Variable("Level", "INT"))
    # Fn_Scale: header line 14, END_VAR line 17, body line 18, END line 19.
    assert scale.body == Span(Position(18, 1), Position(19, 1))


def test_a_pou_without_declarations_starts_its_body_after_the_header() -> None:
    (ts,) = [p for p in parse_file("pump.st", PUMP_ST) if p.ref.pou == "TS_Pump"]
    assert ts.body == Span(Position(17, 1), Position(19, 1))


def test_missing_end_is_an_error() -> None:
    with pytest.raises(FakeFormatError, match="FB_X has no END_FUNCTION_BLOCK"):
        parse_file("x.st", "FUNCTION_BLOCK FB_X\nx := 1;\n")


def test_resolve_is_case_insensitive_and_exactly_one() -> None:
    project = FakeProject(
        {"a.st": "FUNCTION F : INT\nEND_FUNCTION\n", "b.st": "FUNCTION f : INT\nEND_FUNCTION\n"}
    )
    with pytest.raises(AmbiguousName):
        project.resolve("F")
    with pytest.raises(UnknownName):
        project.resolve("G")


def test_tests_and_baseline() -> None:
    lines = ["FUNCTION_BLOCK TS", "TEST T1 CHECKS a, b;", "TEST T2 CHECKS ;", "BASELINE FAIL;"]
    project = FakeProject({"t.st": "\n".join([*lines, "END_FUNCTION_BLOCK", ""])})
    assert project.tests_of("TS") == [("T1", ("a", "b")), ("T2", ())]
    assert project.baseline_fails("TS")


def test_load_and_working_copy_keep_bytes(tmp_path: Path) -> None:
    write_project(tmp_path / "user")
    project = FakeProject.load(tmp_path / "user" / "src")
    assert sorted(project.files) == ["conveyor.st", "pump.st"]
    assert project.files["conveyor.st"] == CONVEYOR_ST
    copy = project.working_copy(tmp_path / "copy")
    assert (tmp_path / "copy" / "conveyor.st").read_bytes() == CONVEYOR_ST.encode()
    assert copy.source_hash() == project.source_hash()
    with pytest.raises(FileNotFoundError):
        FakeProject.load(tmp_path / "missing")


def test_type_blocks_are_declarations_not_pous() -> None:
    text = "TYPE T_A :\r\n  INT;\r\nEND_TYPE\r\nFUNCTION F : INT\r\nEND_FUNCTION\r\n"
    project = FakeProject({"b.st": text, "a.st": "  type T_B :\n BOOL;\n  end_type (* x *)\n"})
    # in path order; a block ends at the end of its END_TYPE line (before the LF)
    assert project.declarations() == (
        "  type T_B :\n BOOL;\n  end_type (* x *)",
        "TYPE T_A :\r\n  INT;\r\nEND_TYPE\r",
    )
    assert [p.ref.pou for p in project.pous] == ["F"]
