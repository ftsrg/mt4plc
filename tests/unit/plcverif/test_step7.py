"""plcverif/step7.py: rewriting a job's sources for PLCverif's STEP 7 parser (phase 5b).

Expected values are worked out by hand from the module docstring's rules. The reserved names come
from PLCverif's grammar (``Step7Language.xtext`` and ``InternalStep7LanguageLexer.g`` in the
installed ``cern.plcverif.plc.step7`` plugin); the R3 texts are the fixture's
(tests/fixtures/reference/R3_ft_avg), whose recorded PLCverif logs show the two parse errors
these rewrites remove.
"""

from __future__ import annotations

import pytest

from mt4plc.plcverif import step7
from mt4plc.plcverif.step7 import (
    RESERVED_WORDS,
    Adapted,
    adapt,
    function_inputs,
    is_reserved,
    mask,
    named_calls,
)

INC1 = (
    "FUNCTION INC1:INT\n\n\tVAR_INPUT\n\t\tX :\tINT;\n\t\tN :\tINT;\n\tEND_VAR\n\n"
    "\tIF X >= N - 1 THEN\n\t\tINC1 := 0;\n\tELSE\n\t\tINC1 := X + 1;\n\tEND_IF;\nEND_FUNCTION\n"
)
ALIAS = "TYPE oscat_delay_buf :\n\tARRAY [0..31]   OF REAL;\nEND_TYPE\n"


# ====================================================================== reserved names


@pytest.mark.parametrize(
    "name",
    [
        "OK",
        "ok",
        "Name",
        "BEGIN",
        "TITLE",
        "VOID",
        "nop",
        "S5TIME",
        "Tia300",
        "DB",
        "dw",
        "MW10",  # a memory address: (I|Q|M|L|PQ|PI)(B|D|W)<digits>
        "ib0",
        "PQW2",
        "PIB1_0",
        "LD5",
        "DBW4",  # a data block field: DB(B|D|W)<digits>, D(D|W)<digits>
        "DD7",
        "DW2",
        "T1",  # a timer or a counter
        "c5",
        "T1_2",
        "REGION",  # read up to the end of the line
        "region_a",
        "END_REGIONS",
    ],
)
def test_reserved(name: str) -> None:
    assert is_reserved(name)


@pytest.mark.parametrize(
    "name",
    [
        "N",  # R3's input: not reserved (a job using it verifies, see the module docstring)
        "IN",
        "I",  # StlKeyword and memory prefixes are names in STEP 7 (rule IdLike)
        "X",
        "L",
        "MX",
        "IW",
        "SET",
        "INC",
        "SIN",
        "TO",
        "IF",  # CODESYS keywords are never renamed
        "INT",
        "TIME",
        "DIV",
        "EN",
        "T",
        "TON",
        "T1x",
        "DBX",
        "MW",
        "MW1A",
        "Speed",
        "OK_1",
    ],
)
def test_not_reserved(name: str) -> None:
    assert not is_reserved(name)


def test_the_reserved_words_are_upper_case_and_not_codesys_keywords() -> None:
    assert all(word == word.upper() for word in RESERVED_WORDS)
    assert not RESERVED_WORDS & {"IF", "AND", "INT", "TIME", "STRING", "VAR", "END_VAR", "EN"}


# ====================================================================== mask


def test_mask_blanks_comments_pragmas_and_strings_keeping_positions() -> None:
    text = "a := 'x,y'; (* c,\nd *) b := \"w$\"z\"; // e(\n{attribute 'f'} g"
    masked = mask(text)
    assert len(masked) == len(text)
    # "'x,y'" 5, "(* c," 5, "d *)" 4, the WSTRING 6, "// e(" 5, the pragma 15 characters
    assert masked == (
        "a := "
        + " " * 5
        + "; "
        + " " * 5
        + "\n"
        + " " * 4
        + " b := "
        + " " * 6
        + "; "
        + " " * 5
        + "\n"
        + " " * 15
        + " g"
    )


