"""plcverif/harness.py against docs/contracts/plcverif.harness.md (clean-room).

Expected harness texts are written out by hand from the contract's template, and the recorded
campaign job folders under tests/fixtures/reference/R1..R3 give three real ``test.scl`` files.
"""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.plcverif.harness import VerifExporter

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "reference"

FB = """FUNCTION_BLOCK Orig
VAR_INPUT
  a : BOOL;
  b : INT := 5;
END_VAR
VAR_OUTPUT
  y : BOOL;
  z : REAL;
END_VAR
VAR
  hidden : INT;
END_VAR
y := a;
END_FUNCTION_BLOCK
"""

HARNESS = """FUNCTION_BLOCK aggr
VAR_INPUT
  a : BOOL;
  b : INT;
END_VAR
VAR_OUTPUT
  outputs_match : BOOL;
END_VAR
VAR
  original : Orig;
  mutant : Mut;
  y_o, y_m : BOOL;
  z_o, z_m : REAL;
END_VAR
BEGIN
  original(a := a, b := b);
  y_o := original.y;
  z_o := original.z;
  mutant(a := a, b := b);
  y_m := mutant.y;
  z_m := mutant.z;
  outputs_match := (y_o = y_m) AND (z_o = z_m);
END_FUNCTION_BLOCK
"""


def export(
    tmp_path: Path,
    original: str = FB,
    mutant: str = "FUNCTION_BLOCK Mut\nEND_FUNCTION_BLOCK\n",
    original_name: str = "Orig",
    mutant_name: str = "Mut",
    sub: str = "out",
) -> list[Path]:
    return VerifExporter().export_comparison_sources(
        original, mutant, original_name, mutant_name, tmp_path / sub
    )


def lines(text: str) -> list[str]:
    return text.replace("\r\n", "\n").split("\n")


# ---------------------------------------------------------------------- export_comparison_sources


def test_files_and_return_order(tmp_path: Path) -> None:
    out = tmp_path / "does" / "not" / "exist"
    paths = VerifExporter().export_comparison_sources(
        FB, "FUNCTION_BLOCK Mut\nEND_FUNCTION_BLOCK  \n\n", "Orig", "Mut", out
    )
    assert paths == [out / "Orig.scl", out / "Mut.scl", out / "test.scl"]
    assert all(isinstance(p, Path) for p in paths)
    assert all(p.is_file() for p in paths)
    assert sorted(p.name for p in out.iterdir()) == ["Mut.scl", "Orig.scl", "test.scl"]


def test_output_dir_may_be_a_str(tmp_path: Path) -> None:
    paths = VerifExporter().export_comparison_sources(FB, FB, "Orig", "Mut", str(tmp_path / "s"))
    assert paths[0].parent == tmp_path / "s"


