"""Clean-room tests of ``mt4plc.platforms.codesys.layout``
(contract: docs/contracts/codesys-layout.md).

Expected values come from the contract and from the committed R6 fixture's files (read by hand), not
from running the implementation.
"""

from __future__ import annotations

import dataclasses
import json
import os
import sys
import types
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectError,
    Codesys4ProjectLayout,
    Codesys4SourceFile,
    discover_codesys4_project,
    to_extended_path,
    to_normal_path,
)

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "reference"
R6 = FIXTURES / "R6_handmade"
R6_FBSDEV = R6 / "R6_handmade.fbsdev"
APP = "Application.iecapp^"

STANDARD_RESOLUTION = "Standard, * (System)"

GOOD_DEVICE: dict[str, Any] = {
    "deviceName": "DevX",
    "identification": {"type": 4096, "id": "0000 0004", "version": "3.5.1.0"},
}
GOOD_TASK: dict[str, Any] = {
    "type": "Cyclic",
    "interval": 10000,
    "priority": 5,
    "calls": ["PLC_PRG"],
}


def make_project(
    root: Path,
    files: dict[str, str | bytes] | None = None,
    *,
    name: str = "P",
    app: str | None = APP,
) -> Path:
    """Write a ``<name>.fbsdev`` folder under ``root``; ``files`` are relative to the app folder."""
    proj = root / f"{name}.fbsdev"
    proj.mkdir(parents=True)
    if app is not None:
        (proj / app).mkdir(parents=True)
        for rel, content in (files or {}).items():
            target = proj / app / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            data = content.encode("utf-8") if isinstance(content, str) else content
            target.write_bytes(data)
    return proj


def by_name(layout: Codesys4ProjectLayout) -> dict[str, Codesys4SourceFile]:
    return {f.relative_path.name: f for f in layout.source_files}


# ---------------------------------------------------------------------------- the R6 fixture


@pytest.fixture(scope="module")
def layout() -> Codesys4ProjectLayout:
    return discover_codesys4_project(R6_FBSDEV)


class TestR6Fixture:
    def test_the_parent_folder_gives_the_same_project(self, layout: Codesys4ProjectLayout) -> None:
        assert discover_codesys4_project(R6) == layout

    def test_roots(self, layout: Codesys4ProjectLayout) -> None:
        assert layout.project_root.name == "R6_handmade.fbsdev"
        assert layout.application_root.name == APP
        assert layout.application_root.parent == layout.project_root
        assert layout.application_path == layout.application_root

    def test_optional_files_are_found(self, layout: Codesys4ProjectLayout) -> None:
        assert layout.libraries_path is not None
        assert layout.libraries_path.name == "Libraries.json"
        assert layout.libraries_lock_path is not None
        assert layout.libraries_lock_path.name == "Libraries.lock.json"
        assert layout.task_configuration_path is not None
        assert layout.task_configuration_path.name == "TaskConfiguration.json"
        assert layout.device_tree_path is not None
        assert layout.device_tree_path.name == "DeviceTree.json"
        for p in (
            layout.libraries_path,
            layout.libraries_lock_path,
            layout.task_configuration_path,
            layout.device_tree_path,
        ):
            assert p.is_file()

    def test_device(self, layout: Codesys4ProjectLayout) -> None:
        assert layout.device_name == "CODESYS_Control_Win_V3_x64_v3_5_21_5"
        assert layout.device_type == 4096
        assert isinstance(layout.device_type, int)
        assert layout.device_id == "0000 0004"
        assert layout.device_version == "3.5.21.50"

    def test_libraries(self, layout: Codesys4ProjectLayout) -> None:
        assert layout.library_placeholders == (("Standard", STANDARD_RESOLUTION),)
        assert layout.library_ids == (
            "co\u267be - A unittest framework for CODESYS, 1.2.0 (www.co5e.org)",
        )

    def test_tasks(self, layout: Codesys4ProjectLayout) -> None:
        assert layout.task_groups == (
            {
                "name": "IEC-Tasks",
                "tasks": {
                    "DefaultTask": {
                        "type": "Cyclic",
                        "interval_ms": 200,
                        "priority": 1,
                        "calls": ("PLC_PRG",),
                        "watchdog_enable": False,
                        "watchdog_time": 0,
                        "watchdog_sensitivity": 0,
                    }
                },
            },
        )

    def test_source_files_are_every_st_file_sorted_by_path(
        self, layout: Codesys4ProjectLayout
    ) -> None:
        names = [f.relative_path.as_posix().split(f"{APP}/", 1)[-1] for f in layout.source_files]
        expected = sorted(
            [
                "FB_Pump.fb.st",
                "FB_Valve.fb.st",
                "FB_Valve.fb.st^/IsOpen.prop.st",
                "FB_Valve.fb.st^/Open.meth.st",
                "Fn_Clamp.fn.st",
                "Fn_Unused.fn.st",
                "PLC_PRG.prg.st",
                "TS_Pump.fb.st",
                "TS_Pump.fb.st^/Test_LowDemand.meth.st",
                "TS_Pump.fb.st^/Test_MinFlow.meth.st",
                "TS_Pump.fb.st^/Test_Stopped.meth.st",
                "TS_Valve.fb.st",
                "TS_Valve.fb.st^/Test_Disabled.meth.st",
                "TS_Valve.fb.st^/Test_InRange.meth.st",
                "TS_Valve.fb.st^/Test_OpenMethod.meth.st",
                "TS_Valve.fb.st^/Test_OverRange.meth.st",
            ]
        )
        assert sorted(names) == expected
        paths = [f.path for f in layout.source_files]
        assert paths == sorted(paths)

    def test_paths(self, layout: Codesys4ProjectLayout) -> None:
        for f in layout.source_files:
            assert f.path.is_absolute()
            assert f.path.is_file()
            assert not f.relative_path.is_absolute()
            assert layout.project_root / f.relative_path == f.path or (
                to_normal_path(layout.project_root / f.relative_path) == to_normal_path(f.path)
            )

    def test_kinds_names_and_parents(self, layout: Codesys4ProjectLayout) -> None:
        files = by_name(layout)
        fb = files["FB_Valve.fb.st"]
        assert (fb.object_name, fb.object_kind, fb.parent_object_name) == ("FB_Valve", "fb", None)
        assert fb.declarations == (("FUNCTION_BLOCK", "FB_Valve"),)
        assert fb.folder_path == ()
        fn = files["Fn_Clamp.fn.st"]
        assert (fn.object_name, fn.object_kind, fn.parent_object_name) == ("Fn_Clamp", "fn", None)
        assert fn.declarations == (("FUNCTION", "Fn_Clamp"),)
        prg = files["PLC_PRG.prg.st"]
        assert (prg.object_name, prg.object_kind) == ("PLC_PRG", "prg")
        assert prg.declarations == (("PROGRAM", "PLC_PRG"),)
        meth = files["Open.meth.st"]
        assert (meth.object_name, meth.object_kind, meth.parent_object_name) == (
            "Open",
            "meth",
            "FB_Valve",
        )
        assert meth.declarations == (("METHOD", "Open"),)
        assert meth.folder_path == ()
        prop = files["IsOpen.prop.st"]
        assert (prop.object_name, prop.object_kind, prop.parent_object_name) == (
            "IsOpen",
            "prop",
            "FB_Valve",
        )
        test_meth = files["Test_MinFlow.meth.st"]
        assert test_meth.parent_object_name == "TS_Pump"

    def test_only_the_children_have_a_parent(self, layout: Codesys4ProjectLayout) -> None:
        for f in layout.source_files:
            assert (f.parent_object_name is None) == (f.object_kind not in ("meth", "prop"))

    def test_frozen(self, layout: Codesys4ProjectLayout) -> None:
        with pytest.raises(dataclasses.FrozenInstanceError):
            layout.device_name = "x"  # type: ignore[misc]
        with pytest.raises(dataclasses.FrozenInstanceError):
            layout.source_files[0].object_name = "x"  # type: ignore[misc]


