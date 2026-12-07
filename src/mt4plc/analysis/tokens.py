"""Tokens of ST source text, from the generated ANTLR lexer.

*Provisional (phase 1).* Mutation points are found at the token level: an operator token inside a
POU body is a candidate. Phase 2 replaces this with the parser-based candidate finder (plan §4:
"Keep the grammar"), which can tell, for example, a unary minus from a subtraction. The lexer
already skips comments and whitespace, so operators inside comments are never candidates.
"""

from __future__ import annotations

from dataclasses import dataclass

from antlr4 import InputStream, Token

from mt4plc.analysis.generated.stLexer import stLexer


@dataclass(frozen=True)
class SourceToken:
    """A token with its 1-based line and 1-based character column."""

    text: str
    line: int
    col: int


def tokenize(text: str) -> tuple[SourceToken, ...]:
    """All tokens of ``text`` that the lexer keeps, in order. Unknown characters are dropped."""
    lexer = stLexer(InputStream(text))
    lexer.removeErrorListeners()
    tokens: list[SourceToken] = []
    while (token := lexer.nextToken()).type != Token.EOF:
        tokens.append(SourceToken(token.text, token.line, token.column + 1))
    return tuple(tokens)