def test_existing_output_dir_is_fine(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    assert len(export(tmp_path)) == 3


def test_sources_are_stripped_at_the_end_plus_one_newline(tmp_path: Path) -> None:
    paths = export(tmp_path, original=FB + "  \n\n\t \n", mutant="MUT BODY   \n\n")
    assert paths[0].read_bytes() == FB.rstrip().encode() + b"\n"
    assert paths[1].read_bytes() == b"MUT BODY\n"


def test_leading_whitespace_of_a_source_is_kept(tmp_path: Path) -> None:
    paths = export(tmp_path, original="  \n" + FB, mutant="\n  x\n")
    assert paths[0].read_bytes().startswith(b"  \nFUNCTION_BLOCK")
    assert paths[1].read_bytes() == b"\n  x\n"


def test_harness_text_exactly(tmp_path: Path) -> None:
    harness = export(tmp_path)[2]
    assert harness.read_bytes() == HARNESS.encode()


def test_files_are_utf8_with_lf_endings(tmp_path: Path, windows_text_defaults: None) -> None:
    original = FB.replace("y := a;", "y := a; (* äöü ✓ *)")
    paths = export(tmp_path, original=original, mutant="(* é *)\n")
    assert "äöü ✓".encode() in paths[0].read_bytes()
    assert paths[1].read_bytes() == "(* é *)\n".encode()
    for p in paths:
        assert b"\r" not in p.read_bytes()
    assert paths[2].read_bytes() == HARNESS.encode()


def test_interface_comes_from_the_original_not_the_mutant(tmp_path: Path) -> None:
    mutant = (
        "FUNCTION_BLOCK Mut\nVAR_INPUT\n  other : DINT;\nEND_VAR\n"
        "VAR_OUTPUT\n  q : BOOL;\nEND_VAR\n"
    )
    assert export(tmp_path, mutant=mutant)[2].read_bytes() == HARNESS.encode()


def test_names_are_used_as_given(tmp_path: Path) -> None:
    text = export(tmp_path, original_name="A_1", mutant_name="B_2_x")
    out = text[2].read_text(encoding="utf-8")
    assert [p.name for p in text] == ["A_1.scl", "B_2_x.scl", "test.scl"]
    assert "  original : A_1;\n  mutant : B_2_x;\n" in out


@pytest.mark.parametrize("keyword", ["var_input", "Var_Input", "VAR_INPUT"])
def test_block_keywords_are_case_insensitive(tmp_path: Path, keyword: str) -> None:
    src = f"{keyword}\n  a : BOOL;\nend_var\nvar_output\n  y : INT;\nEND_VAR\n"
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "  a : BOOL;\nEND_VAR\nVAR_OUTPUT" in out
    assert "  y_o, y_m : INT;" in out
    assert "  outputs_match := (y_o = y_m);" in out


def test_types_have_initial_values_dropped_and_are_stripped(tmp_path: Path) -> None:
    src = (
        "VAR_INPUT\n"
        "  a :\tREAL  ;\n"
        "  b : INT := 5;\n"
        "  c : STRING[10] := 'hi';\n"
        "  d : ARRAY[0..3] OF INT;\n"
        "  e   :   TIME := T#5s  ;\n"
        "END_VAR\n"
        "VAR_OUTPUT\n  y : BOOL := TRUE;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert out.startswith(
        "FUNCTION_BLOCK aggr\nVAR_INPUT\n"
        "  a : REAL;\n  b : INT;\n  c : STRING[10];\n  d : ARRAY[0..3] OF INT;\n  e : TIME;\n"
        "END_VAR\n"
    )
    assert "  y_o, y_m : BOOL;\n" in out
    assert ":= TRUE" not in out


def test_only_the_first_input_and_output_block_are_read(tmp_path: Path) -> None:
    src = (
        "VAR_INPUT\n  a : BOOL;\nEND_VAR\nVAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
        "VAR_INPUT\n  b : BOOL;\nEND_VAR\nVAR_OUTPUT\n  z : BOOL;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "  a : BOOL;" in out
    assert "  b : BOOL;" not in out
    assert "y_o" in out
    assert "z_o" not in out


def test_in_out_blocks_are_not_inputs(tmp_path: Path) -> None:
    src = (
        "VAR_IN_OUT\n  io : INT;\nEND_VAR\nVAR_INPUT\n  a : BOOL;\nEND_VAR\n"
        "VAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "io" not in out
    assert "original(a := a);" in out


def test_lines_with_several_names_are_not_read(tmp_path: Path) -> None:
    src = "VAR_INPUT\n  a, b : INT;\n  c : INT;\nEND_VAR\nVAR_OUTPUT\n  y : INT;\nEND_VAR\n"
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "original(c := c);" in out
    assert "a, b" not in out


def test_variables_outside_input_output_blocks_are_not_read(tmp_path: Path) -> None:
    src = (
        "VAR\n  local : INT;\nEND_VAR\nVAR_INPUT\n  a : INT;\nEND_VAR\n"
        "VAR_OUTPUT\n  y : INT;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "local" not in out.replace("original", "")


def test_crlf_original_source_gives_a_lf_harness(tmp_path: Path) -> None:
    out = export(tmp_path, original=FB.replace("\n", "\r\n"))[2].read_bytes()
    assert out == HARNESS.encode()


def test_no_outputs(tmp_path: Path) -> None:
    src = "VAR_INPUT\n  a : BOOL;\n  b : INT;\nEND_VAR\n"
    text = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert text == "\n".join(
        [
            "FUNCTION_BLOCK aggr",
            "VAR_INPUT",
            "  a : BOOL;",
            "  b : INT;",
            "END_VAR",
            "VAR_OUTPUT",
            "  outputs_match : BOOL;",
            "END_VAR",
            "VAR",
            "  original : Orig;",
            "  mutant : Mut;",
            "",  # the (empty) list of output pairs
            "END_VAR",
            "BEGIN",
            "  original(a := a, b := b);",
            "",  # the (empty) list of "<out>_o := original.<out>;"
            "  mutant(a := a, b := b);",
            "",  # the (empty) list of "<out>_m := mutant.<out>;"
            "  outputs_match := TRUE;",
            "END_FUNCTION_BLOCK",
            "",
        ]
    )


def test_no_inputs(tmp_path: Path) -> None:
    src = "VAR_OUTPUT\n  y : BOOL;\n  z : INT;\nEND_VAR\n"
    text = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    ls = text.split("\n")
    i = ls.index("VAR_INPUT")
    assert ls[i : i + 3] == ["VAR_INPUT", "", "END_VAR"]
    assert "  original();" in ls
    assert "  mutant();" in ls
    assert "  y_o := original.y;" in ls
    assert "  z_m := mutant.z;" in ls
    assert "  outputs_match := (y_o = y_m) AND (z_o = z_m);" in ls
    assert text.endswith("END_FUNCTION_BLOCK\n")


def test_cr_characters_inside_the_sources_are_kept(tmp_path: Path) -> None:
    crlf = FB.replace("\n", "\r\n")
    paths = export(tmp_path, original=crlf, mutant="a\r\nb\r\n\r\n")
    # rstrip + one "\n": every line but the last keeps its CRLF
    assert paths[0].read_bytes() == crlf.rstrip().encode() + b"\n"
    assert paths[0].read_bytes().count(b"\r\n") == FB.count("\n") - 1
    assert paths[1].read_bytes() == b"a\r\nb\n"
    assert paths[2].read_bytes() == HARNESS.encode()


@pytest.mark.parametrize(
    "src",
    [
        "",
        "FUNCTION_BLOCK Orig\nEND_FUNCTION_BLOCK\n",
        "VAR_IN_OUT\n  a : INT;\nEND_VAR\n",
        "VAR_INPUT\n  a, b : INT;\nEND_VAR\n",
        "VAR\n  a : INT;\nEND_VAR\n",
    ],
)
def test_no_io_declarations(tmp_path: Path, src: str) -> None:
    out = tmp_path / "never"
    message = "PLCverif comparison requires I/O declarations for Orig"
    with pytest.raises(ValueError, match=f"^{message}$"):
        VerifExporter().export_comparison_sources(src, "m", "Orig", "Mut", out)
    assert not out.exists()  # raised before anything is written


def test_error_message_uses_the_original_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=re.escape("declarations for FB_Other_2")):
        export(tmp_path, original="x", original_name="FB_Other_2")


@pytest.mark.parametrize("job", ["R1_g4ltl_ex4", "R2_gen_bit", "R3_ft_avg"])
def test_recorded_jobs_reproduce_the_recorded_harness(job: str, tmp_path: Path) -> None:
    folders = sorted((REFERENCE / job / "plcverif").glob("*-*-*-*-*"))
    folders = [f for f in folders if (f / "test.scl").is_file()]
    assert folders
    for folder in folders:
        scl = sorted(p for p in folder.glob("*.scl") if p.name != "test.scl")
        assert len(scl) == 2, folder
        original = next(p for p in scl if "_Mut_" not in p.name)
        mutant = next(p for p in scl if "_Mut_" in p.name)
        out = tmp_path / folder.name
        paths = VerifExporter().export_comparison_sources(
            original.read_text(encoding="utf-8"),
            mutant.read_text(encoding="utf-8"),
            original.stem,
            mutant.stem,
            out,
        )
        assert [p.name for p in paths] == [original.name, mutant.name, "test.scl"]
        recorded = (folder / "test.scl").read_text(encoding="utf-8")
        assert lines(paths[2].read_text(encoding="utf-8")) == lines(recorded), folder.name
        for written, source in ((paths[0], original), (paths[1], mutant)):
            expected = source.read_text(encoding="utf-8").rstrip() + "\n"
            assert lines(written.read_text(encoding="utf-8")) == lines(expected), written.name


def test_recorded_r1_harness_matches_the_documented_template() -> None:
    folder = next((REFERENCE / "R1_g4ltl_ex4" / "plcverif").glob("0189c018-*"))
    text = (folder / "test.scl").read_text(encoding="utf-8")
    assert "  x0 : BOOL;\n" in text.replace("\r\n", "\n")
    assert text.count("BOOL;") >= 6


_ident = st.from_regex(r"[A-Za-z][A-Za-z0-9_]{0,6}", fullmatch=True).filter(
    lambda s: s.upper() != "END_VAR"
)
_type = st.sampled_from(["BOOL", "INT", "REAL", "DWORD", "STRING[10]", "ARRAY[0..3] OF INT"])
_decls = st.lists(st.tuples(_ident, _type), max_size=4, unique_by=lambda t: t[0])


# Deadline (phase 5b, a test-setting change): each example creates a temporary folder and writes
# three files. Typical runtimes are 1-33 ms, but the first example has been seen above the default
# 200 ms on a loaded machine (commit hook, nox -s tests). 2 s is about 60 times the typical worst
# case and still fails an example that hangs, for instance on regex backtracking.
@settings(deadline=timedelta(seconds=2))
@given(ins=_decls, outs=_decls)
def test_harness_structure_invariant(
    ins: list[tuple[str, str]], outs: list[tuple[str, str]]
) -> None:
    import tempfile

    src = (
        "FUNCTION_BLOCK F\nVAR_INPUT\n"
        + "".join(f"  {n} : {t};\n" for n, t in ins)
        + "END_VAR\nVAR_OUTPUT\n"
        + "".join(f"  {n} : {t};\n" for n, t in outs)
        + "END_VAR\n"
    )
    with tempfile.TemporaryDirectory() as td:
        target = Path(td) / "o"
        if not ins and not outs:
            with pytest.raises(ValueError, match="requires I/O declarations for F"):
                VerifExporter().export_comparison_sources(src, "m", "F", "M", target)
            assert not target.exists()
            return
        text = (
            VerifExporter()
            .export_comparison_sources(src, "m", "F", "M", target)[2]
            .read_text(encoding="utf-8")
        )
    ls = text.split("\n")
    call = ", ".join(f"{n} := {n}" for n, _ in ins)
    assert f"  original({call});" in ls
    assert f"  mutant({call});" in ls
    for n, t in ins:
        assert f"  {n} : {t};" in ls
    for n, t in outs:
        assert f"  {n}_o, {n}_m : {t};" in ls
        assert f"  {n}_o := original.{n};" in ls
        assert f"  {n}_m := mutant.{n};" in ls
    match = (
        "  outputs_match := "
        + (" AND ".join(f"({n}_o = {n}_m)" for n, _ in outs) if outs else "TRUE")
        + ";"
    )
    assert match in ls
    assert ls[0] == "FUNCTION_BLOCK aggr"
    assert text.endswith("END_FUNCTION_BLOCK\n")
    assert "\r" not in text


# --------------------------------------------------------------------- normalize_plcverif_source


def norm(text: str) -> str:
    return VerifExporter.normalize_plcverif_source(text)


def test_is_a_static_method() -> None:
    assert norm("x") == VerifExporter().normalize_plcverif_source("x") == "x"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("BIT_OF_DWORD(x, 0)", "((x AND DWORD#1) <> DWORD#0)"),
        ("bit_of_dword(x,0)", "((x AND DWORD#1) <> DWORD#0)"),
        ("Bit_Of_DWord( my_var_2 ,  0 )", "((my_var_2 AND DWORD#1) <> DWORD#0)"),
        ("y := BIT_OF_DWORD(IN0, 0) OR q;", "y := ((IN0 AND DWORD#1) <> DWORD#0) OR q;"),
        (
            "BIT_OF_DWORD(a, 0) AND BIT_OF_DWORD(b, 0)",
            "((a AND DWORD#1) <> DWORD#0) AND ((b AND DWORD#1) <> DWORD#0)",
        ),
    ],
)
def test_bit_of_dword_zero(source: str, expected: str) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    "source", ["BIT_OF_DWORD(x, 1)", "BIT_OF_DWORD(x, 10)", "BIT_OF_DWORD(x, 31)"]
)
def test_other_bit_numbers_are_left_alone(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("SHR(x, 1)", "(x / DWORD#2)"),
        ("shr(x,1)", "(x / DWORD#2)"),
        ("Shr( val_3 ,  1 )", "(val_3 / DWORD#2)"),
        ("y := SHR(in0, 1) + SHR(in1, 1);", "y := (in0 / DWORD#2) + (in1 / DWORD#2);"),
    ],
)
def test_shr_one(source: str, expected: str) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize("source", ["SHR(x, 2)", "SHR(x, 10)", "SHR(x, 0)"])
def test_other_shift_counts_are_left_alone(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("  count : INT := 5;", "  count : INT;"),
        ("count : INT := 5;", "count : INT;"),
        ("\t\tflag : BOOL := TRUE; (* note *)", "\t\tflag : BOOL; (* note *)"),
        ("  t : TIME := T#5s; // comment", "  t : TIME; // comment"),
        ("  x : DWORD := DWORD#1;", "  x : DWORD;"),
        ("  n : STRING[10] := 'hi';", "  n : STRING[10];"),
        ("  a : INT := 1; b : INT := 2;", "  a : INT; b : INT := 2;"),
        ("VAR\n  a : INT := 1;\n  b : INT := 2;\nEND_VAR", "VAR\n  a : INT;\n  b : INT;\nEND_VAR"),
    ],
)
def test_declaration_initial_values_are_dropped(source: str, expected: str) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("BIT_OF_DWORD( x,0)", "((x AND DWORD#1) <> DWORD#0)"),
        ("BIT_OF_DWORD(\tx\t,\t0\t)", "((x AND DWORD#1) <> DWORD#0)"),
        ("BIT_OF_DWORD(\n  x\n  ,\n  0\n)", "((x AND DWORD#1) <> DWORD#0)"),
        ("SHR(\tx\n,  1\n )", "(x / DWORD#2)"),
        ("BIT_OF_DWORD(_Mixed_Case9, 0)", "((_Mixed_Case9 AND DWORD#1) <> DWORD#0)"),
        ("shr(MixedCase, 1)", "(MixedCase / DWORD#2)"),
    ],
)
def test_whitespace_inside_the_parentheses_and_the_identifier_spelling(
    source: str, expected: str
) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "BIT_OF_DWORD (x, 0)",  # whitespace between the name and "("
        "SHR (x, 1)",
        "BIT_OF_DWORD\t(x, 0)",
        "BIT_OF_DWORD(a.b, 0)",  # dotted name
        "SHR(a.b, 1)",
        "BIT_OF_DWORD(a[1], 0)",  # array element
        "SHR(a[1], 1)",
        "BIT_OF_DWORD(x + y, 0)",  # expression
        "SHR(f(x), 1)",
        "BIT_OF_DWORD(1x, 0)",  # not an identifier
    ],
)
def test_shapes_outside_the_rewrite_rules_are_left_alone(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("s : STRING := 'a;b';", "s : STRING;"),  # HAR-B2: the ";" in the string does not count
        ("  a : INT   := 5;", "  a : INT;"),  # whitespace before := is dropped
        ("a : INT := 5;;", "a : INT;;"),
        ("x : INT := 1; (* c *)", "x : INT; (* c *)"),
    ],
)
def test_declaration_rule_cuts_type_and_value_at_the_first_semicolon_outside_a_string(
    source: str, expected: str
) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "x : INT := 5",  # no ";" on the line
        "x : INT :=;",  # empty value
        "  .x : INT := 5;",  # not a plain identifier
        "a.b : INT := 5;",
        "1x : INT := 5;",
    ],
)
def test_declaration_rule_needs_all_its_parts_on_the_line(source: str) -> None:
    assert norm(source) == source