@pytest.mark.parametrize(
    "fixture", ["R1_g4ltl_ex4", "R2_gen_bit", "R3_ft_avg", "R4_gen_sin", "R5_dec_to_hex"]
)
def test_single_fb_reference_projects_are_read(fixture: str) -> None:
    layout = discover_codesys4_project(FIXTURES / fixture)
    assert layout.application_root.name == APP
    assert layout.source_files
    assert layout.device_name is not None
    assert layout.device_type is not None
    assert layout.library_placeholders  # every reference project uses the Standard placeholder
    kinds = {f.object_kind for f in layout.source_files}
    assert "fb" in kinds
    assert "prg" in kinds
    for f in layout.source_files:
        assert f.object_name
        assert f.declarations or f.object_kind in ("alias", "unknown")


def test_r3_alias_file_gives_a_type_declaration() -> None:
    layout = discover_codesys4_project(FIXTURES / "R3_ft_avg")
    alias = by_name(layout)["oscat_delay_buf.alias"]
    assert alias.object_kind == "alias"
    assert alias.object_name == "oscat_delay_buf"
    assert alias.declarations == (("TYPE", "oscat_delay_buf"),)
    assert alias.parent_object_name is None


# ---------------------------------------------------------------------------- finding the project


class TestFindingTheProject:
    def test_the_fbsdev_folder_itself(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"A.prg.st": "PROGRAM A\nEND_PROGRAM\n"})
        layout = discover_codesys4_project(proj)
        assert layout.project_root.name == "P.fbsdev"

    def test_a_folder_holding_one_fbsdev(self, tmp_path: Path) -> None:
        make_project(tmp_path, {"A.prg.st": "PROGRAM A\nEND_PROGRAM\n"})
        layout = discover_codesys4_project(tmp_path)
        assert layout.project_root.name == "P.fbsdev"

    def test_str_path_is_accepted(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        assert discover_codesys4_project(str(proj)).project_root.name == "P.fbsdev"

    def test_missing_path(self, tmp_path: Path) -> None:
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(tmp_path / "nope")

    def test_folder_without_a_project(self, tmp_path: Path) -> None:
        (tmp_path / "other").mkdir()
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(tmp_path)

    def test_several_fbsdev_folders(self, tmp_path: Path) -> None:
        make_project(tmp_path, name="One")
        make_project(tmp_path, name="Two")
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(tmp_path)

    def test_error_class_is_a_value_error(self) -> None:
        assert issubclass(Codesys4ProjectError, ValueError)


class TestApplicationFolder:
    def test_none(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, app=None)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_two_at_the_top(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / "Other.iecapp^").mkdir()
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_a_second_one_deeper_down_counts(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / "Sub" / "Deep.iecapp^").mkdir(parents=True)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_the_application_name_is_free(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"A.prg.st": "PROGRAM A\n"}, app="Whatever.iecapp^")
        layout = discover_codesys4_project(proj)
        assert layout.application_root.name == "Whatever.iecapp^"
        assert [f.object_name for f in layout.source_files] == ["A"]


# ---------------------------------------------------------------------------- source files


class TestSourceFiles:
    @pytest.mark.parametrize(
        ("file_name", "name", "kind"),
        [
            ("T.alias", "T", "alias"),
            ("P.prg.st", "P", "prg"),
            ("F.fb.st", "F", "fb"),
            ("G.fn.st", "G", "fn"),
            ("I.itf.st", "I", "itf"),
            ("M.meth.st", "M", "meth"),
            ("R.prop.st", "R", "prop"),
            ("I2.itf", "I2", "itf"),
            ("M2.meth", "M2", "meth"),
            ("R2.prop", "R2", "prop"),
            ("Plain.st", "Plain", "unknown"),
        ],
    )
    def test_kind_and_name_from_the_file_name(
        self, tmp_path: Path, file_name: str, name: str, kind: str
    ) -> None:
        proj = make_project(tmp_path, {file_name: "(* no header *)\n"})
        layout = discover_codesys4_project(proj)
        assert len(layout.source_files) == 1
        sf = layout.source_files[0]
        assert (sf.object_name, sf.object_kind) == (name, kind)

    def test_an_unknown_st_file_keeps_its_stem_as_name(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"Globals.gvl.st": "(* x *)\n"})
        sf = discover_codesys4_project(proj).source_files[0]
        assert sf.object_kind == "unknown"
        assert sf.object_name == "Globals.gvl"

    def test_other_suffixes_are_not_source_files(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {
                "A.prg.st": "PROGRAM A\n",
                "Libraries.json": "{}",
                "notes.txt": "x",
                "B.prg.st.bak": "PROGRAM B\n",
                "C.xml": "<a/>",
            },
        )
        layout = discover_codesys4_project(proj)
        assert [f.object_name for f in layout.source_files] == ["A"]

    @pytest.mark.parametrize(
        "folder", [".bootapp", ".compileContexts", ".intermediate", ".library-cache"]
    )
    def test_ignored_folders(self, tmp_path: Path, folder: str) -> None:
        proj = make_project(
            tmp_path,
            {
                "A.prg.st": "PROGRAM A\n",
                f"{folder}/Hidden.prg.st": "PROGRAM Hidden\n",
                f"{folder}/deeper/Hidden2.fb.st": "FUNCTION_BLOCK Hidden2\n",
                f"Sub/{folder}/Hidden3.fn.st": "FUNCTION Hidden3 : INT\n",
            },
        )
        layout = discover_codesys4_project(proj)
        assert [f.object_name for f in layout.source_files] == ["A"]

    def test_a_similarly_named_folder_is_not_ignored(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"bootapp/A.prg.st": "PROGRAM A\n"})
        assert [f.object_name for f in discover_codesys4_project(proj).source_files] == ["A"]

    def test_sorted_by_path(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {
                "Z.prg.st": "PROGRAM Z\n",
                "A.prg.st": "PROGRAM A\n",
                "M/B.fb.st": "FUNCTION_BLOCK B\n",
                "F.fb.st": "FUNCTION_BLOCK F\n",
            },
        )
        layout = discover_codesys4_project(proj)
        paths = [f.path for f in layout.source_files]
        assert paths == sorted(paths)
        assert len(paths) == 4

    def test_folder_path_leaves_out_caret_folders(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {
                "Top.prg.st": "PROGRAM Top\n",
                "Lib/Util/U.fn.st": "FUNCTION U : INT\n",
                "Lib/FB.fb.st^/Run.meth.st": "METHOD Run\n",
                "Lib/FB.fb.st": "FUNCTION_BLOCK FB\n",
            },
        )
        files = by_name(discover_codesys4_project(proj))
        assert files["Top.prg.st"].folder_path == ()
        assert files["U.fn.st"].folder_path == ("Lib", "Util")
        assert files["Run.meth.st"].folder_path == ("Lib",)
        assert files["Run.meth.st"].parent_object_name == "FB"
        assert files["FB.fb.st"].folder_path == ("Lib",)

    def test_relative_path_is_relative_to_the_project_root(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"Sub/A.prg.st": "PROGRAM A\n"})
        sf = discover_codesys4_project(proj).source_files[0]
        assert sf.relative_path == Path(APP) / "Sub" / "A.prg.st"
        assert sf.path.is_absolute()
        assert sf.path.name == "A.prg.st"

    def test_no_source_files(self, tmp_path: Path) -> None:
        layout = discover_codesys4_project(make_project(tmp_path))
        assert layout.source_files == ()


