"""Mutation operators: a plain registry, no singletons (plan §4, "keep the operator sets").

The tables are the old tool's operator sets at the pinned commit (``mutator/operators/``
``arithmetic.py``, ``relational.py`` and ``logical.py`` of ``plcmutation`` 89cd961), with their
replacement order:

* AOR: ``+ - * / MOD``, each replaced by the other four;
* ROR: ``>`` and ``<`` by ``>=`` and ``<=``; ``>=`` and ``<=`` by ``>`` and ``<``; ``=`` and ``<>``
  by each other;
* LCR: ``AND``, ``OR``, ``XOR``, each by the other two, and the unary ``NOT`` removed (replacement
  ``""``).

Operator texts are compared in upper case, as the old tool did (ST keywords are case-insensitive).
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

type Table = MappingProxyType[str, tuple[str, ...]]

AOR: Final[Table] = MappingProxyType(
    {
        "+": ("-", "*", "/", "MOD"),
        "-": ("+", "*", "/", "MOD"),
        "*": ("+", "-", "/", "MOD"),
        "/": ("+", "-", "*", "MOD"),
        "MOD": ("+", "-", "*", "/"),
    }
)
ROR: Final[Table] = MappingProxyType(
    {
        ">": (">=", "<="),
        "<": (">=", "<="),
        ">=": (">", "<"),
        "<=": (">", "<"),
        "=": ("<>",),
        "<>": ("=",),
    }
)
LCR: Final[Table] = MappingProxyType(
    {
        "AND": ("OR", "XOR"),
        "OR": ("AND", "XOR"),
        "XOR": ("AND", "OR"),
        "NOT": ("",),
    }
)

OPERATORS: Final[MappingProxyType[str, Table]] = MappingProxyType(
    {"AOR": AOR, "ROR": ROR, "LCR": LCR}
)

# Every operator text some operator mutates: what the candidate finder looks for.
OPERATOR_TEXTS: Final[frozenset[str]] = frozenset(
    text for table in OPERATORS.values() for text in table
)


def replacements(operator: str, token: str) -> tuple[str, ...]:
    """Replacements ``operator`` makes for ``token`` (keywords compared in upper case)."""
    return OPERATORS[operator].get(token.upper(), ())