def test_crlf_lines_keep_their_line_endings() -> None:
    assert norm("  a : INT := 1;\r\n  b : INT;\r\n") == "  a : INT;\r\n  b : INT;\r\n"


@pytest.mark.parametrize(
    "source",
    [
        "x := 1;",
        "  x := 1;",
        "  x : INT;",
        "IF a THEN b := 2; END_IF;",
        "y := f(a : = 1);",
        "(* c : INT := 3; *) x := 1;",
    ],
)
def test_assignments_and_plain_declarations_are_unchanged(source: str) -> None:
    assert norm(source) == source


def test_all_three_rewrites_together() -> None:
    src = (
        "VAR\n  n : INT := 3; (* count *)\nEND_VAR\n"
        "y := BIT_OF_DWORD(in0, 0);\n"
        "z := SHR(in0, 1);\n"
        "k := BIT_OF_DWORD(in0, 2) + SHR(in0, 3);\n"
    )
    assert norm(src) == (
        "VAR\n  n : INT; (* count *)\nEND_VAR\n"
        "y := ((in0 AND DWORD#1) <> DWORD#0);\n"
        "z := (in0 / DWORD#2);\n"
        "k := BIT_OF_DWORD(in0, 2) + SHR(in0, 3);\n"
    )


@given(st.text(alphabet="abcxyz \n\tXYZ_01+*-/<>=;", max_size=80))
def test_text_without_the_patterns_is_returned_unchanged(text: str) -> None:
    # no ":" and no "(" in the alphabet: none of the three rewrites can apply
    assert norm(text) == text


