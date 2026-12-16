"""plans/values.py: the quirks of the value column (plan §3.4).

Expected values are worked out by hand from the rules in the module docstring.
"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.plans import PlanFormatError, array_elements, normalize_value
from mt4plc.plans.values import MAX_ARRAY_ELEMENTS


@pytest.mark.parametrize(
    "text",
    ["TRUE", "FALSE", "5", "-32768", "-3.5", "0.25", "T#1s", "DWORD#16#00000001", "'F'", "'a, b'"],
)
def test_plain_values_are_kept(text: str) -> None:
    assert normalize_value(text) == text


def test_surrounding_whitespace_is_dropped() -> None:
    assert normalize_value("  TRUE\t") == "TRUE"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('"TRUE"', "TRUE"),
        ('" 12 "', "12"),
        ("\"'abc'\"", "'abc'"),
        ("'[1,2]'", "[1,2]"),
        ("\"'[1, 2]'\"", "[1,2]"),
        ('""x""', "x"),  # wrappers come off until none is left
        ('"', '"'),  # a lone quote is no wrapper
        ('""', ""),  # two quotes are a wrapper around nothing
        ("1]'", "1]'"),  # ends like '[...]' but does not start like it: no wrapper
        ("'[1]", "'[1]"),  # starts like it but does not end like it
        ("'[]'", "[]"),
        ("'abc'", "'abc'"),  # single quotes are a STRING literal, not a wrapper
    ],
)
def test_quoted_values(text: str, expected: str) -> None:
    assert normalize_value(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1e+38", "1.0E+38"),
        ("1E38", "1.0E38"),
        ("-5e-3", "-5.0E-3"),
        ("+2e10", "+2.0E10"),
        ("1.5e3", "1.5e3"),  # has a decimal point already
        ("1.0E+38", "1.0E+38"),
        ("e5", "e5"),  # no mantissa digits: not a number
        ("1e", "1e"),
    ],
)
def test_scientific_notation_gets_a_decimal_point(text: str, expected: str) -> None:
    assert normalize_value(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[1, 2, 3]", "[1,2,3]"),
        ("[ 1 ,2,  3 ]", "[1,2,3]"),
        ("[]", "[]"),
        ("[1,,2,]", "[1,2]"),  # empty items are skipped
        ("[3(0), 5]", "[0,0,0,5]"),
        ("[2(1, 2), 3]", "[1,2,1,2,3]"),
        ("[2(2(7))]", "[7,7,7,7]"),
        ("[0(9), 1]", "[1]"),
        ("[1e3, 2]", "[1.0E3,2]"),
        ("[[1, 2], 2([3])]", "[[1,2],[3],[3]]"),
        ("['a,b', 'c']", "['a,b','c']"),  # commas inside a string do not split
        ("['it$'s, ok', 2]", "['it$'s, ok',2]"),  # $' is an escaped quote
        ('["x,y", "z"]', '["x,y","z"]'),
        ("[f(1,2), 3]", "[f(1,2),3]"),  # a call keeps its commas
        ('"[1, 2]"', "[1,2]"),
        ("[5(), 1]", "[1]"),  # a repetition of nothing is nothing
        ("[X, Y]", "[X,Y]"),  # letters are neither quotes nor brackets
    ],
)
def test_arrays(text: str, expected: str) -> None:
    assert normalize_value(text) == expected


def test_array_elements() -> None:
    assert array_elements("[3(0), 5]") == ["0", "0", "0", "5"]
    assert array_elements("  [ a , b ] ") == ["a", "b"]
    assert array_elements("[]") == []
    assert array_elements("TRUE") is None
    assert array_elements("[1,2") is None
    assert array_elements("1,2]") is None


@pytest.mark.parametrize(
    ("text", "elements"),
    [
        ("[X, Y]", ["X", "Y"]),
        ("[a, b, c]", ["a", "b", "c"]),
        ("[[[1], 2], 3]", ["[[1],2]", "3"]),  # the comma after ``[1]`` is still two levels deep
        ("[(1, (2)), 3]", ["(1, (2))", "3"]),
        ("['$'', 1]", ["'$''", "1"]),  # ``$'`` is the escape, the next ``'`` ends the string
        ("['$$', 1]", ["'$$'", "1"]),  # ``$$`` is an escaped ``$``: the quote after it ends it
        ("[3()]", []),
    ],
)
def test_array_elements_are_cut_at_the_top_level_commas(text: str, elements: list[str]) -> None:
    assert array_elements(text) == elements


def test_an_array_that_is_too_large_is_refused() -> None:
    limit = MAX_ARRAY_ELEMENTS
    assert limit == 65_536
    assert len(array_elements(f"[{limit}(0)]") or []) == limit  # exactly at the limit
    with pytest.raises(PlanFormatError, match="more than 65536 elements"):
        normalize_value(f"[{limit + 1}(0)]")
    with pytest.raises(PlanFormatError, match="more than 65536 elements"):
        normalize_value(f"[1, {limit}(0)]")
    with pytest.raises(PlanFormatError, match="more than 65536 elements"):
        normalize_value("[257(256(2))]")
    with pytest.raises(PlanFormatError, match="more than 65536 elements"):
        normalize_value("[" + ",".join(["1"] * (limit + 1)) + "]")


_pieces = [
    "[",
    "]",
    "(",
    ")",
    ",",
    " ",
    "'",
    '"',
    "$",
    "1",
    "2",
    "e",
    "E",
    "+",
    "-",
    "3(",
    "T#",
    ".",
]


@given(st.lists(st.sampled_from(_pieces), max_size=14).map("".join))
def test_normalizing_is_idempotent(text: str) -> None:
    try:
        once = normalize_value(text)
    except PlanFormatError:
        return  # an array that is too large has no normal form
    assert normalize_value(once) == once