def test_replace_names_within_spans_counts_the_start_and_not_the_end() -> None:
    # _replace_names' "within" spans are half-open: a name that starts at a span's begin is in it,
    # one that starts at its end is not. The two "A"s start at 4 and 11.
    text = "a : A; b : A;"
    aliases = {"A": "INT"}
    replaced = step7._replace_names(text, step7._TYPE_USE, aliases, [(4, 5)])
    assert replaced == "a : INT; b : A;"
    assert step7._replace_names(text, step7._TYPE_USE, aliases, [(0, 4), (5, 11)]) == text


# ====================================================================== function inputs


def test_function_inputs_of_r3_inc1() -> None:
    assert function_inputs(INC1) == ("INC1", ("X", "N"))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("FUNCTION F : INT\nVAR_INPUT\n a, b : INT;\n c:BOOL;\nEND_VAR\n", ("F", ("a", "b", "c"))),
        (  # several VAR_INPUT sections, comments and a CONSTANT qualifier
            "(* head *) FUNCTION F : INT\nVAR_INPUT CONSTANT\n a : INT; (* x : y; *)\nEND_VAR\n"
            "VAR\n t : INT;\nEND_VAR\nVAR_INPUT\n b : INT := 3;\nEND_VAR\n",
            ("F", ("a", "b")),
        ),
        ("FUNCTION F : INT\nVAR\n t : INT;\nEND_VAR\nF := 1;\n", ("F", ())),
        (  # an empty declaration is skipped, the ones after it are still read
            "FUNCTION F : INT\nVAR_INPUT\n a : INT;;\n b : INT;\nEND_VAR\n",
            ("F", ("a", "b")),
        ),
    ],
)
def test_function_inputs(text: str, expected: tuple[str, tuple[str, ...]]) -> None:
    assert function_inputs(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "FUNCTION_BLOCK F\nVAR_INPUT\n a : INT;\nEND_VAR\n",
        "PROGRAM P\nVAR_INPUT\n a : INT;\nEND_VAR\n",
        "FUNCTION F : INT\nVAR_INPUT\n a : INT;\nEND_VAR\nVAR_OUTPUT\n q : INT;\nEND_VAR\n",
        "FUNCTION F : INT\nVAR_IN_OUT\n a : INT;\nEND_VAR\n",
        "FUNCTION F : INT\nVAR_INPUT\n a AT %IX0.0 : BOOL;\nEND_VAR\n",
    ],
)
def test_function_inputs_refuses(text: str) -> None:
    assert function_inputs(text) is None


# ====================================================================== named calls

FUNCTIONS = {"INC1": ("X", "N"), "F": ("P", "Q")}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("i := INC1(i, N);", "i := INC1(X := i, N := N);"),  # R3 DELAY line 33
        ("i := INC1( i ,N );", "i := INC1( X := i ,N := N );"),  # spacing kept
        ("i := inc1(i, n);", "i := inc1(X := i, N := n);"),  # names are case-insensitive
        ("i := INC1 (i, N);", "i := INC1 (X := i, N := N);"),
        ("y := INC1(INC1(a, b), N);", "y := INC1(X := INC1(X := a, N := b), N := N);"),
        ("y := INC1(g(a, b), buf[i, j]);", "y := INC1(X := g(a, b), N := buf[i, j]);"),
        ("y := F('a,b', c);", "y := F(P := 'a,b', Q := c);"),
        ("y := INC1(i (* a, b *), N);", "y := INC1(X := i (* a, b *), N := N);"),
        ("y := INC1(i,\n\tN);", "y := INC1(X := i,\n\tN := N);"),
        # a "," two brackets deep does not split the arguments
        ("y := INC1(g(h(a, b)), N);", "y := INC1(X := g(h(a, b)), N := N);"),
        # a ":=" inside brackets (a nested call's named parameter) does not name the argument
        ("y := INC1(g(h(x), p := 1), N);", "y := INC1(X := g(h(x), p := 1), N := N);"),
        # a call of a function that is not the job's, before it, is passed over
        ("y := LIMIT(0, 1, 2) + INC1(i, N);", "y := LIMIT(0, 1, 2) + INC1(X := i, N := N);"),
        # so is a call of the job's function that stays as it is (a single argument)
        ("y := INC1(i) + INC1(a, b);", "y := INC1(i) + INC1(X := a, N := b);"),
    ],
)
def test_positional_calls_get_parameter_names(text: str, expected: str) -> None:
    assert named_calls(text, FUNCTIONS) == expected


