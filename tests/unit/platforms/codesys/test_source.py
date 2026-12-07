"""platforms/codesys/source.py: the structure of one CODESYS 4 source file.

Positions are counted by hand: 1-based lines and character columns, CR not counted.
"""

from __future__ import annotations

import pytest

from mt4plc.model import Position, PouKind, Span, Variable
from mt4plc.platforms.codesys.source import FormatError, parse, scan
from tests.support import exact


def _span(a: int, b: int, c: int, d: int) -> Span:
    return Span(Position(a, b), Position(c, d))


FB = "\r\n".join(
    [
        "FUNCTION_BLOCK FB_A EXTENDS Lib.Base",  # 1
        "VAR_INPUT",  # 2
        "    a, b : INT := 1;",  # 3
        "    c AT %IX0.0 : BOOL;",  # 4
        "END_VAR",  # 5
        "VAR_OUTPUT q : ARRAY [0..3]   OF INT; END_VAR",  # 6: END_VAR at 39..45
        "VAR CONSTANT k : INT := (1 + 2); END_VAR",  # 7: END_VAR at 34..40
        "q[0] := a + b;",  # 8
        "END_FUNCTION_BLOCK",  # 9: 18 characters
        "",
    ]
)


def test_a_function_block_with_sections() -> None:
    s = parse(FB)
    assert (s.kind, s.name, s.extends) == (PouKind.FUNCTION_BLOCK, "FB_A", "Lib.Base")
    assert s.inputs == (Variable("a", "INT"), Variable("b", "INT"), Variable("c", "BOOL"))
    assert s.outputs == (Variable("q", "ARRAY [0..3] OF INT"),)
    assert s.in_outs == ()
    assert s.locals == (Variable("k", "INT"),)
    assert s.body == (_span(7, 41, 9, 1),)
    assert s.extent == _span(1, 1, 9, 19)
    assert s.accessors == ()


def test_the_same_positions_with_lf_line_endings() -> None:
    s = parse(FB.replace("\r\n", "\n"))
    assert s.body == (_span(7, 41, 9, 1),)
    assert s.extent == _span(1, 1, 9, 19)


def test_keywords_in_comments_pragmas_and_strings_do_not_count() -> None:
    text = (
        "FUNCTION F : INT // END_FUNCTION\n"
        "(* VAR (* nested END_VAR *) END_FUNCTION *)\n"
        "{attribute 'x'} F := 'END_FUNCTION $' VAR'; G := \"END_VAR\";\n"
        "END_FUNCTION\n"
    )
    s = parse(text)
    assert (s.kind, s.name, s.extends, s.locals) == (PouKind.FUNCTION, "F", None, ())
    # No section: the body starts on the line after the header.
    assert s.body == (_span(2, 1, 4, 1),)


def test_keywords_are_case_insensitive() -> None:
    text = "function_block fb\nvar_input x : int; end_var\nx := 1;\nend_function_block"
    s = parse(text)
    assert (s.kind, s.name, s.inputs) == (PouKind.FUNCTION_BLOCK, "fb", (Variable("x", "int"),))
    assert s.body == (_span(2, 27, 4, 1),)
    assert s.extent == _span(1, 1, 4, 19)


def test_a_property_with_two_accessors() -> None:
    text = (
        "PROPERTY_GET P : INT\n"  # 1
        "VAR t : INT; END_VAR\n"  # 2: END_VAR at 14..20
        "P := t;\n"  # 3
        "PROPERTY_SET P : INT\n"  # 4
        "t := P;\n"  # 5
        "END_PROPERTY\n"  # 6
    )
    s = parse(text)
    assert (s.kind, s.name, s.locals) == (PouKind.PROPERTY, "P", (Variable("t", "INT"),))
    assert s.body == (_span(2, 21, 4, 1), _span(5, 1, 6, 1))
    assert s.accessors == ("GET", "SET")
    assert s.extent == _span(1, 1, 6, 13)


def test_headers_with_modifiers_return_types_and_interfaces() -> None:
    method = parse("METHOD PUBLIC M : ARRAY [0..1] OF INT\nM[0] := 1;\nEND_METHOD")
    assert (method.kind, method.name, method.extends, method.body) == (
        PouKind.METHOD,
        "M",
        None,
        (_span(2, 1, 3, 1),),
    )
    fb = parse("FUNCTION_BLOCK ABSTRACT FB_X EXTENDS FB_Y IMPLEMENTS I_A, I_B\nEND_FUNCTION_BLOCK")
    assert (fb.name, fb.extends, fb.body) == ("FB_X", "FB_Y", (_span(2, 1, 2, 1),))
    program = parse("PROGRAM P IMPLEMENTS I_A\nEND_PROGRAM\n")
    assert (program.kind, program.name, program.extends) == (PouKind.PROGRAM, "P", None)