class TestDeclarations:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("PROGRAM Main\nEND_PROGRAM\n", (("PROGRAM", "Main"),)),
            ("FUNCTION_BLOCK Fb1\nVAR\nEND_VAR\n", (("FUNCTION_BLOCK", "Fb1"),)),
            ("FUNCTION Fn1 : INT\nEND_FUNCTION\n", (("FUNCTION", "Fn1"),)),
            ("INTERFACE IFoo\nEND_INTERFACE\n", (("INTERFACE", "IFoo"),)),
            ("METHOD Meth1 : BOOL\nEND_METHOD\n", (("METHOD", "Meth1"),)),
            ("PROPERTY Prop1 : INT\nEND_PROPERTY\n", (("PROPERTY", "Prop1"),)),
            ("program lower\nend_program\n", (("PROGRAM", "lower"),)),
            ("Function_Block Mixed\n", (("FUNCTION_BLOCK", "Mixed"),)),
            ("(* header comment *)\nFUNCTION_BLOCK Later\n", (("FUNCTION_BLOCK", "Later"),)),
            ("VAR\nEND_VAR\n", ()),
            ("", ()),
        ],
    )
    def test_header_at_the_start_of_a_line(
        self, tmp_path: Path, text: str, expected: tuple[tuple[str, str], ...]
    ) -> None:
        proj = make_project(tmp_path, {"X.fb.st": text})
        assert discover_codesys4_project(proj).source_files[0].declarations == expected

    def test_a_keyword_in_the_middle_of_a_line_is_not_a_header(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path, {"X.fb.st": "FUNCTION_BLOCK X\nA := 1; (* PROGRAM Other *)\n"}
        )
        assert discover_codesys4_project(proj).source_files[0].declarations == (
            ("FUNCTION_BLOCK", "X"),
        )

    def test_two_headers_in_one_file_are_an_error(self, tmp_path: Path) -> None:
        text = "FUNCTION_BLOCK A\nEND_FUNCTION_BLOCK\nFUNCTION B : INT\nEND_FUNCTION\n"
        proj = make_project(tmp_path, {"A.fb.st": text})
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_alias_declaration(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path, {"Buf.alias": "TYPE Buf :\n\tARRAY [0..3] OF REAL;\nEND_TYPE\n"}
        )
        sf = discover_codesys4_project(proj).source_files[0]
        assert sf.declarations == (("TYPE", "Buf"),)

    def test_alias_without_a_type_line_has_none(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"Buf.alias": "nothing here\n"})
        assert discover_codesys4_project(proj).source_files[0].declarations == ()

    def test_alias_ignores_pou_headers(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"Buf.alias": "PROGRAM NotMe\nTYPE Buf : INT;\n"})
        assert discover_codesys4_project(proj).source_files[0].declarations == (("TYPE", "Buf"),)

    def test_a_type_line_in_a_pou_file_is_not_a_declaration(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"X.fb.st": "FUNCTION_BLOCK X\nTYPE Y : INT;\n"})
        assert discover_codesys4_project(proj).source_files[0].declarations == (
            ("FUNCTION_BLOCK", "X"),
        )

    def test_utf8_bom_is_skipped(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path, {"X.fb.st": b"\xef\xbb\xbfFUNCTION_BLOCK X\r\nEND_FUNCTION_BLOCK\r\n"}
        )
        assert discover_codesys4_project(proj).source_files[0].declarations == (
            ("FUNCTION_BLOCK", "X"),
        )

    def test_non_ascii_text_is_read_as_utf8(
        self, tmp_path: Path, windows_text_defaults: None
    ) -> None:
        text = "(* \u00e1rv\u00edzt\u0171r\u0151 \u267b *)\nFUNCTION_BLOCK X\n"
        proj = make_project(tmp_path, {"X.fb.st": text})
        assert discover_codesys4_project(proj).source_files[0].declarations == (
            ("FUNCTION_BLOCK", "X"),
        )

    def test_crlf_line_endings(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path, {"X.prg.st": b"PROGRAM X\r\nVAR\r\nEND_VAR\r\nEND_PROGRAM\r\n"}
        )
        assert discover_codesys4_project(proj).source_files[0].declarations == (("PROGRAM", "X"),)


class TestDuplicateObjects:
    def test_same_object_in_two_folders(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {"A/X.prg.st": "PROGRAM X\n", "B/X.prg.st": "PROGRAM X\n"},
        )
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_same_child_name_under_the_same_parent(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {
                "A/FB.fb.st^/Run.meth.st": "METHOD Run\n",
                "B/Run.meth.st": "METHOD Run\n",
            },
        )
        # the second is a top-level object `Run`, the first a child of `FB`: different parents
        discover_codesys4_project(proj)
        proj2 = make_project(
            tmp_path / "second",
            {
                "FB.fb.st^/Run.meth.st": "METHOD Run\n",
                "Sub/FB.fb.st^/Run.meth.st": "METHOD Run\n",
            },
        )
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj2)

    def test_same_child_name_under_different_parents_is_fine(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {
                "A.fb.st^/Run.meth.st": "METHOD Run\n",
                "B.fb.st^/Run.meth.st": "METHOD Run\n",
            },
        )
        layout = discover_codesys4_project(proj)
        assert sorted((f.parent_object_name, f.object_name) for f in layout.source_files) == [
            ("A", "Run"),
            ("B", "Run"),
        ]


# ---------------------------------------------------------------------------- device


def write_device(proj: Path, content: Any) -> None:
    (proj / "Devices").mkdir(exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content)
    (proj / "Devices" / "DeviceTree.json").write_text(text, encoding="utf-8")


class TestDevice:
    def test_absent_device_tree(self, tmp_path: Path) -> None:
        layout = discover_codesys4_project(make_project(tmp_path))
        assert layout.device_tree_path is None
        assert layout.device_name is None
        assert layout.device_type is None
        assert layout.device_id is None
        assert layout.device_version is None

    def test_good_device(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_device(proj, GOOD_DEVICE)
        layout = discover_codesys4_project(proj)
        assert layout.device_tree_path == proj / "Devices" / "DeviceTree.json"
        assert (
            layout.device_name,
            layout.device_type,
            layout.device_id,
            layout.device_version,
        ) == (
            "DevX",
            4096,
            "0000 0004",
            "3.5.1.0",
        )

    def test_extra_keys_are_ignored(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_device(proj, {**GOOD_DEVICE, "children": [1, 2], "x": None})
        assert discover_codesys4_project(proj).device_name == "DevX"

    @pytest.mark.parametrize(
        "bad",
        [
            "{not json",
            "",
            "[]",
            "null",
            {"identification": GOOD_DEVICE["identification"]},
            {"deviceName": "D"},
            {"deviceName": "D", "identification": "x"},
            {"deviceName": "D", "identification": {"id": "1", "version": "1"}},
            {"deviceName": "D", "identification": {"type": 1, "version": "1"}},
            {"deviceName": "D", "identification": {"type": 1, "id": "1"}},
        ],
    )
    def test_malformed_device_tree(self, tmp_path: Path, bad: Any) -> None:
        proj = make_project(tmp_path)
        write_device(proj, bad)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)


# ---------------------------------------------------------------------------- libraries


def write_libraries(proj: Path, references: Any, *, raw: str | None = None) -> None:
    text = (
        raw
        if raw is not None
        else json.dumps({"references": references, "placeholderOverrides": {}})
    )
    (proj / APP / "Libraries.json").write_text(text, encoding="utf-8")


class TestLibraries:
    def test_absent(self, tmp_path: Path) -> None:
        layout = discover_codesys4_project(make_project(tmp_path))
        assert layout.libraries_path is None
        assert layout.libraries_lock_path is None
        assert layout.library_ids == ()
        assert layout.library_placeholders == ()

    def test_lock_file_path(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"Libraries.lock.json": "{}"})
        layout = discover_codesys4_project(proj)
        assert layout.libraries_lock_path == proj / APP / "Libraries.lock.json"
        assert layout.libraries_path is None

    def test_libraries_in_order(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_libraries(
            proj,
            {
                "Zed": {"$type": "ManagedLibrary", "libraryId": "Zed, 1.0"},
                "Std": {"$type": "Placeholder", "placeholder": "Standard"},
                "Alpha": {"$type": "ManagedLibrary", "libraryId": "Alpha, 2.0"},
            },
        )
        layout = discover_codesys4_project(proj)
        assert layout.libraries_path == proj / APP / "Libraries.json"
        assert layout.library_ids == ("Zed, 1.0", "Alpha, 2.0")
        assert layout.library_placeholders == (("Standard", STANDARD_RESOLUTION),)

    def test_empty_references(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, {})
        layout = discover_codesys4_project(proj)
        assert layout.library_ids == ()
        assert layout.library_placeholders == ()

    @pytest.mark.parametrize(
        "bad_reference",
        [
            {"$type": "ManagedLibrary"},
            {"$type": "ManagedLibrary", "libraryId": ""},
            {"$type": "ManagedLibrary", "libraryId": 7},
            {"$type": "ManagedLibrary", "libraryId": None},
            {"$type": "Placeholder", "placeholder": "SomethingElse"},
            {"$type": "Placeholder", "placeholder": ""},
        ],
    )
    def test_bad_reference(self, tmp_path: Path, bad_reference: dict[str, Any]) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, {"A": bad_reference})
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize("raw", ["{oops", "", "[]", "null"])
    def test_malformed_file(self, tmp_path: Path, raw: str) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, None, raw=raw)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)


