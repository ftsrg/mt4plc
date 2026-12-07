"""analysis/candidates.py: operator terminals of the parse trees of the body spans.

Expected positions are counted by hand (1-based line and character column, CR not counted).
"""

from __future__ import annotations

import sys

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


def test_a_comment_that_starts_before_the_body_is_still_a_comment() -> None:
    # The whole text is lexed, so the comment opened on line 1 hides the '<' on line 2.
    text = "VAR x : INT; END_VAR (* note\n< not an operator *) y := a - b;\n"
    body = (Span(Position(2, 1), Position(3, 1)),)
    assert find_candidates(text, body, OPS) == (Candidate("-", 2, 29),)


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
