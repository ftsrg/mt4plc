"""plans/plan.py: the plain Koziolek CSV (testN, stateK, i|o, fb.var, value), ids, merge, origin."""

from __future__ import annotations

import hashlib

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.plans import (
    PlanFormatError,
    PlanRow,
    TestPlan,
    merge,
    parse_origin,
    read_csv,
    write_csv,
)

CSV = """\
test1, state1, i, FB_A.In1, 5
test1,state1,o,FB_A.Out1,TRUE

test2,state1,i,FB_A.In1,"1,5"
"""


def test_read_csv_strips_fields_skips_blank_lines_and_honours_quotes() -> None:
    assert read_csv(CSV) == (
        PlanRow("test1", "state1", "i", "FB_A.In1", "5"),
        PlanRow("test1", "state1", "o", "FB_A.Out1", "TRUE"),
        PlanRow("test2", "state1", "i", "FB_A.In1", "1,5"),
    )


def test_row_fb_and_var() -> None:
    row = PlanRow("test1", "state1", "i", "FB_A.st.x", "1")
    assert row.fb == "FB_A"
    assert row.var == "st.x"
    assert row.fields() == ("test1", "state1", "i", "FB_A.st.x", "1")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("test1,state1,i,FB_A.In1\n", "line 1: expected 5 fields, found 4"),
        ("\ntest1,state1,i,FB_A.In1,1,2\n", "line 2: expected 5 fields, found 6"),
        ("test1,state1,x,FB_A.In1,1\n", "direction must be 'i' or 'o', not 'x'"),
        ("test1,state1,I,FB_A.In1,1\n", "direction must be 'i' or 'o'"),
        ("test1,state1,i,In1,1\n", "variable 'In1' is not 'fb_name.var'"),
    ],
)
def test_read_csv_errors(text: str, message: str) -> None:
    with pytest.raises(PlanFormatError, match=message):
        read_csv(text)


def test_write_csv_is_headerless_with_lf() -> None:
    rows = (PlanRow("test1", "state1", "i", "FB_A.In1", "1,5"), PlanRow("t", "s", "o", "F.v", "x"))
    assert write_csv(rows) == 'test1,state1,i,FB_A.In1,"1,5"\nt,s,o,F.v,x\n'


def test_plan_id_hashes_the_normalized_rows() -> None:
    plan = TestPlan(read_csv(CSV))
    normalized = (
        'test1,state1,i,FB_A.In1,5\ntest1,state1,o,FB_A.Out1,TRUE\ntest2,state1,i,FB_A.In1,"1,5"\n'
    )
    expected = hashlib.sha256(normalized.encode()).hexdigest()
    assert plan.id == "sha256:" + expected
    assert plan.short_id == expected[:8]


def test_plan_id_ignores_whitespace_and_origin() -> None:
    a = TestPlan(read_csv("test1,state1,i,FB_A.In1,5\n"), origin={"source": "human"})
    b = TestPlan(
        read_csv(" test1 ,state1, i ,FB_A.In1 , 5 \n"), origin={"source": "llm", "model": "m"}
    )
    assert a.id == b.id
    assert TestPlan(read_csv("test1,state1,i,FB_A.In1,6\n")).id != a.id


def test_plan_cases_target_and_rows() -> None:
    plan = TestPlan(read_csv(CSV))
    assert plan.target == "FB_A"
    assert plan.cases == ("test1", "test2")
    assert plan.rows_of("test2") == (PlanRow("test2", "state1", "i", "FB_A.In1", "1,5"),)
    assert plan.origin == {"source": "human"}


def test_plan_needs_rows_of_one_fb() -> None:
    with pytest.raises(PlanFormatError, match=r"^a test plan needs at least one row$"):
        TestPlan(())
    # The message lists the FB names as the plan compares them: upper-cased.
    with pytest.raises(
        PlanFormatError, match=r"^a test plan covers one FB; found \['FB_A', 'FB_B'\]$"
    ):
        TestPlan(read_csv("t,s,i,FB_A.x,1\nt,s,i,fb_b.x,1\n"))
    # FB names are case-insensitive.
    assert TestPlan(read_csv("t,s,i,FB_A.x,1\nt,s,i,fb_a.y,1\n")).target == "FB_A"


def test_merge_deduplicates_rows() -> None:
    first = TestPlan(read_csv("test1,s1,i,FB_A.x,1\ntest1,s1,o,FB_A.y,2\n"))
    second = TestPlan(read_csv("test1,s1,o,FB_A.y,2\ntest2,s1,i,FB_A.x,3\n"))
    merged = merge(first, second)
    assert merged.rows == (
        PlanRow("test1", "s1", "i", "FB_A.x", "1"),
        PlanRow("test1", "s1", "o", "FB_A.y", "2"),
        PlanRow("test2", "s1", "i", "FB_A.x", "3"),
    )
    assert merged.origin == {"source": "human"}


def test_merge_deduplicates_rows_within_the_second_plan() -> None:
    first = TestPlan(read_csv("t1,s,i,FB_A.x,1\n"))
    second = TestPlan(read_csv("t2,s,i,FB_A.x,1\nt2,s,i,FB_A.x,1\n"))
    assert len(merge(first, second).rows) == 2


def test_merge_needs_the_same_fb() -> None:
    with pytest.raises(PlanFormatError, match="different FBs"):
        merge(TestPlan(read_csv("t,s,i,FB_A.x,1\n")), TestPlan(read_csv("t,s,i,FB_B.x,1\n")))
    merged = merge(TestPlan(read_csv("t,s,i,FB_A.x,1\n")), TestPlan(read_csv("t,s,i,fb_a.x,2\n")))
    assert len(merged.rows) == 2


@pytest.mark.parametrize(
    ("text", "origin"),
    [
        ("human", {"source": "human"}),
        ("llm:gpt-5.5", {"source": "llm", "model": "gpt-5.5"}),
        ("llm:gpt-5.5:enhanced", {"source": "llm", "model": "gpt-5.5", "prompt": "enhanced"}),
        ("plcverif", {"source": "plcverif"}),
        ("plcverif:job42", {"source": "plcverif", "job": "job42"}),
    ],
)
def test_parse_origin(text: str, origin: dict[str, str]) -> None:
    assert parse_origin(text) == origin


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("robot", "origin must start with one of llm, plcverif, human"),
        ("llm", "an llm origin needs a model"),
        ("llm::x", "an llm origin needs a model"),
        ("human:bob", "a human origin takes no detail"),
    ],
)
def test_parse_origin_errors(text: str, message: str) -> None:
    # The start of the message states the rule; the usage hint after it may change (TODO Q11).
    with pytest.raises(PlanFormatError, match=f"^{message}"):
        parse_origin(text)


_field = st.text(alphabet='ab1," ._', min_size=1, max_size=6).map(str.strip).filter(bool)
_rows = st.lists(
    st.builds(
        PlanRow,
        case=_field,
        state=_field,
        direction=st.sampled_from(["i", "o"]),
        variable=_field.map(lambda v: "FB_A." + v),
        value=_field,
    ),
    min_size=1,
    max_size=6,
).map(tuple)


@given(_rows)
def test_write_then_read_round_trips(rows: tuple[PlanRow, ...]) -> None:
    assert read_csv(write_csv(rows)) == rows


@given(_rows, _rows)
def test_merge_is_idempotent(a: tuple[PlanRow, ...], b: tuple[PlanRow, ...]) -> None:
    merged = merge(TestPlan(a), TestPlan(b))
    assert merge(merged, merged).rows == merged.rows
    assert merge(merged, TestPlan(b)).rows == merged.rows