def test_a_one_line_object_has_an_empty_body() -> None:
    s = parse("FUNCTION F : INT END_FUNCTION")
    assert s.body == (_span(1, 18, 1, 18),)


def test_a_byte_order_mark_is_skipped() -> None:
    s = parse("﻿FUNCTION F : INT\nEND_FUNCTION")
    assert (s.kind, s.name) == (PouKind.FUNCTION, "F")


def test_scan_tokens() -> None:
    tokens = scan("a:=b..c<>d; 'x$'y' T#5MS")
    assert [(t.kind, t.text) for t in tokens] == [
        ("word", "a"),
        ("symbol", ":="),
        ("word", "b"),
        ("symbol", ".."),
        ("word", "c"),
        ("symbol", "<>"),
        ("word", "d"),
        ("symbol", ";"),
        ("string", "'x$'y'"),
        ("word", "T#5MS"),
    ]
    assert [t.upper for t in tokens[:2]] == ["A", ""]  # only words have an upper form
    assert (tokens[8].start, tokens[8].end) == (Position(1, 13), Position(1, 19))
    assert (tokens[8].offset, tokens[8].end_offset) == (12, 18)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "the file holds no POU"),
        ("(* only a comment *)\n", "the file holds no POU"),
        ("TYPE x : INT; END_TYPE", "line 1: expected a POU, found 'TYPE'"),
        ("PROPERTY P : INT\nEND_PROPERTY", "line 1: a PROPERTY needs PROPERTY_GET or PROPERTY_SET"),
        ("FUNCTION F : INT\nF := 1;\n", "line 2: expected END_FUNCTION at the end of the file"),
        (
            "FUNCTION F : INT\nEND_FUNCTION\nFUNCTION G : INT\nEND_FUNCTION",
            "line 2: unexpected END_FUNCTION in the body",
        ),
        (
            "FUNCTION_BLOCK A\nMETHOD M\nEND_FUNCTION_BLOCK",
            "line 2: unexpected METHOD in the body",
        ),
        (
            "FUNCTION F : INT\nF := 1;\nVAR x : INT; END_VAR\nEND_FUNCTION",
            "line 3: unexpected VAR in the body",
        ),
        (
            "FUNCTION F : INT\nF := 1; END_VAR\nEND_FUNCTION",
            "line 2: unexpected END_VAR in the body",
        ),
        ("FUNCTION F : INT\n(* open (* inner *)\nEND_FUNCTION", "line 2: comment is not closed"),
        ("FUNCTION F : INT\n(*)\nEND_FUNCTION", "line 2: comment is not closed"),
        ("FUNCTION F : INT\n{ open\nEND_FUNCTION", "line 2: pragma is not closed"),
        ("FUNCTION F : INT\nF := 'abc;\nEND_FUNCTION", "line 2: string is not closed"),
        ("FUNCTION F : INT\nVAR x : INT;\nEND_FUNCTION", "line 2: VAR is not closed by END_VAR"),
        ("FUNCTION F : INT\nVAR\nEND_FUNCTION", "line 2: VAR is not closed by END_VAR"),
        (
            "FUNCTION F : INT\nVAR x\n: := 1; END_VAR\nEND_FUNCTION",
            "line 2: declaration without a type",  # the declaration starts on line 2, ':' is on 3
        ),
        (
            "FUNCTION F : INT\nVAR x\ny : INT; END_VAR\nEND_FUNCTION",
            "line 2: declaration without a name",  # 'x' is on line 2, 'y' on 3
        ),
        (
            "FUNCTION_BLOCK\nVAR_INPUT x : INT; END_VAR\nEND_FUNCTION_BLOCK",
            "line 1: FUNCTION_BLOCK without a name",  # a section keyword is not a name
        ),
        (
            "FUNCTION_BLOCK\nFB_X\nEND_FUNCTION_BLOCK",
            "line 1: FUNCTION_BLOCK without a name",  # the name is on the next line
        ),
        ("FUNCTION F : INT\nVAR x; END_VAR\nEND_FUNCTION", "line 2: declaration without a type"),
        ("FUNCTION F : INT\nVAR x : ; END_VAR\nEND_FUNCTION", "line 2: declaration without a type"),
        (
            "FUNCTION F : INT\nVAR x : := 1; END_VAR\nEND_FUNCTION",
            "line 2: declaration without a type",
        ),
        (
            "FUNCTION F : INT\nVAR : INT; END_VAR\nEND_FUNCTION",
            "line 2: declaration without a name",
        ),
        (
            "FUNCTION F : INT\nVAR x y : INT; END_VAR\nEND_FUNCTION",
            "line 2: declaration without a name",
        ),
        (
            "FUNCTION F : INT\nVAR x, : INT; END_VAR\nEND_FUNCTION",
            "line 2: declaration without a name",
        ),
        ("FUNCTION_BLOCK\nEND_FUNCTION_BLOCK", "line 1: FUNCTION_BLOCK without a name"),
        ("FUNCTION_BLOCK PUBLIC\nEND_FUNCTION_BLOCK", "line 1: FUNCTION_BLOCK without a name"),
        ("FUNCTION : INT\nEND_FUNCTION", "line 1: FUNCTION without a name"),
        ("FUNCTION_BLOCK A EXTENDS\nEND_FUNCTION_BLOCK", "line 1: EXTENDS without a base name"),
        ("FUNCTION_BLOCK A EXTENDS b.\nEND_FUNCTION_BLOCK", "line 1: EXTENDS without a base name"),
        (
            "FUNCTION_BLOCK A EXTENDS b..c\nEND_FUNCTION_BLOCK",
            "line 1: EXTENDS without a base name",
        ),
        ("FUNCTION_BLOCK A EXTENDS 'b'\nEND_FUNCTION_BLOCK", "line 1: EXTENDS without a base name"),
        ("FUNCTION_BLOCK A B\nEND_FUNCTION_BLOCK", "line 1: unexpected 'B' in the header"),
        (
            "PROPERTY_GET P : INT\nPROPERTY_SET Q : INT\nEND_PROPERTY",
            "the accessors name different properties: ['P', 'Q']",
        ),
    ],
)
def test_layouts_it_does_not_know_fail_closed(text: str, message: str) -> None:
    with pytest.raises(FormatError, match=exact(message)):
        parse(text)