# ---------------------------------------------------------------------------- tasks


def write_tasks(proj: Path, groups: Any, *, raw: str | None = None) -> None:
    text = raw if raw is not None else json.dumps({"taskGroups": groups, "systemEvents": []})
    (proj / APP / "TaskConfiguration.json").write_text(text, encoding="utf-8")


def one_group(
    task: dict[str, Any], *, group_name: str = "G", task_name: str = "T"
) -> list[dict[str, Any]]:
    return [{"groupName": group_name, "tasks": {task_name: task}}]


class TestTasks:
    def test_absent(self, tmp_path: Path) -> None:
        layout = discover_codesys4_project(make_project(tmp_path))
        assert layout.task_configuration_path is None
        assert layout.task_groups == ()

    def test_minimal_task_gets_the_defaults(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({"type": "Freewheeling", "interval": 5000, "priority": 3}))
        layout = discover_codesys4_project(proj)
        assert layout.task_configuration_path == proj / APP / "TaskConfiguration.json"
        assert layout.task_groups == (
            {
                "name": "G",
                "tasks": {
                    "T": {
                        "type": "Freewheeling",
                        "interval_ms": 5,
                        "priority": 3,
                        "calls": (),
                        "watchdog_enable": False,
                        "watchdog_time": 0,
                        "watchdog_sensitivity": 0,
                    }
                },
            },
        )

    def test_all_fields(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        task = {
            "type": "Event",
            "interval": 20000,
            "priority": 7,
            "calls": ["A", "B"],
            "watchdogEnable": True,
            "watchdogTime": 100,
            "watchdogSensitivity": 2,
        }
        write_tasks(proj, one_group(task))
        (group,) = discover_codesys4_project(proj).task_groups
        assert group["tasks"]["T"] == {  # type: ignore[index]
            "type": "Event",
            "interval_ms": 20,
            "priority": 7,
            "calls": ("A", "B"),
            "watchdog_enable": True,
            "watchdog_time": 100,
            "watchdog_sensitivity": 2,
        }
        assert isinstance(group["tasks"]["T"]["calls"], tuple)  # type: ignore[index]

    @pytest.mark.parametrize(
        "task_type",
        ["Cyclic", "Freewheeling", "Event", "ExternalEvent", "Status", "ParentSynchron"],
    )
    def test_every_documented_task_type(self, tmp_path: Path, task_type: str) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({**GOOD_TASK, "type": task_type}))
        (group,) = discover_codesys4_project(proj).task_groups
        assert group["tasks"]["T"]["type"] == task_type  # type: ignore[index]

    def test_groups_and_tasks_keep_their_order(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(
            proj,
            [
                {
                    "groupName": "G2",
                    "tasks": {"b": GOOD_TASK, "a": {**GOOD_TASK, "interval": 3000}},
                },
                {"groupName": "G1", "tasks": {}},
            ],
        )
        groups = discover_codesys4_project(proj).task_groups
        assert [g["name"] for g in groups] == ["G2", "G1"]
        assert list(groups[0]["tasks"]) == ["b", "a"]  # type: ignore[call-overload]
        assert groups[0]["tasks"]["a"]["interval_ms"] == 3  # type: ignore[index]
        assert groups[1]["tasks"] == {}

    def test_empty_task_group_list(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, [])
        assert discover_codesys4_project(proj).task_groups == ()

    @pytest.mark.parametrize(
        "task",
        [
            {**GOOD_TASK, "type": "Nonsense"},
            {k: v for k, v in GOOD_TASK.items() if k != "type"},
            {**GOOD_TASK, "type": 3},
            {k: v for k, v in GOOD_TASK.items() if k != "interval"},
            {**GOOD_TASK, "interval": 0},
            {**GOOD_TASK, "interval": -1000},
            {**GOOD_TASK, "interval": 1500},
            {**GOOD_TASK, "interval": 200000.0},
            {**GOOD_TASK, "interval": "200000"},
            {k: v for k, v in GOOD_TASK.items() if k != "priority"},
            {**GOOD_TASK, "priority": 0},
            {**GOOD_TASK, "priority": -2},
            {**GOOD_TASK, "priority": "1"},
            {**GOOD_TASK, "calls": "PLC_PRG"},
            {**GOOD_TASK, "calls": [""]},
            {**GOOD_TASK, "calls": ["A", ""]},
            {**GOOD_TASK, "calls": [1]},
            {**GOOD_TASK, "watchdogTime": -1},
            {**GOOD_TASK, "watchdogTime": 1.5},
            {**GOOD_TASK, "watchdogSensitivity": -1},
            {**GOOD_TASK, "watchdogSensitivity": "1"},
            "not an object",
            None,
        ],
    )
    def test_bad_task(self, tmp_path: Path, task: Any) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group(task))
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize(
        "groups",
        [
            {"not": "a list"},
            "text",
            ["not an object"],
            [{"tasks": {}}],
            [{"groupName": "", "tasks": {}}],
            [{"groupName": 5, "tasks": {}}],
            [{"groupName": "G", "tasks": []}],
            [{"groupName": "G", "tasks": "x"}],
        ],
    )
    def test_bad_task_groups(self, tmp_path: Path, groups: Any) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, groups)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize("raw", ["{oops", "", "[]", "null", "3", '"text"'])
    def test_malformed_file(self, tmp_path: Path, raw: str) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, None, raw=raw)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)


# TestTasks: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@settings(deadline=None, max_examples=30)
@given(ms=st.integers(min_value=1, max_value=10**6))
def test_interval_is_converted_from_microseconds_to_milliseconds(ms: int) -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        proj = make_project(Path(d), {"A.prg.st": "PROGRAM A\n"})
        write_tasks(proj, one_group({**GOOD_TASK, "interval": ms * 1000}))
        (group,) = discover_codesys4_project(proj).task_groups
        assert group["tasks"]["T"]["interval_ms"] == ms  # type: ignore[index]


# ---------------------------------------------------------------------------- extended paths


class TestExtendedPaths:
    @pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is a Windows thing")
    def test_prefix_is_added_to_an_absolute_path(self) -> None:
        assert to_extended_path(r"C:\work\x.st") == Path("\\\\?\\C:\\work\\x.st")

    @pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is a Windows thing")
    def test_a_relative_path_is_made_absolute(self) -> None:
        expected = "\\\\?\\" + os.path.abspath("some_rel")
        assert str(to_extended_path("some_rel")) == expected

    @pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is a Windows thing")
    def test_the_prefix_is_added_once(self) -> None:
        once = to_extended_path(r"C:\work\x.st")
        assert to_extended_path(once) == once
        assert str(to_extended_path(str(once))).count("?") == 1

    @pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is a Windows thing")
    def test_a_slash_prefixed_path_is_returned_unchanged(self) -> None:
        assert (
            str(to_extended_path("//?/C:/work/x.st")).replace("/", "\\") == "\\\\?\\C:\\work\\x.st"
        )

    @pytest.mark.skipif(sys.platform == "win32", reason="elsewhere the path is returned as it is")
    def test_elsewhere_the_path_is_unchanged(self) -> None:
        assert to_extended_path("/a/b") == Path("/a/b")
        assert to_extended_path("rel/x") == Path("rel/x")

    @pytest.mark.parametrize(
        ("given", "expected"),
        [
            ("\\\\?\\C:\\work\\x.st", "C:\\work\\x.st"),
            ("//?/C:/work/x.st", "C:/work/x.st"),
            ("C:\\work\\x.st", "C:\\work\\x.st"),
            ("rel\\x.st", "rel\\x.st"),
        ],
    )
    @pytest.mark.skipif(sys.platform != "win32", reason="Windows path syntax")
    def test_to_normal_path_strips_the_prefix(self, given: str, expected: str) -> None:
        assert to_normal_path(given) == Path(expected)

    def test_a_plain_path_is_unchanged_by_to_normal_path(self, tmp_path: Path) -> None:
        assert to_normal_path(tmp_path) == tmp_path


