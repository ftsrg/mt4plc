"""Operators, the generation engine, deterministic ids and ``apply`` (shared by every platform)."""

from mt4plc.mutation.apply import MutationMismatch, apply, mutated_line, undo
from mt4plc.mutation.engine import generate
from mt4plc.mutation.ids import IdCollision, check_unique, mutant_id
from mt4plc.mutation.operators import OPERATORS, replacements

__all__ = [
    "OPERATORS",
    "IdCollision",
    "MutationMismatch",
    "apply",
    "check_unique",
    "generate",
    "mutant_id",
    "mutated_line",
    "replacements",
    "undo",
]
