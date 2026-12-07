"""model/source.py: positions are 1-based line and character column; CR is never a column."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.model import Position, PouKind, PouSource, SourceRef, Span
from mt4plc.model.source import line_at, line_starts, offset_of, sha256_text, text_of
from tests.support import exact

TEXT_LF = "ab\ncde\n\nf"
TEXT_CRLF = "ab\r\ncde\r\n\r\nf"


def test_position_order_is_line_then_column() -> None:
    assert Position(1, 9) < Position(2, 1)
    assert Position(2, 1) < Position(2, 2)
    assert not Position(2, 2) < Position(2, 2)


def test_span_is_half_open() -> None:
    span = Span(Position(2, 3), Position(4, 1))
    assert span.contains(Position(2, 3))
    assert span.contains(Position(3, 50))
    assert not span.contains(Position(4, 1))
    assert not span.contains(Position(2, 2))


def test_line_starts() -> None:
    assert line_starts(TEXT_LF) == [0, 3, 7, 8]
    assert line_starts("") == [0]


@pytest.mark.parametrize("text", [TEXT_LF, TEXT_CRLF])
def test_line_at_drops_the_line_ending(text: str) -> None:
    assert [line_at(text, n) for n in (1, 2, 3, 4)] == ["ab", "cde", "", "f"]


@pytest.mark.parametrize("line", [0, 5])
def test_line_at_outside(line: int) -> None:
    with pytest.raises(ValueError, match="outside the text"):
        line_at(TEXT_LF, line)


def test_line_at_only_strips_one_cr() -> None:
    assert line_at("a\r\r\nb", 1) == "a\r"


def test_offset_of_lf_and_crlf() -> None:
    # "cde" starts at offset 3 (LF) or 4 (CRLF); column 2 is "d".
    assert offset_of(TEXT_LF, Position(2, 2)) == 4
    assert offset_of(TEXT_CRLF, Position(2, 2)) == 5
    # The end of a line (one past its last character) is a valid position.
    assert offset_of(TEXT_LF, Position(2, 4)) == 6
    assert offset_of(TEXT_CRLF, Position(2, 4)) == 7
    assert offset_of(TEXT_LF, Position(1, 1)) == 0


@pytest.mark.parametrize(
    ("pos", "message"),
    [
        (Position(0, 1), "line 0 is outside"),
        (Position(5, 1), "line 5 is outside"),
        (Position(2, 0), "column 0 is outside"),
        (Position(2, 5), "column 5 is outside"),
    ],
)
def test_offset_of_outside(pos: Position, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        offset_of(TEXT_LF, pos)


def test_offset_of_column_message_gives_the_valid_range() -> None:
    # Line 2 is "cde": columns 1..4 are valid (4 = end of the line).
    with pytest.raises(ValueError, match=exact("column 5 is outside line 2 (1..4)")):
        offset_of(TEXT_LF, Position(2, 5))
    with pytest.raises(ValueError, match=exact("line 5 is outside the text (1..4)")):
        offset_of(TEXT_LF, Position(5, 1))


def test_offset_of_cr_is_not_a_column() -> None:
    # "ab\r\n": columns 1..3 exist (3 = end of line); the CR is not column 3's character.
    with pytest.raises(ValueError, match="column 4"):
        offset_of(TEXT_CRLF, Position(1, 4))


def test_text_of_spans_lines() -> None:
    assert text_of(TEXT_LF, Span(Position(1, 2), Position(2, 3))) == "b\ncd"
    assert text_of(TEXT_CRLF, Span(Position(1, 2), Position(2, 3))) == "b\r\ncd"


def test_sha256_text() -> None:
    # sha256("abc"), a published test vector (FIPS 180-2, appendix B.1).
    assert sha256_text("abc") == (
        "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def _pou(text: str) -> PouSource:
    return PouSource(
        ref=SourceRef("FB_A", "a.st"),
        kind=PouKind.FUNCTION_BLOCK,
        text=text,
        extent=Span(Position(2, 1), Position(4, 4)),
        body=(Span(Position(3, 1), Position(4, 1)),),
    )


def test_pou_source_body_and_text() -> None:
    source = _pou("x\nFB\nbody\nEND\ny")
    assert source.in_body(Position(3, 2))
    assert not source.in_body(Position(2, 1))
    assert not source.in_body(Position(4, 1))
    assert source.pou_text() == "FB\nbody\nEND"
    assert source.pou_hash() == sha256_text("FB\nbody\nEND")


def test_pou_hash_ignores_text_outside_the_pou() -> None:
    assert _pou("x\nFB\nbody\nEND\ny").pou_hash() == _pou("other\nFB\nbody\nEND\nz").pou_hash()
    assert _pou("x\nFB\nbody\nEND\ny").pou_hash() != _pou("x\nFB\nbodY\nEND\ny").pou_hash()


def test_source_ref_defaults_to_no_child() -> None:
    assert SourceRef("P", "p.st").child is None
    assert SourceRef("P", "p.st") < SourceRef("P", "q.st")


@given(st.lists(st.text(alphabet="ab \t", max_size=6), min_size=1, max_size=6), st.booleans())
def test_offsets_round_trip_through_lines(lines: list[str], crlf: bool) -> None:
    """Every (line, col) maps to the character that line_at shows at that column."""
    text = ("\r\n" if crlf else "\n").join(lines)
    for number, line in enumerate(lines, start=1):
        assert line_at(text, number) == line
        for col, char in enumerate(line, start=1):
            assert text[offset_of(text, Position(number, col))] == char
