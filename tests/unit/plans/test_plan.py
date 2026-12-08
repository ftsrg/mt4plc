"""plans/plan.py: the Koziolek CSV (testN, stateK, i|o, fb.var, value), ids, merge, origin."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.plans import (
    PlanFormatError,
    PlanRow,
    TestPlan,
    merge,
    origin_text,
    parse_origin,
    read_csv,
    write_csv,
)

REFERENCE = Path(__file__).parents[2] / "fixtures" / "reference"
# The plan CSVs of the campaign (recorded): (file, FB, rows, cases), counted with grep/cut/sort.
CAMPAIGN_PLANS = [
    (
        "R1_g4ltl_ex4/G4LTL_Example_IndustrialAutomation_Example4_simple_passed.csv",
        "G4LTL_Example_IndustrialAutomation_Example4",
        48,
        8,
    ),
    ("R2_gen_bit/HUMAN_GEN_BIT_enhanced_passed.csv", "GEN_BIT", 868, 12),
    ("R3_ft_avg/human_plcbead_FT_AVG_enhanced_passed.csv", "FT_AVG", 250, 14),
    ("R4_gen_sin/HUMAN_GEN_SIN_simple_passed.csv", "GEN_SIN", 36, 6),
    ("R5_dec_to_hex/HUMAN_DEC_TO_HEX_simple_passed.csv", "DEC_TO_HEX", 34, 17),
]

CSV = """\
test1, state1, i, FB_A.In1, 5
test1,state1,o,FB_A.Out1,TRUE

