"""The structure of one CODESYS 4 source file (``*.fb.st``, ``*.meth.st``, ...): pure, no I/O.

A CODESYS 4 project keeps one object per file. This module finds, in the text of one file:

* the object: its kind keyword (``FUNCTION_BLOCK``, ``FUNCTION``, ``PROGRAM``, ``METHOD``, or the
  accessors ``PROPERTY_GET`` / ``PROPERTY_SET`` of a property), its name and what it ``EXTENDS``;
* its declaration sections (``VAR_INPUT`` ... ``END_VAR``) and the variables they declare;
* its body spans: from the end of the last ``END_VAR`` (or the line after the header when there is
  no section) up to the ``END_<kind>`` that closes the file. A property has one body span per
  accessor, each up to the next accessor or ``END_PROPERTY``.

Positions are 1-based lines and character columns of the text as given (a ``CR`` before ``LF`` is
part of the line ending, never a column). Comments (``(* *)``, nested, and ``//``), pragmas
(``{ }``) and string literals (``'...'``, ``"..."`` with ``$`` escapes) are skipped, so keywords
inside them do not count. Keywords are case-insensitive.

Anything else fails closed with :class:`FormatError`: a file with no object, an unknown kind, a
missing ``END_<kind>``, a second object in the file, an unclosed comment, pragma, string or
section, a declaration without a type, and a ``PROPERTY`` written without its accessors.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from typing import Final

from mt4plc.model.source import Position, PouKind, Span, Variable, line_starts

KINDS: Final = {
    "FUNCTION_BLOCK": PouKind.FUNCTION_BLOCK,
    "FUNCTION": PouKind.FUNCTION,
    "PROGRAM": PouKind.PROGRAM,
    "METHOD": PouKind.METHOD,
}
ACCESSORS: Final = {"PROPERTY_GET": "GET", "PROPERTY_SET": "SET"}
MODIFIERS: Final = frozenset({"ABSTRACT", "FINAL", "PUBLIC", "PRIVATE", "PROTECTED", "INTERNAL"})
SECTIONS: Final = frozenset(
    {"VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR_TEMP", "VAR_STAT", "VAR_INST"}
    | {"VAR_EXTERNAL"}
)
QUALIFIERS: Final = frozenset({"CONSTANT", "RETAIN", "PERSISTENT", "NON_RETAIN"})
# Words that start or end an object: one in the middle of a file means a second object.
OBJECT_WORDS: Final = (
    frozenset(KINDS)
    | frozenset(ACCESSORS)
    | {"PROPERTY"}
    | {f"END_{k}" for k in [*KINDS, "PROPERTY"]}
)

_WORD = re.compile(r"[A-Za-z0-9_#]+")
_SYMBOLS2 = frozenset({":=", "=>", "..", "<=", ">=", "<>", "**"})
_SPACE = re.compile(r"\s+")


class FormatError(ValueError):
    """The file is not one object in the layout this reader knows; the message says why."""


@dataclass(frozen=True)
class Token:
    """A word, a string literal or a symbol, with its offsets and positions in the text."""

    kind: str  # "word" | "string" | "symbol"
    text: str
    offset: int  # of the first character
    end_offset: int  # after the last character
    start: Position
    end: Position  # the position after the last character

    @property
    def upper(self) -> str:
        return self.text.upper() if self.kind == "word" else ""


@dataclass(frozen=True)
class Structure:
    """What one source file holds (see the module docstring)."""

    kind: PouKind
    name: str
    extends: str | None
    inputs: tuple[Variable, ...]
    outputs: tuple[Variable, ...]
    in_outs: tuple[Variable, ...]
    locals: tuple[Variable, ...]
    extent: Span
    body: tuple[Span, ...]
    accessors: tuple[str, ...]  # "GET" / "SET" per body span of a property; () otherwise


class _Positions:
    def __init__(self, text: str) -> None:
        self.starts = line_starts(text)

    def at(self, offset: int) -> Position:
        line = bisect.bisect_right(self.starts, offset)
        return Position(line, offset - self.starts[line - 1] + 1)


def _skip_comment(text: str, index: int, where: _Positions) -> int:
    """The offset after the (nested) comment that starts at ``index``."""
    depth, i = 0, index
    while i < len(text):
        pair = text[i : i + 2]
        if pair == "(*":
            depth, i = depth + 1, i + 2
        elif pair == "*)":
            depth, i = depth - 1, i + 2
            if depth == 0:
                return i
        else:
            i += 1
    raise FormatError(f"line {where.at(index).line}: comment is not closed")


def _skip_string(text: str, index: int, where: _Positions) -> int:
    """The offset after the string literal that starts at ``index`` (``$`` escapes a character)."""
    quote, i = text[index], index + 1
    while i < len(text):
        if text[i] == "$":
            i += 2
        elif text[i] == quote:
            return i + 1
        else:
            i += 1
    raise FormatError(f"line {where.at(index).line}: string is not closed")


def scan(text: str) -> list[Token]:
    """The words, string literals and symbols of ``text``, without comments and pragmas."""
    where = _Positions(text)
    tokens: list[Token] = []

    def add(kind: str, start: int, end: int) -> None:
        tokens.append(Token(kind, text[start:end], start, end, where.at(start), where.at(end)))

    i = 0
    while i < len(text):
        char, pair = text[i], text[i : i + 2]
        if char.isspace() or char == "﻿":
            i += 1
        elif pair == "(*":
            i = _skip_comment(text, i, where)
        elif pair == "//":
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
        elif char == "{":
            end = text.find("}", i)
            if end < 0:
                raise FormatError(f"line {where.at(i).line}: pragma is not closed")
            i = end + 1
        elif char in "'\"":
            end = _skip_string(text, i, where)
            add("string", i, end)
            i = end
        elif match := _WORD.match(text, i):
            add("word", i, match.end())
            i = match.end()
        else:
            end = i + 2 if pair in _SYMBOLS2 else i + 1
            add("symbol", i, end)
            i = end
    return tokens


def _type_text(text: str, tokens: list[Token]) -> str:
    return _SPACE.sub(" ", text[tokens[0].offset : tokens[-1].end_offset])


def _declarations(text: str, tokens: list[Token]) -> list[Variable]:
    """The variables of one section's declarations ``a, b : T := init;``."""
    found: list[Variable] = []
    statement: list[Token] = []
    depth = 0
    for token in [*tokens, None]:
        if token is not None and not (token.text == ";" and depth == 0):
            depth += token.text in "([" if token.kind == "symbol" else 0
            depth -= token.text in ")]" if token.kind == "symbol" else 0
            statement.append(token)
            continue
        if statement:
            found.extend(_declaration(text, statement))
        statement = []
    return found


