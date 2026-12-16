"""platforms/codesys/counit.py: CoUnit ST text from grouped test data (clean-room tests).

Written from docs/contracts/counit.md only. Expected values come from

* the contract's rules (worked out by hand in each test, the derivation is written next to it),
* the recorded campaign suites and methods of R1-R5 (tests/fixtures/reference; CRLF there, LF here),
* Hypothesis invariants that the contract states.

The fixtures have no in-out variable and no array input; those branches are derived by hand.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys.counit import (
    format_iec_literal,
    generate_test_method_st,
    infer_type,
    sanitize_iec_identifier,
    sanitize_test_method_name,
    suite_fb_st,
)

REFERENCE = Path(__file__).parents[3] / "fixtures" / "reference"
APP = "Application.iecapp^"

type State = dict[str, list[tuple[str, str]]]
type Test = dict[str, State]
type Tests = dict[str, Test]

HEADER = (
    "METHOD {n}\nVAR_INPUT\nEND_VAR\n\nCoUnit.TEST('{n}');\n\n"
    "sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);\n"
)
FOOTER = "\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n"

# ------------------------------------------------------------------------------------------------
# sanitize_iec_identifier
# ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("abc", "abc"),
        ("Abc_9", "Abc_9"),
        ("3x", "var_3x"),  # contract example
        ("", "var_"),  # contract example
        ("a b", "a_b"),  # other characters become _
        ("st.x", "st_x"),
        ("x-1", "x_1"),
        ("a__b", "a_b"),  # runs of _ collapse
        ("a . b", "a_b"),  # ' ', '.', ' ' -> ___ -> _
        ("_a_", "a"),  # leading and trailing _ go
        ("__a__b__", "a_b"),
        ("___", "var_"),  # all underscores -> empty -> var_
        ("!!", "var_"),  # all other characters -> empty -> var_
        ("_1", "var_1"),  # strip first, then the digit check
        ("1", "var_1"),
        ("aäb", "a_b"),  # non-ASCII letters are 'other characters'
        ("ä", "var_"),
    ],
)
def test_sanitize_identifier_examples(name: str, expected: str) -> None:
    assert sanitize_iec_identifier(name) == expected


@given(st.text())
def test_sanitize_identifier_is_always_a_valid_identifier(name: str) -> None:
    result = sanitize_iec_identifier(name)
    assert re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", result)  # never empty, never starts with a digit
    assert "__" not in result
    if result != "var_":
        assert not result.endswith("_")


@given(st.from_regex(r"[A-Za-z][A-Za-z0-9]{0,20}", fullmatch=True))
def test_sanitize_identifier_keeps_alphanumeric_names(name: str) -> None:
    assert sanitize_iec_identifier(name) == name


@given(st.from_regex(r"[A-Za-z0-9_]{0,10}", fullmatch=True))
def test_sanitize_identifier_ignores_surrounding_other_characters(core: str) -> None:
    # "!" and "?" become "_", which joins the underscore run at the end and is then trimmed
    assert sanitize_iec_identifier("!" + core + "?") == sanitize_iec_identifier(core)


# ------------------------------------------------------------------------------------------------
# sanitize_test_method_name
# ------------------------------------------------------------------------------------------------


def test_method_name_is_md5_prefix_of_the_example() -> None:
    expected = "m_" + hashlib.md5(b"test0").hexdigest()[:8]  # contract example
    assert sanitize_test_method_name("test0") == expected


@given(st.text())
def test_method_name_is_md5_prefix_of_utf8(name: str) -> None:
    expected = "m_" + hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
    result = sanitize_test_method_name(name)
    assert result == expected
    assert re.fullmatch(r"m_[0-9a-f]{8}", result)
    assert sanitize_test_method_name(name) == result  # deterministic


def test_method_name_of_non_ascii_text_uses_utf8() -> None:
    assert sanitize_test_method_name("ä€") == "m_" + hashlib.md5("ä€".encode()).hexdigest()[:8]


# ------------------------------------------------------------------------------------------------
# infer_type
# ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("TRUE", "BOOL"),
        ("FALSE", "BOOL"),
        ("  TRUE  ", "BOOL"),  # stripped first
        ("T#1s", "TIME"),
        ("TIME#5ms", "TIME"),
        ("T#1.5s", "TIME"),  # TIME is checked before '.'
        ("16#FF", "DWORD"),
        ("0X1F", "DWORD"),
        ("STRING_TO_DWORD('x')", "DWORD"),
        ("STRING_TO_WORD('x')", "WORD"),
        ("STRING_TO_BYTE('x')", "BYTE"),
        ("1.5", "REAL"),
        ("-0.25", "REAL"),
        ("1.0E+38", "REAL"),
        ("'a.b'", "REAL"),  # '.' is checked before the quote rule (table order)
        ("[1.0,2.0]", "REAL"),  # '.' is checked before '['
        ("[1,2,3]", "ARRAY"),
        ("'abc'", "STRING"),
        ('"abc"', "STRING"),
        ("''", "STRING"),
        ("42", "INT"),
        ("-5", "INT"),
        ("0", "INT"),
        ("abc", "INT"),  # anything else
        ("", "INT"),
        ("DWORD#16#00000001", "INT"),  # none of the rules in the table matches it
    ],
)
def test_infer_type_table(value: str, expected: str) -> None:
    assert infer_type(value) == expected


@given(st.integers())
def test_infer_type_of_integers_is_int(n: int) -> None:
    assert infer_type(str(n)) == "INT"


@given(st.integers(min_value=0, max_value=10**6), st.integers(min_value=0, max_value=999))
def test_infer_type_of_decimals_is_real(whole: int, frac: int) -> None:
    assert infer_type(f"{whole}.{frac}") == "REAL"
    assert infer_type(f"-{whole}.{frac}") == "REAL"


@given(
    st.text(alphabet=" \t", max_size=3),
    st.sampled_from(["TRUE", "T#1s", "[1,2]", "7", "1.5", "'a'"]),
)
def test_infer_type_strips_whitespace(pad: str, value: str) -> None:
    assert infer_type(pad + value + pad) == infer_type(value)


# ------------------------------------------------------------------------------------------------
# format_iec_literal
# ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "target", "expected"),
    [
        # plain values are unchanged (stripped)
        ("5", None, "5"),
        ("  5  ", "INT", "5"),
        ("-5.0", "REAL", "-5.0"),
        ("TRUE", "BOOL", "TRUE"),
        ("1.0E+38", "REAL", "1.0E+38"),
        ("DWORD#16#00000001", "DWORD", "DWORD#16#00000001"),
        ("[1,2,3]", "ARRAY [0..2] OF INT", "[1,2,3]"),
        ("T#1s", "TIME", "T#1s"),
        ("anything", "SOMETYPE", "anything"),  # unknown type: no rule applies
        # rule 1: wrapping quotes are removed
        ('"[1,2]"', None, "[1,2]"),  # inside starts with [
        ("'[1,2]'", "INT", "[1,2]"),
        ("'1,2'", "ARRAY [0..1] OF INT", "1,2"),  # target starts with ARRAY
        ('"TRUE"', "BOOL", "TRUE"),
        ("'false'", None, "false"),  # any case, the case is kept
        ('"T#1s"', None, "T#1s"),  # contains #
        ("'DWORD#16#0000000F'", "DWORD", "DWORD#16#0000000F"),
        ('"5"', "INT", "5"),  # an integer
        ("'-5'", None, "-5"),
        ('"  7 "', None, "7"),  # the inside is stripped before the test
        # ... otherwise the quotes stay
        ("'abc'", None, "'abc'"),
        ('"abc"', "INT", '"abc"'),
        ('"1.5"', "REAL", '"1.5"'),  # not an integer
        ('"-"', None, '"-"'),
        # ... and never for STRING / WSTRING (any case)
        ("'5'", "STRING", "'5'"),
        ('"5"', "WSTRING", '"5"'),
        ('"5"', "wstring", '"5"'),
        ("'TRUE'", "wstring", "'TRUE'"),
        # rule 2: hex
        ("0x1F", "DWORD", "16#1F"),
        ("0XaB", "WORD", "16#aB"),  # any case of x and of the digits
        ("[0x1,0x2]", "ARRAY [0..1] OF INT", "[16#1,16#2]"),  # every occurrence
        ("0xFFFF", None, "16#FFFF"),
        ("0xZZ", None, "0xZZ"),  # no hex digits after 0x
        # rule 3: time
        ("5", "TIME", "T#5"),
        ("1s", "TIME", "T#1s"),
        ("t#1s", "TIME", "t#1s"),  # any case
        ("TIME#1s", "TIME", "TIME#1s"),
        ("time#1s", "TIME", "time#1s"),
        ("1s", None, "1s"),  # only for the target type TIME
        ("1s", "INT", "1s"),
        # rule 4: string
        ("abc", "STRING", "'abc'"),
        ("'abc'", "STRING", "'abc'"),
        ('"abc"', "STRING", "'abc'"),  # re-wrapped
        ("", "STRING", "''"),
        ("a'b", "STRING", "'a'b'"),  # only a value wrapped at both ends counts as wrapped
        ("abc", "WSTRING", "abc"),  # not for WSTRING
        ("'abc'", "WSTRING", "'abc'"),
        ('"abc"', "WSTRING", '"abc"'),
        (" abc ", "STRING", "'abc'"),  # stripped first
        ("0", "STRING", "'0'"),
        ("'0'", "STRING", "'0'"),
    ],
)
def test_format_literal_rules(value: str, target: str | None, expected: str) -> None:
    assert format_iec_literal(value, target) == expected


def test_format_literal_target_type_defaults_to_none() -> None:
    assert format_iec_literal("5") == "5"
    assert format_iec_literal("0x10") == "16#10"
    assert format_iec_literal('"[1]"') == "[1]"


_PLAIN = st.from_regex(r"[A-Za-z0-9_+.#-]{1,12}", fullmatch=True).filter(
    lambda s: "x" not in s.lower() and not s.upper().startswith(("T#", "TIME#"))
)


@given(
    _PLAIN, st.sampled_from([None, "INT", "REAL", "BOOL", "DWORD", "FOO", "ARRAY [0..3] OF INT"])
)
def test_format_literal_leaves_plain_values_alone(value: str, target: str | None) -> None:
    assert format_iec_literal(value, target) == value
    assert format_iec_literal(f"  {value}\t", target) == value


@given(
    st.integers(),
    st.sampled_from([None, "INT", "DINT", "LREAL", "BOOL", "DWORD"]),
    st.sampled_from(["'", '"']),
)
def test_format_literal_unquotes_integers(n: int, target: str | None, quote: str) -> None:
    assert format_iec_literal(f"{quote}{n}{quote}", target) == str(n)
    assert format_iec_literal(str(n), target) == str(n)


@given(st.from_regex(r"[a-wyzA-WYZ ]{1,10}", fullmatch=True))
def test_format_literal_for_string_always_wraps_in_single_quotes(text: str) -> None:
    body = text.strip()
    assert format_iec_literal(text, "STRING") == f"'{body}'"
    assert format_iec_literal(f"'{body}'", "STRING") == f"'{body}'"
    assert format_iec_literal(f'"{body}"', "STRING") == f"'{body}'"


@given(st.lists(st.from_regex(r"[0-9a-fA-F]{1,8}", fullmatch=True), min_size=1, max_size=4))
def test_format_literal_hex_in_arrays(digits: list[str]) -> None:
    src = "[" + ",".join("0x" + d for d in digits) + "]"
    assert format_iec_literal(src, None) == "[" + ",".join("16#" + d for d in digits) + "]"


# ------------------------------------------------------------------------------------------------
# generate_test_method_st: hand-worked cases
# ------------------------------------------------------------------------------------------------


def test_method_single_state_exact_text() -> None:
    # single state "----": no header, messages '<name> failed for <var>'; BOOL/INT from var_types
    states: Test = {"----": {"i": [("a", "1")], "o": [("q", "TRUE")]}}
    got = generate_test_method_st("TestX", states, {"A": "INT", "Q": "BOOL"}, set())
    assert got == (
        HEADER.format(n="TestX")
        + "// Arrange: Inputs\nsut.a := 1;\n\n// Act\nsut();\n\n"
        + "// Assert: Outputs\nAssertEquals_BOOL(TRUE, sut.q, 'TestX failed for q');\n"
        + FOOTER
    )


@pytest.mark.parametrize("single", ["----", "state0", "0"])
def test_method_single_state_names_have_no_header(single: str) -> None:
    states: Test = {single: {"i": [("a", "1")], "o": [("q", "2")]}}
    got = generate_test_method_st("T", states, {}, set())
    assert "Cycle" not in got
    assert "failed for q');" in got
    assert "[" + single + "]" not in got
    assert "'T failed for q'" in got


@pytest.mark.parametrize("name", ["state1", "1", "a", "none", "state00x"])
def test_method_one_state_with_other_name_gets_a_header(name: str) -> None:
    states: Test = {name: {"i": [("a", "1")], "o": [("q", "2")]}}
    got = generate_test_method_st("T", states, {}, set())
    assert f"\n\n// --- Cycle 0 ({name}) ---\n// Arrange: Inputs\n" in got
    assert f"'T [{name}] failed for q'" in got


def test_method_multi_state_exact_text() -> None:
    # two states; "state10" sorts after "state2" (integer, not text order); the input order of the
    # dict is state10, state2.
    states: Test = {
        "state10": {"i": [("a", "10")], "o": [("q", "FALSE")]},
        "state2": {"i": [("a", "2")], "o": [("q", "TRUE")]},
    }
    got = generate_test_method_st("T", states, {"A": "INT", "Q": "BOOL"}, set())
    assert got == (
        HEADER.format(n="T")
        + "\n// --- Cycle 0 (state2) ---\n"
        + "// Arrange: Inputs\nsut.a := 2;\n\n// Act\nsut();\n\n"
        + "// Assert: Outputs\nAssertEquals_BOOL(TRUE, sut.q, 'T [state2] failed for q');\n"
        + "\n// --- Cycle 1 (state10) ---\n"
        + "// Arrange: Inputs\nsut.a := 10;\n\n// Act\nsut();\n\n"
        + "// Assert: Outputs\nAssertEquals_BOOL(FALSE, sut.q, 'T [state10] failed for q');\n"
        + FOOTER
    )


def test_method_state_order_ties_and_digit_extraction() -> None:
    # digits of the name, concatenated: "a1b0" -> 10, "state9" -> 9, "x" and "y" -> 0 (tie: input
    # order), "state007" -> 7.
    names = ["a1b0", "state9", "y", "x", "state007"]
    states: Test = {n: {"i": [], "o": [("q", "1")]} for n in names}
    got = generate_test_method_st("T", states, {}, set())
    order = re.findall(r"// --- Cycle (\d+) \((.*?)\) ---", got)
    assert order == [("0", "y"), ("1", "x"), ("2", "state007"), ("3", "state9"), ("4", "a1b0")]


def test_method_two_states_named_like_single_are_not_single() -> None:
    states: Test = {"----": {"i": [], "o": [("q", "1")]}, "state0": {"i": [], "o": [("q", "2")]}}
    got = generate_test_method_st("T", states, {}, set())
    assert got.count("// --- Cycle") == 2
    assert "'T [----] failed for q'" in got
    assert "'T [state0] failed for q'" in got


def test_method_no_states_is_still_a_method() -> None:
    got = generate_test_method_st("T", {}, {}, set())
    assert got.startswith(HEADER.format(n="T"))
    assert got.endswith("CoUnit.TEST_FINISHED();\n\nEND_METHOD\n")


def test_method_empty_state_lists() -> None:
    got = generate_test_method_st("T", {"----": {"i": [], "o": []}}, {}, set())
    assert "// Arrange: Inputs\n" in got
    assert "\n// Act\nsut();\n" in got
    assert "// Assert: Outputs\n" in got
    assert "sut." not in got.replace("sut.FB_Init", "")
    assert "AssertEquals" not in got


def test_method_input_literals_use_the_declared_type() -> None:
    # TIME gets T#, STRING gets quotes, hex gets 16#; var_types are looked up by upper-case name
    states: Test = {
        "----": {
            "i": [("pt", "1s"), ("txt", "abc"), ("h", "0x1F"), ("free", "0x10"), ("n", '"5"')],
            "o": [],
        }
    }
    types = {"PT": "TIME", "TXT": "STRING", "H": "DWORD", "N": "INT"}
    got = generate_test_method_st("T", states, types, set())
    assert "sut.pt := T#1s;\n" in got
    assert "sut.txt := 'abc';\n" in got
    assert "sut.h := 16#1F;\n" in got
    assert "sut.free := 16#10;\n" in got  # no declared type: no type rule
    assert "sut.n := 5;\n" in got


def test_method_variable_with_dots_and_mixed_case() -> None:
    # var_types key is VAR.upper(); the text keeps the variable as written
    states: Test = {"----": {"i": [("St.x", "1.5")], "o": [("St.y", "2.5")]}}
    got = generate_test_method_st("T", states, {"ST.X": "REAL", "ST.Y": "REAL"}, set())
    assert "sut.St.x := 1.5;\n" in got
    assert "AssertEquals_REAL(2.5, sut.St.y, 0.0001, 'T failed for St.y');\n" in got


@pytest.mark.parametrize(
    ("declared", "value", "line"),
    [
        ("BOOL", "TRUE", "AssertEquals_BOOL(TRUE, sut.v, 'T failed for v');"),
        ("INT", "7", "AssertEquals_INT(7, sut.v, 'T failed for v');"),
        ("REAL", "1.5", "AssertEquals_REAL(1.5, sut.v, 0.0001, 'T failed for v');"),
        ("LREAL", "1.5", "AssertEquals_LREAL(1.5, sut.v, 0.0001, 'T failed for v');"),
        ("Real", "1.5", "AssertEquals_REAL(1.5, sut.v, 0.0001, 'T failed for v');"),  # upper-cased
        ("TIME", "1s", "AssertEquals_TIME(T#1s, sut.v, 'T failed for v');"),
        ("STRING", "abc", "AssertEquals_STRING('abc', sut.v, 'T failed for v');"),
        # the text before the first '(' is the type, so STRING(80) is STRING (and a STRING literal)
        ("STRING(80)", "abc", "AssertEquals_STRING('abc', sut.v, 'T failed for v');"),
        ("  STRING (80)", "'abc'", "AssertEquals_STRING('abc', sut.v, 'T failed for v');"),
        ("ARRAY [0..2] OF INT", "[1,2,3]", "AssertEquals_ARRAY([1,2,3], sut.v, 'T failed for v');"),
        (
            "ARRAY [0..2] OF STRING(10)",
            "[1,2,3]",
            "AssertEquals_ARRAY([1,2,3], sut.v, 'T failed for v');",
        ),
        ("DWORD", "0x1F", "AssertEquals_DWORD(16#1F, sut.v, 'T failed for v');"),
        ("MYTYPE", "x", "AssertEquals_MYTYPE(x, sut.v, 'T failed for v');"),  # unknown: as it is
    ],
)
def test_method_assertion_for_declared_type(declared: str, value: str, line: str) -> None:
    got = generate_test_method_st(
        "T", {"----": {"i": [], "o": [("v", value)]}}, {"V": declared}, set()
    )
    assert f"// Assert: Outputs\n{line}\n" in got


@pytest.mark.parametrize(
    ("value", "line"),
    [
        # no declared type: infer_type of the value
        ("TRUE", "AssertEquals_BOOL(TRUE, sut.v, 'T failed for v');"),
        ("T#2s", "AssertEquals_TIME(T#2s, sut.v, 'T failed for v');"),
        ("16#FF", "AssertEquals_DWORD(16#FF, sut.v, 'T failed for v');"),
        ("0x10", "AssertEquals_DWORD(16#10, sut.v, 'T failed for v');"),
        ("1.5", "AssertEquals_REAL(1.5, sut.v, 0.0001, 'T failed for v');"),
        ("[1,2]", "AssertEquals_ARRAY([1,2], sut.v, 'T failed for v');"),
        ("'x'", "AssertEquals_STRING('x', sut.v, 'T failed for v');"),
        ("-3", "AssertEquals_INT(-3, sut.v, 'T failed for v');"),
        ("weird", "AssertEquals_INT(weird, sut.v, 'T failed for v');"),
    ],
)
def test_method_assertion_for_undeclared_variable(value: str, line: str) -> None:
    got = generate_test_method_st(
        "T", {"----": {"i": [], "o": [("v", value)]}}, {"OTHER": "BOOL"}, set()
    )
    assert f"// Assert: Outputs\n{line}\n" in got


def test_method_assertions_keep_the_order_of_the_outputs() -> None:
    states: Test = {"----": {"i": [], "o": [("c", "1"), ("a", "2"), ("b", "3")]}}
    got = generate_test_method_st("T", states, {}, set())
    assert re.findall(r"sut\.(\w),", got) == ["c", "a", "b"]


# ---- in-out variables (not in any fixture): derived by hand from the contract ----


def test_method_in_out_variables_are_arguments() -> None:
    # in_out_vars = {IO, AA, ZZ}; the state sets io (an input). io is not assigned but passed as
    # `io := <v>` with <v> = sanitize("io_T") = "io_T" (state "----": no suffix). The other
    # in-out variables are passed as `<NAME> := <NAME>_T`, sorted (AA before ZZ), after io.
    states: Test = {"----": {"i": [("io", "5"), ("b", "2")], "o": [("b", "2")]}}
    got = generate_test_method_st("T", states, {"IO": "INT", "B": "INT"}, {"IO", "ZZ", "AA"})
    assert got == (
        HEADER.format(n="T")
        + "// Arrange: Inputs\nsut.b := 2;\n\n// Act\n"
        + "sut(io := io_T, AA := AA_T, ZZ := ZZ_T);\n\n"
        + "// Assert: Outputs\nAssertEquals_INT(2, sut.b, 'T failed for b');\n"
        + FOOTER
    )


def test_method_in_out_variable_not_set_is_still_passed() -> None:
    # no input at all: every in-out variable is passed, sorted by upper-case name
    states: Test = {"----": {"i": [], "o": [("q", "TRUE")]}}
    got = generate_test_method_st("T", states, {"Q": "BOOL"}, {"ZED", "ALPHA", "MID"})
    assert "\nsut(ALPHA := ALPHA_T, MID := MID_T, ZED := ZED_T);\n" in got
    assert "sut.ZED" not in got.replace("sut.ZED :=", "")


def test_method_in_out_names_use_upper_case_even_for_the_unset_ones() -> None:
    # the set one keeps the case of the state's variable name, the others the case of in_out_vars
    states: Test = {"----": {"i": [("Io", "1")], "o": []}}
    got = generate_test_method_st("T", states, {}, {"IO", "OTHER"})
    assert "\nsut(Io := Io_T, OTHER := OTHER_T);\n" in got


def test_method_in_out_value_suffix_and_state_names() -> None:
    # v = sanitize(f"{var}_{name}{suffix}"). Two states: suffix is _<state name>; the ones named
    # "none" or "" get no suffix. A single state named "state0" still gets "_state0".
    states: Test = {
        "state1": {"i": [("io", "1")], "o": []},
        "state2": {"i": [], "o": []},
    }
    got = generate_test_method_st("T", states, {}, {"IO"})
    assert "\nsut(io := io_T_state1);\n" in got
    assert "\nsut(IO := IO_T_state2);\n" in got

    single0: Test = {"state0": {"i": [("io", "1")], "o": []}}
    assert "\nsut(io := io_T_state0);\n" in generate_test_method_st("T", single0, {}, {"IO"})

    for no_suffix in ("none", ""):
        # digits: none -> 0; two states with the same weight 0 keep input order
        states2: Test = {
            no_suffix: {"i": [("io", "1")], "o": []},
            "state5": {"i": [("io", "2")], "o": []},
        }
        text = generate_test_method_st("T", states2, {}, {"IO"})
        assert "\nsut(io := io_T);\n" in text
        assert "\nsut(io := io_T_state5);\n" in text


def test_method_variable_name_is_sanitized_in_the_suite_variable() -> None:
    # <v> = sanitize("st.x_T.1") ... dots and spaces become _, name "T.1" -> "T_1"
    states: Test = {"----": {"i": [("st.x", "[1,2]")], "o": []}}
    got = generate_test_method_st("T.1", states, {}, set())
    assert "sut.st.x := st_x_T_1;\n" in got


# ---- array inputs (not in any fixture) ----


def test_method_array_input_is_assigned_from_a_suite_variable() -> None:
    # literal starts with "[": `sut.<var> := <v>;` with <v> = sanitize("arr_T") = "arr_T"
    states: Test = {"----": {"i": [("arr", "[1,2,3]"), ("n", "4")], "o": []}}
    got = generate_test_method_st("T", states, {"ARR": "ARRAY [0..2] OF INT", "N": "INT"}, set())
    assert "// Arrange: Inputs\nsut.arr := arr_T;\nsut.n := 4;\n" in got
    assert "[1,2,3]" not in got


def test_method_array_input_with_suffix_in_a_multi_state_test() -> None:
    states: Test = {"s1": {"i": [("arr", "[1]")], "o": []}, "s2": {"i": [("arr", "[2]")], "o": []}}
    got = generate_test_method_st("T", states, {}, set())
    assert "sut.arr := arr_T_s1;\n" in got
    assert "sut.arr := arr_T_s2;\n" in got


def test_method_array_input_with_no_suffix_for_none_state() -> None:
    states: Test = {"none": {"i": [("arr", "[1]")], "o": []}, "state3": {"i": [], "o": []}}
    got = generate_test_method_st("T", states, {}, set())
    assert "sut.arr := arr_T;\n" in got


def test_method_in_out_array_is_passed_not_assigned() -> None:
    states: Test = {"----": {"i": [("arr", "[1,2]")], "o": []}}
    got = generate_test_method_st("T", states, {"ARR": "ARRAY [0..1] OF INT"}, {"ARR"})
    assert "\nsut(arr := arr_T);\n" in got
    assert "sut.arr :=" not in got


def test_method_array_output() -> None:
    states: Test = {"----": {"i": [], "o": [("arr", "[1,2]")]}}
    got = generate_test_method_st("T", states, {"ARR": "ARRAY [0..1] OF INT"}, set())
    assert "AssertEquals_ARRAY([1,2], sut.arr, 'T failed for arr');\n" in got


# ---- Hypothesis: structure of a generated method ----

_NAMES = st.from_regex(r"[a-z][a-z0-9]{0,5}", fullmatch=True)


@settings(deadline=None)
@given(
    st.lists(st.integers(min_value=0, max_value=99), min_size=2, max_size=6, unique=True),
    st.lists(_NAMES, min_size=0, max_size=4, unique=True),
    st.lists(_NAMES, min_size=0, max_size=4, unique=True),
)
def test_method_structure_invariants(nums: list[int], ins: list[str], outs: list[str]) -> None:
    states: Test = {
        f"state{n}": {"i": [(v, str(n)) for v in ins], "o": [(v, "TRUE") for v in outs]}
        for n in nums
    }
    got = generate_test_method_st("TName", states, {}, set())
    assert got.startswith(HEADER.format(n="TName"))
    assert got.endswith("\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n")
    cycles = re.findall(r"// --- Cycle (\d+) \(state(\d+)\) ---", got)
    assert [int(n) for _, n in cycles] == sorted(nums)  # sorted by the integer of the digits
    assert [int(i) for i, _ in cycles] == list(range(len(nums)))  # index counts from 0
    assert got.count("sut();") == len(nums)
    assert got.count("AssertEquals_BOOL(") == len(nums) * len(outs)
    assert got.count("\n// Arrange: Inputs\n") == len(nums)
    assert got.count("\n// Assert: Outputs\n") == len(nums)
    for n in nums:
        for v in ins:
            assert f"sut.{v} := {n};\n" in got
        for v in outs:
            assert f"'TName [state{n}] failed for {v}'" in got


@settings(deadline=None)
@given(st.lists(st.integers(min_value=0, max_value=50), min_size=1, max_size=5, unique=True))
def test_method_declared_in_out_names_always_appear_in_the_call(nums: list[int]) -> None:
    in_out = {"IO_A", "IO_B"}
    states: Test = {f"state{n}": {"i": [], "o": []} for n in nums}
    got = generate_test_method_st("T", states, {}, in_out)
    for n in nums:
        suffix = (
            f"_state{n}"  # also for a single "state0": only ----, empty and none have no suffix
        )
        assert f"sut(IO_A := IO_A_T{suffix}, IO_B := IO_B_T{suffix});" in got


# ------------------------------------------------------------------------------------------------
# suite_fb_st: hand-worked cases
# ------------------------------------------------------------------------------------------------


def _suite(name: str, sut: str, decls: list[str], calls: list[str]) -> str:
    body = "\t" + "\n\t".join(decls) + "\n" if decls else ""
    return (
        f"FUNCTION_BLOCK {name} EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n\tsut: {sut};\nEND_VAR\n"
        f"VAR_OUTPUT\nEND_VAR\nVAR\n{body}END_VAR\n\n"
        + "".join(f"{c}();\n" for c in calls)
        + "\nEND_FUNCTION_BLOCK\n"
    )


def test_suite_without_declarations() -> None:
    tests: Tests = {
        "Test0": {"----": {"i": [("a", "1")], "o": [("q", "2")]}},
        "Test2": {"----": {"i": [], "o": []}},
        "Test1": {"----": {"i": [], "o": []}},
    }
    got = suite_fb_st("S_Tests", "S", tests, {}, set())
    assert got == _suite("S_Tests", "S", [], ["Test0", "Test2", "Test1"])  # order of the dict


def test_suite_with_in_out_and_array_declarations() -> None:
    # One test "T", one state "----" (no suffix). In the order of the contract's rules:
    #   io  (in-out input, declared INT)              -> io_T : INT := 5;
    #   arr (array input, declared ARRAY [0..1])      -> arr_T : ARRAY [0..1] OF INT := [1,2];
    #   in-out not set: ZZ (IO is set), declared DINT  -> ZZ_T : DINT;
    tests: Tests = {"T": {"----": {"i": [("io", "5"), ("arr", "[1,2]")], "o": []}}}
    types = {"IO": "INT", "ARR": "ARRAY [0..1] OF INT", "ZZ": "DINT"}
    got = suite_fb_st("S_Tests", "S", tests, types, {"IO", "ZZ"})
    assert got == _suite(
        "S_Tests",
        "S",
        ["io_T : INT := 5;", "arr_T : ARRAY [0..1] OF INT := [1,2];", "ZZ_T : DINT;"],
        ["T"],
    )


def test_suite_undeclared_types_default() -> None:
    # in-out without declared type -> INT; array without declared type -> ARRAY [0..99] OF INT;
    # unset in-out without declared type -> INT
    tests: Tests = {"T": {"----": {"i": [("io", "5"), ("arr", "[1,2]")], "o": []}}}
    got = suite_fb_st("S", "X", tests, {}, {"IO", "UNSET"})
    assert got == _suite(
        "S",
        "X",
        ["io_T : INT := 5;", "arr_T : ARRAY [0..99] OF INT := [1,2];", "UNSET_T : INT;"],
        ["T"],
    )


def test_suite_in_out_literal_uses_the_declared_type() -> None:
    tests: Tests = {"T": {"----": {"i": [("io", "1s"), ("h", "0x1F")], "o": []}}}
    got = suite_fb_st("S", "X", tests, {"IO": "TIME", "H": "DWORD"}, {"IO", "H"})
    assert "\tio_T : TIME := T#1s;\n\th_T : DWORD := 16#1F;\n" in got


def test_suite_unset_in_out_are_sorted_and_per_state() -> None:
    # two states "state1", "state2" (suffix _state1/_state2); no inputs; unset in-out B, A sorted
    # A, B. States are taken in the order of the dict: state1 first then state2.
    tests: Tests = {"T": {"state1": {"i": [], "o": []}, "state2": {"i": [], "o": []}}}
    got = suite_fb_st("S", "X", tests, {"A": "BOOL"}, {"B", "A"})
    assert got == _suite(
        "S",
        "X",
        ["A_T_state1 : BOOL;", "B_T_state1 : INT;", "A_T_state2 : BOOL;", "B_T_state2 : INT;"],
        ["T"],
    )


def test_suite_declarations_follow_test_then_state_order_of_the_dicts() -> None:
    tests: Tests = {
        "T2": {"----": {"i": [("arr", "[2]")], "o": []}},
        "T1": {"----": {"i": [("arr", "[1]")], "o": []}},
    }
    got = suite_fb_st("S", "X", tests, {"ARR": "ARRAY [0..0] OF INT"}, set())
    assert got == _suite(
        "S",
        "X",
        ["arr_T2 : ARRAY [0..0] OF INT := [2];", "arr_T1 : ARRAY [0..0] OF INT := [1];"],
        ["T2", "T1"],
    )


def test_suite_declarations_have_no_duplicates() -> None:
    # "----" and "none" both have no suffix, so both states declare arr_T once
    tests: Tests = {
        "T": {
            "----": {"i": [("arr", "[1,2]")], "o": []},
            "none": {"i": [("arr", "[1,2]")], "o": []},
        }
    }
    got = suite_fb_st("S", "X", tests, {}, set())
    assert got.count("arr_T :") == 1
    assert got == _suite("S", "X", ["arr_T : ARRAY [0..99] OF INT := [1,2];"], ["T"])


def test_suite_in_out_array_declared_once() -> None:
    # an in-out array input matches both declaration rules; the text is the same -> once
    tests: Tests = {"T": {"----": {"i": [("arr", "[1,2]")], "o": []}}}
    got = suite_fb_st("S", "X", tests, {"ARR": "ARRAY [0..1] OF INT"}, {"ARR"})
    assert got.count("arr_T") == 1
    assert "\tarr_T : ARRAY [0..1] OF INT := [1,2];\n" in got


def test_suite_matches_the_method_arguments() -> None:
    # every variable the method uses as a suite variable is declared in the suite
    states: Test = {
        "state1": {"i": [("io", "1"), ("arr", "[1]")], "o": []},
        "state2": {"i": [("arr", "[2]")], "o": []},
    }
    types = {"IO": "INT", "ARR": "ARRAY [0..0] OF INT", "ZZ": "INT"}
    in_out = {"IO", "ZZ"}
    suite = suite_fb_st("S", "X", {"T": states}, types, in_out)
    method = generate_test_method_st("T", states, types, in_out)
    used = set(re.findall(r":= (\w+)[,;)]", method)) - {"FALSE"}
    declared = set(re.findall(r"^\t(\w+) :", suite, re.MULTILINE))
    assert (
        used
        == declared
        == {
            "io_T_state1",
            "arr_T_state1",
            "ZZ_T_state1",
            "arr_T_state2",
            "IO_T_state2",
            "ZZ_T_state2",
        }
    )


def test_suite_empty_tests_has_no_calls() -> None:
    got = suite_fb_st("S", "X", {}, {}, set())
    assert got.startswith(
        "FUNCTION_BLOCK S EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n\tsut: X;\nEND_VAR\n"
    )
    assert got.endswith("END_FUNCTION_BLOCK\n")
    assert "();" not in got
    assert "VAR\nEND_VAR\n" in got


@given(st.lists(_NAMES, min_size=0, max_size=8, unique=True))
def test_suite_calls_every_test_once_in_order(names: list[str]) -> None:
    tests: Tests = {n: {"----": {"i": [], "o": []}} for n in names}
    got = suite_fb_st("Suite", "Fb", tests, {}, set())
    assert got.startswith("FUNCTION_BLOCK Suite EXTENDS CoUnit.FB_TestSuite\n")
    assert "\n\tsut: Fb;\n" in got
    assert got.endswith("\n\nEND_FUNCTION_BLOCK\n")
    assert re.findall(r"^(\w+)\(\);$", got, re.MULTILINE) == names


# ------------------------------------------------------------------------------------------------
# The recorded campaign suites and methods (R1-R5)
# ------------------------------------------------------------------------------------------------

# (fixture folder, FB under test); the plan is the *_passed.csv of the folder
PROJECTS = [
    ("R1_g4ltl_ex4", "G4LTL_Example_IndustrialAutomation_Example4"),
    ("R2_gen_bit", "GEN_BIT"),
    ("R3_ft_avg", "FT_AVG"),
    ("R4_gen_sin", "GEN_SIN"),
    ("R5_dec_to_hex", "DEC_TO_HEX"),
]


def _app(folder: str) -> Path:
    return next((REFERENCE / folder).glob("*.fbsdev")) / APP


def _lf(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def _plan(folder: str) -> Tests:
    """The plan CSV as Tests: TestN, the CSV's state names, variable names after the first dot."""
    csv_file = next((REFERENCE / folder).glob("*_passed.csv"))
    tests: Tests = {}
    for raw in csv_file.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        test, state, kind, target, value = (p.strip() for p in raw.split(",", 4))
        assert test.startswith("test")
        name = "Test" + test[4:]
        var = target.split(".", 1)[1]
        states: Test = tests.setdefault(name, {})
        entry = states.setdefault(state, {"i": [], "o": []})
        entry[kind].append((var, value))
    return tests