# TestExtendedPaths: module level, not a method (Hypothesis fails a method run from
# several instances, as mutmut's repeated in-process pytest runs do).
@pytest.mark.skipif(sys.platform != "win32", reason="the \\\\?\\ prefix is a Windows thing")
@given(name=st.text(alphabet="abcdefXYZ_019", min_size=1, max_size=12))
def test_normal_inverts_extended(name: str) -> None:
    extended = to_extended_path(name)
    assert str(extended).startswith("\\\\?\\")
    assert to_normal_path(extended) == Path(os.path.abspath(name))
    assert to_extended_path(extended) == extended


# ---------------------------------------------------------------------------- documented quirks
# The contract keeps these behaviours of the copied code on purpose ("quirk kept, copy-first").
# Each test pins the documented behaviour, not what would be nicer.


class TestQuirkDeviceValuesAreConverted:
    @staticmethod
    def device(tmp_path: Path, **overrides: Any) -> Codesys4ProjectLayout:
        proj = make_project(tmp_path)
        data: dict[str, Any] = {
            "deviceName": "D",
            "identification": {"type": 1, "id": "1", "version": "1"},
        }
        data.update(overrides)
        write_device(proj, data)
        return discover_codesys4_project(proj)

    @pytest.mark.parametrize("name", [5, None, 1.5, True, ["a"], {"k": 1}, ""])
    def test_quirk_device_name_is_taken_as_it_is(self, tmp_path: Path, name: Any) -> None:
        assert self.device(tmp_path, deviceName=name).device_name == name

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("4096", 4096), (1.5, 1), (True, 1), (False, 0), (7, 7), ("  12 ", 12), (2.99, 2)],
    )
    def test_quirk_device_type_is_int_of_the_value(
        self, tmp_path: Path, raw: Any, expected: int
    ) -> None:
        ident = {"type": raw, "id": "1", "version": "1"}
        layout = self.device(tmp_path, identification=ident)
        assert layout.device_type == expected
        assert isinstance(layout.device_type, int)

    @pytest.mark.parametrize(
        ("raw", "expected"), [(7, "7"), (1.5, "1.5"), (True, "True"), (None, "None"), ("x", "x")]
    )
    def test_quirk_device_id_and_version_are_str_of_the_value(
        self, tmp_path: Path, raw: Any, expected: str
    ) -> None:
        ident = {"type": 1, "id": raw, "version": raw}
        layout = self.device(tmp_path, identification=ident)
        assert layout.device_id == expected
        assert layout.device_version == expected

    @pytest.mark.parametrize("raw", ["abc", None, {}, [], "1.5"])
    def test_a_type_that_int_rejects_is_an_error(self, tmp_path: Path, raw: Any) -> None:
        proj = make_project(tmp_path)
        write_device(
            proj, {"deviceName": "D", "identification": {"type": raw, "id": "1", "version": "1"}}
        )
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize("missing", ["type", "id", "version"])
    def test_a_missing_identification_key_is_an_error(self, tmp_path: Path, missing: str) -> None:
        ident = {"type": 1, "id": "1", "version": "1"}
        del ident[missing]
        proj = make_project(tmp_path)
        write_device(proj, {"deviceName": "D", "identification": ident})
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)


class TestQuirkTasks:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("yes", True),
            (True, True),
            (1, True),
            ("0", True),
            ([1], True),
            (False, False),
            (0, False),
            ("", False),
            (None, False),
        ],
    )
    def test_quirk_watchdog_enable_is_the_truth_value(
        self, tmp_path: Path, value: Any, expected: bool
    ) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({**GOOD_TASK, "watchdogEnable": value}))
        (group,) = discover_codesys4_project(proj).task_groups
        flag = group["tasks"]["T"]["watchdog_enable"]  # type: ignore[index]
        assert flag is expected

    def test_watchdog_enable_defaults_to_false(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group(GOOD_TASK))
        (group,) = discover_codesys4_project(proj).task_groups
        assert group["tasks"]["T"]["watchdog_enable"] is False  # type: ignore[index]

    def test_quirk_a_group_without_tasks_has_no_tasks(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, [{"groupName": "G"}])
        assert discover_codesys4_project(proj).task_groups == ({"name": "G", "tasks": {}},)

    @pytest.mark.parametrize("tasks", [[], "x", 5, None])
    def test_tasks_that_is_not_an_object_is_an_error(self, tmp_path: Path, tasks: Any) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, [{"groupName": "G", "tasks": tasks}])
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_quirk_json_booleans_pass_as_integers(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        task = {**GOOD_TASK, "priority": True, "watchdogTime": True, "watchdogSensitivity": False}
        write_tasks(proj, one_group(task))
        (group,) = discover_codesys4_project(proj).task_groups
        t = group["tasks"]["T"]  # type: ignore[index]
        assert t["priority"] == 1
        assert t["watchdog_time"] == 1
        assert t["watchdog_sensitivity"] == 0

    def test_a_boolean_interval_is_not_a_whole_number_of_milliseconds(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({**GOOD_TASK, "interval": True}))
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize("raw", ["{}", '{"systemEvents": []}'])
    def test_missing_task_groups_means_no_groups(self, tmp_path: Path, raw: str) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, None, raw=raw)
        layout = discover_codesys4_project(proj)
        assert layout.task_groups == ()
        assert layout.task_configuration_path is not None


class TestJsonFilesAreReadWithoutABom:
    BOM = b"\xef\xbb\xbf"

    def test_quirk_device_tree_with_a_bom_is_an_error(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / "Devices").mkdir()
        (proj / "Devices" / "DeviceTree.json").write_bytes(
            self.BOM + json.dumps(GOOD_DEVICE).encode()
        )
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_quirk_libraries_with_a_bom_is_an_error(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / APP / "Libraries.json").write_bytes(self.BOM + b'{"references": {}}')
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_quirk_task_configuration_with_a_bom_is_an_error(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / APP / "TaskConfiguration.json").write_bytes(self.BOM + b'{"taskGroups": []}')
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_the_same_files_without_a_bom_are_read(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / "Devices").mkdir()
        (proj / "Devices" / "DeviceTree.json").write_bytes(json.dumps(GOOD_DEVICE).encode())
        (proj / APP / "Libraries.json").write_bytes(b'{"references": {}}')
        (proj / APP / "TaskConfiguration.json").write_bytes(b'{"taskGroups": []}')
        assert discover_codesys4_project(proj).device_name == "DevX"


class TestLibrariesDocumentedCases:
    def test_a_missing_references_key_means_no_libraries(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, None, raw="{}")
        layout = discover_codesys4_project(proj)
        assert layout.library_ids == ()
        assert layout.library_placeholders == ()
        assert layout.libraries_path is not None

    @pytest.mark.parametrize("refs", [None, [], "x", 5])
    def test_references_that_is_not_an_object_is_an_error(self, tmp_path: Path, refs: Any) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, refs)
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize("ref", [None, 5, "text", []])
    def test_a_reference_that_is_not_an_object_is_an_error(self, tmp_path: Path, ref: Any) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, {"A": ref})
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    @pytest.mark.parametrize(
        "ref",
        [
            {"$type": "Other", "libraryId": "x"},
            {"libraryId": "no type at all"},
            {"$type": None, "placeholder": "Standard"},
            {"$type": "managedlibrary", "libraryId": "case matters"},
        ],
    )
    def test_a_reference_of_another_or_no_type_is_ignored(self, tmp_path: Path, ref: Any) -> None:
        proj = make_project(tmp_path)
        write_libraries(
            proj,
            {"Ignored": ref, "Kept": {"$type": "ManagedLibrary", "libraryId": "Kept, 1.0"}},
        )
        layout = discover_codesys4_project(proj)
        assert layout.library_ids == ("Kept, 1.0",)
        assert layout.library_placeholders == ()


