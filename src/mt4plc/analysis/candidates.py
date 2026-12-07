"""Mutation candidates from the ANTLR parse tree of a POU's body (plan §2.1, §4).

Each body span is lexed on its own with the generated ``st`` lexer: the text outside the span is
blanked (every character but the line breaks becomes a space), so line and column stay absolute in
the file, and nothing outside the body (a declaration's string the lexer might read differently,
for example) can change how the body is lexed. A span starts outside any comment or string (the
platforms' readers guarantee it). The span's tokens are parsed with the grammar's statement-list
rule (``blockFunctionality``). A candidate is an operator terminal of those parse trees: a terminal
whose text, in upper case, is one of the operator texts the caller asks for.

The grammar (plan §4) was changed in phase 2 with the author's approval: pragmas ``{...}``, IEC
strings and the ``=>`` token (``docs/phase-reports/phase-2.md``, "Review fixes and author
decisions"). It still does not know every construct of CODESYS ST (for example a call with several
positional arguments, ``LIMIT(0, N, 32)``), so many real bodies parse only with ANTLR's error
recovery. Recovery keeps every token it consumes in the tree, as an error node; a token that no
statement can start with ends one parse, is kept as a one-token tree of its own, and parsing goes
on after it. So every token of the body is a terminal of exactly one tree, and the candidates are
the operator tokens of the body: the old tool's walk of its parse trees, except where the grammar
changes above lex a text differently (no mutated POU of R1-R6 is affected). What a terminal means
in a broken tree (a binary or a unary minus, for example) is not reliable, so it is not used: a
unary ``+`` / ``-`` is an AOR candidate like a binary one (the old tool's behaviour, kept by the
author's decision for campaign parity).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from antlr4 import CommonTokenStream, InputStream, Token
from antlr4.ListTokenSource import ListTokenSource
from antlr4.tree.Tree import ParseTree, TerminalNode, TerminalNodeImpl

from mt4plc.analysis.generated.stLexer import stLexer
from mt4plc.analysis.generated.stParser import stParser
from mt4plc.model.source import offset_of

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from mt4plc.model.source import Span


_NOT_A_LINE_BREAK = re.compile(r"[^\r\n]")


@dataclass(frozen=True)
class Candidate:
    """An operator in a body: its text as written, 1-based line and 1-based character column."""

    text: str
    line: int
    col: int


def lex(text: str) -> list[Token]:
    """Every token the lexer keeps (comments and whitespace are skipped; unknown characters too)."""
    lexer = stLexer(InputStream(text))
    lexer.removeErrorListeners()
    tokens: list[Token] = lexer.getAllTokens()
    return tokens


def only(text: str, span: Span) -> str:
    """``text`` with every character outside ``span`` but the line breaks replaced by a space."""
    start, end = offset_of(text, span.start), offset_of(text, span.end)
    before, after = (_NOT_A_LINE_BREAK.sub(" ", part) for part in (text[:start], text[end:]))
    return before + text[start:end] + after


def parse_statements(tokens: Sequence[Token]) -> list[ParseTree]:
    """Parse trees covering every token of ``tokens``, in order (see the module docstring)."""
    stream = CommonTokenStream(ListTokenSource(list(tokens)))
    parser = stParser(stream)
    parser.removeErrorListeners()
    trees: list[ParseTree] = []
    while stream.LA(1) != Token.EOF:
        start = stream.index
        trees.append(parser.blockFunctionality())
        if stream.index == start:  # no statement can start with this token
            trees.append(TerminalNodeImpl(stream.LT(1)))
            stream.consume()
    return trees


def terminals(tree: ParseTree) -> list[Token]:
    """The tokens of ``tree``'s terminals, in source order, without tokens made up by recovery."""
    found: list[Token] = []
    stack: list[ParseTree] = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, TerminalNode):
            token = node.getSymbol()
            if token.tokenIndex >= 0:  # a "<missing ...>" token conjured by recovery has -1
                found.append(token)
            continue
        stack.extend(reversed(list(node.getChildren())))
    return found


def find_candidates(
    text: str, body: Sequence[Span], operators: Collection[str]
) -> tuple[Candidate, ...]:
    """The operators in ``text``'s ``body`` spans, in source order.

    ``operators`` are operator texts in upper case (``"+"``, ``"MOD"``, ``"AND"``, ...); a terminal
    matches when its text in upper case is one of them.
    """
    candidates: list[Candidate] = []
    for span in body:
        for tree in parse_statements(lex(only(text, span))):
            candidates.extend(
                Candidate(token.text, token.line, token.column + 1)
                for token in terminals(tree)
                if token.text.upper() in operators
            )
    return tuple(candidates)