def _declarations(fb_text: str) -> tuple[dict[str, str], set[str]]:
    """var_types (upper-case name -> type text) and the VAR_IN_OUT names from the FB declaration."""
    text = re.sub(r"\(\*.*?\*\)", "", fb_text, flags=re.DOTALL)
    var_types: dict[str, str] = {}
    in_out: set[str] = set()
    for section in re.finditer(
        r"^\s*(VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR)\b[^\n]*\n(.*?)^\s*END_VAR",
        text,
        re.DOTALL | re.MULTILINE,
    ):
        for raw_decl in section.group(2).split(";"):
            decl = raw_decl.strip()
            if ":" not in decl:
                continue
            names, rest = decl.split(":", 1)
            type_text = rest.split(":=", 1)[0].strip()
            for name in names.split(","):
                var_types[name.strip().upper()] = type_text
                if section.group(1) == "VAR_IN_OUT":
                    in_out.add(name.strip().upper())
    return var_types, in_out


@pytest.mark.parametrize(("folder", "fb"), PROJECTS)
def test_recorded_methods(folder: str, fb: str) -> None:
    app = _app(folder)
    tests = _plan(folder)
    var_types, in_out = _declarations(_lf(app / f"{fb}.fb.st"))
    assert in_out == set()  # the contract: no fixture has an in-out variable
    recorded = sorted(p.name for p in (app / f"{fb}_Tests.fb.st^").glob("*.meth.st"))
    assert recorded == sorted(f"{n}.meth.st" for n in tests)  # the plan and the recording agree
    for name, states in tests.items():
        expected = _lf(app / f"{fb}_Tests.fb.st^" / f"{name}.meth.st")
        assert generate_test_method_st(name, states, var_types, in_out) == expected, name