class TestSourceFileDocumentedCases:
    def test_a_second_type_line_of_an_alias_is_ignored(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"A.alias": "TYPE First : INT;\nTYPE Second : INT;\n"})
        sf = discover_codesys4_project(proj).source_files[0]
        assert sf.declarations == (("TYPE", "First"),)

    @pytest.mark.parametrize(
        "names",
        [
            ("X.fb.st", "X.fn.st"),
            ("X.prg.st", "X.st"),
            ("X.alias", "X.fb.st"),
            ("X.itf.st", "X.itf"),
        ],
    )
    def test_the_same_object_name_clashes_whatever_the_kind(
        self, tmp_path: Path, names: tuple[str, str]
    ) -> None:
        proj = make_project(tmp_path, {names[0]: "(* a *)\n", names[1]: "(* b *)\n"})
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_the_same_name_in_different_folders_clashes_too(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"A/X.fb.st": "(* a *)\n", "B/X.fn.st": "(* b *)\n"})
        with pytest.raises(Codesys4ProjectError):
            discover_codesys4_project(proj)

    def test_the_same_name_under_different_parents_does_not_clash(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {"P1.fb.st^/X.meth.st": "METHOD X\n", "P2.fb.st^/X.prop.st": "PROPERTY X : INT\n"},
        )
        assert len(discover_codesys4_project(proj).source_files) == 2

    def test_the_unknown_kind_name_is_the_stem_without_the_last_suffix(
        self, tmp_path: Path
    ) -> None:
        proj = make_project(tmp_path, {"Globals.gvl.st": "(* x *)\n"})
        sf = discover_codesys4_project(proj).source_files[0]
        assert (sf.object_name, sf.object_kind) == ("Globals.gvl", "unknown")


class TestSecondReviewDecisions:
    @pytest.mark.parametrize("groups", [None, {}, {"a": 1}, "x", 5, 1.5, True, False])
    def test_task_groups_that_is_present_but_not_a_list_is_an_error(
        self, tmp_path: Path, groups: Any
    ) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, groups)
        with pytest.raises(Codesys4ProjectError, match="taskGroups must be an array"):
            discover_codesys4_project(proj)

    def test_the_nearest_caret_folder_is_the_parent(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {
                "FB.fb.st": "FUNCTION_BLOCK FB\n",
                "FB.fb.st^/M.meth.st": "METHOD M\n",
                "FB.fb.st^/M.meth.st^/X.st": "(* nested *)\n",
            },
        )
        files = by_name(discover_codesys4_project(proj))
        assert files["X.st"].parent_object_name == "M"
        assert files["M.meth.st"].parent_object_name == "FB"
        assert files["FB.fb.st"].parent_object_name is None

    def test_a_plain_folder_between_the_file_and_the_caret_folder_does_not_change_the_parent(
        self, tmp_path: Path
    ) -> None:
        proj = make_project(
            tmp_path,
            {"FB.fb.st^/Sub/M.meth.st": "METHOD M\n", "Top/Y.prg.st": "PROGRAM Y\n"},
        )
        files = by_name(discover_codesys4_project(proj))
        assert files["M.meth.st"].parent_object_name == "FB"
        assert files["Y.prg.st"].parent_object_name is None


# ------------------------------------------------------------------ mutation triage clauses

BACKSLASH_PREFIX = "\\\\?\\"  # \\?\
SLASH_PREFIX = "//?/"


class TestLT1ToNormalPathOnEveryOs:
    @pytest.mark.parametrize(
        "text",
        [
            BACKSLASH_PREFIX + "C:\\x",
            SLASH_PREFIX + "C:/x",
            BACKSLASH_PREFIX + "rel",
            SLASH_PREFIX + "rel",
            BACKSLASH_PREFIX + "C:\\a b\\c.st",
        ],
    )
    def test_the_prefix_loses_exactly_four_characters(self, text: str) -> None:
        assert to_normal_path(text) == Path(text[4:])
        assert str(to_normal_path(text)) == str(Path(text[4:]))

    def test_the_documented_examples(self) -> None:
        assert to_normal_path(BACKSLASH_PREFIX + "C:\\x") == Path("C:\\x")
        assert to_normal_path(SLASH_PREFIX + "C:/x") == Path("C:/x")

    def test_a_path_object_with_the_prefix_is_stripped_too(self) -> None:
        stripped = to_normal_path(Path(SLASH_PREFIX + "C:/x"))
        assert not str(stripped).startswith(BACKSLASH_PREFIX)
        assert not str(stripped).startswith(SLASH_PREFIX)
        assert stripped == Path("C:/x")

    @pytest.mark.parametrize(
        "text",
        [
            "/a/b",
            "C:/a",
            "C:\\a\\b",
            "rel/x",
            "x",
            "//server/share",
            "\\\\server\\share",
            "a" + SLASH_PREFIX + "b",
            "\\\\.\\C:\\x",
            "\\\\?C:\\x",
            "//?",
            "/?/x",
        ],
    )
    def test_any_other_path_is_returned_unchanged(self, text: str) -> None:
        assert to_normal_path(text) == Path(text)
        assert to_normal_path(Path(text)) == Path(text)

    def test_the_prefix_is_removed_once(self) -> None:
        text = SLASH_PREFIX + SLASH_PREFIX + "x"
        assert to_normal_path(text) == Path(text[4:])


