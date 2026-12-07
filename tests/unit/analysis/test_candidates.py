"""analysis/candidates.py: operator terminals of the parse trees of the body spans.

Expected positions are counted by hand (1-based line and character column, CR not counted).
"""

from __future__ import annotations

import sys

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.analysis import Candidate, find_candidates
from mt4plc.analysis.candidates import lex, parse_statements, terminals
from mt4plc.model import Position, Span

OPS = frozenset(
    {"+", "-", "*", "/", "MOD", ">", "<", ">=", "<=", "=", "<>", "AND", "OR", "XOR", "NOT"}
)


def _all(text: str) -> tuple[Span, ...]:
    """One span over the whole text."""
    lines = text.split("\n")
    return (Span(Position(1, 1), Position(len(lines), len(lines[-1]) + 1)),)


def test_one_binary_operator() -> None:
    assert find_candidates("x := a + b;", _all("x := a + b;"), OPS) == (Candidate("+", 1, 8),)


def test_positions_after_crlf_and_keyword_operators() -> None:
    text = "a := 1;\r\nIF a >= 2 THEN b := NOT c; END_IF;\r\n"
    assert find_candidates(text, _all(text), OPS) == (
        Candidate(">=", 2, 6),
        Candidate("NOT", 2, 21),
    )


def test_only_tokens_inside_the_body_spans_count() -> None:
    text = (
        "FUNCTION_BLOCK F\n"  # 1
        "VAR x : INT := 1 + 2; END_VAR\n"  # 2: declaration, not in the body
        "(* a < b *) y := 'p+q' ; // c - d\n"  # 3: comment, string, line comment
        "z := y * 2;\n"  # 4: '*' at column 8
        "END_FUNCTION_BLOCK\n"  # 5
    )
    body = (Span(Position(3, 1), Position(5, 1)),)
    assert find_candidates(text, body, OPS) == (Candidate("*", 4, 8),)


def test_text_outside_the_body_does_not_change_how_the_body_is_lexed() -> None:
    # Only the span is lexed: the comment opened on line 1, outside the span, does not reach into
    # it (a reader never makes a span start inside a comment; see the module docstring).
    text = "VAR x : INT; END_VAR (* note\n< not an operator *) y := a - b;\n"
    body = (Span(Position(2, 1), Position(3, 1)),)
    assert find_candidates(text, body, OPS) == (
        Candidate("<", 2, 1),
        Candidate("not", 2, 3),
        Candidate("*", 2, 19),
        Candidate("-", 2, 29),
    )


def test_a_span_that_starts_and_ends_inside_a_line_keeps_the_columns() -> None:
    # The body starts right after END_VAR (column 21) and ends before END_FUNCTION_BLOCK.
    text = "VAR x : INT; END_VAR y := a - b; END_FUNCTION_BLOCK + 1\r\nz := c * d;\r\n"
    body = (Span(Position(1, 21), Position(1, 34)),)
    assert find_candidates(text, body, OPS) == (Candidate("-", 1, 29),)


@pytest.mark.parametrize(
    "declaration",
    [
        r"VAR sPath : STRING := 'C:\data\log.csv'; END_VAR",  # no backslash escapes
        "VAR s : STRING := 'it$'s'; END_VAR",  # $' is a quote inside the string
        'VAR w : WSTRING := "it\'s"; END_VAR',  # a quote inside a WSTRING
    ],
)
def test_strings_in_the_declarations_do_not_hide_body_operators(declaration: str) -> None:
    text = f"FUNCTION_BLOCK F\n{declaration}\ny := a + b;\nz := 'x';\nEND_FUNCTION_BLOCK\n"
    body = (Span(Position(3, 1), Position(5, 1)),)
    assert find_candidates(text, body, OPS) == (Candidate("+", 3, 8),)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("{attribute 'x'} a := b + c;", Candidate("+", 1, 24)),
        ("{attribute 'a < b'} x := y * 2;", Candidate("*", 1, 28)),  # nothing inside a pragma
        ("{warning\n'x'}\ny := a - 1;", Candidate("-", 3, 8)),  # a pragma over two lines
    ],
)
def test_a_pragma_hides_only_itself(text: str, expected: Candidate) -> None:
    assert find_candidates(text, _all(text), OPS) == (expected,)


@pytest.mark.parametrize(
    ("word", "plus", "minus"),
    [
        ("TITLE", 13, 21),
        ("VERSION", 15, 25),
        ("FAMILY", 14, 23),
        ("AUTHOR", 14, 23),
        ("NAME", 12, 19),
        ("NON_RETAIN", 18, 31),
        ("UNLINKED", 16, 27),
    ],
)
def test_the_old_scl_header_words_are_identifiers(word: str, plus: int, minus: int) -> None:
    text = f"a := {word}1 + {word} - 2;"  # a name starting with the word, then the word itself
    assert find_candidates(text, _all(text), OPS) == (
        Candidate("+", 1, plus),
        Candidate("-", 1, minus),
    )