@given(
    st.text(alphabet="abc xyz\n", max_size=40),
    st.from_regex(r"[a-z][a-z0-9_]{0,5}", fullmatch=True),
)
def test_surrounding_text_is_kept_around_a_rewrite(prefix: str, ident: str) -> None:
    out = norm(f"{prefix} BIT_OF_DWORD({ident}, 0) {prefix}")
    assert out == f"{prefix} (({ident} AND DWORD#1) <> DWORD#0) {prefix}"


# ---------------------------------------------------------- clauses from the mutation triage


def test_har_t1_a_name_with_an_upper_case_first_letter_is_rewritten_by_rule_3() -> None:
    assert norm("Speed : INT := 5;") == "Speed : INT;"
    assert norm("  Z : BOOL := TRUE; (* c *)") == "  Z : BOOL; (* c *)"


def test_har_t2_the_interface_type_ends_at_the_first_assignment(tmp_path: Path) -> None:
    src = "VAR_INPUT\n  s : STRING := 'a:=b';\nEND_VAR\nVAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "VAR_INPUT\n  s : STRING;\nEND_VAR\n" in out
    assert "original(s := s);" in out


def test_interface_reader_cuts_a_declaration_at_the_first_semicolon_even_in_a_string(
    tmp_path: Path,
) -> None:
    # contract, export_comparison_sources: the reader does not follow HAR-B2; the type is the text
    # before the first ":=" and the next declaration must start a line
    src = (
        "VAR_INPUT\n  s : STRING := 'a;b';\n  n : INT;\nEND_VAR\nVAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "VAR_INPUT\n  s : STRING;\n  n : INT;\nEND_VAR\n" in out
    assert "original(s := s, n := n);" in out


@pytest.mark.parametrize(
    "inputs",
    [
        "  s : STRING := 'END_VAR';\n  n : INT;\n",  # END_VAR inside a string
        "  s : STRING; (* END_VAR *)\n  n : INT;\n",  # inside a comment: s is read, n is not
    ],
)
def test_interface_block_ends_at_the_first_end_var_even_inside_a_string_or_a_comment(
    tmp_path: Path, inputs: str
) -> None:
    src = f"VAR_INPUT\n{inputs}END_VAR\nVAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "n : INT" not in out
    assert "n := n" not in out


def test_interface_end_var_inside_a_string_leaves_no_input(tmp_path: Path) -> None:
    # contract: the block text is "  s : STRING := '", which has no ";": no input at all
    src = (
        "VAR_INPUT\n  s : STRING := 'END_VAR';\n  n : INT;\nEND_VAR\n"
        "VAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert out.startswith("FUNCTION_BLOCK aggr\nVAR_INPUT\n\nEND_VAR\n")
    assert "  original();" in out


def test_interface_end_var_inside_a_comment_keeps_the_declarations_before_it(
    tmp_path: Path,
) -> None:
    src = (
        "VAR_INPUT\n  a : INT; (* END_VAR *)\n  b : INT;\nEND_VAR\n"
        "VAR_OUTPUT\n  y : BOOL;\nEND_VAR\n"
    )
    out = export(tmp_path, original=src)[2].read_text(encoding="utf-8")
    assert "VAR_INPUT\n  a : INT;\nEND_VAR\n" in out
    assert "original(a := a);" in out


# Rule 3, phase 5b clauses HAR-B1 and HAR-B2 (author's decision of 2026-12-10). Quirk (b), kept,
# follows further down.


def test_har_b2_a_semicolon_inside_a_string_does_not_end_the_value() -> None:
    assert norm("s : STRING := 'a;b';") == "s : STRING;"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("s : STRING := 'a;b';", "s : STRING;"),
        ("s : STRING := 'a;b'; // c;d", "s : STRING; // c;d"),  # rest starts after the string
        ('w : WSTRING := "a;b";', "w : WSTRING;"),
        ("s : STRING := 'it$'s;x';", "s : STRING;"),  # $' does not close a '...' string
        ('w : WSTRING := "it$"s;x";', "w : WSTRING;"),  # $" does not close a "..." string
        ("s : STRING := 'a$$'; // z", "s : STRING; // z"),  # $$ is one escaped character
        ("s : STRING := ';';", "s : STRING;"),  # the value may start with a quote
        ("s : STRING := '';", "s : STRING;"),
        ("s : STRING := 'a;' + 'b;c';", "s : STRING;"),  # two literals
        ("s : STRING := 'a;' + 'b;c'; x", "s : STRING; x"),
        ('s : STRING := "a\'b;c";', "s : STRING;"),  # a ' inside a "..." string is plain text
        ("s : STRING := 'a\"b;c';", "s : STRING;"),  # and a " inside a '...' string
        ("s : STRING[20] := 'a;b'; (* k *)", "s : STRING[20]; (* k *)"),
        ("  s : STRING := 'a;b';\r\n", "  s : STRING;\r\n"),
        ("a : STRING := 'x;y';\nb : INT := 2;\n", "a : STRING;\nb : INT;\n"),
    ],
)
def test_har_b2_the_value_ends_at_the_first_semicolon_outside_a_string_literal(
    source: str, expected: str
) -> None:
    assert norm(source) == expected