def _separated(tokens: list[Token], separator: str) -> bool:
    """``tokens`` are words with ``separator`` between them: ``a``, ``a , b``, ``a . b . c``."""
    return len(tokens) % 2 == 1 and all(
        (t.kind == "word") if i % 2 == 0 else (t.text == separator) for i, t in enumerate(tokens)
    )


def _declaration(text: str, tokens: list[Token]) -> list[Variable]:
    colon = next((i for i, t in enumerate(tokens) if t.kind == "symbol" and t.text == ":"), None)
    if colon is None or colon == len(tokens) - 1:
        raise FormatError(f"line {tokens[0].start.line}: declaration without a type")
    names = tokens[:colon]
    at = next((i for i, t in enumerate(names) if t.upper == "AT"), len(names))
    names = names[:at]
    if not _separated(names, ","):
        raise FormatError(f"line {tokens[0].start.line}: declaration without a name")
    rest = tokens[colon + 1 :]
    depth, end = 0, len(rest)
    for i, token in enumerate(rest):
        if token.kind == "symbol" and token.text in "([":
            depth += 1
        elif token.kind == "symbol" and token.text in ")]":
            depth -= 1
        elif token.text == ":=" and depth == 0:
            end = i
            break
    if end == 0:
        raise FormatError(f"line {tokens[0].start.line}: declaration without a type")
    type_text = _type_text(text, rest[:end])
    return [Variable(t.text, type_text) for t in names[::2]]


@dataclass
class _Block:
    """One object header with its sections and body: the whole file, or one property accessor."""

    keyword: str
    name: str
    extends: str | None
    sections: list[tuple[str, list[Variable]]]
    body: Span