@pytest.mark.parametrize(("folder", "fb"), PROJECTS)
def test_recorded_suite(folder: str, fb: str) -> None:
    app = _app(folder)
    tests = _plan(folder)
    var_types, in_out = _declarations(_lf(app / f"{fb}.fb.st"))
    expected = _lf(app / f"{fb}_Tests.fb.st")
    assert suite_fb_st(f"{fb}_Tests", fb, tests, var_types, in_out) == expected


@pytest.mark.parametrize(("folder", "fb"), PROJECTS)
def test_recorded_output_is_lf_only(folder: str, fb: str) -> None:
    tests = _plan(folder)
    var_types, in_out = _declarations(_lf(_app(folder) / f"{fb}.fb.st"))
    assert "\r" not in suite_fb_st(f"{fb}_Tests", fb, tests, var_types, in_out)
    for name, states in tests.items():
        assert "\r" not in generate_test_method_st(name, states, var_types, in_out)


def test_recorded_fixtures_cover_every_outcome_class() -> None:
    # sanity of the harness: the fixtures really have what the contract says they exercise
    r1 = _plan("R1_g4ltl_ex4")
    assert all(list(s) == ["----"] for s in r1.values())  # single state "----"
    r2 = _plan("R2_gen_bit")
    assert any(len(s) > 1 and "state0" in s for s in r2.values())  # states state0, state1, ...
    r3 = _plan("R3_ft_avg")
    assert any(len(s) > 2 for s in r3.values())  # many states
    r5 = _plan("R5_dec_to_hex")
    assert any(v.startswith("'") for s in r5.values() for st_ in s.values() for _, v in st_["o"])


