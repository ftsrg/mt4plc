"""Mutation operators: a plain registry, no singletons (plan §4).

*Provisional (phase 1).* The replacement tables are the binary-operator tables of the old tool's
operator sets (``mutator/operators/*`` at the pinned commit); the unary ``NOT`` removal is left to
phase 2, which owns the operator sets.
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
    }
)

OPERATORS: Final[MappingProxyType[str, Table]] = MappingProxyType(
    {"AOR": AOR, "ROR": ROR, "LCR": LCR}
)


def replacements(operator: str, token: str) -> tuple[str, ...]:
    """Replacements ``operator`` makes for ``token`` (keywords compared in upper case)."""
    return OPERATORS[operator].get(token.upper(), ())
