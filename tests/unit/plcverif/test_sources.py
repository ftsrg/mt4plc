"""plcverif/sources.py: the PLCverif source set of one mutant (new code, phase 5).

Expected texts are worked out by hand from the module docstring's rules on the small sources
below: T (the target FB) declares an instance of H1 and a variable of TYPE_A; H1 calls F2; U is
not reached from T.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from mt4plc.model import Mutant, Position, PouKind, PouSource, SourceRef, Span
from mt4plc.mutation import MutationMismatch
from mt4plc.plcverif.sources import (
    SourceSetError,
    comparison_set,
    identifiers,
    mutant_name,
    mutated_pou_text,
    normalize,
    reaches,
    rename,
    write_source_set,
)
from tests.support import exact

T = "\n".join(
    [
        "FUNCTION_BLOCK T",
        "VAR_INPUT",
        "  i : INT;",
        "END_VAR",
        "VAR_OUTPUT",
        "  o : INT;",
        "END_VAR",
        "VAR",
        "  h : H1;",
        "  a : TYPE_A;",
        "END_VAR",
        "h(x := i);",
        "o := h.y + 1;",
        "END_FUNCTION_BLOCK",
    ]
)
H1 = "\n".join(
    [
        "FUNCTION_BLOCK H1",
        "VAR_INPUT",
        "  x : INT;",
        "END_VAR",
        "VAR_OUTPUT",
        "  y : INT;",
        "END_VAR",
        "y := F2(x) * 2;",
        "END_FUNCTION_BLOCK",
    ]
)
F2 = "FUNCTION F2 : INT\nVAR_INPUT\n  v : INT;\nEND_VAR\nF2 := v - 1;\nEND_FUNCTION"
U = "FUNCTION U : INT\nU := 0;\nEND_FUNCTION"
POUS = {"T": T, "H1": H1, "F2": F2, "U": U}
# Structures, not aliases: aliases are inlined (plcverif/step7.py, see the R3 test below).
TYPE_A = "TYPE TYPE_A : STRUCT b : TYPE_B; END_STRUCT END_TYPE"
TYPE_B = "TYPE TYPE_B : STRUCT n : INT; END_STRUCT END_TYPE"
UNUSED = "TYPE UNUSED : INT; END_TYPE"
GLOBALS = "VAR_GLOBAL\n  g : INT;\nEND_VAR"
DECLARATIONS = (TYPE_A, TYPE_B, UNUSED, GLOBALS)
DECLARED = (
    ("dependencies/TYPE_A.scl", TYPE_A),
    ("dependencies/TYPE_B.scl", TYPE_B),
    ("dependencies/declaration_3.scl", GLOBALS),  # the third declaration included
)


def resolve(name: str) -> tuple[str, str] | None:
    for pou, text in POUS.items():
        if pou.upper() == name.upper():
            return pou, text
    return None


# ---------------------------------------------------------------------- text helpers


def test_identifiers_skip_comments_strings_and_members() -> None:
    text = "a := b.c; (* D *) // E\ns := 'F$'G'; x := \"H\" + INT#5 + T#2s;"
    assert identifiers(text) == {"A", "B", "S", "X", "INT", "T"}


def test_identifiers_of_a_comment_over_several_lines() -> None:
    assert identifiers("(* a\nb *) c") == {"C"}


def test_rename_is_case_insensitive_and_leaves_members_comments_and_strings() -> None:
    text = "buff : delay; buff.delay := DELAY(1); (* delay *) 'delay' Delay2"
    assert rename(text, {"Delay": "D_M"}) == (
        "buff : D_M; buff.delay := D_M(1); (* delay *) 'delay' Delay2"
    )


def test_normalize_makes_lf_and_drops_initial_values() -> None:
    assert normalize("VAR\r\n  x : INT := 5;\r\n  y : BOOL;\r\nEND_VAR\r\n") == (
        "VAR\n  x : INT;\n  y : BOOL;\nEND_VAR\n"
    )


def test_mutant_name() -> None:
    assert mutant_name("FT_AVG", "m_1a2b3c4d") == "FT_AVG_Mut_m_1a2b3c4d"


def _source() -> PouSource:
    text = "X\nFUNCTION_BLOCK F\na := b > c;\nEND_FUNCTION_BLOCK\nY\n"
    ref = SourceRef("F", "f.st")
    # extent: line 2 col 1 up to the end of line 4 ("END_FUNCTION_BLOCK" has 18 characters)
    extent = Span(Position(2, 1), Position(4, 19))
    return PouSource(ref, PouKind.FUNCTION_BLOCK, text, extent, (Span(Position(3, 1), extent.end),))


def test_mutated_pou_text_is_the_extent_with_the_mutant_applied() -> None:
    mutant = Mutant("m_1", SourceRef("F", "f.st"), 3, 8, "ROR", ">", ">=")
    assert mutated_pou_text(_source(), mutant) == (
        "FUNCTION_BLOCK F\na := b >= c;\nEND_FUNCTION_BLOCK"
    )
    removal = Mutant("m_2", SourceRef("F", "f.st"), 3, 8, "ROR", ">", "")  # the end moves back
    assert (
        mutated_pou_text(_source(), removal) == "FUNCTION_BLOCK F\na := b  c;\nEND_FUNCTION_BLOCK"
    )


def test_mutated_pou_text_refuses_a_token_that_moved() -> None:
    mutant = Mutant("m_1", SourceRef("F", "f.st"), 3, 3, "ROR", ">", ">=")
    with pytest.raises(MutationMismatch):
        mutated_pou_text(_source(), mutant)


# ---------------------------------------------------------------------- comparison sets


def test_a_mutant_in_the_target() -> None:
    mutated = T.replace("h.y + 1", "h.y - 1")
    result = comparison_set(
        target="t",  # names are case-insensitive; the declared spelling is used
        mutated_pou="T",
        mutated_text=mutated,
        mutant_id="m_1",
        resolve=resolve,
        declarations=DECLARATIONS,
    )
    assert result.target == "T"
    assert result.mutant_name == "T_Mut_m_1"
    assert result.original_text == T
    assert result.mutant_text == mutated.replace("FUNCTION_BLOCK T", "FUNCTION_BLOCK T_Mut_m_1")
    # reached from T: H1, then F2 (through H1); U is not reached
    assert result.dependencies == (
        ("dependencies/H1.scl", H1),
        ("dependencies/F2.scl", F2),
        *DECLARED,
    )


def test_declarations_after_an_alias_only_one_are_still_written() -> None:
    # SPEED is an alias: inlined, and its declaration left out; the ones after it still count,
    # and the numbering of unnamed declarations still counts it (GLOBALS is the fourth included)
    speed = "TYPE SPEED : INT; END_TYPE"
    t = T.replace("  i : INT;", "  i : SPEED;")
    result = comparison_set(
        target="T",
        mutated_pou="T",
        mutated_text=t.replace("h.y + 1", "h.y - 1"),
        mutant_id="m_1",
        resolve=lambda name: ("T", t) if name.upper() == "T" else resolve(name),
        declarations=(speed, *DECLARATIONS),
    )
    assert result.original_text == T
    assert result.dependencies == (
        ("dependencies/H1.scl", H1),
        ("dependencies/F2.scl", F2),
        ("dependencies/TYPE_A.scl", TYPE_A),
        ("dependencies/TYPE_B.scl", TYPE_B),
        ("dependencies/declaration_4.scl", GLOBALS),
    )


def test_a_mutant_in_a_helper_renames_the_call_path() -> None:
    mutated = F2.replace("v - 1", "v + 1")
    result = comparison_set(
        target="T",
        mutated_pou="F2",
        mutated_text=mutated,
        mutant_id="m_2",
        resolve=resolve,
        declarations=DECLARATIONS,
    )
    assert result.original_text == T
    assert result.mutant_text == T.replace("FUNCTION_BLOCK T", "FUNCTION_BLOCK T_Mut_m_2").replace(
        "h : H1;", "h : H1_Mut_m_2;"
    )
    f2_copy = (
        "FUNCTION F2_Mut_m_2 : INT\nVAR_INPUT\n  v : INT;\nEND_VAR\n"
        "F2_Mut_m_2 := v + 1;\nEND_FUNCTION"
    )
    h1_copy = H1.replace("FUNCTION_BLOCK H1", "FUNCTION_BLOCK H1_Mut_m_2").replace(
        "F2(x)", "F2_Mut_m_2(x)"
    )
    assert result.dependencies == (
        ("dependencies/H1.scl", H1),
        ("dependencies/F2.scl", F2),
        ("dependencies/F2_Mut_m_2.scl", f2_copy),
        ("dependencies/H1_Mut_m_2.scl", h1_copy),
        *DECLARED,
    )


def test_a_mutant_in_a_pou_the_target_does_not_reach_is_refused() -> None:
    # The mutant copy of T would be T unchanged, and PLCverif would prove it "equivalent".
    message = "u is not reached from the body of T: PLCverif cannot judge mutant m_3 on T"
    with pytest.raises(SourceSetError, match=exact(message)):
        comparison_set(
            target="T",
            mutated_pou="u",
            mutated_text=U.replace("0", "1"),
            mutant_id="m_3",
            resolve=resolve,
        )


def test_reaches() -> None:
    assert reaches("T", "T", resolve)
    assert reaches("T", "h1", resolve)  # called by T
    assert reaches("t", "F2", resolve)  # through H1
    assert not reaches("T", "U", resolve)
    assert not reaches("H1", "T", resolve)  # callers are not reached
    assert not reaches("NOPE", "T", resolve)  # not a POU


def _function(name: str, body: str) -> str:
    return f"FUNCTION {name} : INT\nVAR_INPUT\n  v : INT;\nEND_VAR\n{body}\nEND_FUNCTION"


def test_a_mutant_deep_in_a_call_path_renames_every_caller_and_no_other_pou() -> None:
    # T2 calls A and D, A calls B, B calls C; the mutant is in C. On the path: T2, A, B, C;
    # D is reached but does not reach C.
    t2 = (
        "FUNCTION_BLOCK T2\nVAR_INPUT\n  i : INT;\nEND_VAR\nVAR_OUTPUT\n  o : INT;\nEND_VAR\n"
        "o := A(i) + D(i);\nEND_FUNCTION_BLOCK"
    )
    pous = {
        "T2": t2,
        "A": _function("A", "A := B(v);"),
        "B": _function("B", "B := C(v);"),
        "C": _function("C", "C := v + 1;"),
        "D": _function("D", "D := v;"),
    }

    def resolve_deep(name: str) -> tuple[str, str] | None:
        return (name, pous[name]) if name in pous else None

    result = comparison_set(
        target="T2",
        mutated_pou="C",
        mutated_text=_function("C", "C := v - 1;"),
        mutant_id="m_7",
        resolve=resolve_deep,
    )
    assert result.mutant_text == t2.replace("T2", "T2_Mut_m_7").replace("A(i)", "A_Mut_m_7(i)")
    # reached, in the order found (T2's callees A and D by name, then B, then C), then the
    # renamed copies by name
    assert result.dependencies == (
        ("dependencies/A.scl", pous["A"]),
        ("dependencies/D.scl", pous["D"]),
        ("dependencies/B.scl", pous["B"]),
        ("dependencies/C.scl", pous["C"]),
        ("dependencies/A_Mut_m_7.scl", _function("A_Mut_m_7", "A_Mut_m_7 := B_Mut_m_7(v);")),
        ("dependencies/B_Mut_m_7.scl", _function("B_Mut_m_7", "B_Mut_m_7 := C_Mut_m_7(v);")),
        ("dependencies/C_Mut_m_7.scl", _function("C_Mut_m_7", "C_Mut_m_7 := v - 1;")),
    )


def test_texts_are_normalized() -> None:
    crlf = {"T": T.replace("  i : INT;", "  i : INT := 3;").replace("\n", "\r\n")}

    def resolve_crlf(name: str) -> tuple[str, str] | None:
        return ("T", crlf["T"]) if name.upper() == "T" else resolve(name)

    result = comparison_set(
        target="T",
        mutated_pou="T",
        mutated_text=crlf["T"],
        mutant_id="m_4",
        resolve=resolve_crlf,
        # a member's initial value is dropped (a declaration line ``name : type := value;``)
        declarations=("TYPE TYPE_A :\r\nSTRUCT\r\n  x : INT := 1;\r\nEND_STRUCT\r\nEND_TYPE",),
    )
    assert result.original_text == T
    assert result.mutant_text == T.replace("FUNCTION_BLOCK T", "FUNCTION_BLOCK T_Mut_m_4")
    assert result.dependencies[-1] == (
        "dependencies/TYPE_A.scl",
        "TYPE TYPE_A :\nSTRUCT\n  x : INT;\nEND_STRUCT\nEND_TYPE",
    )


def test_an_unknown_target_is_refused() -> None:
    with pytest.raises(SourceSetError, match=exact("NOPE is not a POU of the project")):
        comparison_set(
            target="NOPE", mutated_pou="NOPE", mutated_text="", mutant_id="m_5", resolve=resolve
        )


# ---------------------------------------------------------------------- writing


def test_write_source_set(tmp_path: Path) -> None:
    result = comparison_set(
        target="T",
        mutated_pou="F2",
        mutated_text=F2.replace("v - 1", "v + 1"),
        mutant_id="m_2",
        resolve=resolve,
        declarations=(TYPE_A, TYPE_B),
    )
    paths = write_source_set(result, tmp_path / "job")
    job = tmp_path / "job"
    assert [p.relative_to(job).as_posix() for p in paths] == [
        "T.scl",
        "T_Mut_m_2.scl",
        "test.scl",
        "dependencies/H1.scl",
        "dependencies/F2.scl",
        "dependencies/F2_Mut_m_2.scl",
        "dependencies/H1_Mut_m_2.scl",
        "dependencies/TYPE_A.scl",
        "dependencies/TYPE_B.scl",
    ]
    assert (job / "dependencies" / "H1.scl").read_bytes() == (H1 + "\n").encode()
    assert (job / "T.scl").read_bytes() == (T + "\n").encode()
    harness = (job / "test.scl").read_text(encoding="utf-8")
    assert "  original : T;\n  mutant : T_Mut_m_2;\n" in harness
    assert all(b"\r" not in p.read_bytes() for p in paths)


@pytest.mark.usefixtures("windows_text_defaults")
def test_write_source_set_writes_utf8_lf_and_makes_folders(tmp_path: Path) -> None:
    base = comparison_set(
        target="T", mutated_pou="T", mutated_text=T, mutant_id="m_8", resolve=resolve
    )
    text = "\n  (* über *)\nTYPE X : INT; END_TYPE\n\n"
    result = dataclasses.replace(base, dependencies=(("deep/er/X.scl", text),))
    paths = write_source_set(result, tmp_path / "job")
    assert paths[-1] == tmp_path / "job" / "deep" / "er" / "X.scl"
    # trailing whitespace stripped and one LF added, leading whitespace kept; UTF-8 with LF
    assert paths[-1].read_bytes() == "\n  (* über *)\nTYPE X : INT; END_TYPE\n".encode()


def test_a_target_without_inputs_or_outputs_cannot_be_compared(tmp_path: Path) -> None:
    bare = "FUNCTION_BLOCK B\nVAR\n  z : INT;\nEND_VAR\nz := z + 1;\nEND_FUNCTION_BLOCK"
    result = comparison_set(
        target="B",
        mutated_pou="B",
        mutated_text=bare,
        mutant_id="m_6",
        resolve=lambda name: ("B", bare) if name.upper() == "B" else None,
    )
    with pytest.raises(ValueError, match="requires I/O declarations for B"):
        write_source_set(result, tmp_path)


# ---------------------------------------------------------------------- STEP 7 rewrites (phase 5b)

R3_APP = (
    Path(__file__).parents[2]
    / "fixtures"
    / "reference"
    / "R3_ft_avg"
    / "human_plcbead_FT_AVG_enhanced.fbsdev"
    / "Application.iecapp^"
)


def _r3(file: str) -> str:
    return (R3_APP / file).read_text(encoding="utf-8")


def test_r3_helper_mutant_gets_the_alias_inlined_and_named_calls() -> None:
    # R3's recorded PLCverif logs: "mismatched input 'ARRAY' expecting 'STRUCT'" (the alias) and
    # "mismatched input ',' expecting ')'" / "missing ';' at 'N'" (the positional calls).
    pous = {"FT_AVG": _r3("FT_AVG.fb.st"), "DELAY": _r3("DELAY.fb.st"), "INC1": _r3("INC1.fn.st")}

    def resolve_r3(name: str) -> tuple[str, str] | None:
        return next(((p, t) for p, t in pous.items() if p == name.upper()), None)

    result = comparison_set(
        target="FT_AVG",
        mutated_pou="DELAY",
        mutated_text=pous["DELAY"].replace("LIMIT(0,N,32) - 1", "LIMIT(0,N,32) + 1"),
        mutant_id="m_9",
        resolve=resolve_r3,
        declarations=(_r3("oscat_delay_buf.alias"),),
    )
    files = dict(result.dependencies)
    # the alias-only declaration is left out; FT_AVG reaches DELAY, DELAY reaches INC1
    assert list(files) == [
        "dependencies/DELAY.scl",
        "dependencies/INC1.scl",
        "dependencies/DELAY_Mut_m_9.scl",
    ]
    for name in ("dependencies/DELAY.scl", "dependencies/DELAY_Mut_m_9.scl"):
        assert "\t\tbuf :\tARRAY [0..31] OF REAL;\n" in files[name]
        assert "oscat_delay_buf" not in files[name]
        assert "\t\ti := INC1(X := i, N := N);\n" in files[name]
    # LIMIT is not a function of the job: left as it is
    assert "\tstop := LIMIT(0,N,32) + 1;\n" in files["dependencies/DELAY_Mut_m_9.scl"]
    assert "\tstop := LIMIT(0,N,32) - 1;\n" in files["dependencies/DELAY.scl"]
    assert "\tbuff.N := LIMIT(0, N, 32);\n" in result.original_text
    assert "\t\tbuff :\tDELAY_Mut_m_9;\n" in result.mutant_text
    assert (result.target, result.mutant_name, result.names) == ("FT_AVG", "FT_AVG_Mut_m_9", ())


def test_reserved_names_are_renamed_and_mapped_back() -> None:
    t1 = (
        "FUNCTION_BLOCK T1\nVAR_INPUT\n  i : INT;\nEND_VAR\nVAR_OUTPUT\n  OK : BOOL;\nEND_VAR\n"
        "OK := i > 0;\nEND_FUNCTION_BLOCK"
    )
    result = comparison_set(
        target="T1",
        mutated_pou="T1",
        mutated_text=t1.replace("i > 0", "i >= 0"),
        mutant_id="m_8",
        resolve=lambda name: ("T1", t1) if name.upper() == "T1" else None,
    )
    # T1 is a timer constant and OK a keyword for STEP 7; T1_Mut_m_8 is a plain name
    assert (result.target, result.mutant_name) == ("S7_T1", "T1_Mut_m_8")
    assert result.original_text == t1.replace("T1", "S7_T1").replace("OK", "S7_OK")
    assert result.mutant_text == (
        t1.replace("T1", "T1_Mut_m_8").replace("OK", "S7_OK").replace("i > 0", "i >= 0")
    )
    assert result.names == (("S7_OK", "OK"), ("S7_T1", "T1"))
    assert result.project_name("S7_T1") == "T1"
    assert result.project_name("S7_OK") == "OK"
    assert result.project_name("i") == "i"
    # case-insensitive (code review): PLCverif may report another spelling
    assert result.project_name("s7_t1") == "T1"
    assert result.project_name("S7_ok") == "OK"
    assert result.project_name("I") == "I"  # not renamed: returned as given