# ------------------------------------------------------------------------------------------------
# Contract section "Edge cases" E1-E16 (answers of the triage). Tests with "quirk" in the name pin
# behaviour the contract marks "quirk (kept, copy-first)": it looks like a campaign accident and is
# listed for review, so a change of these tests is a decision, not a fix.
# ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "target", "expected"),
    [
        # E1: every target-type comparison is on the upper-cased text
        ('"5"', "string", "'5'"),  # contract example: no unwrapping, then rule 4 re-wraps
        ('"5"', "String", "'5'"),
        ('"5"', "wstring", '"5"'),  # rule 1 skipped, rule 4 does not apply to WSTRING
        ("'1,2'", "array [0..1] of int", "1,2"),  # ARRAY prefix, rule 1
        ("5", "time", "T#5"),  # rule 3
        ("5", "Time", "T#5"),
        ("abc", "string", "'abc'"),  # rule 4
    ],
)
def test_e1_target_type_is_compared_upper_cased(value: str, target: str, expected: str) -> None:
    assert format_iec_literal(value, target) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("true", "BOOL"),
        ("False", "BOOL"),
        ("t#1s", "TIME"),
        ("time#1s", "TIME"),
        ("Time#2ms", "TIME"),
        ("0x1F", "DWORD"),
        ("16#ff", "DWORD"),
        ("string_to_dword(x)", "DWORD"),
        ("string_to_word(x)", "WORD"),
        ("string_to_byte(x)", "BYTE"),
    ],
)
def test_e2_infer_type_is_case_insensitive(value: str, expected: str) -> None:
    assert infer_type(value) == expected