def _header(tokens: list[Token]) -> tuple[str, str | None, int]:
    """Name, ``EXTENDS`` base and the index after the header (tokens[0] is the kind keyword)."""
    keyword, line = tokens[0], tokens[0].start.line
    end = 1
    while (
        end < len(tokens) and tokens[end].start.line == line and tokens[end].upper not in SECTIONS
    ):
        end += 1
    header = tokens[1:end]
    i = 0
    while i < len(header) and header[i].upper in MODIFIERS:
        i += 1
    if i == len(header) or header[i].kind != "word":
        raise FormatError(f"line {line}: {keyword.text} without a name")
    name = header[i].text
    rest = header[i + 1 :]
    if rest and rest[0].text == ":":  # a return type, up to EXTENDS / IMPLEMENTS
        rest = rest[
            next(
                (j for j, t in enumerate(rest) if t.upper in ("EXTENDS", "IMPLEMENTS")), len(rest)
            ) :
        ]
    extends: str | None = None
    if rest and rest[0].upper == "EXTENDS":
        parts = rest[1:]
        stop = next((j for j, t in enumerate(parts) if t.upper == "IMPLEMENTS"), len(parts))
        dotted = parts[:stop]
        if not _separated(dotted, "."):
            raise FormatError(f"line {line}: EXTENDS without a base name")
        extends = "".join(t.text for t in dotted)
        rest = parts[stop:]
    if rest and rest[0].upper != "IMPLEMENTS":
        raise FormatError(f"line {line}: unexpected {rest[0].text!r} in the header")
    return name, extends, end


def _block(text: str, tokens: list[Token], end: Position) -> _Block:
    """One header, its sections and its body, which ends at ``end``."""
    name, extends, i = _header(tokens)
    sections: list[tuple[str, list[Variable]]] = []
    body_start = Position(tokens[0].start.line + 1, 1)
    while i < len(tokens) and tokens[i].upper in SECTIONS:
        section, opened = tokens[i].upper, tokens[i]
        i += 1
        while i < len(tokens) and tokens[i].upper in QUALIFIERS:
            i += 1
        close = next((j for j in range(i, len(tokens)) if tokens[j].upper == "END_VAR"), None)
        if close is None:
            raise FormatError(f"line {opened.start.line}: {opened.text} is not closed by END_VAR")
        sections.append((section, _declarations(text, tokens[i:close])))
        body_start, i = tokens[close].end, close + 1
    for token in tokens[i:]:
        if token.upper in OBJECT_WORDS or token.upper in SECTIONS or token.upper == "END_VAR":
            raise FormatError(f"line {token.start.line}: unexpected {token.text} in the body")
    return _Block(tokens[0].upper, name, extends, sections, Span(min(body_start, end), end))


def parse(text: str) -> Structure:
    """The structure of the one object in ``text``; raises :class:`FormatError`."""
    tokens = scan(text)
    if not tokens:
        raise FormatError("the file holds no POU")
    first = tokens[0]
    if first.upper in KINDS:
        kind, terminator = KINDS[first.upper], f"END_{first.upper}"
    elif first.upper in ACCESSORS:
        kind, terminator = PouKind.PROPERTY, "END_PROPERTY"
    elif first.upper == "PROPERTY":
        raise FormatError(f"line {first.start.line}: a PROPERTY needs PROPERTY_GET or PROPERTY_SET")
    else:
        raise FormatError(f"line {first.start.line}: expected a POU, found {first.text!r}")
    last = tokens[-1]
    if last.upper != terminator:
        raise FormatError(f"line {last.start.line}: expected {terminator} at the end of the file")
    content = tokens[:-1]
    starts = [0]
    if kind is PouKind.PROPERTY:
        starts = [i for i, t in enumerate(content) if t.upper in ACCESSORS]
    blocks = [
        _block(text, content[a:b], content[b].start if b < len(content) else last.start)
        for a, b in zip(starts, [*starts[1:], len(content)], strict=True)
    ]
    names = {b.name.upper() for b in blocks}
    if len(names) > 1:
        raise FormatError(f"the accessors name different properties: {sorted(names)}")
    variables: dict[str, list[Variable]] = {
        "inputs": [],
        "outputs": [],
        "in_outs": [],
        "locals": [],
    }
    for block in blocks:
        for section, declared in block.sections:
            bucket = {"VAR_INPUT": "inputs", "VAR_OUTPUT": "outputs", "VAR_IN_OUT": "in_outs"}
            variables[bucket.get(section, "locals")].extend(declared)
    return Structure(
        kind=kind,
        name=blocks[0].name,
        extends=blocks[0].extends,
        inputs=tuple(variables["inputs"]),
        outputs=tuple(variables["outputs"]),
        in_outs=tuple(variables["in_outs"]),
        locals=tuple(variables["locals"]),
        extent=Span(Position(1, 1), last.end),
        body=tuple(b.body for b in blocks),
        accessors=tuple(ACCESSORS[b.keyword] for b in blocks) if kind is PouKind.PROPERTY else (),
    )