def test_an_output_assignment_is_one_token_and_not_an_operator() -> None:
    text = "f(Q => q, R := a > b);"
    assert "=>" in [t.text for t in lex(text)]
    assert find_candidates(text, _all(text), OPS) == (Candidate(">", 1, 18),)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (r"s := 'C:\data\log.csv'; y := a + b;", Candidate("+", 1, 32)),
        (r"s := 'end\'; y := b - c;", Candidate("-", 1, 21)),  # a backslash escapes nothing
        ("s := 'it$'s'; y := a + b;", Candidate("+", 1, 22)),
        ("s := '$$'; c := 'a$Nb'; d := a < b;", Candidate("<", 1, 32)),
        ("s := 'a + b$'c - d'; e := f * g;", Candidate("*", 1, 29)),  # operators in a string
        ('w := "it\'s $"q$" + x"; e := f - g;', Candidate("-", 1, 31)),  # $" in a WSTRING
        ('w := WSTRING#"a\'b"; e := f - g;', Candidate("-", 1, 28)),
        ("s := 'abc\ny := a + b; // '", Candidate("+", 2, 8)),  # a string ends at the line
    ],
)
def test_strings_follow_iec_rules(text: str, expected: Candidate) -> None:
    assert find_candidates(text, _all(text), OPS) == (expected,)


def test_only_the_requested_operator_texts() -> None:
    text = "x := a + b > c AND d;"
    assert find_candidates(text, _all(text), {"AND"}) == (Candidate("AND", 1, 16),)
    assert find_candidates(text, _all(text), set()) == ()


def test_operators_match_case_insensitively_and_keep_their_spelling() -> None:
    # The grammar's keywords are upper case; 'mod' is an identifier token for the lexer, and the
    # parser keeps it in the tree through error recovery.
    text = "y := a mod b;"
    assert find_candidates(text, _all(text), OPS) == (Candidate("mod", 1, 8),)


def test_a_token_no_statement_can_start_with_is_kept_and_parsing_goes_on() -> None:
    text = "AND x := a + b; ELSE y := c - d;"
    assert find_candidates(text, _all(text), OPS) == (
        Candidate("AND", 1, 1),
        Candidate("+", 1, 12),
        Candidate("-", 1, 29),
    )


def test_tokens_made_up_by_error_recovery_are_not_candidates() -> None:
    # The missing ')' is conjured by recovery; only the real '>' counts.
    text = "x := (a > b;\ny := c = d;"
    assert find_candidates(text, _all(text), OPS) == (Candidate(">", 1, 9), Candidate("=", 2, 8))


def test_calls_with_several_positional_arguments_keep_their_operators() -> None:
    # The grammar has no rule for LIMIT(0, N, 32); recovery still keeps the binary '-'.
    text = "stop := LIMIT(0,N,32) - 1;"
    assert find_candidates(text, _all(text), OPS) == (Candidate("-", 1, 23),)


def test_several_spans_in_order() -> None:
    text = "a := b + c;\nd := e - f;\ng := h * i;\n"
    body = (Span(Position(3, 1), Position(4, 1)), Span(Position(1, 1), Position(2, 1)))
    # Spans are taken in the order given; line 2 is in neither span.
    assert find_candidates(text, body, OPS) == (Candidate("*", 3, 8), Candidate("+", 1, 8))


def test_an_empty_body() -> None:
    assert find_candidates("FUNCTION F : INT\nEND_FUNCTION\n", (), OPS) == ()
    text = "x := 1;"
    assert find_candidates(text, (Span(Position(1, 1), Position(1, 1)),), OPS) == ()


def test_long_operator_chains_do_not_exhaust_the_recursion_limit() -> None:
    count = sys.getrecursionlimit() + 200
    text = "x := a" + " OR a" * count + ";"
    candidates = find_candidates(text, _all(text), OPS)
    assert len(candidates) == count
    assert candidates[-1] == Candidate("OR", 1, 8 + 5 * (count - 1))


def test_every_token_is_a_terminal_of_exactly_one_tree() -> None:
    text = "IF a THEN b := LIMIT(0, c, 3) - 1; ELSE AND ; END_IF"
    tokens = lex(text)
    seen = [t for tree in parse_statements(tokens) for t in terminals(tree)]
    assert [(t.line, t.column, t.text) for t in seen] == [
        (t.line, t.column, t.text) for t in tokens
    ]


_PIECES = st.sampled_from(
    [
        "a", "b1", "16#FF", "1.5", "T#5MS", "'s+t'", ":=", ";", "(", ")", ",", "[", "]", ".",
        "IF", "THEN", "ELSE", "END_IF", "FOR", "TO", "DO", "END_FOR", "CASE", "OF", ":",
        "(* x - y *)", "// p * q\n", "\n", "\r\n",
        "{p + q}", '"w-x"', "'$'-'", "=>",
        *sorted(OPS), "mod", "and", "**", "DIV", "&",
    ]
)  # fmt: skip


@given(st.lists(_PIECES, max_size=40))
def test_candidates_are_exactly_the_operator_tokens_of_the_lexer(pieces: list[str]) -> None:
    """Whatever the statements look like, every operator token of the body is one candidate."""
    text = " ".join(pieces)
    expected = tuple(
        Candidate(t.text, t.line, t.column + 1) for t in lex(text) if t.text.upper() in OPS
    )
    assert find_candidates(text, _all(text), OPS) == expected