@pytest.mark.parametrize("value", ["DWORD#16#00000001", "WORD#16#0001", "INT#5", "LREAL#1"])
def test_e3_quirk_typed_literals_are_not_recognized_by_infer_type(value: str) -> None:
    # E3: starts with none of the listed prefixes, no '.', '[' or quote, not all digits -> INT
    assert infer_type(value) == "INT"


def test_e3_quirk_undeclared_typed_hex_output_is_asserted_as_int() -> None:
    states: Test = {"----": {"i": [], "o": [("v", "DWORD#16#00000001")]}}
    got = generate_test_method_st("T", states, {}, set())
    assert "AssertEquals_INT(DWORD#16#00000001, sut.v, 'T failed for v');\n" in got


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # E4: STRING(80) is neither STRING nor WSTRING: rule 1 applies, rule 4 does not
        ("'abc'", "'abc'"),
        ('"abc"', '"abc"'),  # double quotes are not turned into single ones
        ("abc", "abc"),  # not wrapped
        ("'5'", "5"),  # an integer inside quotes is unwrapped
    ],
)
def test_e4_quirk_input_with_a_declared_string_length(value: str, expected: str) -> None:
    assert format_iec_literal(value, "STRING(80)") == expected


def test_e4_quirk_input_path_keeps_the_length_output_path_cuts_it() -> None:
    types = {"V": "STRING(80)"}
    in_states: Test = {"----": {"i": [("v", "'5'"), ("w", "abc")], "o": []}}
    got_in = generate_test_method_st("T", in_states, {"V": "STRING(80)", "W": "STRING(80)"}, set())
    assert "sut.v := 5;\n" in got_in  # input: the raw type text, so not a string literal
    assert "sut.w := abc;\n" in got_in
    out_states: Test = {"----": {"i": [], "o": [("v", "abc")]}}
    got_out = generate_test_method_st("T", out_states, types, set())
    assert "AssertEquals_STRING('abc', sut.v, 'T failed for v');\n" in got_out  # cut at '('


