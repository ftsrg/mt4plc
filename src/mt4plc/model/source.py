"""Where POUs live and what they look like: references, positions, spans, sources and interfaces.

Positions are absolute in the file that holds the POU: 1-based line, 1-based character column.
A carriage return before a line feed is part of the line ending, never a column.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, order=True)
class Position:
    """A character position: 1-based line, 1-based column."""

    line: int
    col: int


@dataclass(frozen=True, order=True)
class Span:
    """A half-open range of positions: ``start`` is inside, ``end`` is the first position after."""

    start: Position
    end: Position

    def contains(self, pos: Position) -> bool:
        return self.start <= pos < self.end


@dataclass(frozen=True, order=True)
class SourceRef:
    """One POU (or one child of a POU) in the project.

    ``file`` is the project-relative path with forward slashes. ``child`` names a part inside a
    container POU (for example a METHOD of a function block); ``None`` for the POU itself.
    """

    pou: str
    file: str
    child: str | None = None


class PouKind(StrEnum):
    FUNCTION_BLOCK = "FUNCTION_BLOCK"
    FUNCTION = "FUNCTION"
    PROGRAM = "PROGRAM"
    METHOD = "METHOD"
    PROPERTY = "PROPERTY"


def line_starts(text: str) -> list[int]:
    """Offsets in ``text`` where each line starts (index 0 is line 1)."""
    starts = [0]
    for index, char in enumerate(text):
        if char == "\n":
            starts.append(index + 1)
    return starts


def offset_of(text: str, pos: Position) -> int:
    """Offset in ``text`` of ``pos``. Raises ``ValueError`` when the position is not in the text."""
    starts = line_starts(text)
    if not 1 <= pos.line <= len(starts):
        raise ValueError(f"line {pos.line} is outside the text (1..{len(starts)})")
    length = len(line_at(text, pos.line))
    if not 1 <= pos.col <= length + 1:
        raise ValueError(f"column {pos.col} is outside line {pos.line} (1..{length + 1})")
    return starts[pos.line - 1] + pos.col - 1


def line_at(text: str, line: int) -> str:
    """Line ``line`` (1-based) of ``text``, without its line ending (LF or CRLF)."""
    lines = text.split("\n")
    if not 1 <= line <= len(lines):
        raise ValueError(f"line {line} is outside the text (1..{len(lines)})")
    return lines[line - 1].removesuffix("\r")


def text_of(text: str, span: Span) -> str:
    """The characters of ``text`` inside ``span``."""
    return text[offset_of(text, span.start) : offset_of(text, span.end)]


def sha256_text(text: str) -> str:
    """``sha256:<hex>`` of the UTF-8 encoding of ``text``."""
    data = text.encode("utf-8")  # pragma: no mutate - "UTF-8" is utf-8
    digest = hashlib.sha256(data).hexdigest()
    return "sha256:" + digest


@dataclass(frozen=True)
class PouSource:
    """The source of one POU: the full text of its file plus where the POU and its body are.

    ``extent`` covers the whole POU (declaration and implementation); ``body`` lists the
    implementation spans, which is where mutation points may be.
    """

    ref: SourceRef
    kind: PouKind
    text: str
    extent: Span
    body: tuple[Span, ...]

    def in_body(self, pos: Position) -> bool:
        return any(span.contains(pos) for span in self.body)

    def pou_text(self) -> str:
        return text_of(self.text, self.extent)

    def pou_hash(self) -> str:
        """Hash of the POU's own text; used to detect stale verdicts (plan §3.3a)."""
        return sha256_text(self.pou_text())


@dataclass(frozen=True)
class Variable:
    name: str
    type: str


@dataclass(frozen=True)
class PouInterface:
    """What renderers and checks need to know about a POU's interface.

    ``locals`` are the variables of every other declaration section (``VAR``, ``VAR_TEMP``,
    ``VAR_STAT``, ...), in declaration order. ``extends`` is the base named after ``EXTENDS``, as
    written (it may be qualified, ``CoUnit.FB_TestSuite``).
    """

    ref: SourceRef
    kind: PouKind
    inputs: tuple[Variable, ...] = ()
    outputs: tuple[Variable, ...] = ()
    in_outs: tuple[Variable, ...] = ()
    extends: str | None = None
    locals: tuple[Variable, ...] = ()
