"""mutation/engine.py and operators.py: the old tool's operator sets on parse-tree candidates."""

from __future__ import annotations

import pytest

from mt4plc.model import Position, PouKind, PouSource, SourceRef, Span
from mt4plc.model.source import sha256_text
from mt4plc.mutation import OPERATORS, apply, generate, mutant_id, replacements
from mt4plc.mutation.operators import OPERATOR_TEXTS

REF = SourceRef("FB_A", "a.st")
# line 1 header, line 2 declaration with an operator-like default, lines 3-4 body, line 5 end.
TEXT = (
    "FUNCTION_BLOCK FB_A\n"
    "VAR x : INT := 1 + 2; END_VAR\n"
    "IF a > b THEN y := a - b; END_IF\n"
    "(* c < d *) z := a AND b;\n"
    "END_FUNCTION_BLOCK\n"
)


def _source(text: str = TEXT) -> PouSource:
    return PouSource(
        ref=REF,
        kind=PouKind.FUNCTION_BLOCK,
        text=text,
        extent=Span(Position(1, 1), Position(5, 19)),
        body=(Span(Position(3, 1), Position(5, 1)),),
    )


def test_operator_tables_are_the_old_tools_sets() -> None:
    assert replacements("ROR", ">") == (">=", "<=")
    assert replacements("ROR", "<") == (">=", "<=")
    assert replacements("ROR", ">=") == (">", "<")
    assert replacements("ROR", "<=") == (">", "<")
    assert replacements("ROR", "=") == ("<>",)
    assert replacements("ROR", "<>") == ("=",)
    assert replacements("AOR", "+") == ("-", "*", "/", "MOD")
    assert replacements("AOR", "-") == ("+", "*", "/", "MOD")
    assert replacements("AOR", "*") == ("+", "-", "/", "MOD")
    assert replacements("AOR", "/") == ("+", "-", "*", "MOD")
    assert replacements("AOR", "mod") == ("+", "-", "*", "/")
    assert replacements("LCR", "AND") == ("OR", "XOR")
    assert replacements("LCR", "or") == ("AND", "XOR")
    assert replacements("LCR", "XOR") == ("AND", "OR")
    assert replacements("LCR", "NOT") == ("",)
    assert replacements("LCR", "not") == ("",)
    assert replacements("LCR", ">") == ()
    assert replacements("AOR", "NOT") == ()
    assert list(OPERATORS) == ["AOR", "ROR", "LCR"]
    assert sorted(OPERATOR_TEXTS) == sorted(
        ["+", "-", "*", "/", "MOD", ">", "<", ">=", "<=", "=", "<>", "AND", "OR", "XOR", "NOT"]
    )


def test_generate_only_inside_the_body() -> None:
    mutants = generate(_source(), ["AOR", "ROR", "LCR"])
    # body: '>' at 3:6 (2 ROR), '-' at 3:22 (4 AOR), 'AND' at 4:20 (2 LCR) = 8.
    # Not mutated: '+' in the declaration (line 2), '<' inside the comment.
    assert [(m.line, m.col, m.operator, m.original, m.replacement) for m in mutants] == [
        (3, 6, "ROR", ">", ">="),
        (3, 6, "ROR", ">", "<="),
        (3, 22, "AOR", "-", "+"),
        (3, 22, "AOR", "-", "*"),
        (3, 22, "AOR", "-", "/"),
        (3, 22, "AOR", "-", "MOD"),
        (4, 20, "LCR", "AND", "OR"),
        (4, 20, "LCR", "AND", "XOR"),
    ]
    first = mutants[0]
    assert first.ref == REF
    assert first.id == mutant_id(REF, 3, 6, "ROR", ">", ">=")
    assert first.excluded is None


def test_generate_respects_the_operator_list_order() -> None:
    mutants = generate(_source("FUNCTION_BLOCK FB_A\n\na := b + c > d;\n\n\n"), ["ROR", "AOR"])
    assert [(m.col, m.operator) for m in mutants] == [(8, "AOR")] * 4 + [(12, "ROR")] * 2
    assert generate(_source(), ["LCR"]) == tuple(
        m for m in generate(_source(), ["LCR", "ROR"]) if m.operator == "LCR"
    )


def test_skip_division_mod_drops_those_replacements() -> None:
    mutants = generate(_source(), ["AOR"], skip_division_mod=True)
    assert [m.replacement for m in mutants] == ["+", "*"]
    # An original '/' or MOD is still mutated (to the other operators).
    text = "FUNCTION_BLOCK FB_A\n\na := b / c MOD d;\n\n\n"
    kept = generate(_source(text), ["AOR"], skip_division_mod=True)
    assert [(m.original, m.replacement) for m in kept] == [
        ("/", "+"),
        ("/", "-"),
        ("/", "*"),
        ("MOD", "+"),
        ("MOD", "-"),
        ("MOD", "*"),
    ]


def test_ids_are_unique_within_a_pou() -> None:
    mutants = generate(_source(), ["AOR", "ROR", "LCR"])
    assert len({m.id for m in mutants}) == len(mutants)


def test_skipping_division_and_mod_keeps_the_replacements_listed_after_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The skip is per replacement: a '/' or MOD in the middle of a table does not end the list."""
    monkeypatch.setattr(
        "mt4plc.mutation.engine.replacements",
        lambda operator, text: ("/", "+", "MOD", "-") if text == "*" else (),
    )
    text = "FUNCTION_BLOCK FB_A" + chr(10) * 2 + "a := b * c;" + chr(10) * 3
    kept = generate(_source(text), ["AOR"], skip_division_mod=True)
    assert [m.replacement for m in kept] == ["+", "-"]
    everything = generate(_source(text), ["AOR"], skip_division_mod=False)
    assert [m.replacement for m in everything] == ["/", "+", "MOD", "-"]


def test_not_is_removed() -> None:
    text = "FUNCTION_BLOCK FB_A" + chr(10) * 2 + "IF NOT a THEN b := 1; END_IF;" + chr(10) * 3
    (mutant,) = generate(_source(text), ["LCR"])
    assert (mutant.line, mutant.col, mutant.original, mutant.replacement) == (3, 4, "NOT", "")
    assert apply(text, mutant).split(chr(10))[2] == "IF  a THEN b := 1; END_IF;"


def test_every_mutant_records_the_hash_of_the_whole_text() -> None:
    mutants = generate(_source(), ["AOR", "ROR", "LCR"])
    assert {m.file_hash for m in mutants} == {sha256_text(TEXT)}
    assert sha256_text(TEXT).startswith("sha256:")
    # The hash is not part of the id.
    changed = TEXT.replace("END_FUNCTION_BLOCK", "END_FUNCTION_BLOCK (* changed *)")
    again = generate(_source(changed), ["AOR", "ROR", "LCR"])
    assert [m.id for m in again] == [m.id for m in mutants]
    assert {m.file_hash for m in again} == {sha256_text(changed)}