@pytest.mark.parametrize(
    ("value", "target", "expected"),
    [
        ("'0x10'", "STRING", "'16#10'"),
        ("'0x10'", None, "'16#10'"),
        ("100x1F", None, "1016#1F"),  # no word boundary in the pattern
    ],
)
def test_e5_quirk_hex_is_rewritten_inside_strings(
    value: str, target: str | None, expected: str
) -> None:
    assert format_iec_literal(value, target) == expected


@pytest.mark.parametrize(
    ("value", "target", "expected"),
    [
        ('"0x1F"', "DWORD", '"16#1F"'),  # quotes first: no '#' and not an integer, so they stay
        ("'0x1F'", "DWORD", "'16#1F'"),
        ("'0x1F'", None, "'16#1F'"),
    ],
)
def test_e6_quirk_quotes_are_decided_before_hex(
    value: str, target: str | None, expected: str
) -> None:
    assert format_iec_literal(value, target) == expected


def test_e7_method_without_states() -> None:
    got = generate_test_method_st("X", {}, {}, set())
    assert got == (
        "METHOD X\nVAR_INPUT\nEND_VAR\n\nCoUnit.TEST('X');\n\n"
        "sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);\n\n"
        "CoUnit.TEST_FINISHED();\n\nEND_METHOD\n"
    )