@pytest.mark.parametrize(
    "text",
    [
        "y := INC1(i);",  # a single argument may stay unnamed
        "y := INC1();",
        "y := INC1(X := i, N := N);",  # already named
        "y := INC1(i, N := N);",  # mixed
        "y := INC1(i, Q => N);",
        "y := INC1((i) := 1, N);",  # a ":=" after a bracketed part is still outside brackets
        "y := INC1(a, b, c);",  # not as many arguments as inputs
        "y := LIMIT(0, N, 32);",  # not a function of the job
        "y := inst.INC1(i, N);",  # a method
        "y := INC1(i, N;",  # not closed
        "(* INC1(i, N) *) s := 'INC1(i, N)';",  # comments and strings are not code
    ],
)
def test_calls_left_as_they_are(text: str) -> None:
    assert named_calls(text, FUNCTIONS) == text


# ====================================================================== adapt


def test_adapt_r3_inlines_the_alias_and_names_the_calls() -> None:
    delay = (
        "FUNCTION_BLOCK DELAY\n\tVAR\n\t\tbuf :\toscat_delay_buf;\n\t\ti :\tINT;\n\tEND_VAR\n"
        "\ti := INC1(i, N);\nEND_FUNCTION_BLOCK\n"
    )
    adapted = adapt([delay, INC1], [ALIAS])
    assert adapted.pous == (
        "FUNCTION_BLOCK DELAY\n\tVAR\n\t\tbuf :\tARRAY [0..31] OF REAL;\n\t\ti :\tINT;\n\tEND_VAR\n"
        "\ti := INC1(X := i, N := N);\nEND_FUNCTION_BLOCK\n",
        INC1,
    )
    assert adapted.declarations == (None,)  # it held only the alias
    assert (dict(adapted.renamed), dict(adapted.original)) == ({}, {})


def test_adapt_keeps_structs_enums_and_other_text_of_a_declaration() -> None:
    struct = "TYPE S :\nSTRUCT\n  a : INT;\nEND_STRUCT\nEND_TYPE\n"
    enum = "TYPE E : (red, green) := red;\nEND_TYPE\n"
    mixed = "TYPE A : INT := 5;\nEND_TYPE\n" + struct
    adapted = adapt(["FUNCTION_BLOCK F\nVAR\n s : S; e : E; a : A;\nEND_VAR\n"], [mixed, enum])
    assert adapted.declarations == ("\n" + struct, enum)
    assert adapted.pous == ("FUNCTION_BLOCK F\nVAR\n s : S; e : E; a : INT;\nEND_VAR\n",)


def test_adapt_inlines_an_alias_after_a_struct_of_the_same_text() -> None:
    # only the ";" is cut from an alias' type: "BOX" keeps its X
    struct = "TYPE S : STRUCT a : INT; END_STRUCT END_TYPE\n"
    adapted = adapt(
        ["FUNCTION_BLOCK F\nVAR\n b : B; s : S;\nEND_VAR\n"],
        [struct + "TYPE B : BOX; END_TYPE\n"],
    )
    assert adapted.pous == ("FUNCTION_BLOCK F\nVAR\n b : BOX; s : S;\nEND_VAR\n",)
    assert adapted.declarations == (struct + "\n",)


def test_adapt_resolves_aliases_of_aliases_and_skips_members_and_comments() -> None:
    declarations = ["TYPE B : ARRAY [1..2] OF A; END_TYPE\n", "TYPE A : INT; END_TYPE\n"]
    pou = "FUNCTION_BLOCK F\nVAR\n x : B; (* B *)\nEND_VAR\nx[1] := s.B + A#1;\n"
    adapted = adapt([pou], declarations)
    assert adapted.pous == (
        "FUNCTION_BLOCK F\nVAR\n x : ARRAY [1..2] OF INT; (* B *)\nEND_VAR\nx[1] := s.B + A#1;\n",
    )
    assert adapted.declarations == (None, None)