_PLAIN = st.text(alphabet="abcxyz019+*-", min_size=1, max_size=6)  # no blank, ";", quote, "$"
_INSIDE = st.text(alphabet="abc xyz;:=()*", max_size=8)  # text inside a string literal


@st.composite
def _values(draw: st.DrawFn) -> str:
    """A value: string literals and plain pieces, starting with a non-blank character."""
    first = draw(
        st.one_of(
            _PLAIN,
            _INSIDE.map(lambda t: f"'{t}'"),
            _INSIDE.map(lambda t: f'"{t}"'),
        )
    )
    more = draw(
        st.lists(
            st.one_of(
                _PLAIN,
                st.just(" "),
                _INSIDE.map(lambda t: f"'{t}'"),
                _INSIDE.map(lambda t: f'"{t}"'),
                _INSIDE.map(lambda t: f"'{t}$'{t}'"),  # an escaped quote inside the literal
            ),
            max_size=4,
        )
    )
    return first + "".join(more)


@given(
    value=_values(),
    rest=st.text(alphabet="abc ;'\"/(*)", max_size=10),
    indent=st.text(alphabet=" \t", max_size=3),
)
def test_har_b2_property_the_value_ends_at_the_first_semicolon_outside_a_string(
    value: str, rest: str, indent: str
) -> None:
    # hand-built from the clause: the value is the literals and plain pieces up to the ";"
    assert norm(f"{indent}v : STRING := {value};{rest}") == f"{indent}v : STRING;{rest}"