class TestLT2ToExtendedPathNtBranch:
    @pytest.fixture
    def nt(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(os, "name", "nt")

    def test_the_prefix_is_put_before_the_absolute_path(self, nt: None) -> None:
        assert to_extended_path("/x/y") == Path(BACKSLASH_PREFIX + os.path.abspath("/x/y"))

    def test_a_relative_path_is_made_absolute_first(self, nt: None) -> None:
        assert to_extended_path("rel/z") == Path(BACKSLASH_PREFIX + os.path.abspath("rel/z"))

    def test_a_path_object_is_accepted(self, nt: None, tmp_path: Path) -> None:
        assert to_extended_path(tmp_path) == Path(BACKSLASH_PREFIX + os.path.abspath(tmp_path))

    @pytest.mark.parametrize(
        "text",
        [
            BACKSLASH_PREFIX + "C:\\x",
            SLASH_PREFIX + "C:/x",
            BACKSLASH_PREFIX + "rel",
            SLASH_PREFIX + "rel",
        ],
    )
    def test_a_path_that_already_has_the_prefix_is_returned_unchanged(
        self, nt: None, text: str
    ) -> None:
        result = to_extended_path(text)
        assert result == Path(text)
        assert str(result) == str(Path(text))

    def test_the_prefix_is_added_once(self, nt: None) -> None:
        once = to_extended_path("/x/y")
        assert to_extended_path(once) == once
        assert to_extended_path(str(once)) == once

    @pytest.mark.parametrize("name", ["posix", "java", "other"])
    def test_with_any_other_os_name_the_path_is_returned_as_it_is(
        self, monkeypatch: pytest.MonkeyPatch, name: str
    ) -> None:
        # Only the module's view of os.name changes; pathlib keeps the host flavour.
        stand_in = types.SimpleNamespace(name=name, path=os.path)
        monkeypatch.setattr("mt4plc.platforms.codesys.layout.os", stand_in)
        assert to_extended_path("/x/y") == Path("/x/y")
        assert to_extended_path("rel/z") == Path("rel/z")
        assert to_extended_path(BACKSLASH_PREFIX + "C:\\x") == Path(BACKSLASH_PREFIX + "C:\\x")


class TestLT3ExactErrorTexts:
    @staticmethod
    def message(path: Path) -> str:
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(path)
        return str(exc.value)

    @staticmethod
    def assert_same_parent(text: str, previous_rel: Path, relative: Path) -> None:
        # L-U1: both paths are the files' relative paths (str(Path), relative to the
        # project root), so the whole text is pinned.
        assert text == (
            "Object 'X' is represented by multiple source files in the same parent: "
            f"{previous_rel} and {relative}"
        )

    def test_project_directory_not_found(self, tmp_path: Path) -> None:
        missing = tmp_path / "nope"
        assert self.message(missing) == f"CODESYS 4 project directory not found: {missing}"

    def test_no_fbsdev_directory(self, tmp_path: Path) -> None:
        assert self.message(tmp_path) == (
            f"Expected exactly one .fbsdev directory in {tmp_path.resolve()}, found 0"
        )

    def test_two_fbsdev_directories(self, tmp_path: Path) -> None:
        make_project(tmp_path, name="One")
        make_project(tmp_path, name="Two")
        assert self.message(tmp_path) == (
            f"Expected exactly one .fbsdev directory in {tmp_path.resolve()}, found 2"
        )

    def test_no_application_directory(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, app=None)
        assert self.message(proj) == (
            f"Expected exactly one CODESYS 4 application directory under {proj.resolve()}, found 0"
        )

    def test_two_application_directories(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        (proj / "Other.iecapp^").mkdir()
        assert self.message(proj) == (
            f"Expected exactly one CODESYS 4 application directory under {proj.resolve()}, found 2"
        )

    def test_multiple_declarations_in_one_file(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path,
            {"A.fb.st": "FUNCTION_BLOCK A\nEND_FUNCTION_BLOCK\nFUNCTION B : INT\nEND_FUNCTION\n"},
        )
        assert self.message(proj) == (
            "Multiple POU/object declarations are not supported in one source file: "
            f"{Path(APP) / 'A.fb.st'} (FUNCTION_BLOCK A, FUNCTION B)"
        )

    def test_three_declarations_are_joined_by_comma_and_space(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"A.prg.st": "PROGRAM A\nPROGRAM B\nMETHOD C : INT\n"})
        assert self.message(proj) == (
            "Multiple POU/object declarations are not supported in one source file: "
            f"{Path(APP) / 'A.prg.st'} (PROGRAM A, PROGRAM B, METHOD C)"
        )

    def test_the_same_object_twice_in_the_same_parent(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"A/X.prg.st": "PROGRAM X\n", "B/X.prg.st": "PROGRAM X\n"})
        self.assert_same_parent(
            self.message(proj), Path(APP) / "A" / "X.prg.st", Path(APP) / "B" / "X.prg.st"
        )

    def test_the_same_object_name_with_two_kinds(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"X.fb.st": "(* a *)\n", "X.fn.st": "(* b *)\n"})
        self.assert_same_parent(self.message(proj), Path(APP) / "X.fb.st", Path(APP) / "X.fn.st")

    # -- wrapped JSON errors

    def device_message(self, tmp_path: Path, content: Any) -> tuple[str, Path]:
        proj = make_project(tmp_path)
        write_device(proj, content)
        return self.message(proj), proj / "Devices" / "DeviceTree.json"

    def test_device_error_prefix(self, tmp_path: Path) -> None:
        text, path = self.device_message(tmp_path, {"deviceName": "D"})
        prefix = f"Invalid CODESYS 4 device metadata: {path.resolve()}: "
        assert text.startswith(prefix)
        assert len(text) > len(prefix)

    def test_device_error_prefix_for_malformed_json(self, tmp_path: Path) -> None:
        text, path = self.device_message(tmp_path, "{not json")
        assert text.startswith(f"Invalid CODESYS 4 device metadata: {path.resolve()}: ")

    def library_message(self, tmp_path: Path, references: Any) -> str:
        proj = make_project(tmp_path)
        write_libraries(proj, references)
        text = self.message(proj)
        prefix = (
            f"Invalid CODESYS 4 library metadata: {(proj / APP / 'Libraries.json').resolve()}: "
        )
        assert text.startswith(prefix)
        return text[len(prefix) :]

    @pytest.mark.parametrize(
        "reference",
        [
            {"$type": "ManagedLibrary"},
            {"$type": "ManagedLibrary", "libraryId": ""},
            {"$type": "ManagedLibrary", "libraryId": 5},
        ],
    )
    def test_managed_library_without_a_library_id(self, tmp_path: Path, reference: Any) -> None:
        assert self.library_message(tmp_path, {"A": reference}) == (
            "managed library reference has no libraryId"
        )

    @pytest.mark.parametrize("placeholder", ["", 5, None])
    def test_placeholder_without_a_placeholder_name(self, tmp_path: Path, placeholder: Any) -> None:
        reference = {"$type": "Placeholder", "placeholder": placeholder}
        assert self.library_message(tmp_path, {"A": reference}) == (
            "placeholder library reference has no placeholder"
        )

    def test_placeholder_reference_without_the_key(self, tmp_path: Path) -> None:
        assert self.library_message(tmp_path, {"A": {"$type": "Placeholder"}}) == (
            "placeholder library reference has no placeholder"
        )

    def test_unknown_placeholder(self, tmp_path: Path) -> None:
        reference = {"$type": "Placeholder", "placeholder": "Mystery"}
        assert self.library_message(tmp_path, {"A": reference}) == (
            "no CODESYS 3.5 default resolution is known for placeholder 'Mystery'"
        )

    def task_message(self, tmp_path: Path, groups: Any) -> str:
        proj = make_project(tmp_path)
        write_tasks(proj, groups)
        text = self.message(proj)
        prefix = (
            "Invalid CODESYS 4 task configuration: "
            f"{(proj / APP / 'TaskConfiguration.json').resolve()}: "
        )
        assert text.startswith(prefix)
        return text[len(prefix) :]

    @pytest.mark.parametrize("groups", [None, {}, "x", 5])
    def test_task_groups_not_an_array(self, tmp_path: Path, groups: Any) -> None:
        assert self.task_message(tmp_path, groups) == "taskGroups must be an array"

    @pytest.mark.parametrize("group", ["x", 5, None, []])
    def test_task_group_not_an_object(self, tmp_path: Path, group: Any) -> None:
        assert self.task_message(tmp_path, [group]) == "task group must be an object"

    @pytest.mark.parametrize(
        "group", [{"tasks": {}}, {"groupName": "", "tasks": {}}, {"groupName": 5, "tasks": {}}]
    )
    def test_task_group_without_a_group_name(self, tmp_path: Path, group: Any) -> None:
        assert self.task_message(tmp_path, [group]) == "task group has no groupName"

    @pytest.mark.parametrize("tasks", [[], "x", 5, None])
    def test_task_group_tasks_not_an_object(self, tmp_path: Path, tasks: Any) -> None:
        group = {"groupName": "G", "tasks": tasks}
        assert self.task_message(tmp_path, [group]) == "task group tasks must be an object"

    def test_a_task_value_that_is_not_an_object(self, tmp_path: Path) -> None:
        group = {"groupName": "G", "tasks": {"T": 5}}
        assert self.task_message(tmp_path, [group]) == (
            "task must have a string name and object value"
        )

    @pytest.mark.parametrize("value", ["x", None, [], 1.5])
    def test_other_task_values_that_are_not_objects(self, tmp_path: Path, value: Any) -> None:
        group = {"groupName": "G", "tasks": {"T": value}}
        assert self.task_message(tmp_path, [group]) == (
            "task must have a string name and object value"
        )

    def test_invalid_task_fields(self, tmp_path: Path) -> None:
        group = {"groupName": "G", "tasks": {"Tsk": {**GOOD_TASK, "type": "Nonsense"}}}
        assert self.task_message(tmp_path, [group]) == "invalid task fields: Tsk"

    def test_invalid_task_fields_for_calls(self, tmp_path: Path) -> None:
        group = {"groupName": "G", "tasks": {"Tsk": {**GOOD_TASK, "calls": [""]}}}
        assert self.task_message(tmp_path, [group]) == "invalid task fields: Tsk"

    @pytest.mark.parametrize(
        "bad",
        [{"interval": 0}, {"interval": -1000}, {"priority": 0}, {"priority": -3}],
    )
    def test_invalid_task_interval_or_priority(self, tmp_path: Path, bad: dict[str, Any]) -> None:
        group = {"groupName": "G", "tasks": {"Tsk": {**GOOD_TASK, **bad}}}
        assert self.task_message(tmp_path, [group]) == "invalid task interval or priority: Tsk"

    @pytest.mark.parametrize(
        "bad",
        [
            {"watchdogTime": -1},
            {"watchdogSensitivity": -1},
            {"watchdogTime": "1"},
            {"watchdogSensitivity": 1.5},
        ],
    )
    def test_invalid_task_watchdog_settings(self, tmp_path: Path, bad: dict[str, Any]) -> None:
        group = {"groupName": "G", "tasks": {"Tsk": {**GOOD_TASK, **bad}}}
        assert self.task_message(tmp_path, [group]) == "invalid task watchdog settings: Tsk"

    @pytest.mark.parametrize("interval", [1, 999, 1500, 200001])
    def test_task_interval_not_a_whole_number_of_milliseconds(
        self, tmp_path: Path, interval: int
    ) -> None:
        group = {"groupName": "G", "tasks": {"Tsk": {**GOOD_TASK, "interval": interval}}}
        assert self.task_message(tmp_path, [group]) == (
            "task interval is not a whole number of milliseconds: Tsk"
        )