def test_adapt_renames_reserved_names_everywhere() -> None:
    fb = (
        "FUNCTION_BLOCK F\nVAR_INPUT\n  Ok : BOOL;\n  dw : WORD;\nEND_VAR\n"
        "VAR\n  t1 : G;\nEND_VAR\n"
        "t1(OK := ok);\ndw := DW#16#FF; (* OK *)\nmsg := 'OK';\n"
    )
    g = "FUNCTION_BLOCK G\nVAR_INPUT\n  OK : BOOL;\nEND_VAR\nIF t1.OK THEN END_IF;\n"
    adapted = adapt([fb, g])
    assert adapted.pous == (
        "FUNCTION_BLOCK F\nVAR_INPUT\n  S7_Ok : BOOL;\n  S7_dw : WORD;\nEND_VAR\n"
        "VAR\n  S7_t1 : G;\nEND_VAR\n"
        "S7_t1(S7_Ok := S7_Ok);\nS7_dw := DW#16#FF; (* OK *)\nmsg := 'OK';\n",
        "FUNCTION_BLOCK G\nVAR_INPUT\n  S7_Ok : BOOL;\nEND_VAR\nIF S7_t1.S7_Ok THEN END_IF;\n",
    )
    # the first spelling seen names the new name; it maps back to that spelling
    assert dict(adapted.renamed) == {"DW": "S7_dw", "OK": "S7_Ok", "T1": "S7_t1"}
    assert dict(adapted.original) == {"S7_dw": "dw", "S7_Ok": "Ok", "S7_t1": "t1"}
    assert adapted.name("ok") == "S7_Ok"
    assert adapted.name("Speed") == "Speed"


def test_adapt_avoids_names_that_are_taken() -> None:
    adapted = adapt(["FUNCTION_BLOCK F\nVAR\n OK, s7_ok, S72_OK : BOOL;\nEND_VAR\n"])
    assert adapted.pous == ("FUNCTION_BLOCK F\nVAR\n S73_OK, s7_ok, S72_OK : BOOL;\nEND_VAR\n",)
    assert dict(adapted.original) == {"S73_OK": "OK"}


def test_adapt_numbers_a_taken_name_from_2() -> None:
    adapted = adapt(["FUNCTION_BLOCK F\nVAR\n OK, s7_ok : BOOL;\nEND_VAR\n"])
    assert adapted.pous == ("FUNCTION_BLOCK F\nVAR\n S72_OK, s7_ok : BOOL;\nEND_VAR\n",)
    assert dict(adapted.original) == {"S72_OK": "OK"}


def test_adapt_names_calls_of_renamed_and_mutant_functions() -> None:
    # the function list is read after the renaming, from every POU text of the job
    fn = "FUNCTION Fn_Mut_m_1 : INT\nVAR_INPUT\n name : INT;\n b : INT;\nEND_VAR\n"
    adapted = adapt(["y := Fn_Mut_m_1(a, NAME);\n", fn])
    # the first spelling seen is the call's NAME
    assert adapted.pous[0] == "y := Fn_Mut_m_1(S7_NAME := a, b := S7_NAME);\n"


def test_adapt_without_anything_to_do() -> None:
    texts = ["FUNCTION_BLOCK F\nVAR_INPUT\n a : INT;\nEND_VAR\nb := a;\n"]
    assert adapt(texts) == Adapted(tuple(texts), ())


# ---------------------------------------------------------------------- code review (phase 5b)


def test_adapt_resolves_an_alias_whose_type_is_another_alias() -> None:
    # review finding 1: "TYPE B : A;" has a bare alias name as its whole type
    adapted = adapt(
        ["FUNCTION_BLOCK F\nVAR\n x : B;\nEND_VAR\n"],
        ["TYPE B : A; END_TYPE\n", "TYPE A : INT; END_TYPE\n"],
    )
    assert adapted.pous == ("FUNCTION_BLOCK F\nVAR\n x : INT;\nEND_VAR\n",)
    assert adapted.declarations == (None, None)