@given(
    typ=st.text(alphabet="ABCINT[]0.9", min_size=1, max_size=8),
    value=_PLAIN,
    pad=st.text(alphabet=" \t", max_size=3),
)
def test_har_b1_property_a_non_blank_type_and_value_are_rewritten_whatever_the_padding(
    typ: str, value: str, pad: str
) -> None:
    # whitespace before ":=" goes with the value, the type keeps its own text
    assert norm(f"v :{pad}{typ}{pad}:={pad}{value};") == f"v :{pad}{typ};"


@given(
    pad_type=st.text(alphabet=" \t", min_size=0, max_size=4),
    pad_value=st.text(alphabet=" \t", min_size=0, max_size=4),
)
def test_har_b1_property_a_blank_type_or_blank_value_is_never_rewritten(
    pad_type: str, pad_value: str
) -> None:
    blank_type = f"v :{pad_type}:= 5;"
    blank_value = f"v : INT :={pad_value};"
    assert norm(blank_type) == blank_type
    assert norm(blank_value) == blank_value


@given(
    body=st.text(alphabet="abc xyz;:=()*", max_size=12),
    quote=st.sampled_from(["'", '"']),
)
def test_har_b2_property_an_unclosed_string_leaves_the_line_unchanged(
    body: str, quote: str
) -> None:
    line = f"s : STRING := {quote}{body}"
    assert norm(line) == line


