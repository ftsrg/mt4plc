"""Clean-room tests of ``mt4plc.platforms.codesys.conversion``
(contract: docs/contracts/codesys-conversion.md).

Expected texts are written out by hand from the contract's rules (and, for R6, from the fixture
files' contents).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys.conversion import (
    Codesys4AccessorSource,
    Codesys4ConversionError,
    Codesys35ObjectSource,
    convert_source_file,
)
from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectError,
    Codesys4SourceFile,
    discover_codesys4_project,
)

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "reference"
R6_APP = FIXTURES / "R6_handmade" / "R6_handmade.fbsdev" / "Application.iecapp^"


def source(
    name: str = "X",
    kind: str = "fb",
    declarations: tuple[tuple[str, str], ...] = (),
    parent: str | None = None,
) -> Codesys4SourceFile:
    return Codesys4SourceFile(
        path=Path("/p") / f"{name}.{kind}.st",
        relative_path=Path("Application.iecapp^") / f"{name}.{kind}.st",
        object_name=name,
        object_kind=kind,
        parent_object_name=parent,
        declarations=declarations,
        folder_path=(),
    )


def convert(text: str, **kwargs: object) -> Codesys35ObjectSource:
    return convert_source_file(source(**kwargs), text)  # type: ignore[arg-type]


def read_r6(*parts: str) -> str:
    return (R6_APP.joinpath(*parts)).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------- data classes


class TestDataClasses:
    def test_defaults(self) -> None:
        obj = Codesys35ObjectSource(source=source(), declaration="d", implementation="i")
        assert obj.accessors == ()
        assert obj.base_type is None
        assert obj.return_type is None

    def test_frozen(self) -> None:
        obj = Codesys35ObjectSource(source=source(), declaration="d", implementation="i")
        with pytest.raises(dataclasses.FrozenInstanceError):
            obj.declaration = "x"  # type: ignore[misc]
        acc = Codesys4AccessorSource("GET", "d", "i")
        with pytest.raises(dataclasses.FrozenInstanceError):
            acc.name = "SET"  # type: ignore[misc]

    def test_progress_name_of_a_top_level_object(self) -> None:
        obj = Codesys35ObjectSource(source=source("FB_Valve"), declaration="", implementation="")
        assert obj.progress_name == "FB_Valve"

    def test_progress_name_of_a_child_object(self) -> None:
        obj = Codesys35ObjectSource(
            source=source("Open", "meth", parent="FB_Valve"), declaration="", implementation=""
        )
        assert obj.progress_name == "FB_Valve.Open"

    def test_error_hierarchy(self) -> None:
        assert issubclass(Codesys4ConversionError, Codesys4ProjectError)
        assert issubclass(Codesys4ConversionError, ValueError)


# ---------------------------------------------------------------------------- the header


class TestHeader:
    def test_no_header_is_an_error(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("VAR\n  x : INT;\nEND_VAR\n")

    @pytest.mark.parametrize("text", ["", "   \n\n", "(* only a comment *)\n"])
    def test_empty_or_comment_only_is_an_error(self, text: str) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert(text)

    def test_a_keyword_without_a_name_is_no_header(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("PROGRAM   \n")

    def test_the_error_names_the_file(self) -> None:
        with pytest.raises(Codesys4ConversionError) as exc:
            convert("nothing\n", name="Weird", kind="prg")
        assert "Weird.prg.st" in str(exc.value)

    @pytest.mark.parametrize("keyword", ["program", "Program", "PROGRAM"])
    def test_keyword_case_is_free(self, keyword: str) -> None:
        obj = convert(f"{keyword} Main\nEND_PROGRAM\n", kind="prg", name="Main")
        assert obj.declaration == f"{keyword} Main"

    def test_leading_spaces_and_earlier_lines_are_skipped(self) -> None:
        obj = convert(
            "(* a comment *)\n\n   PROGRAM Main\nVAR\nEND_VAR\nx := 1;\nEND_PROGRAM\n", kind="prg"
        )
        assert obj.declaration == "PROGRAM Main\nVAR\nEND_VAR"
        assert obj.implementation == "x := 1;"

    def test_function_block_is_not_read_as_function(self) -> None:
        obj = convert("FUNCTION_BLOCK Fb\nEND_FUNCTION_BLOCK\n")
        assert obj.declaration == "FUNCTION_BLOCK Fb"
        assert obj.return_type is None

    def test_declarations_of_the_same_kind_are_accepted(self) -> None:
        obj = convert("PROGRAM P\nEND_PROGRAM\n", kind="prg", declarations=(("PROGRAM", "P"),))
        assert obj.declaration == "PROGRAM P"

    def test_declaration_kind_is_compared_case_insensitively(self) -> None:
        obj = convert(
            "function_block P\nEND_FUNCTION_BLOCK\n", declarations=(("FUNCTION_BLOCK", "P"),)
        )
        assert obj.declaration == "function_block P"

    @pytest.mark.parametrize(
        ("declared", "text"),
        [
            ("FUNCTION", "FUNCTION_BLOCK Fb\nEND_FUNCTION_BLOCK\n"),
            ("PROGRAM", "FUNCTION_BLOCK Fb\nEND_FUNCTION_BLOCK\n"),
            ("METHOD", "PROGRAM P\nEND_PROGRAM\n"),
            ("TYPE", "PROGRAM P\nEND_PROGRAM\n"),
            ("FUNCTION_BLOCK", "FUNCTION F : INT\nEND_FUNCTION\n"),
        ],
    )
    def test_declaration_kind_mismatch_is_an_error(self, declared: str, text: str) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert(text, declarations=((declared, "x"),))

    def test_only_the_first_declaration_is_compared(self) -> None:
        obj = convert(
            "PROGRAM P\nEND_PROGRAM\n",
            kind="prg",
            declarations=(("PROGRAM", "P"), ("FUNCTION", "Q")),
        )
        assert obj.declaration == "PROGRAM P"


# ---------------------------------------------------------------------------- POUs


class TestPous:
    def test_program_with_a_var_section(self) -> None:
        text = "PROGRAM Main\nVAR\n    a : INT;\nEND_VAR\n\na := a + 1;\nEND_PROGRAM\n"
        obj = convert(text, kind="prg", name="Main")
        assert obj.declaration == "PROGRAM Main\nVAR\n    a : INT;\nEND_VAR"
        assert obj.implementation == "a := a + 1;"
        assert obj.accessors == ()
        assert obj.base_type is None
        assert obj.return_type is None

    def test_declaration_runs_to_the_last_var_section(self) -> None:
        text = (
            "FUNCTION_BLOCK F\nVAR_INPUT\n  a : INT;\nEND_VAR\nVAR_OUTPUT\n  b : INT;\nEND_VAR\n"
            "VAR\n  c : INT;\nEND_VAR\nb := a;\nEND_FUNCTION_BLOCK\n"
        )
        obj = convert(text)
        assert obj.declaration == (
            "FUNCTION_BLOCK F\nVAR_INPUT\n  a : INT;\nEND_VAR\nVAR_OUTPUT\n  b : INT;\nEND_VAR\nVAR\n  c : INT;\nEND_VAR"  # noqa: E501
        )
        assert obj.implementation == "b := a;"

    @pytest.mark.parametrize(
        "opener",
        [
            "VAR",
            "VAR_INPUT",
            "VAR_OUTPUT",
            "VAR_IN_OUT",
            "VAR_TEMP",
            "VAR_STAT",
            "VAR_CONFIG",
            "VAR_GLOBAL",
            "VAR CONSTANT",
            "VAR_INPUT RETAIN",
        ],
    )
    def test_every_var_flavour_belongs_to_the_declaration(self, opener: str) -> None:
        text = f"FUNCTION_BLOCK F\n{opener}\n  a : INT;\nEND_VAR\na := 1;\nEND_FUNCTION_BLOCK\n"
        obj = convert(text)
        assert obj.declaration == f"FUNCTION_BLOCK F\n{opener}\n  a : INT;\nEND_VAR"
        assert obj.implementation == "a := 1;"

    def test_no_var_section_gives_the_header_alone(self) -> None:
        obj = convert("PROGRAM P\nx := 1;\ny := 2;\nEND_PROGRAM\n", kind="prg")
        assert obj.declaration == "PROGRAM P"
        assert obj.implementation == "x := 1;\ny := 2;"

    def test_empty_body(self) -> None:
        obj = convert("PROGRAM P\nEND_PROGRAM\n", kind="prg")
        assert obj.declaration == "PROGRAM P"
        assert obj.implementation == ""

    def test_a_missing_end_keyword_takes_the_text_to_the_end(self) -> None:
        obj = convert("PROGRAM P\nVAR\n  a : INT;\nEND_VAR\na := 1;\nb := 2;\n", kind="prg")
        assert obj.declaration == "PROGRAM P\nVAR\n  a : INT;\nEND_VAR"
        assert obj.implementation == "a := 1;\nb := 2;"

    def test_text_after_the_end_keyword_is_dropped(self) -> None:
        obj = convert("PROGRAM P\na := 1;\nEND_PROGRAM\n(* trailing *)\nPROGRAM Q\n", kind="prg")
        assert obj.implementation == "a := 1;"

    def test_statements_that_look_like_keywords_stay_in_the_implementation(self) -> None:
        text = "PROGRAM P\nVAR\n  VarCount : INT;\nEND_VAR\nVarCount := VarCount + 1;\nIF TRUE THEN\n  x := 1;\nEND_IF;\nEND_PROGRAM\n"  # noqa: E501
        obj = convert(text, kind="prg")
        assert obj.declaration == "PROGRAM P\nVAR\n  VarCount : INT;\nEND_VAR"
        assert obj.implementation == "VarCount := VarCount + 1;\nIF TRUE THEN\n  x := 1;\nEND_IF;"

    def test_the_implementation_is_stripped(self) -> None:
        obj = convert("PROGRAM P\n\n\n   \n  a := 1;  \n\n\nEND_PROGRAM\n", kind="prg")
        assert obj.implementation == "a := 1;"

    def test_crlf_text(self) -> None:
        text = (
            "PROGRAM P\r\nVAR\r\n  a : INT;\r\nEND_VAR\r\n\r\na := 1;\r\nb := 2;\r\nEND_PROGRAM\r\n"
        )
        obj = convert(text, kind="prg")
        assert obj.declaration.replace("\r\n", "\n") == "PROGRAM P\nVAR\n  a : INT;\nEND_VAR"
        assert obj.implementation.replace("\r\n", "\n") == "a := 1;\nb := 2;"

    def test_method(self) -> None:
        text = "METHOD Run : BOOL\nVAR_INPUT\n  x : INT;\nEND_VAR\n\nRun := x > 0;\nEND_METHOD\n"
        obj = convert(text, name="Run", kind="meth", parent="FB")
        assert obj.declaration == "METHOD Run : BOOL\nVAR_INPUT\n  x : INT;\nEND_VAR"
        assert obj.implementation == "Run := x > 0;"
        assert obj.return_type is None
        assert obj.progress_name == "FB.Run"

    def test_interface(self) -> None:
        obj = convert("INTERFACE IFoo\nEND_INTERFACE\n", kind="itf")
        assert obj.declaration == "INTERFACE IFoo"
        assert obj.implementation == ""

    def test_interface_with_a_var_section(self) -> None:
        obj = convert("INTERFACE IFoo\nVAR\n a : INT;\nEND_VAR\nEND_INTERFACE\n", kind="itf")
        assert obj.declaration == "INTERFACE IFoo\nVAR\n a : INT;\nEND_VAR"

    def test_a_pou_with_a_nested_end_of_another_kind(self) -> None:
        text = "FUNCTION_BLOCK F\nx := 1;\nEND_FUNCTION_BLOCK\n"
        assert convert(text).implementation == "x := 1;"


class TestFunctions:
    def test_return_type(self) -> None:
        text = "FUNCTION Fn : INT\nVAR_INPUT\n  a : INT;\nEND_VAR\nFn := a;\nEND_FUNCTION\n"
        obj = convert(text, kind="fn", name="Fn")
        assert obj.return_type == "INT"
        assert obj.declaration == "FUNCTION Fn : INT\nVAR_INPUT\n  a : INT;\nEND_VAR"
        assert obj.implementation == "Fn := a;"

    @pytest.mark.parametrize(
        ("header", "ret"),
        [
            ("FUNCTION F : INT", "INT"),
            ("FUNCTION F: BOOL", "BOOL"),
            ("FUNCTION F :   STRING  ", "STRING"),
            ("FUNCTION F : ARRAY[0..3] OF INT", "ARRAY[0..3] OF INT"),
            ("function f : real", "real"),
        ],
    )
    def test_return_type_forms(self, header: str, ret: str) -> None:
        obj = convert(f"{header}\nEND_FUNCTION\n", kind="fn", name="F")
        assert obj.return_type == ret

    def test_a_function_without_a_colon_is_an_error(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("FUNCTION F\nF := 1;\nEND_FUNCTION\n", kind="fn")

    def test_the_colon_must_be_on_the_header_line(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("FUNCTION F\n  : INT\nEND_FUNCTION\n", kind="fn")

    def test_a_colon_in_a_later_line_does_not_count(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("FUNCTION F\nVAR\n a : INT;\nEND_VAR\nEND_FUNCTION\n", kind="fn")


# ---------------------------------------------------------------------------- aliases


class TestAliases:
    def test_alias(self) -> None:
        text = "TYPE oscat_delay_buf :\n\tARRAY [0..31]   OF REAL;\nEND_TYPE\n"
        obj = convert(
            text, name="oscat_delay_buf", kind="alias", declarations=(("TYPE", "oscat_delay_buf"),)
        )
        assert obj.declaration == "TYPE oscat_delay_buf :\n\tARRAY [0..31]   OF REAL;\nEND_TYPE"
        assert obj.base_type == "ARRAY [0..31]   OF REAL"
        assert obj.implementation == ""
        assert obj.accessors == ()
        assert obj.return_type is None

    @pytest.mark.parametrize(
        ("text", "base"),
        [
            ("TYPE T : INT;\nEND_TYPE", "INT"),
            ("TYPE T : INT ;\nEND_TYPE", "INT"),
            ("TYPE T:INT;\nEND_TYPE", "INT"),
            ("type t : string[20];\nend_type", "string[20]"),
            ("TYPE T :\n   REAL\n;\nEND_TYPE", "REAL"),
        ],
    )
    def test_base_type_forms(self, text: str, base: str) -> None:
        assert convert(text, kind="alias", name="T").base_type == base

    def test_text_before_the_header_and_after_end_type_is_dropped(self) -> None:
        text = "(* c *)\nTYPE T : INT;\nEND_TYPE\nsomething else\n"
        obj = convert(text, kind="alias", name="T")
        assert obj.declaration == "TYPE T : INT;\nEND_TYPE"

    @pytest.mark.parametrize(
        "text",
        [
            "TYPE T : INT;\n",  # no END_TYPE
            "TYPE T INT;\nEND_TYPE\n",  # no colon
            "TYPE T : INT\nEND_TYPE\n",  # no semicolon
            "TYPE T :\nEND_TYPE\n",
        ],
    )
    def test_malformed_alias(self, text: str) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert(text, kind="alias", name="T")

    def test_alias_with_a_declaration_of_another_kind(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert(
                "TYPE T : INT;\nEND_TYPE\n",
                kind="alias",
                name="T",
                declarations=(("PROGRAM", "T"),),
            )

    def test_the_r3_alias_file(self) -> None:
        proj = FIXTURES / "R3_ft_avg"
        layout = discover_codesys4_project(proj)
        (sf,) = [f for f in layout.source_files if f.object_kind == "alias"]
        obj = convert_source_file(sf, sf.path.read_text(encoding="utf-8"))
        assert obj.base_type == "ARRAY [0..31]   OF REAL"
        assert obj.implementation == ""
        assert obj.progress_name == "oscat_delay_buf"


# ---------------------------------------------------------------------------- properties


class TestProperties:
    def test_property_get_only(self) -> None:
        text = "PROPERTY_GET IsOpen : BOOL\nIsOpen := Position > 0;\nEND_PROPERTY\n"
        obj = convert(text, name="IsOpen", kind="prop", parent="FB_Valve")
        assert obj.accessors == (
            Codesys4AccessorSource("GET", "PROPERTY IsOpen : BOOL", "IsOpen := Position > 0;"),
        )
        assert obj.declaration == "PROPERTY IsOpen : BOOL"
        assert obj.implementation == ""
        assert obj.progress_name == "FB_Valve.IsOpen"

    def test_get_and_set_in_one_file(self) -> None:
        text = (
            "PROPERTY_GET Level : INT\nLevel := stored;\nEND_PROPERTY\n"
            "PROPERTY_SET Level : INT\nstored := Level;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="Level", kind="prop", parent="FB")
        assert [a.name for a in obj.accessors] == ["GET", "SET"]
        assert obj.accessors[0] == Codesys4AccessorSource(
            "GET", "PROPERTY Level : INT", "Level := stored;"
        )
        assert obj.accessors[1] == Codesys4AccessorSource(
            "SET", "PROPERTY Level : INT", "stored := Level;"
        )
        assert obj.declaration == "PROPERTY Level : INT"
        assert obj.implementation == ""

    def test_accessors_keep_the_file_order(self) -> None:
        text = (
            "PROPERTY_SET Level : INT\nstored := Level;\nEND_PROPERTY\n"
            "PROPERTY_GET Level : INT\nLevel := stored;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="Level", kind="prop", parent="FB")
        assert [a.name for a in obj.accessors] == ["SET", "GET"]
        assert obj.declaration == obj.accessors[0].declaration

    def test_every_accessor_declaration_uses_the_type_of_the_first_header(self) -> None:
        text = (
            "PROPERTY_GET Level : INT\nLevel := stored;\nEND_PROPERTY\n"
            "PROPERTY_SET Level : DINT\nstored := Level;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="Level", kind="prop", parent="FB")
        assert [a.declaration for a in obj.accessors] == [
            "PROPERTY Level : INT",
            "PROPERTY Level : INT",
        ]

    def test_the_accessor_body_is_everything_up_to_end_property(self) -> None:
        text = (
            "PROPERTY_GET P : INT\nVAR\n  t : INT;\nEND_VAR\n\nt := 1;\nP := t;\n\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert obj.accessors[0].implementation == "VAR\n  t : INT;\nEND_VAR\n\nt := 1;\nP := t;"

    def test_get_set_blocks_under_a_property_header(self) -> None:
        text = "PROPERTY P : INT\nGET\n  P := 1;\nSET\n  x := P;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert [a.name for a in obj.accessors] == ["GET", "SET"]
        assert [a.declaration for a in obj.accessors] == ["GET", "SET"]
        assert "P := 1;" in obj.accessors[0].implementation
        assert "x := P;" in obj.accessors[1].implementation
        assert "x := P;" not in obj.accessors[0].implementation
        assert "P := 1;" not in obj.accessors[1].implementation

    def test_a_property_header_with_text_before_the_first_block(self) -> None:
        text = "PROPERTY P : INT\n(* note *)\n\nGET\n  P := 1;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert [a.name for a in obj.accessors] == ["GET"]
        assert "P := 1;" in obj.accessors[0].implementation

    def test_a_property_without_any_accessor_is_an_error(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("PROPERTY P : INT\nEND_PROPERTY\n", name="P", kind="prop", parent="FB")

    def test_property_get_without_the_closing_end_property(self) -> None:
        text = "PROPERTY_GET P : INT\nP := 1;\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert len(obj.accessors) == 1
        assert obj.accessors[0].name == "GET"
        assert "P := 1;" in obj.accessors[0].implementation

    def test_property_get_header_without_a_type_gives_one_accessor_with_the_header(self) -> None:
        obj = convert("PROPERTY_GET P\nP := 1;\nEND_PROPERTY\n", name="P", kind="prop", parent="FB")
        assert len(obj.accessors) == 1
        assert obj.accessors[0].name == "GET"
        assert obj.accessors[0].declaration == "PROPERTY_GET P"
        assert obj.accessors[0].implementation == "P := 1;"

    def test_property_set_alone(self) -> None:
        text = "PROPERTY_SET P : INT\nx := P;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert [a.name for a in obj.accessors] == ["SET"]
        assert obj.accessors[0].implementation == "x := P;"
        assert obj.accessors[0].declaration == "PROPERTY P : INT"


# ---------------------------------------------------------------------------- fixtures


class TestR6Fixtures:
    def test_fb_valve(self) -> None:
        obj = convert_source_file(_sf("FB_Valve.fb.st"), read_r6("FB_Valve.fb.st"))
        assert obj.declaration == (
            "FUNCTION_BLOCK FB_Valve\n"
            "VAR_INPUT\n    Cmd : INT;\n    Enable : BOOL;\n    Ramp : TIME;\nEND_VAR\n"
            "VAR_OUTPUT\n    Position : INT;\n    Clipped : INT;\n    Alarm : BOOL;\n    Settle : TIME;\nEND_VAR"  # noqa: E501
        )
        assert obj.implementation == (
            "Position := Fn_Clamp(Cmd, 0, 100);\n"
            "IF NOT Enable THEN\n    Position := 0;\nEND_IF;\n"
            "Clipped := Cmd - Position;\n"
            "Alarm := Enable AND (Cmd > 100);\n"
            "Settle := Ramp + T#50MS;"
        )
        assert obj.progress_name == "FB_Valve"

    def test_fn_clamp(self) -> None:
        obj = convert_source_file(_sf("Fn_Clamp.fn.st"), read_r6("Fn_Clamp.fn.st"))
        assert obj.return_type == "INT"
        assert obj.declaration == (
            "FUNCTION Fn_Clamp : INT\nVAR_INPUT\n    X : INT;\n    Lo : INT;\n    Hi : INT;\nEND_VAR"  # noqa: E501
        )
        assert obj.implementation == (
            "IF (X < Lo) OR (Hi < Lo) THEN\n    Fn_Clamp := Lo;\n"
            "ELSIF X > Hi THEN\n    Fn_Clamp := Hi;\n"
            "ELSE\n    Fn_Clamp := X;\nEND_IF;"
        )

    def test_method_open(self) -> None:
        obj = convert_source_file(
            _sf("FB_Valve.fb.st^/Open.meth.st"), read_r6("FB_Valve.fb.st^", "Open.meth.st")
        )
        assert obj.declaration == "METHOD Open : BOOL\nVAR_INPUT\n    Pct : INT;\nEND_VAR"
        assert obj.implementation == (
            "Open := (Pct >= 0) AND (Pct <= 100);\nIF Open THEN\n    Cmd := Pct;\n    Enable := TRUE;\nEND_IF;"  # noqa: E501
        )
        assert obj.progress_name == "FB_Valve.Open"

    def test_property_is_open(self) -> None:
        obj = convert_source_file(
            _sf("FB_Valve.fb.st^/IsOpen.prop.st"), read_r6("FB_Valve.fb.st^", "IsOpen.prop.st")
        )
        assert obj.accessors == (
            Codesys4AccessorSource("GET", "PROPERTY IsOpen : BOOL", "IsOpen := Position > 0;"),
        )
        assert obj.progress_name == "FB_Valve.IsOpen"

    def test_plc_prg(self) -> None:
        obj = convert_source_file(_sf("PLC_PRG.prg.st"), read_r6("PLC_PRG.prg.st"))
        assert obj.declaration == (
            "PROGRAM PLC_PRG\nVAR\n    suiteValve : TS_Valve;\n    suitePump : TS_Pump;\nEND_VAR"
        )
        assert obj.implementation == "coUnit.RUN();"

    def test_raw_crlf_bytes_of_a_fixture(self) -> None:
        raw = (R6_APP / "Fn_Clamp.fn.st").read_bytes().decode("utf-8-sig")
        obj = convert_source_file(_sf("Fn_Clamp.fn.st"), raw)
        assert obj.return_type == "INT"
        assert obj.implementation.replace("\r\n", "\n").startswith("IF (X < Lo) OR (Hi < Lo) THEN")


def _sf(relative: str) -> Codesys4SourceFile:
    layout = discover_codesys4_project(FIXTURES / "R6_handmade")
    matches = [
        f
        for f in layout.source_files
        if f.relative_path.as_posix().endswith(f"{R6_APP.name}/{relative}")
    ]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize(
    "fixture",
    ["R1_g4ltl_ex4", "R2_gen_bit", "R3_ft_avg", "R4_gen_sin", "R5_dec_to_hex", "R6_handmade"],
)
def test_every_source_file_of_the_reference_projects_converts(fixture: str) -> None:
    layout = discover_codesys4_project(FIXTURES / fixture)
    assert layout.source_files
    for sf in layout.source_files:
        obj = convert_source_file(sf, sf.path.read_text(encoding="utf-8-sig"))
        assert obj.source is sf
        assert obj.declaration
        kind = sf.object_kind
        if kind == "alias":
            assert obj.base_type
        if kind == "fn":
            assert obj.return_type
        if kind != "fn":
            assert obj.return_type is None
        if kind == "prop":
            assert obj.accessors
        else:
            assert obj.accessors == ()


# ---- properties of the split

idents = st.from_regex(r"[A-Za-z][A-Za-z0-9_]{0,8}", fullmatch=True).filter(
    lambda s: not s.upper().startswith(("END", "VAR", "IF", "THEN"))
)
var_kinds = st.sampled_from(["VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR_TEMP"])
statements = st.lists(st.from_regex(r"x_[a-z0-9_]{0,6} := [0-9]{1,3};", fullmatch=True), max_size=5)


@settings(deadline=None, max_examples=60)
@given(
    kind=st.sampled_from(
        [
            ("PROGRAM", "END_PROGRAM"),
            ("FUNCTION_BLOCK", "END_FUNCTION_BLOCK"),
            ("METHOD", "END_METHOD"),
        ]
    ),
    name=idents,
    sections=st.lists(
        st.tuples(var_kinds, st.lists(idents, min_size=1, max_size=3, unique=True)), max_size=3
    ),
    body=statements,
    trailing=st.sampled_from(["", "\n", "\n\n(* tail *)\n"]),
)
def test_split_reassembles_the_input(
    kind: tuple[str, str],
    name: str,
    sections: list[tuple[str, list[str]]],
    body: list[str],
    trailing: str,
) -> None:
    header, end = kind
    decl_lines = [f"{header} {name}"]
    for opener, variables in sections:
        decl_lines.append(opener)
        decl_lines.extend(f"    {v} : INT;" for v in variables)
        decl_lines.append("END_VAR")
    text = "\n".join([*decl_lines, "", *body, end]) + trailing
    obj = convert(text, name=name, kind="prg")
    assert obj.declaration == "\n".join(decl_lines)
    assert obj.implementation == "\n".join(body)
    assert obj.return_type is None
    assert obj.base_type is None
    assert obj.accessors == ()


@settings(deadline=None, max_examples=40)
@given(
    name=idents,
    ret=st.sampled_from(["INT", "BOOL", "REAL", "STRING", "ARRAY[0..2] OF INT"]),
    body=statements,
)
def test_function_return_type_round_trip(name: str, ret: str, body: list[str]) -> None:
    text = "\n".join(
        [f"FUNCTION {name} : {ret}", "VAR_INPUT", "    a : INT;", "END_VAR", *body, "END_FUNCTION"]
    )
    obj = convert(text, name=name, kind="fn")
    assert obj.return_type == ret
    assert obj.declaration == f"FUNCTION {name} : {ret}\nVAR_INPUT\n    a : INT;\nEND_VAR"
    assert obj.implementation == "\n".join(body)


# ---------------------------------------------------------------------------- documented rules
# (contract after the clean-room review)


class TestVarSections:
    def test_var_in_out_ends_the_declaration_like_other_sections(self) -> None:
        text = "FUNCTION_BLOCK F\nVAR_IN_OUT\n  a : INT;\nEND_VAR\na := 1;\nEND_FUNCTION_BLOCK\n"
        obj = convert(text)
        assert obj.declaration == "FUNCTION_BLOCK F\nVAR_IN_OUT\n  a : INT;\nEND_VAR"
        assert obj.implementation == "a := 1;"

    def test_a_trailing_var_in_out_section_is_not_left_in_the_implementation(self) -> None:
        text = (
            "FUNCTION_BLOCK F\nVAR_INPUT\n  a : INT;\nEND_VAR\nVAR_IN_OUT\n  b : INT;\nEND_VAR\n"
            "b := a;\nEND_FUNCTION_BLOCK\n"
        )
        obj = convert(text)
        assert obj.declaration.endswith("VAR_IN_OUT\n  b : INT;\nEND_VAR")
        assert obj.implementation == "b := a;"

    @pytest.mark.parametrize("opener", ["VAR_INPUT_X", "VAR_A_B_C", "VAR_CONFIG", "VAR_EXTERNAL"])
    def test_multi_part_var_names(self, opener: str) -> None:
        text = f"PROGRAM P\n{opener}\n  a : INT;\nEND_VAR\na := 1;\nEND_PROGRAM\n"
        obj = convert(text, kind="prg")
        assert obj.declaration == f"PROGRAM P\n{opener}\n  a : INT;\nEND_VAR"
        assert obj.implementation == "a := 1;"


class TestHeaderSpanningLines:
    def test_keyword_and_name_on_separate_lines_form_a_header(self) -> None:
        text = "FUNCTION_BLOCK\nF\nVAR\n  a : INT;\nEND_VAR\na := 1;\nEND_FUNCTION_BLOCK\n"
        obj = convert(text)
        assert obj.declaration == "FUNCTION_BLOCK\nF\nVAR\n  a : INT;\nEND_VAR"
        assert obj.implementation == "a := 1;"

    def test_the_header_ends_at_the_end_of_the_names_line(self) -> None:
        obj = convert("PROGRAM\n\n  Main extra\nx := 1;\nEND_PROGRAM\n", kind="prg")
        assert obj.declaration == "PROGRAM\n\n  Main extra"
        assert obj.implementation == "x := 1;"

    def test_a_declaration_kind_is_still_checked_for_such_a_header(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("PROGRAM\nMain\n", kind="prg", declarations=(("FUNCTION", "Main"),))

    def test_the_following_line_is_taken_as_the_name(self) -> None:
        """``PROGRAM`` / ``END_PROGRAM``: the next word counts as the name, so this is a header."""
        obj = convert("PROGRAM\nEND_PROGRAM\n", kind="prg")
        assert obj.declaration.startswith("PROGRAM")
        assert obj.accessors == ()

    def test_a_keyword_at_the_very_end_has_no_name(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("PROGRAM\n\n   ")


class TestAliasQuirk:
    def test_quirk_an_empty_base_type_is_not_an_error_here(self) -> None:
        obj = convert("TYPE T : ;\nEND_TYPE\n", kind="alias", name="T")
        assert obj.base_type == ""
        assert obj.declaration == "TYPE T : ;\nEND_TYPE"
        assert obj.implementation == ""


class TestPropertyCodesys4Layout:
    def test_text_between_one_accessors_end_and_the_next_header_belongs_to_the_first(self) -> None:
        text = (
            "PROPERTY_GET P : INT\nP := 1;\nEND_PROPERTY\n// c\n"
            "PROPERTY_SET P : INT\nx := P;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert [a.implementation for a in obj.accessors] == ["P := 1;\n\n// c", "x := P;"]

    def test_the_contract_example(self) -> None:
        obj = convert("PROPERTY_GET P : INT\nP := 1;\nEND_PROPERTY\n// c\n", name="P", kind="prop")
        assert obj.accessors[0].implementation == "P := 1;\n\n// c"

    def test_two_end_property_lines_inside_one_accessor(self) -> None:
        text = "PROPERTY_GET P : INT\na := 1;\nEND_PROPERTY\nb := 2;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop")
        assert obj.accessors[0].implementation == "a := 1;\n\nb := 2;"

    def test_text_after_the_last_end_property_stays_in_the_last_accessor(self) -> None:
        text = "PROPERTY_SET P : INT\nx := P;\nEND_PROPERTY\n(* tail *)\n"
        obj = convert(text, name="P", kind="prop")
        assert obj.accessors[0].implementation == "x := P;\n\n(* tail *)"

    def test_text_before_the_first_header_is_not_in_any_accessor(self) -> None:
        text = "(* leading *)\nPROPERTY_GET P : INT\nP := 1;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop")
        assert obj.accessors == (Codesys4AccessorSource("GET", "PROPERTY P : INT", "P := 1;"),)

    def test_headers_are_matched_at_the_start_of_a_line_case_insensitively(self) -> None:
        text = (
            "property_get P : INT\nP := 1;\nEND_PROPERTY\n"
            "property_set P : INT\nx := P;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop")
        assert [a.name for a in obj.accessors] == ["GET", "SET"]

    def test_the_type_is_the_text_after_the_first_colon_of_the_file_header_line(self) -> None:
        text = (
            "PROPERTY_GET P : ARRAY[0..3] OF INT\nP := 1;\nEND_PROPERTY\n"
            "PROPERTY_SET P : DINT\nx;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop")
        assert [a.declaration for a in obj.accessors] == ["PROPERTY P : ARRAY[0..3] OF INT"] * 2
        assert obj.declaration == "PROPERTY P : ARRAY[0..3] OF INT"
        assert obj.implementation == ""

    def test_quirk_a_header_line_without_a_colon_raises_index_error(self) -> None:
        text = (
            "PROPERTY_GET P\nx := 1;\nEND_PROPERTY\nPROPERTY_SET P : INT\ny := 2;\nEND_PROPERTY\n"
        )
        with pytest.raises(IndexError):
            convert(text, name="P", kind="prop")


class TestPropertyBlocks:
    def test_blocks_start_at_get_and_set_lines(self) -> None:
        text = "PROPERTY P : INT\nGET\n  P := 1;\nSET\n  x := P;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert obj.accessors == (
            Codesys4AccessorSource("GET", "GET", "P := 1;"),
            Codesys4AccessorSource("SET", "SET", "x := P;"),
        )

    def test_text_before_the_first_block_is_ignored(self) -> None:
        text = (
            "PROPERTY P : INT\n(* note *)\nVAR\n t : INT;\nEND_VAR\nGET\n  P := 1;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop")
        assert obj.accessors == (Codesys4AccessorSource("GET", "GET", "P := 1;"),)

    def test_blocks_are_cut_at_the_first_end_property(self) -> None:
        text = "PROPERTY P : INT\nGET\n  P := 1;\nEND_PROPERTY\nSET\n  x := P;\n"
        obj = convert(text, name="P", kind="prop")
        assert [a.name for a in obj.accessors] == ["GET"]

    def test_without_end_property_the_body_runs_to_the_end(self) -> None:
        obj = convert("PROPERTY P : INT\nSET\n  x := P;\n", name="P", kind="prop")
        assert obj.accessors == (Codesys4AccessorSource("SET", "SET", "x := P;"),)

    def test_a_block_line_may_be_indented_and_lower_case(self) -> None:
        text = "PROPERTY P : INT\n   get\n  P := 1;\n  Set\n  x := P;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop")
        assert [a.name for a in obj.accessors] == ["GET", "SET"]
        assert [a.declaration for a in obj.accessors] == ["get", "Set"]
        assert [a.implementation for a in obj.accessors] == ["P := 1;", "x := P;"]

    def test_get_must_be_a_whole_word(self) -> None:
        text = "PROPERTY P : INT\nGET\n  GETTER := 1;\n  SETTING := 2;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop")
        assert len(obj.accessors) == 1
        assert obj.accessors[0].implementation == "GETTER := 1;\n  SETTING := 2;"

    def test_a_block_may_hold_several_lines(self) -> None:
        text = "PROPERTY P : INT\nGET\n  a := 1;\n\n  P := a;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop")
        assert obj.accessors[0].implementation == "a := 1;\n\n  P := a;"

    def test_no_block_means_no_accessor(self) -> None:
        with pytest.raises(Codesys4ConversionError):
            convert("PROPERTY P : INT\n(* nothing *)\nEND_PROPERTY\n", name="P", kind="prop")


class TestPropertyOtherHeaders:
    @pytest.mark.parametrize(
        ("keyword", "name"), [("PROPERTY_GET", "GET"), ("PROPERTY_SET", "SET")]
    )
    def test_one_accessor_named_after_the_header_kind(self, keyword: str, name: str) -> None:
        obj = convert(f"{keyword} P\nx := 1;\nEND_PROPERTY\n", name="P", kind="prop")
        assert len(obj.accessors) == 1
        assert obj.accessors[0].name == name
        assert obj.accessors[0].declaration == f"{keyword} P"
        assert obj.accessors[0].implementation == "x := 1;"
        assert obj.declaration == f"{keyword} P"
        assert obj.implementation == ""

    def test_the_body_runs_to_the_first_end_property(self) -> None:
        obj = convert(
            "PROPERTY_GET P\nx := 1;\nEND_PROPERTY\nignored := 2;\n", name="P", kind="prop"
        )
        assert obj.accessors == (Codesys4AccessorSource("GET", "PROPERTY_GET P", "x := 1;"),)

    def test_without_end_property_the_text_runs_to_the_end(self) -> None:
        obj = convert("PROPERTY_SET P\nx := 1;\ny := 2;\n", name="P", kind="prop")
        assert obj.accessors[0].implementation == "x := 1;\ny := 2;"


class TestLastVarSection:
    def test_the_declaration_runs_to_the_end_of_the_last_var_section(self) -> None:
        text = (
            "FUNCTION_BLOCK F\nVAR\n a : INT;\nEND_VAR\nx := 1;\n"
            "VAR\n b : INT;\nEND_VAR\ny := 2;\nEND_FUNCTION_BLOCK\n"
        )
        obj = convert(text)
        assert obj.declaration == (
            "FUNCTION_BLOCK F\nVAR\n a : INT;\nEND_VAR\nx := 1;\nVAR\n b : INT;\nEND_VAR"
        )
        assert obj.implementation == "y := 2;"


class TestSecondReviewDecisions:
    def test_the_contract_example_of_the_other_headers(self) -> None:
        obj = convert("PROPERTY_GET P\n P := 1;\nEND_PROPERTY\n", name="P", kind="prop")
        assert obj.accessors == (Codesys4AccessorSource("GET", "PROPERTY_GET P", "P := 1;"),)
        assert obj.declaration == "PROPERTY_GET P"
        assert obj.implementation == ""

    def test_block_layout_declaration_is_the_stripped_header_and_implementation_is_empty(
        self,
    ) -> None:
        text = "  PROPERTY P : INT  \nGET\n  P := 1;\nSET\n  x := P;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert obj.declaration == "PROPERTY P : INT"
        assert obj.implementation == ""
        assert [a.name for a in obj.accessors] == ["GET", "SET"]

    def test_an_end_line_of_another_kind_stays_in_the_body(self) -> None:
        """Contract example: ``END_METHOD`` inside a FUNCTION_BLOCK file; text after the matching
        terminator is dropped."""
        text = (
            "FUNCTION_BLOCK F\nVAR\nEND_VAR\nx := 1;\nEND_METHOD\ny := 2;\nEND_FUNCTION_BLOCK\nz;\n"
        )
        obj = convert(text)
        assert obj.declaration == "FUNCTION_BLOCK F\nVAR\nEND_VAR"
        assert obj.implementation == "x := 1;\nEND_METHOD\ny := 2;"

    @pytest.mark.parametrize(
        ("header", "end", "other"),
        [
            ("PROGRAM P", "END_PROGRAM", "END_FUNCTION"),
            ("METHOD M : INT", "END_METHOD", "END_PROPERTY"),
            ("INTERFACE I", "END_INTERFACE", "END_METHOD"),
        ],
    )
    def test_only_the_headers_own_end_keyword_ends_the_body(
        self, header: str, end: str, other: str
    ) -> None:
        text = f"{header}\nx := 1;\n{other}\ny := 2;\n{end}\ntail := 3;\n"
        obj = convert(text, kind="prg")
        assert obj.implementation == f"x := 1;\n{other}\ny := 2;"

    def test_without_the_own_terminator_the_body_runs_to_the_end(self) -> None:
        text = "FUNCTION_BLOCK F\nx := 1;\nEND_METHOD\ny := 2;\n"
        assert convert(text).implementation == "x := 1;\nEND_METHOD\ny := 2;"


class TestEndPropertyQuirk:
    """Quirk (kept, copy-first): an ``END_PROPERTY`` line plus the whitespace-only lines directly
    before and after it becomes one empty line; the text on either side is joined by ``\n\n``."""

    @staticmethod
    def get_impl(body: list[str]) -> str:
        text = "\n".join(["PROPERTY_GET P : INT", *body]) + "\n"
        return convert(text, name="P", kind="prop").accessors[0].implementation

    @pytest.mark.parametrize(
        "body",
        [
            ["P := 1;", "END_PROPERTY", "// c"],
            ["P := 1;", "END_PROPERTY", "", "// c"],
            ["P := 1;", "", "END_PROPERTY", "", "", "// c"],
            ["P := 1;", "   ", "END_PROPERTY", "\t", "  ", "// c"],
        ],
    )
    def test_the_contract_examples_join_the_two_sides_with_one_empty_line(
        self, body: list[str]
    ) -> None:
        assert self.get_impl(body) == "P := 1;\n\n// c"

    def test_the_end_line_own_spaces_go_and_the_next_indentation_stays(self) -> None:
        body = ["P := 1;", "  END_PROPERTY  ", "    // c"]
        assert self.get_impl(body) == "P := 1;\n\n    // c"

    def test_the_text_before_keeps_its_indentation(self) -> None:
        body = ["    P := 1;", "END_PROPERTY", "// c"]
        assert self.get_impl(body) == "P := 1;\n\n// c"  # the whole text is stripped

    def test_blank_lines_that_are_not_next_to_it_stay(self) -> None:
        body = ["a;", "", "b;", "END_PROPERTY", "c;", "", "d;"]
        assert self.get_impl(body) == "a;\n\nb;\n\nc;\n\nd;"

    def test_the_example_that_started_it_all(self) -> None:
        text = (
            "PROPERTY_GET P : INT\nP := 1;\nEND_PROPERTY\n\n(* between *)\n\n"
            "PROPERTY_SET P : INT\nx := P;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert obj.accessors[0].implementation == "P := 1;\n\n(* between *)"
        assert obj.accessors[1].implementation == "x := P;"

    def test_an_end_property_at_the_end_leaves_nothing_after_the_strip(self) -> None:
        assert self.get_impl(["P := 1;", "", "END_PROPERTY", ""]) == "P := 1;"

    def test_two_consecutive_end_property_lines(self) -> None:
        impl = self.get_impl(["a;", "END_PROPERTY", "END_PROPERTY", "b;"])
        assert impl.startswith("a;\n")
        assert impl.endswith("b;")
        assert "END_PROPERTY" not in impl


# ------------------------------------------------------------------ mutation triage clauses


def rel_of(sf: Codesys4SourceFile) -> str:
    return str(sf.relative_path)


class TestV1ExactErrorTexts:
    def test_no_declaration(self) -> None:
        sf = source("Weird", "prg")
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "nothing here\n")
        assert str(exc.value) == f"Unable to identify a supported declaration in {sf.relative_path}"

    def test_metadata_does_not_match(self) -> None:
        sf = source("F", "fb", declarations=(("FUNCTION", "F"),))
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "FUNCTION_BLOCK F\nEND_FUNCTION_BLOCK\n")
        assert str(exc.value) == f"Source metadata does not match declaration in {sf.relative_path}"

    def test_alias_base_type(self) -> None:
        sf = source("T", "alias")
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "TYPE T INT;\nEND_TYPE\n")
        assert str(exc.value) == f"Unable to identify alias base type in {sf.relative_path}"

    def test_alias_without_end_type(self) -> None:
        sf = source("T", "alias")
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "TYPE T : INT;\n")
        assert str(exc.value) == f"Unable to identify alias base type in {sf.relative_path}"

    def test_function_return_type(self) -> None:
        sf = source("F", "fn")
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "FUNCTION F\nEND_FUNCTION\n")
        assert str(exc.value) == f"Unable to identify function return type in {sf.relative_path}"

    def test_property_without_accessor(self) -> None:
        sf = source("P", "prop", parent="FB")
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "PROPERTY P : INT\nEND_PROPERTY\n")
        assert str(exc.value) == f"Property has no GET or SET accessor in {sf.relative_path}"

    def test_the_text_names_the_relative_path_of_the_given_source(self) -> None:
        sf = Codesys4SourceFile(
            path=Path("/abs/elsewhere/Q.prg.st"),
            relative_path=Path("Application.iecapp^") / "Lib" / "Q.prg.st",
            object_name="Q",
            object_kind="prg",
            parent_object_name=None,
            declarations=(),
            folder_path=("Lib",),
        )
        with pytest.raises(Codesys4ConversionError) as exc:
            convert_source_file(sf, "")
        assert str(exc.value) == (
            "Unable to identify a supported declaration in "
            f"{Path('Application.iecapp^') / 'Lib' / 'Q.prg.st'}"
        )


class TestV2TheSourceIsKept:
    @pytest.mark.parametrize(
        ("kind", "text", "extra"),
        [
            ("alias", "TYPE T : INT;\nEND_TYPE\n", {}),
            ("fn", "FUNCTION F : INT\nEND_FUNCTION\n", {}),
            ("fb", "FUNCTION_BLOCK F\nVAR\nEND_VAR\nEND_FUNCTION_BLOCK\n", {}),
            ("prg", "PROGRAM F\nEND_PROGRAM\n", {}),
            ("meth", "METHOD F : INT\nEND_METHOD\n", {"parent": "FB"}),
            ("itf", "INTERFACE F\nEND_INTERFACE\n", {}),
            ("prop", "PROPERTY_GET F : INT\nF := 1;\nEND_PROPERTY\n", {"parent": "FB"}),
            (
                "prop",
                "PROPERTY_GET F : INT\nF := 1;\nEND_PROPERTY\n"
                "PROPERTY_SET F : INT\nx := F;\nEND_PROPERTY\n",
                {"parent": "FB"},
            ),
            ("prop", "PROPERTY F : INT\nGET\n  F := 1;\nEND_PROPERTY\n", {"parent": "FB"}),
            ("prop", "PROPERTY_GET F\nF := 1;\nEND_PROPERTY\n", {"parent": "FB"}),
        ],
    )
    def test_result_source_is_the_given_object(
        self, kind: str, text: str, extra: dict[str, str]
    ) -> None:
        sf = source("F", kind, **extra)  # type: ignore[arg-type]
        assert convert_source_file(sf, text).source is sf


class TestV3PropertyTypeAfterTheFirstColon:
    def test_a_colon_inside_the_type_text_is_kept(self) -> None:
        text = "PROPERTY_GET P : INT // unit: mm\nP := 1;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert obj.accessors[0].declaration == "PROPERTY P : INT // unit: mm"
        assert obj.declaration == "PROPERTY P : INT // unit: mm"

    def test_every_accessor_gets_the_same_full_type(self) -> None:
        text = (
            "PROPERTY_GET P : STRING[10] (* a: b *)\nP := 1;\nEND_PROPERTY\n"
            "PROPERTY_SET P : INT\nx := P;\nEND_PROPERTY\n"
        )
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert [a.declaration for a in obj.accessors] == ["PROPERTY P : STRING[10] (* a: b *)"] * 2


class TestV4TerminatorsBeforeTheHeader:
    def test_a_terminator_inside_a_block_comment_before_the_header_does_not_cut_the_body(
        self,
    ) -> None:
        text = (
            "(*\nEND_FUNCTION_BLOCK\n*)\nFUNCTION_BLOCK F\nVAR\nEND_VAR\nx := 1;\n"
            "END_FUNCTION_BLOCK\n"
        )
        obj = convert(text)
        assert obj.implementation == "x := 1;"
        assert obj.declaration == "FUNCTION_BLOCK F\nVAR\nEND_VAR"

    @pytest.mark.parametrize(
        ("kind", "header", "end"),
        [
            ("prg", "PROGRAM P", "END_PROGRAM"),
            ("fn", "FUNCTION P : INT", "END_FUNCTION"),
            ("meth", "METHOD P", "END_METHOD"),
            ("itf", "INTERFACE P", "END_INTERFACE"),
        ],
    )
    def test_the_same_for_every_pou_kind(self, kind: str, header: str, end: str) -> None:
        text = f"(*\n{end}\n*)\n{header}\nx := 1;\n{end}\n"
        assert convert(text, name="P", kind=kind).implementation == "x := 1;"

    def test_a_terminator_before_an_alias_header(self) -> None:
        text = "(*\nEND_TYPE\n*)\nTYPE T : INT;\nEND_TYPE\n"
        obj = convert(text, name="T", kind="alias")
        assert obj.base_type == "INT"
        assert obj.declaration == "TYPE T : INT;\nEND_TYPE"

    def test_a_property_terminator_before_the_header(self) -> None:
        text = "(*\nEND_PROPERTY\n*)\nPROPERTY_GET P : INT\nP := 1;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert obj.accessors[0].implementation == "P := 1;"

    def test_a_property_block_terminator_before_the_header(self) -> None:
        text = "(*\nEND_PROPERTY\n*)\nPROPERTY P : INT\nGET\n  P := 1;\nEND_PROPERTY\n"
        obj = convert(text, name="P", kind="prop", parent="FB")
        assert [a.implementation for a in obj.accessors] == ["P := 1;"]