test2,state1,i,FB_A.In1,"1,5"
"""


# ====================================================================== reading


def test_read_csv_strips_fields_skips_blank_lines_and_honours_quotes() -> None:
    assert read_csv(CSV) == (
        PlanRow("test1", "state1", "i", "FB_A.In1", "5"),
        PlanRow("test1", "state1", "o", "FB_A.Out1", "TRUE"),
        PlanRow("test2", "state1", "i", "FB_A.In1", "1,5"),
    )


def test_a_row_is_normalized_when_it_is_built() -> None:
    row = PlanRow(" test1 ", " s ", " i ", " FB_A.x ", ' "1e+5" ')
    assert row == PlanRow("test1", "s", "i", "FB_A.x", "1.0E+5")
    assert row.fields() == ("test1", "s", "i", "FB_A.x", "1.0E+5")
    assert row.body() == ("s", "i", "FB_A.x", "1.0E+5")


def test_row_fb_and_var() -> None:
    row = PlanRow("test1", "state1", "i", "FB_A.st.x", "1")
    assert row.fb == "FB_A"
    assert row.var == "st.x"


@pytest.mark.parametrize("variable", [".x", ".x.y", "FB_A.", "FB_A", ""])
def test_the_fb_is_the_part_before_the_first_dot_and_neither_part_is_empty(variable: str) -> None:
    with pytest.raises(PlanFormatError, match=r"is not 'fb_name.var'"):
        PlanRow("t", "s", "i", variable, "1")


def test_a_value_of_two_double_quotes_is_empty() -> None:
    with pytest.raises(PlanFormatError, match=r"^FB_A.x: the value is empty$"):
        PlanRow("t", "s", "i", "FB_A.x", '""')


def test_the_unquoted_array_is_one_value() -> None:
    # The LLM writes the array with commas and no quotes: the fifth and later fields are the value.
    text = "test1, state1, i, FB_A.Data, [1, 2, 3]\ntest1, state1, o, FB_A.Sum, 6\n"
    assert read_csv(text) == (
        PlanRow("test1", "state1", "i", "FB_A.Data", "[1,2,3]"),
        PlanRow("test1", "state1", "o", "FB_A.Sum", "6"),
    )


def test_a_string_value_keeps_its_comma_and_space() -> None:
    assert read_csv("t,s,o,FB_A.Name,'a, b'\n") == (PlanRow("t", "s", "o", "FB_A.Name", "'a, b'"),)


def test_repetition_scientific_and_quoted_values() -> None:
    text = 't,s,i,FB_A.Buf,"[3(0), 7]"\nt,s,i,FB_A.Big,1e+38\nt,s,o,FB_A.Ok,"TRUE"\n'
    assert [row.value for row in read_csv(text)] == ["[0,0,0,7]", "1.0E+38", "TRUE"]


def test_a_byte_order_mark_and_crlf_are_accepted() -> None:
    rows = read_csv("﻿t,s,i,FB_A.x,1\r\nt,s,o,FB_A.y,2\r\n")
    assert rows == (PlanRow("t", "s", "i", "FB_A.x", "1"), PlanRow("t", "s", "o", "FB_A.y", "2"))


def test_a_blank_line_made_of_spaces_and_commas_is_skipped() -> None:
    assert read_csv(" , ,\n\t\n") == ()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("test1,state1,i,FB_A.In1\n", "line 1: expected 5 fields, found 4"),
        ("\ntest1,state1,i\n", "line 2: expected 5 fields, found 3"),
        ("test1,state1,x,FB_A.In1,1\n", "line 1: direction must be 'i' or 'o', not 'x'"),
        ("test1,state1,I,FB_A.In1,1\n", "direction must be 'i' or 'o'"),
        ("test1,state1,i,In1,1\n", "line 1: variable 'In1' is not 'fb_name.var'"),
        ("test1,state1,i,.In1,1\n", "variable '.In1' is not 'fb_name.var'"),
        ("test1,state1,i,FB_A.,1\n", "variable 'FB_A.' is not 'fb_name.var'"),
        ("a,b,i,FB_A.x,1\n,s,i,FB_A.x,1\n", "line 2: the test case name is empty"),
        ("t,s,i,FB_A.x,\n", r"line 1: FB_A\.x: the value is empty"),
        ("t,s,i,FB_A.x,[65537(0)]\n", "line 1: an array of more than 65536 elements"),
    ],
)
def test_read_csv_errors(text: str, message: str) -> None:
    with pytest.raises(PlanFormatError, match=message):
        read_csv(text)


def test_the_line_number_of_an_error_follows_a_multi_line_quoted_value() -> None:
    with pytest.raises(PlanFormatError, match="line 3: direction"):
        read_csv('t,s,i,FB_A.x,"a\nb"\nt,s,z,FB_A.x,1\n')


@pytest.mark.parametrize(("name", "fb", "rows", "cases"), CAMPAIGN_PLANS)
def test_the_campaign_plans_read(name: str, fb: str, rows: int, cases: int) -> None:
    text = (REFERENCE / name).read_text(encoding="utf-8")
    plan = TestPlan(read_csv(text))
    assert plan.target == fb
    assert len(plan.rows) == rows
    assert len(plan.cases) == cases
    assert read_csv(write_csv(plan.rows)) == plan.rows


def test_a_campaign_plan_row_by_row() -> None:
    # R5's first two lines, copied by hand from the recorded file.
    text = (REFERENCE / CAMPAIGN_PLANS[4][0]).read_text(encoding="utf-8")
    rows = read_csv(text)
    assert rows[:2] == (
        PlanRow("test0", "----", "i", "DEC_TO_HEX.DecimalValue", "0"),
        PlanRow("test0", "----", "o", "DEC_TO_HEX.HexString", "'0'"),
    )
    # R2 spells a typed hex literal and R4 a time literal; both stay as written.
    r2 = read_csv((REFERENCE / CAMPAIGN_PLANS[1][0]).read_text(encoding="utf-8"))
    assert r2[0] == PlanRow("test0", "state0", "i", "GEN_BIT.IN0", "DWORD#16#00000001")
    r4 = read_csv((REFERENCE / CAMPAIGN_PLANS[3][0]).read_text(encoding="utf-8"))
    assert r4[0] == PlanRow("test0", "----", "i", "GEN_SIN.PT", "T#0s")


# ====================================================================== writing


def test_write_csv_is_headerless_with_lf() -> None:
    rows = (PlanRow("test1", "state1", "i", "FB_A.In1", "1,5"), PlanRow("t", "s", "o", "F.v", "x"))
    assert write_csv(rows) == 'test1,state1,i,FB_A.In1,"1,5"\nt,s,o,F.v,x\n'


def test_write_csv_of_nothing_is_empty() -> None:
    assert write_csv(()) == ""


def test_an_array_is_written_in_one_quoted_field() -> None:
    rows = read_csv("t,s,i,FB_A.d,[1, 2, 2(3)]\n")
    assert write_csv(rows) == 't,s,i,FB_A.d,"[1,2,3,3]"\n'


# ====================================================================== the plan


def test_plan_id_hashes_the_normalized_rows() -> None:
    plan = TestPlan(read_csv(CSV))
    normalized = (
        'test1,state1,i,FB_A.In1,5\ntest1,state1,o,FB_A.Out1,TRUE\ntest2,state1,i,FB_A.In1,"1,5"\n'
    )
    expected = hashlib.sha256(normalized.encode()).hexdigest()
    assert plan.id == "sha256:" + expected
    assert plan.short_id == expected[:8]


def test_plan_id_ignores_whitespace_spelling_and_origin() -> None:
    a = TestPlan(read_csv("test1,state1,i,FB_A.In1,5\ntest1,state1,i,FB_A.D,[0,0,7]\n"))
    b = TestPlan(
        read_csv(" test1 ,state1, i ,FB_A.In1 , 5 \ntest1,state1,i,FB_A.D,'[2(0), 7]'\n"),
        origin={"source": "llm", "model": "m"},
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


# ====================================================================== merge


def _plan(text: str) -> TestPlan:
    return TestPlan(read_csv(text))


def test_merge_drops_a_case_with_the_same_rows_under_another_name() -> None:
    first = _plan("test1,s1,i,FB_A.x,1\ntest1,s1,o,FB_A.y,2\n")
    second = _plan("other,s1,i,FB_A.x,1\nother,s1,o,FB_A.y,2\ntest2,s1,i,FB_A.x,3\n")
    merged = merge(first, second)
    assert merged.rows == (
        PlanRow("test1", "s1", "i", "FB_A.x", "1"),
        PlanRow("test1", "s1", "o", "FB_A.y", "2"),
        PlanRow("test2", "s1", "i", "FB_A.x", "3"),
    )
    assert merged.cases == ("test1", "test2")


def test_merge_keeps_cases_that_share_only_some_rows() -> None:
    first = _plan("t1,s1,i,FB_A.x,1\nt1,s1,o,FB_A.y,2\n")
    second = _plan("t2,s1,i,FB_A.x,1\n")  # a prefix of t1: a different case
    assert len(merge(first, second).cases) == 2


def test_merge_compares_the_rows_in_order() -> None:
    first = _plan("t1,s1,i,FB_A.x,1\nt1,s1,i,FB_A.z,2\n")
    second = _plan("t2,s1,i,FB_A.z,2\nt2,s1,i,FB_A.x,1\n")
    assert merge(first, second).cases == ("t1", "t2")


@pytest.mark.parametrize(
    "other",
    [
        "t2,s2,i,FB_A.x,1\n",  # the state
        "t2,s1,o,FB_A.x,1\n",  # the direction
        "t2,s1,i,FB_A.y,1\n",  # the variable
        "t2,s1,i,FB_A.x,2\n",  # the value
        "t2,s1,i,fb_a.x,1\n",  # the FB spelled differently: still a different row
    ],
)
def test_merge_keeps_a_case_that_differs_in_any_column(other: str) -> None:
    assert len(merge(_plan("t1,s1,i,FB_A.x,1\n"), _plan(other)).cases) == 2


def test_merge_drops_duplicate_cases_inside_one_plan_and_keeps_the_first() -> None:
    plan = _plan("a,s,i,FB_A.x,1\nb,s,i,FB_A.x,1\nc,s,i,FB_A.x,2\n")
    merged = merge(plan, plan)
    assert merged.cases == ("a", "c")


def test_merge_groups_the_rows_of_a_case_that_is_split_in_the_file() -> None:
    first = _plan("a,s1,i,FB_A.x,1\nb,s1,i,FB_A.x,2\na,s2,i,FB_A.x,3\n")
    merged = merge(first, _plan("c,s1,i,FB_A.x,9\n"))
    assert [(r.case, r.state) for r in merged.rows] == [
        ("a", "s1"),
        ("a", "s2"),
        ("b", "s1"),
        ("c", "s1"),
    ]


def test_merge_renames_a_case_whose_name_is_taken_by_a_different_case() -> None:
    first = _plan("test0,s,i,FB_A.x,1\ntest1,s,i,FB_A.x,2\n")
    second = _plan("test0,s,i,FB_A.x,3\ntest1,s,i,FB_A.x,4\nlogin,s,i,FB_A.x,5\n")
    merged = merge(first, second)
    # test0 -> the first free test<N> (test2), then test1 -> test3.
    assert merged.cases == ("test0", "test1", "test2", "test3", "login")
    assert [r.value for r in merged.rows] == ["1", "2", "3", "4", "5"]
    third = _plan("login,s,i,FB_A.x,6\n")
    assert merge(merged, third).cases[-1] == "login0"


def test_a_renamed_case_never_takes_the_name_of_a_later_kept_case() -> None:
    # B's test1 clashes with A's test1 and is renamed; B's own test0 keeps its name, so the
    # renamed case must not become test0: it takes the first name no input case has (test2).
    a = _plan("test1,s,i,FB_A.x,1\n")
    b = _plan("test1,s,i,FB_A.x,2\ntest0,s,i,FB_A.x,3\n")
    merged = merge(a, b)
    assert merged.cases == ("test1", "test2", "test0")
    assert [r.value for r in merged.rows] == ["1", "2", "3"]


def test_a_unique_case_of_a_later_plan_is_not_renamed() -> None:
    # C's test1 clashes with nothing that is kept: B's test0 is renamed, test1 is not.
    a = _plan("test0,s,i,FB_A.x,1\n")
    b = _plan("test0,s,i,FB_A.x,2\n")
    c = _plan("test1,s,i,FB_A.x,3\n")
    merged = merge(a, b, c)
    assert merged.cases == ("test0", "test2", "test1")
    assert [r.value for r in merged.rows] == ["1", "2", "3"]


def test_a_renamed_case_keeps_its_name_when_it_does_not_end_in_digits() -> None:
    # Only a trailing number is swapped: caseX has none, so it becomes caseX0.
    first = _plan("caseX,s,i,FB_A.x,1\n")
    second = _plan("caseX,s,i,FB_A.x,2\n")
    assert merge(first, second).cases == ("caseX", "caseX0")


def test_merge_of_three_plans_and_the_origin_names_them() -> None:
    a, b, c = (_plan(f"t,s,i,FB_A.x,{n}\n") for n in (1, 2, 3))
    merged = merge(a, b, c)
    assert len(merged.cases) == 3
    assert merged.origin == {"source": "merge", "plans": f"{a.id},{b.id},{c.id}"}
    assert parse_origin(origin_text(merged.origin)) == merged.origin


def test_the_merge_origin_lists_a_plan_once() -> None:
    a = _plan("t,s,i,FB_A.x,1\n")
    assert merge(a, a).origin == {"source": "merge", "plans": a.id}


def test_merge_needs_the_same_fb() -> None:
    with pytest.raises(
        PlanFormatError, match=r"cannot merge plans for different FBs \(FB_A, FB_B\)"
    ):
        merge(_plan("t,s,i,FB_A.x,1\n"), _plan("t,s,i,FB_B.x,1\n"))
    with pytest.raises(PlanFormatError, match="different FBs"):
        merge(_plan("t,s,i,FB_A.x,1\n"), _plan("t,s,i,FB_A.x,2\n"), _plan("t,s,i,FB_C.x,1\n"))
    merged = merge(_plan("t,s,i,FB_A.x,1\n"), _plan("t,s,i,fb_a.x,2\n"))
    assert len(merged.cases) == 2


def test_merge_of_the_campaign_plans_with_themselves_changes_nothing() -> None:
    text = (REFERENCE / CAMPAIGN_PLANS[0][0]).read_text(encoding="utf-8")
    plan = _plan(text)
    merged = merge(plan, plan)
    assert merged.rows == plan.rows
    assert merged.id == plan.id


# ====================================================================== origin


@pytest.mark.parametrize(
    ("text", "origin"),
    [
        ("human", {"source": "human"}),
        ("llm:gpt-5.5", {"source": "llm", "model": "gpt-5.5"}),
        ("llm:gpt-5.5:enhanced", {"source": "llm", "model": "gpt-5.5", "prompt": "enhanced"}),
        ("plcverif", {"source": "plcverif"}),
        ("plcverif:job42", {"source": "plcverif", "job": "job42"}),
        ("merge:sha256:" + "a" * 64, {"source": "merge", "plans": "sha256:" + "a" * 64}),
        (
            f"merge:sha256:{'a' * 64},sha256:{'b' * 64}",
            {"source": "merge", "plans": f"sha256:{'a' * 64},sha256:{'b' * 64}"},
        ),
    ],
)
def test_parse_origin_and_back(text: str, origin: dict[str, str]) -> None:
    assert parse_origin(text) == origin
    assert origin_text(origin) == text


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("robot", "origin must start with one of llm, plcverif, human, merge"),
        ("llm", "an llm origin needs a model"),
        ("llm::x", "an llm origin needs a model"),
        ("human:bob", "a human origin takes no detail"),
        ("merge", "a merge origin lists plan ids"),
        ("merge:abc", "a merge origin lists plan ids"),
        (f"merge:sha256:{'a' * 64},", "a merge origin lists plan ids"),
        (f"merge:sha256:{'A' * 64}", "a merge origin lists plan ids"),
        (f"merge:sha256:{'a' * 63}", "a merge origin lists plan ids"),
        (f"merge:xsha256:{'a' * 64}", "a merge origin lists plan ids"),
        (f"merge:sha256:{'a' * 64}x", "a merge origin lists plan ids"),
    ],
)
def test_parse_origin_errors(text: str, message: str) -> None:
    # The start of the message states the rule; the usage hint after it may change (TODO Q11).
    with pytest.raises(PlanFormatError, match=f"^{message}"):
        parse_origin(text)


# ====================================================================== properties

_alphabet = "ab1,\" ._[](),'$eE+-#"
_field = st.text(alphabet=_alphabet, min_size=1, max_size=8)
_raw_row = st.tuples(
    _field,
    _field,
    st.sampled_from(["i", "o"]),
    _field.map(lambda v: "FB_A." + v),
    _field,
)


def _rows(raw: list[tuple[str, str, str, str, str]]) -> tuple[PlanRow, ...] | None:
    try:
        return tuple(PlanRow(*fields) for fields in raw)
    except PlanFormatError:
        return None  # an empty case name or value after stripping: not a row


@given(st.lists(_raw_row, min_size=1, max_size=6))
def test_write_then_read_round_trips(raw: list[tuple[str, str, str, str, str]]) -> None:
    rows = _rows(raw)
    if rows is None:
        return
    text = write_csv(rows)
    assert read_csv(text) == rows
    assert write_csv(read_csv(text)) == text


@given(st.lists(_raw_row, min_size=1, max_size=5))
def test_merge_is_idempotent(raw: list[tuple[str, str, str, str, str]]) -> None:
    rows = _rows(raw)
    if rows is None:
        return
    plan = TestPlan(rows)
    merged = merge(plan, plan)
    assert merge(merged, merged).rows == merged.rows
    assert merge(merged, plan).rows == merged.rows
    assert len({tuple(r.body() for r in merged.rows_of(c)) for c in merged.cases}) == len(
        merged.cases
    )  # no two cases of the merged plan have the same rows