@pytest.mark.parametrize(
    "source",
    [
        "s : STRING := 'abc;",  # string not closed on its line
        "s : STRING := 'a := b;",
        'w : WSTRING := "abc;',
        "s : STRING := 'it$';",  # $' escapes the closing quote: the string never closes
        "s : STRING := 'a;b'",  # the only ";" is inside the string
        "s : STRING := 'a\nb';",  # a string literal is on one line
    ],
)
def test_har_b2_a_string_not_closed_on_its_line_leaves_the_line_unchanged(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    "source",
    ["x : 'a' := 5;", "x : STRING['a'] := 5;", 'x : "b" := 5;', "x : IN'T := 5;", 'x : IN"T := 5;'],
)
def test_har_b2_a_quote_in_the_type_leaves_the_line_unchanged(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("x : INT := 5 'a';", "x : INT;"),  # a closed string may follow other characters
        ("x : INT := 5 'a'; // c", "x : INT; // c"),
        ("x : INT := 5 'a;b';", "x : INT;"),
    ],
)
def test_har_b2_a_closed_string_may_follow_other_characters(source: str, expected: str) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "x : INT := 5 'a;",  # the unclosed quote starts after other characters
        'x : INT := 5 "a;',
        "x : INT := 5 'a' 'b;",  # ... after a closed string
        "x : INT := 'a'b';",
    ],
)
def test_har_b2_an_unclosed_quote_anywhere_in_the_value_leaves_the_line_unchanged(
    source: str,
) -> None:
    assert norm(source) == source