def test_adapt_resolves_a_chain_of_three_aliases_in_any_order() -> None:
    chain = "TYPE C : b; END_TYPE\nTYPE A : ARRAY [0..1] OF INT; END_TYPE\nTYPE B : a; END_TYPE\n"
    adapted = adapt(["FUNCTION_BLOCK F\nVAR\n x : C;\n y : POINTER TO B;\nEND_VAR\n"], [chain])
    assert adapted.pous == (
        "FUNCTION_BLOCK F\nVAR\n x : ARRAY [0..1] OF INT;\n y : POINTER TO ARRAY [0..1] OF INT;"
        "\nEND_VAR\n",
    )
    assert adapted.declarations == (None,)  # three aliases and line breaks only


BUF = "TYPE BUF : ARRAY [0..1] OF INT; END_TYPE\n"
BUF_TYPE = "ARRAY [0..1] OF INT"


def test_adapt_never_inlines_an_alias_in_a_body() -> None:
    # review finding 2: a CASE label, a jump label and a FOR bound are no type positions
    body = (
        "CASE i OF\n1: Buf := 2;\n2: buf := 3;\nEND_CASE;\n"
        "lbl: BUF := 4;\n"
        "FOR i := 0 TO buf DO\n  i := i;\nEND_FOR;\n"
    )
    fb = (
        "FUNCTION_BLOCK F\nVAR_INPUT\n  buf : INT;\nEND_VAR\nVAR\n  b : Buf;\n  i : INT;\nEND_VAR\n"
        + body
    )
    adapted = adapt([fb], [BUF])
    assert adapted.pous == (fb.replace("  b : Buf;", f"  b : {BUF_TYPE};"),)


def test_adapt_inlines_an_alias_in_every_declaration_part() -> None:
    # VAR blocks of any kind, a FUNCTION's return type, a METHOD's and a PROPERTY's, struct
    # members of a kept TYPE, a global declaration, POINTER TO / REFERENCE TO / ARRAY OF
    fn = "FUNCTION G : buf\nVAR_INPUT\n  a : REFERENCE TO Buf;\nEND_VAR\nG := a;\n"
    method = "METHOD M : BUF\nVAR_TEMP\n  t : ARRAY [1..2] OF buf;\nEND_VAR\nM := t[1];\n"
    prop = "PROPERTY P : Buf\n"
    struct = "TYPE S :\nSTRUCT\n  m : buf;\nEND_STRUCT\nEND_TYPE\n"
    gvl = "VAR_GLOBAL\n  g : BUF;\nEND_VAR\n"
    adapted = adapt([fn, method, prop], [BUF + struct, gvl])
    assert adapted.pous == (
        f"FUNCTION G : {BUF_TYPE}\nVAR_INPUT\n  a : REFERENCE TO {BUF_TYPE};\nEND_VAR\nG := a;\n",
        f"METHOD M : {BUF_TYPE}\nVAR_TEMP\n  t : ARRAY [1..2] OF {BUF_TYPE};\nEND_VAR\n"
        "M := t[1];\n",
        f"PROPERTY P : {BUF_TYPE}\n",
    )
    assert adapted.declarations == (
        f"\nTYPE S :\nSTRUCT\n  m : {BUF_TYPE};\nEND_STRUCT\nEND_TYPE\n",
        f"VAR_GLOBAL\n  g : {BUF_TYPE};\nEND_VAR\n",
    )


def test_adapt_does_not_take_a_variable_named_like_var_for_a_var_block() -> None:
    # "var_count" is a name, not VAR_<kind>: the body from it to the METHOD's END_VAR is no
    # declaration part
    fb = (
        "FUNCTION_BLOCK F\nVAR\n  var_count : INT;\nEND_VAR\n"
        "var_count := 1;\nCASE var_count OF\n1: buf := 2;\nEND_CASE;\n"
        "METHOD M\nVAR\n  z : INT;\nEND_VAR\n"
    )
    assert adapt([fb], [BUF]).pous == (fb,)