class TestLT4ValidationCases:
    def test_interval_ms_is_an_int(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({**GOOD_TASK, "interval": 20000}))
        (group,) = discover_codesys4_project(proj).task_groups
        value = group["tasks"]["T"]["interval_ms"]  # type: ignore[index]
        assert value == 20
        assert type(value) is int

    @pytest.mark.parametrize(("micro", "milli"), [(1000, 1), (200000, 200), (3_000_000, 3000)])
    def test_interval_ms_is_the_floor_division_by_1000(
        self, tmp_path: Path, micro: int, milli: int
    ) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({**GOOD_TASK, "interval": micro}))
        (group,) = discover_codesys4_project(proj).task_groups
        value = group["tasks"]["T"]["interval_ms"]  # type: ignore[index]
        assert value == milli
        assert type(value) is int

    def test_an_interval_of_one_microsecond_passes_positivity_and_fails_as_not_whole_ms(
        self, tmp_path: Path
    ) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group({**GOOD_TASK, "interval": 1}, task_name="Tx"))
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(proj)
        assert str(exc.value).endswith(": task interval is not a whole number of milliseconds: Tx")

    def test_a_placeholder_that_is_an_empty_string(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, {"A": {"$type": "Placeholder", "placeholder": ""}})
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(proj)
        assert str(exc.value).endswith(": placeholder library reference has no placeholder")

    def test_a_placeholder_that_is_not_a_string(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_libraries(proj, {"A": {"$type": "Placeholder", "placeholder": 5}})
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(proj)
        assert str(exc.value).endswith(": placeholder library reference has no placeholder")

    def test_a_task_whose_value_is_not_an_object(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path)
        write_tasks(proj, [{"groupName": "G", "tasks": {"T": 5}}])
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(proj)
        assert str(exc.value).endswith(": task must have a string name and object value")


# ---------------------------------------------------------------------------- checkpoint 3 clean-up


class TestLU1SameParentNamesBothFilesRelatively:
    HEAD = "Object 'X' is represented by multiple source files in the same parent: "

    @staticmethod
    def message(path: Path) -> str:
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(path)
        return str(exc.value)

    def test_the_example_of_the_contract(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"X.fb.st": "(* a *)\n", "X.fn.st": "(* b *)\n"})
        first = str(Path(APP) / "X.fb.st")
        second = str(Path(APP) / "X.fn.st")
        assert self.message(proj) == f"{self.HEAD}{first} and {second}"

    def test_no_absolute_path_and_no_extended_prefix(self, tmp_path: Path) -> None:
        proj = make_project(tmp_path, {"X.fb.st": "(* a *)\n", "X.fn.st": "(* b *)\n"})
        text = self.message(proj)
        assert str(tmp_path) not in text
        assert str(proj) not in text
        assert str(proj.resolve()) not in text
        assert "\\\\?\\" not in text
        pair = text.removeprefix(self.HEAD).split(" and ")
        assert len(pair) == 2
        assert not any(Path(p).is_absolute() for p in pair)
        assert all(p.startswith(APP) for p in pair)

    def test_nested_files_are_relative_to_the_project_root(self, tmp_path: Path) -> None:
        proj = make_project(
            tmp_path, {"Sub/X.prg.st": "PROGRAM X\n", "Sub/X.fb.st": "FUNCTION_BLOCK X\n"}
        )
        sub = Path(APP) / "Sub"
        # layout order is "sorted by path": X.fb.st comes before X.prg.st
        assert self.message(proj) == f"{self.HEAD}{sub / 'X.fb.st'} and {sub / 'X.prg.st'}"

    def test_with_three_files_the_first_two_in_the_layouts_order_are_named(
        self, tmp_path: Path
    ) -> None:
        proj = make_project(
            tmp_path,
            {"X.prg.st": "PROGRAM X\n", "X.fn.st": "(* b *)\n", "X.fb.st": "(* a *)\n"},
        )
        # sorted by path: X.fb.st, X.fn.st, X.prg.st
        assert self.message(proj) == (
            f"{self.HEAD}{Path(APP) / 'X.fb.st'} and {Path(APP) / 'X.fn.st'}"
        )

    def test_the_order_is_path_order_by_component_not_string_order(self, tmp_path: Path) -> None:
        # L-U1: sorted() of Path objects, component by component. By components `A` < `A B`; as
        # strings `A B/X.fb.st` < `A/X.prg.st` (space sorts before the separator), so a string
        # sort would name the files the other way round.
        proj = make_project(
            tmp_path, {"A/X.prg.st": "PROGRAM X\n", "A B/X.fb.st": "FUNCTION_BLOCK X\n"}
        )
        assert self.message(proj) == (
            f"{self.HEAD}{Path(APP) / 'A' / 'X.prg.st'} and {Path(APP) / 'A B' / 'X.fb.st'}"
        )

    def test_the_second_file_is_the_first_whose_key_was_already_seen(self, tmp_path: Path) -> None:
        # sorted: A/Y.fb.st, B/X.fb.st, C/X.fn.st, C/Y.prg.st; the first repeated key in that
        # order is X at C/X.fn.st, the earlier file with the key is B/X.fb.st (Y repeats later)
        proj = make_project(
            tmp_path,
            {
                "A/Y.fb.st": "FUNCTION_BLOCK Y\n",
                "B/X.fb.st": "FUNCTION_BLOCK X\n",
                "C/X.fn.st": "(* x *)\n",
                "C/Y.prg.st": "PROGRAM Y\n",
            },
        )
        text = self.message(proj)
        assert text == (
            f"Object 'X' is represented by multiple source files in the same parent: "
            f"{Path(APP) / 'B' / 'X.fb.st'} and {Path(APP) / 'C' / 'X.fn.st'}"
        )

    def test_the_names_in_the_message_come_from_the_same_relative_paths_as_the_files(
        self, tmp_path: Path
    ) -> None:
        # the relative_path of a source file of a valid project is of the same form
        proj = make_project(tmp_path, {"X.fb.st": "(* a *)\n"})
        (source,) = discover_codesys4_project(proj).source_files
        assert source.relative_path == Path(APP) / "X.fb.st"


class TestLU2NonIntIntervalOrPriorityIsInvalidTaskFields:
    @staticmethod
    def message(tmp_path: Path, task: dict[str, Any]) -> str:
        proj = make_project(tmp_path)
        write_tasks(proj, one_group(task, task_name="Tsk"))
        with pytest.raises(Codesys4ProjectError) as exc:
            discover_codesys4_project(proj)
        return str(exc.value)

    @pytest.mark.parametrize("value", ["10000", 10000.0, 1.5, None])
    def test_an_interval_that_is_not_an_int(self, tmp_path: Path, value: Any) -> None:
        text = self.message(tmp_path, {**GOOD_TASK, "interval": value})
        assert text.endswith(": invalid task fields: Tsk")

    @pytest.mark.parametrize("value", ["5", 5.0, 2.5, None])
    def test_a_priority_that_is_not_an_int(self, tmp_path: Path, value: Any) -> None:
        text = self.message(tmp_path, {**GOOD_TASK, "priority": value})
        assert text.endswith(": invalid task fields: Tsk")

    @pytest.mark.parametrize("bad", [{"interval": 0}, {"interval": -1000}, {"priority": 0}])
    def test_an_int_that_is_not_positive_is_the_other_reason(
        self, tmp_path: Path, bad: dict[str, Any]
    ) -> None:
        text = self.message(tmp_path, {**GOOD_TASK, **bad})
        assert text.endswith(": invalid task interval or priority: Tsk")

    def test_a_non_int_with_a_non_positive_other_field_is_still_invalid_fields(
        self, tmp_path: Path
    ) -> None:
        # the type check comes first: a string interval with priority 0 is a type error
        text = self.message(tmp_path, {**GOOD_TASK, "interval": "x", "priority": 0})
        assert text.endswith(": invalid task fields: Tsk")