@pytest.mark.parametrize("source", ["x : A;B := 5;", "x : INT; y := 5;"])
def test_har_b1_a_semicolon_anywhere_in_the_type_leaves_the_line_unchanged(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("x : INT := 5 (* don't *);", "x : INT;"),  # the quote in the comment opens no string
        ("x : INT := 5 (* a;b *);", "x : INT;"),
        ("x : INT := 5 (* ; *);", "x : INT;"),
        ("x : INT := (* c *) 5;", "x : INT;"),  # a value may start with a comment
        ('x : INT := 5 (* "q" *) + 1;', "x : INT;"),
        ("x : INT := 5 (* 'q;r *);", "x : INT;"),
        ("x : INT := 5 (* a;b *) (* c;d *);", "x : INT;"),
        ("x : INT := 5 (* a;b *); (* tail *)", "x : INT; (* tail *)"),
        ("x : INT := 5 / 2;", "x : INT;"),  # a "/" not followed by "/" is a plain character
        ("x : INT := (1 + 2) * 3;", "x : INT;"),  # a "(" not followed by "*" is plain
        ("  x : INT := 5 (* a;b *);\r\n", "  x : INT;\r\n"),
        ("s : STRING := '(* ;';", "s : STRING;"),  # a comment opener inside a string is text
        ("s : STRING := '//;';", "s : STRING;"),
    ],
)
def test_har_b3_a_comment_in_the_value_is_skipped(source: str, expected: str) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("x : INT := 5; // a;b", "x : INT; // a;b"),  # a comment after the ";" is kept
        ("x : INT := 5; (* a;b *)", "x : INT; (* a;b *)"),
        ("x : INT := 5; // don't", "x : INT; // don't"),
    ],
)
def test_har_b3_a_comment_after_the_semicolon_is_part_of_the_rest(
    source: str, expected: str
) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize(
    "source",
    [
        "x : INT := 5 (* a;b",  # the comment is not closed on its line
        "x : INT := 5 (* a *) (* b;",
        "x : INT := 5 (*",
        "x : INT := 5 (* a;b\n*);",  # a (* comment is closed on the same line
        "x : INT := 5 // c;",  # a ";" after "//" is inside the comment
        "x : INT := 5 // c",
        "x : INT := 5 // a;b;",
    ],
)
def test_har_b3_an_unclosed_comment_or_a_line_comment_leaves_the_line_unchanged(
    source: str,
) -> None:
    assert norm(source) == source


@given(
    value=_values(),
    comment=st.text(alphabet="abc xyz;'\"(/", max_size=8),
    rest=st.text(alphabet="abc ;'\"/(*)", max_size=10),
)
def test_har_b3_property_a_comment_piece_never_ends_the_value(
    value: str, comment: str, rest: str
) -> None:
    # hand-built from the clause: ";" and quotes inside "(* ... *)" are plain characters
    line = f"v : STRING := {value} (* {comment} *) + 1;{rest}"
    assert norm(line) == f"v : STRING;{rest}"


def test_har_b2_a_semicolon_after_the_string_ends_the_value_even_with_a_later_string() -> None:
    # the rest, from the first ";" outside a string, is kept as it is (a string inside it too)
    assert norm("s : STRING := 'a;b'; t := 'c;d';") == "s : STRING; t := 'c;d';"


@pytest.mark.parametrize(
    "source",
    [
        "x :  := 5;",
        "x : := 5;",
        "x : INT := ;",
        "x : INT :=  ;",
        "x :\t:= 5;",  # tab-only type
        "x : INT :=\t;",  # tab-only value
        "x : INT :=\r\n;",  # value with only a CRLF
        "x :\r\n:= 5;",
        "x : INT := ;5;",  # the value would start with ";"
        "x :   := 'a;b';",  # whitespace-only type, string value
    ],
)
def test_har_b1_a_whitespace_only_type_or_value_leaves_the_line_unchanged(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("x : INT := 5;", "x : INT;"),
        ("x :INT:=5;", "x :INT;"),
        ("x :INT :=5;", "x :INT;"),
        ("x : INT :=\n5;", "x : INT;"),  # quirk (b), kept
        ("x : INT :=\t5;", "x : INT;"),
    ],
)
def test_har_b1_a_type_and_a_value_starting_with_a_non_blank_character_are_rewritten(
    source: str, expected: str
) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize("source", ["x : INT :=;", "x ::= 5;"])
def test_har_b1_a_truly_empty_type_or_value_is_refused(source: str) -> None:
    assert norm(source) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("x : INT :=\n5;", "x : INT;"),
        ("x : INT :=\n\n5; // c", "x : INT; // c"),
        ("x : INT\n:= 5;", "x : INT;"),
        ("a : INT := 1;\r\nb : INT :=\r\n2;\r\n", "a : INT;\r\nb : INT;\r\n"),
        ("x\n: INT := 5;", "x\n: INT;"),
    ],
)
def test_quirk_rule3_whitespace_around_the_assignment_may_span_line_breaks(
    source: str, expected: str
) -> None:
    assert norm(source) == expected


@pytest.mark.parametrize("source", ["x : INT :=\n;", "x :\n:= 5;"])
def test_quirk_rule3_multiline_shapes_that_stay_unchanged(source: str) -> None:
    assert norm(source) == source