def test_e7_single_state_without_inputs_or_outputs() -> None:
    got = generate_test_method_st("X", {"----": {"i": [], "o": []}}, {}, set())
    assert got == (
        HEADER.format(n="X")
        + "// Arrange: Inputs\n\n// Act\nsut();\n\n// Assert: Outputs\n"
        + "\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n"
    )


def test_e7_multi_state_block_without_inputs_or_outputs() -> None:
    got = generate_test_method_st("X", {"state1": {"i": [], "o": []}}, {}, set())
    assert got == (
        "METHOD X\nVAR_INPUT\nEND_VAR\n\nCoUnit.TEST('X');\n\n"
        "sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);\n"
        "\n// --- Cycle 0 (state1) ---\n"
        "// Arrange: Inputs\n\n// Act\nsut();\n\n// Assert: Outputs\n"
        "\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n"
    )


def test_e7_suite_without_tests() -> None:
    assert suite_fb_st("S", "T", {}, {}, set()) == (
        "FUNCTION_BLOCK S EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n\tsut: T;\nEND_VAR\n"
        "VAR_OUTPUT\nEND_VAR\nVAR\nEND_VAR\n\n\nEND_FUNCTION_BLOCK\n"
    )


def test_e8_quirk_declaration_order_interleaves_inputs_then_unset_in_out() -> None:
    # contract example: inputs b=[1], A=5, c=[2]; in-out {A, Z, M}; T1 / state1
    tests: Tests = {
        "T1": {"state1": {"i": [("b", "[1]"), ("A", "5"), ("c", "[2]")], "o": []}},
    }
    got = suite_fb_st("S", "X", tests, {"A": "INT", "Z": "BOOL"}, {"A", "Z", "M"})
    assert got == _suite(
        "S",
        "X",
        [
            "b_T1_state1 : ARRAY [0..99] OF INT := [1];",
            "A_T1_state1 : INT := 5;",
            "c_T1_state1 : ARRAY [0..99] OF INT := [2];",
            "M_T1_state1 : INT;",
            "Z_T1_state1 : BOOL;",
        ],
        ["T1"],
    )


