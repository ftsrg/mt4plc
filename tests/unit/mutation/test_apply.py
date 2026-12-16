"""mutation/apply.py: one token replaced at the recorded position; undo restores (plan §6.1)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.model import Mutant, SourceRef
from mt4plc.mutation import MutationMismatch, apply, mutated_line, undo

REF = SourceRef("FB_A", "a.st")
TEXT = "x := 1;\r\nIF a > b THEN\r\n  y := a + b;\r\nEND_IF\r\n"


def _m(line: int, col: int, original: str, replacement: str) -> Mutant:
    return Mutant("m_t", REF, line, col, "X", original, replacement)


def test_apply_replaces_one_token() -> None:
    assert apply(TEXT, _m(2, 6, ">", ">=")) == TEXT.replace("a > b", "a >= b")
    assert apply(TEXT, _m(3, 10, "+", "MOD")) == TEXT.replace("a + b", "a MOD b")


def test_apply_can_remove_a_token() -> None:
    assert apply("y := NOT a;", _m(1, 6, "NOT", "")) == "y :=  a;"


def test_mutated_line() -> None:
    assert mutated_line(TEXT, _m(2, 6, ">", "<=")) == "IF a <= b THEN"


def test_undo_restores_the_original() -> None:
    mutant = _m(3, 10, "+", "-")
    assert undo(apply(TEXT, mutant), mutant) == TEXT


@pytest.mark.parametrize(
    ("mutant", "message"),
    [
        (_m(2, 4, ">", ">="), r"expected '>' at 2:4, found 'a'"),
        (_m(2, 6, ">=", ">"), r"expected '>=' at 2:6, found '> '"),
        (_m(9, 1, ">", ">="), "line 9 is outside"),
        (_m(2, 99, ">", ">="), "column 99 is outside"),
    ],
)
def test_apply_refuses_a_mismatch(mutant: Mutant, message: str) -> None:
    with pytest.raises(MutationMismatch, match=message):
        apply(TEXT, mutant)


def test_undo_refuses_text_without_the_replacement() -> None:
    with pytest.raises(MutationMismatch, match="expected '>=' at 2:6"):
        undo(TEXT, _m(2, 6, ">", ">="))


def test_mismatch_message_names_the_mutant() -> None:
    with pytest.raises(MutationMismatch, match=r"^m_t: "):
        apply(TEXT, _m(1, 1, "+", "-"))


_words = st.lists(st.sampled_from(["a", "b", ":=", "1", ";"]), min_size=0, max_size=4)


@given(
    before=_words,
    after=_words,
    lines_before=st.integers(0, 3),
    crlf=st.booleans(),
    op=st.sampled_from(["+", "-", "*", "/", "MOD", ">", ">=", "AND", "XOR"]),
    replacement=st.sampled_from(["+", "<>", "OR", ""]),
)
def test_apply_changes_exactly_one_token_and_undo_restores(
    before: list[str],
    after: list[str],
    lines_before: int,
    crlf: bool,
    op: str,
    replacement: str,
) -> None:
    newline = "\r\n" if crlf else "\n"
    prefix = " ".join(before)
    line = f"{prefix} {op} {' '.join(after)}"
    text = newline.join(["x := 0;"] * lines_before + [line, "END"])
    mutant = _m(lines_before + 1, len(prefix) + 2, op, replacement)
    mutated = apply(text, mutant)
    expected_line = f"{prefix} {replacement} {' '.join(after)}"
    assert mutated.split(newline) == [*text.split(newline)[:lines_before], expected_line, "END"]
    assert undo(mutated, mutant) == text