def test_declarations_split_at_semicolons_outside_brackets() -> None:
    text = (
        "FUNCTION_BLOCK A\n"
        "VAR\n"
        "    p : ST := (x := 1; y := [2, 3]);\n"  # no ';' inside brackets ends a declaration
        "    r : STRING(10) := 'a;b'\n"  # the last declaration may lack its ';'
        "END_VAR\n"
        "END_FUNCTION_BLOCK\n"
    )
    s = parse(text)
    assert s.locals == (Variable("p", "ST"), Variable("r", "STRING(10)"))


def test_a_header_with_two_modifiers() -> None:
    s = parse("METHOD PUBLIC FINAL M : INT\nEND_METHOD")
    assert (s.kind, s.name) == (PouKind.METHOD, "M")


def test_in_out_variables_are_their_own_group() -> None:
    text = (
        "FUNCTION_BLOCK A\n"
        "VAR_IN_OUT io : INT; END_VAR\n"
        "VAR_INPUT i : INT; END_VAR\n"
        "VAR_OUTPUT o : INT; END_VAR\n"
        "VAR_TEMP t : INT; END_VAR\n"
        "END_FUNCTION_BLOCK\n"
    )
    s = parse(text)
    assert s.in_outs == (Variable("io", "INT"),)
    assert (s.inputs, s.outputs) == ((Variable("i", "INT"),), (Variable("o", "INT"),))
    assert s.locals == (Variable("t", "INT"),)


def test_a_type_with_nested_brackets_ends_at_the_initial_value() -> None:
    s = parse("FUNCTION_BLOCK A\nVAR x : ARRAY[0..((2))] OF INT := 3; END_VAR\nEND_FUNCTION_BLOCK")
    assert s.locals == (Variable("x", "ARRAY[0..((2))] OF INT"),)


def test_a_return_type_runs_to_the_end_of_the_header() -> None:
    s = parse("FUNCTION F : ARRAY [0..1] OF INT\nEND_FUNCTION")
    assert (s.name, s.extends) == ("F", None)


def _words(text: str) -> list[str]:
    return [t.text for t in scan(text)]


def test_what_follows_a_comment_is_scanned_right_after_it() -> None:
    assert _words("(**)F (* a *)G(*(*b*)*)H") == ["F", "G", "H"]


def test_a_line_comment_ends_at_the_end_of_its_line() -> None:
    assert _words("x\na // b c\nd") == ["x", "a", "d"]
    assert _words("a // b c") == ["a"]  # the last line has no line break
    assert _words("a //") == ["a"]


def test_a_pragma_ends_at_its_own_closing_brace() -> None:
    assert _words("(* } *){a}b {c} d {e}") == ["b", "d"]


def test_an_escape_in_a_string_skips_one_character() -> None:
    assert _words("'$$' x") == ["'$$'", "x"]
    assert _words("'a$'b' x") == ["'a$'b'", "x"]