def test_e8_quirk_same_in_out_set_twice_with_different_values_declares_the_name_twice() -> None:
    tests: Tests = {"T1": {"state1": {"i": [("A", "5"), ("A", "6")], "o": []}}}
    got = suite_fb_st("S", "X", tests, {"A": "INT"}, {"A"})
    assert got == _suite("S", "X", ["A_T1_state1 : INT := 5;", "A_T1_state1 : INT := 6;"], ["T1"])


def test_e8_identical_declaration_lines_are_removed() -> None:
    tests: Tests = {"T1": {"state1": {"i": [("A", "5"), ("A", "5")], "o": []}}}
    got = suite_fb_st("S", "X", tests, {"A": "INT"}, {"A"})
    assert got == _suite("S", "X", ["A_T1_state1 : INT := 5;"], ["T1"])


def test_e9_quirk_in_out_wins_over_array_without_a_declared_type() -> None:
    states: Test = {"s1": {"i": [("a", "[1,2]")], "o": []}}
    method = generate_test_method_st("T1", states, {}, {"A"})
    assert "\nsut(a := a_T1_s1);\n" in method  # passed, nothing assigned
    assert "sut.a :=" not in method
    # the default is INT, not ARRAY [0..99] OF INT: an array literal in an INT variable
    assert suite_fb_st("S", "X", {"T1": states}, {}, {"A"}) == _suite(
        "S", "X", ["a_T1_s1 : INT := [1,2];"], ["T1"]
    )


def test_e9_in_out_array_with_declared_type_uses_it() -> None:
    states: Test = {"s1": {"i": [("a", "[1,2]")], "o": []}}
    got = suite_fb_st("S", "X", {"T1": states}, {"A": "ARRAY [0..1] OF INT"}, {"A"})
    assert got == _suite("S", "X", ["a_T1_s1 : ARRAY [0..1] OF INT := [1,2];"], ["T1"])


def test_e10_array_test_looks_at_the_formatted_literal() -> None:
    # "' [1,2]'" (quoted, no type) is unwrapped to "[1,2]": an array input from a suite variable
    states: Test = {"----": {"i": [("a", "' [1,2]'")], "o": []}}
    method = generate_test_method_st("T", states, {}, set())
    assert "sut.a := a_T;\n" in method
    suite = suite_fb_st("S", "X", {"T": states}, {}, set())
    assert suite == _suite("S", "X", ["a_T : ARRAY [0..99] OF INT := [1,2];"], ["T"])


def test_e10_string_target_is_not_unwrapped_so_not_an_array() -> None:
    states: Test = {"----": {"i": [("a", "'[1,2]'")], "o": []}}
    method = generate_test_method_st("T", states, {"A": "STRING"}, set())
    assert "sut.a := '[1,2]';\n" in method
    assert suite_fb_st("S", "X", {"T": states}, {"A": "STRING"}, set()) == _suite(
        "S", "X", [], ["T"]
    )


@pytest.mark.parametrize(
    ("value", "target", "expected"),
    [
        ("'", None, "'"),
        ('"', None, '"'),
        ("'", "INT", "'"),
        ("'", "ARRAY [0..1] OF INT", ""),  # the one exception: empty text
        ("'", "STRING", "'"),
        ('"', "STRING", "''"),  # re-wrapped: empty inside
    ],
)
def test_e11_quirk_a_lone_quote_counts_as_wrapped(
    value: str, target: str | None, expected: str
) -> None:
    assert format_iec_literal(value, target) == expected


def test_e11_quirk_infer_type_of_a_lone_quote_is_string() -> None:
    assert infer_type("'") == "STRING"


@pytest.mark.parametrize("target", ["STRING", "string", "String", "WSTRING", "wstring"])
@pytest.mark.parametrize("value", ["' 5 '", "'5'", '"5"', "'TRUE'", "'T#1s'", "'[1,2]'"])
def test_e12_string_targets_are_never_unwrapped(value: str, target: str) -> None:
    got = format_iec_literal(value, target)
    if target.upper() == "WSTRING":
        assert got == value  # rule 4 does not apply either
    else:
        # rule 4: a value wrapped in "..." is re-wrapped in '...'; the inside is untouched
        assert got == "'" + value[1:-1] + "'"
        assert got[1:-1] == value[1:-1]


def test_e12_contract_examples() -> None:
    assert format_iec_literal("' 5 '", "STRING") == "' 5 '"
    assert format_iec_literal("' 5 '", "string") == "' 5 '"
    assert format_iec_literal("' 5 '", None) == "5"  # for comparison


@pytest.mark.parametrize(("value"), ['"12', "'12", '12"', "12'", '"abc', "'TRUE", 'TRUE"'])
@pytest.mark.parametrize("target", [None, "INT", "BOOL"])
def test_e13_rule_1_needs_the_same_quote_at_both_ends(value: str, target: str | None) -> None:
    assert format_iec_literal(value, target) == value


def test_e13_mixed_quotes_are_not_wrapped() -> None:
    assert format_iec_literal("'12\"", None) == "'12\""
    assert format_iec_literal("\"12'", None) == "\"12'"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("'--5'", "--5"),
        ('"---7"', "---7"),
        ("'-5'", "-5"),
        ("'X12'", "'X12'"),
        ("'-'", "'-'"),
        ("'--'", "'--'"),
        ("'1-2'", "'1-2'"),  # lstrip only removes leading '-'
        ("'5-'", "'5-'"),
        ("'1.5'", "'1.5'"),
        ("''", "''"),  # empty inside is not an integer
    ],
)
def test_e14_integer_test_is_lstrip_minus_then_digits(value: str, expected: str) -> None:
    assert format_iec_literal(value, None) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("'abc", "''abc'"),
        ("abc'", "'abc''"),
        ('"abc', "'\"abc'"),
        ('abc"', "'abc\"'"),
        ("'a'b", "''a'b'"),
        ("a\"b'", "'a\"b''"),
    ],
)
def test_e15_quirk_rule_4_wraps_without_escaping(value: str, expected: str) -> None:
    assert format_iec_literal(value, "STRING") == expected


def _cycle_order(names: list[str]) -> list[str]:
    states: Test = {n: {"i": [], "o": []} for n in names}
    got = generate_test_method_st("T", states, {}, set())
    cycles = re.findall(r"// --- Cycle (\d+) \((.*?)\) ---", got)
    assert [int(i) for i, _ in cycles] == list(range(len(names)))
    return [n for _, n in cycles]


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["init", "state0"], ["init", "state0"]),  # contract: tie at 0, input order
        (["state0", "init"], ["state0", "init"]),  # the tie keeps the input order the other way
        (["state1", "init"], ["init", "state1"]),  # no digits sorts as 0, not after the others
        (["state2", "state1", "init"], ["init", "state1", "state2"]),
        (["b", "a", "state3", "c"], ["b", "a", "c", "state3"]),
    ],
)
def test_e16_state_names_without_digits_sort_as_zero(names: list[str], expected: list[str]) -> None:
    assert _cycle_order(names) == expected
