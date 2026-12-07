"""analysis/tokens.py: lexer tokens with 1-based line and character column."""

from __future__ import annotations

import pytest

from mt4plc.analysis import SourceToken, tokenize


def test_tokens_and_positions() -> None:
    assert tokenize("y := x + 1;") == (
        SourceToken("y", 1, 1),
        SourceToken(":=", 1, 3),
        SourceToken("x", 1, 6),
        SourceToken("+", 1, 8),
        SourceToken("1", 1, 10),
        SourceToken(";", 1, 11),
    )


def test_comments_and_whitespace_are_skipped() -> None:
    text = "(* a > b *)\na := b; // c < d\n"
    assert [t.text for t in tokenize(text)] == ["a", ":=", "b", ";"]


def test_lines_and_columns_after_crlf() -> None:
    tokens = tokenize("a := 1;\r\n  IF a >= 2 THEN\r\n")
    assert SourceToken(">=", 2, 8) in tokens
    assert SourceToken("IF", 2, 3) in tokens


def test_multi_character_operators_are_single_tokens() -> None:
    texts = [t.text for t in tokenize("a := b <> c AND d <= e OR f >= g XOR h MOD 2;")]
    for operator in ("<>", "AND", "<=", "OR", ">=", "XOR", "MOD", ":="):
        assert operator in texts
    assert "=" not in texts
    assert "<" not in texts


def test_unknown_characters_are_dropped_without_output(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert [t.text for t in tokenize("a := b ? c;")] == ["a", ":=", "b", "c", ";"]
    assert capsys.readouterr().err == ""


def test_empty_text() -> None:
    assert tokenize("") == ()
