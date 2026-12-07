"""mutation/ids.py: m_ + first 8 hex digits of sha256 over the compact JSON identity (plan §3.5)."""

from __future__ import annotations

import hashlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.model import Mutant, SourceRef
from mt4plc.mutation import IdCollision, check_unique, mutant_id
from mt4plc.mutation.ids import identity_key

REF = SourceRef("FB_Conveyor", "FB_Conveyor.fb.st")


def test_identity_key_is_compact_json_of_all_seven_fields() -> None:
    assert identity_key(REF, 12, 9, "ROR", ">", ">=") == (
        '["FB_Conveyor","FB_Conveyor.fb.st",null,12,9,"ROR",">",">="]'
    )
    child = SourceRef("FB_Valve", "FB_Valve.fb.st", "Open")
    assert identity_key(child, 1, 2, "AOR", "+", "-") == (
        '["FB_Valve","FB_Valve.fb.st","Open",1,2,"AOR","+","-"]'
    )
    assert identity_key(SourceRef("Fé", "é.st"), 1, 1, "AOR", "+", "-").startswith('["Fé","é.st"')


def test_mutant_id_by_hand() -> None:
    key = '["FB_Conveyor","FB_Conveyor.fb.st",null,12,9,"ROR",">",">="]'
    expected = "m_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:8]
    assert mutant_id(REF, 12, 9, "ROR", ">", ">=") == expected
    assert len(expected) == 10


@pytest.mark.parametrize(
    "changed",
    [
        (SourceRef("FB_Other", "FB_Conveyor.fb.st"), 12, 9, "ROR", ">", ">="),
        (SourceRef("FB_Conveyor", "x.st"), 12, 9, "ROR", ">", ">="),
        (SourceRef("FB_Conveyor", "FB_Conveyor.fb.st", "M"), 12, 9, "ROR", ">", ">="),
        (REF, 13, 9, "ROR", ">", ">="),
        (REF, 12, 10, "ROR", ">", ">="),
        (REF, 12, 9, "AOR", ">", ">="),
        (REF, 12, 9, "ROR", "<", ">="),
        (REF, 12, 9, "ROR", ">", "<="),
    ],
)
def test_every_identity_field_changes_the_id(
    changed: tuple[SourceRef, int, int, str, str, str],
) -> None:
    assert mutant_id(*changed) != mutant_id(REF, 12, 9, "ROR", ">", ">=")


@given(st.integers(1, 10_000), st.integers(1, 300))
def test_ids_are_deterministic(line: int, col: int) -> None:
    assert mutant_id(REF, line, col, "AOR", "+", "-") == mutant_id(REF, line, col, "AOR", "+", "-")


def _m(mid: str, line: int) -> Mutant:
    return Mutant(mid, REF, line, 1, "AOR", "+", "-")


def test_check_unique() -> None:
    check_unique([_m("m_1", 1), _m("m_2", 2), _m("m_1", 1)])  # same mutant twice is fine
    with pytest.raises(IdCollision, match="m_1 is shared by two different mutants"):
        check_unique([_m("m_1", 1), _m("m_1", 2)])


@pytest.mark.parametrize(
    "other",
    [
        Mutant("m_1", SourceRef("Other", "p.st"), 1, 1, "AOR", "+", "-"),
        Mutant("m_1", SourceRef("FB_Conveyor", "other.st"), 1, 1, "AOR", "+", "-"),
        Mutant("m_1", SourceRef("FB_Conveyor", "FB_Conveyor.fb.st", "M"), 1, 1, "AOR", "+", "-"),
        Mutant("m_1", REF, 2, 1, "AOR", "+", "-"),
        Mutant("m_1", REF, 1, 2, "AOR", "+", "-"),
        Mutant("m_1", REF, 1, 1, "ROR", "+", "-"),
        Mutant("m_1", REF, 1, 1, "AOR", "-", "-"),
        Mutant("m_1", REF, 1, 1, "AOR", "+", "*"),
    ],
    ids=["pou", "file", "child", "line", "col", "operator", "original", "replacement"],
)
def test_check_unique_compares_every_identity_field(other: Mutant) -> None:
    first = Mutant("m_1", REF, 1, 1, "AOR", "+", "-")
    with pytest.raises(IdCollision):
        check_unique([first, other])
