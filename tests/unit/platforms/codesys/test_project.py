"""platforms/codesys/project.py: reading CODESYS 4 projects, on R6 and modified copies of it.

Expected values are read off the fixture files by hand (tests/fixtures/reference/R6_handmade).
"""

from __future__ import annotations

import errno
import re
import shutil
from pathlib import Path

import pytest

from mt4plc.analysis.candidates import find_candidates
from mt4plc.config import Target
from mt4plc.errors import ConfigError, PlatformNotSupported
from mt4plc.model import Position, PouKind, SourceRef, Span, Variable
from mt4plc.mutation.operators import OPERATOR_TEXTS
from mt4plc.platforms.base import AmbiguousName, PlatformSettings, UnknownName
from mt4plc.platforms.codesys import CODESYS, CodesysSettings
from mt4plc.platforms.codesys import project as project_module
from mt4plc.platforms.codesys.project import _extended, _long, open_project, validate_target
from tests.support import exact

REFERENCE = Path(__file__).parents[3] / "fixtures" / "reference"
R6 = REFERENCE / "R6_handmade" / "R6_handmade.fbsdev"
SETTINGS = CodesysSettings(gateway="Gateway-1", device="0001")

VALVE = SourceRef("FB_Valve", "FB_Valve.fb.st")
IS_OPEN = SourceRef("FB_Valve", "FB_Valve.fb.st^/IsOpen.prop.st", "IsOpen")
OPEN = SourceRef("FB_Valve", "FB_Valve.fb.st^/Open.meth.st", "Open")


def _span(a: int, b: int, c: int, d: int) -> Span:
    return Span(Position(a, b), Position(c, d))


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """A copy of R6's committed project folder to change.

    A checkout where R6 was opened in CODESYS also holds git-ignored caches (.library-cache,
    .compileContexts); they are left out so that the tests see the fixture as committed.
    """
    caches = shutil.ignore_patterns(
        ".library-cache", ".compileContexts", "*.compileinfo", "*.precompilecache", "*.opt"
    )
    return Path(shutil.copytree(R6, tmp_path / "R6.fbsdev", ignore=caches))


def _app(root: Path) -> Path:
    return root / "Application.iecapp^"


def test_the_platform_opens_codesys_projects() -> None:
    assert CODESYS.open_project is open_project
    assert CODESYS.validate_target is validate_target


def test_resolve() -> None:
    project = open_project(R6, SETTINGS)
    assert project.resolve("fb_valve") == VALVE
    assert project.resolve("FN_CLAMP") == SourceRef("Fn_Clamp", "Fn_Clamp.fn.st")
    assert project.resolve("PLC_PRG") == SourceRef("PLC_PRG", "PLC_PRG.prg.st")
    with pytest.raises(UnknownName, match=exact("Open")):
        project.resolve("Open")  # a METHOD is not a POU of its own
    with pytest.raises(UnknownName):
        project.resolve("Libraries")  # not a POU file


def test_two_pous_of_one_name_are_ambiguous(copy: Path) -> None:
    (_app(copy) / "INCLUDE").mkdir()
    shutil.copy(_app(copy) / "Fn_Clamp.fn.st", _app(copy) / "INCLUDE" / "FN_CLAMP.fn.st")
    project = open_project(copy, SETTINGS)
    with pytest.raises(
        AmbiguousName, match=exact("fn_clamp: Fn_Clamp.fn.st, INCLUDE/FN_CLAMP.fn.st")
    ):
        project.resolve("fn_clamp")


def test_pous_are_ordered_by_the_text_of_their_path(copy: Path) -> None:
    app = _app(copy)
    (app / "x").mkdir()
    (app / "x" / "x.fn.st").write_bytes(b"x")
    (app / "x.fn.st").write_bytes(b"x")
    # '.' sorts before '/' as text, but ["x"] sorts before ["x.fn.st"] as a list of parts.
    with pytest.raises(AmbiguousName, match=exact("x: x.fn.st, x/x.fn.st")):
        open_project(copy, SETTINGS).resolve("x")


def test_a_pou_in_a_folder_keeps_its_children(copy: Path) -> None:
    app = _app(copy)
    (app / "INCLUDE" / "FB_Inc.fb.st^").mkdir(parents=True)
    pou = b"FUNCTION_BLOCK FB_Inc\r\nEND_FUNCTION_BLOCK\r\n"
    (app / "INCLUDE" / "FB_Inc.fb.st").write_bytes(pou)
    method = b"METHOD M\r\nEND_METHOD\r\n"
    (app / "INCLUDE" / "FB_Inc.fb.st^" / "M.meth.st").write_bytes(method)
    project = open_project(copy, SETTINGS)
    inc = project.resolve("FB_Inc")
    assert project.children(inc) == (SourceRef("FB_Inc", "INCLUDE/FB_Inc.fb.st^/M.meth.st", "M"),)


PREFIX = "\\\\?\\"  # the four characters: two backslashes, a question mark, a backslash


@pytest.mark.parametrize(
    ("absolute", "windows", "expected"),
    [
        (r"C:\p\a", True, PREFIX + r"C:\p\a"),
        (PREFIX + r"C:\p\a", True, PREFIX + r"C:\p\a"),  # not twice
        # UNC: \\server\share\p -> \\?\UNC\server\share\p (the two leading backslashes go)
        (r"\\server\share\p", True, PREFIX + r"UNC\server\share\p"),
        (PREFIX + r"UNC\server\share\p", True, PREFIX + r"UNC\server\share\p"),
        (r"\\server\share\p", False, r"\\server\share\p"),
        (r"C:\p\a", False, r"C:\p\a"),
        ("/home/a", False, "/home/a"),
    ],
)
def test_the_extended_length_prefix_is_added_once_on_windows(
    absolute: str, windows: bool, expected: str
) -> None:
    assert _extended(absolute, windows) == expected


def test_a_path_gets_the_prefix_only_where_the_platform_is_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(project_module, "WINDOWS", True)
    assert _long(tmp_path) == PREFIX + str(tmp_path.resolve())
    monkeypatch.setattr(project_module, "WINDOWS", False)
    assert _long(tmp_path) == str(tmp_path.resolve())


def test_children_are_the_methods_and_properties_in_file_order() -> None:
    project = open_project(R6, SETTINGS)
    assert project.children(VALVE) == (IS_OPEN, OPEN)
    assert project.children(project.resolve("TS_Pump")) == tuple(
        SourceRef("TS_Pump", f"TS_Pump.fb.st^/{name}.meth.st", name)
        for name in ("Test_LowDemand", "Test_MinFlow", "Test_Stopped")
    )
    assert project.children(project.resolve("Fn_Clamp")) == ()
    assert project.children(OPEN) == ()
    with pytest.raises(UnknownName, match=exact("Close (FB_Valve.fb.st^/Close.meth.st)")):
        project.children(SourceRef("FB_Valve", "FB_Valve.fb.st^/Close.meth.st", "Close"))
    with pytest.raises(UnknownName, match=exact("Nope (Nope.fb.st)")):
        project.read(SourceRef("Nope", "Nope.fb.st"))


def test_read_a_function_block() -> None:
    source = open_project(R6, SETTINGS).read(VALVE)
    assert (source.ref, source.kind) == (VALVE, PouKind.FUNCTION_BLOCK)
    assert source.text == (_app(R6) / "FB_Valve.fb.st").read_bytes().decode("utf-8")
    assert source.text.count("\r\n") == 21  # CRLF kept
    # The last END_VAR is line 12 (columns 1-7); END_FUNCTION_BLOCK is line 21 (18 characters).
    assert source.body == (_span(12, 8, 21, 1),)
    assert source.extent == _span(1, 1, 21, 19)


def test_read_a_method_and_a_property() -> None:
    project = open_project(R6, SETTINGS)
    method = project.read(OPEN)
    assert (method.kind, method.body, method.extent) == (
        PouKind.METHOD,
        (_span(4, 8, 11, 1),),
        _span(1, 1, 11, 11),
    )
    prop = project.read(IS_OPEN)
    # PROPERTY_GET IsOpen : BOOL / IsOpen := Position > 0; / END_PROPERTY
    assert (prop.kind, prop.body, prop.extent) == (
        PouKind.PROPERTY,
        (_span(2, 1, 3, 1),),
        _span(1, 1, 3, 13),
    )


def test_interfaces() -> None:
    project = open_project(R6, SETTINGS)
    valve = project.interface(VALVE)
    assert valve.ref == VALVE
    assert valve.inputs == (
        Variable("Cmd", "INT"),
        Variable("Enable", "BOOL"),
        Variable("Ramp", "TIME"),
    )
    assert valve.outputs == (
        Variable("Position", "INT"),
        Variable("Clipped", "INT"),
        Variable("Alarm", "BOOL"),
        Variable("Settle", "TIME"),
    )
    assert (valve.in_outs, valve.extends, valve.locals) == ((), None, ())
    suite = project.interface(project.resolve("TS_Valve"))
    assert (suite.extends, suite.inputs, suite.locals) == (
        "CoUnit.FB_TestSuite",
        (Variable("sut", "FB_Valve"),),
        (),
    )
    pump = project.interface(project.resolve("FB_Pump"))
    assert pump.locals == (Variable("Valve", "FB_Valve"),)
    assert project.interface(OPEN).inputs == (Variable("Pct", "INT"),)
    assert project.interface(OPEN).kind is PouKind.METHOD


def _append(path: Path, data: bytes = b" ") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((path.read_bytes() if path.exists() else b"") + data)


def test_the_source_hash_leaves_out_settings_and_caches(copy: Path) -> None:
    first = open_project(copy, SETTINGS).source_hash()
    assert first.startswith("sha256:")
    assert open_project(R6, SETTINGS).source_hash() == first  # the folder's name does not count
    for name in (
        "Communication.settings.json",  # connection settings: in the config hash ([codesys])
        "Devices/DeviceTree.json",
        "ProjectInfo.json",
        ".library-cache/x.bin",
        ".library-cache/X.fb.st",
        "Application.iecapp^/.compileContexts/x.bin",
        "Application.iecapp^/.compileContexts/X.fb.st",  # an ST file in a cache folder
        "user.opt",
        "Application.iecapp^/Application.compileinfo",
    ):
        _append(copy / name)
    assert open_project(copy, SETTINGS).source_hash() == first


@pytest.mark.parametrize(
    "name",
    [
        "FB_Valve.fb.st",  # a POU
        "FB_Valve.fb.st^/Open.meth.st",  # a METHOD
        "FB_Valve.fb.st^/IsOpen.prop.st",  # a PROPERTY
        "INCLUDE/Extra.FN.ST",  # in a folder, suffix in upper case (new file)
        "T.alias",  # a TYPE declaration (new file)
        "S.struct",  # DUTs and GVLs (phase 4b; new files)
        "E.ENUM",
        "U.union",
        "Lib/G.gvl",
        "I_Valve.itf",  # an interface (new file)
        "../Application.iecapp",  # the application object
        "Libraries.json",  # library and task settings (author decision 2026-12-07)
        "Libraries.lock.json",
        "TaskConfiguration.json",
        "LIBRARIES.JSON",  # names compared case-insensitively, like the suffixes (new file)
    ],
)
def test_the_source_hash_covers_the_sources(copy: Path, name: str) -> None:
    first = open_project(copy, SETTINGS).source_hash()
    _append(_app(copy) / name)
    assert open_project(copy, SETTINGS).source_hash() != first


def test_a_project_needs_its_application_object(copy: Path) -> None:
    (copy / "Application.iecapp").unlink()
    with pytest.raises(FileNotFoundError):
        open_project(copy, SETTINGS)


def test_the_source_hash_sees_a_renamed_file(copy: Path) -> None:
    first = open_project(copy, SETTINGS).source_hash()
    (_app(copy) / "Fn_Unused.fn.st").rename(_app(copy) / "Fn_Unused2.fn.st")
    assert open_project(copy, SETTINGS).source_hash() != first


def test_the_project_is_read_when_it_is_opened(copy: Path) -> None:
    project = open_project(copy, SETTINGS)
    before = project.read(VALVE).text
    (_app(copy) / "FB_Valve.fb.st").write_bytes(b"changed")
    assert project.read(VALVE).text == before


def test_working_copy(tmp_path: Path) -> None:
    project = open_project(R6, SETTINGS)
    dest = tmp_path / "work" / "copy.fbsdev"
    copied = project.working_copy(dest)
    assert copied.source_hash() == project.source_hash()
    assert copied.read(OPEN) == project.read(OPEN)
    assert (dest / "Application.iecapp").is_file()
    with pytest.raises(FileExistsError):
        project.working_copy(dest)


def test_a_working_copy_leaves_build_output_and_caches_out(copy: Path, tmp_path: Path) -> None:
    for build in (".bootapp", ".intermediate", ".compileContexts"):
        (_app(copy) / build).mkdir()
        (_app(copy) / build / "out.bin").write_bytes(b"build")
    (copy / ".library-cache").mkdir()
    (copy / ".library-cache" / "lib.bin").write_bytes(b"library")
    (copy / "user.opt").write_bytes(b"options")
    (copy / "a.opt").mkdir()  # a folder with a cache suffix is not a cache file
    open_project(copy, SETTINGS).working_copy(tmp_path / "work")
    work = tmp_path / "work"
    assert not any((_app(work) / build).exists() for build in (".bootapp", ".intermediate"))
    assert not (_app(work) / ".compileContexts").exists()
    assert not (work / "user.opt").exists()
    assert (work / "a.opt").is_dir()
    assert (work / ".library-cache" / "lib.bin").read_bytes() == b"library"  # kept: speeds a build


def test_a_working_copy_inside_the_project_is_refused(copy: Path) -> None:
    project = open_project(copy, SETTINGS)
    for dest in (copy, copy / "work"):
        with pytest.raises(ValueError, match="must be outside the project"):
            project.working_copy(dest)
    assert not (copy / "work").exists()


def test_a_working_copy_of_a_project_with_long_paths(tmp_path: Path) -> None:
    r1 = next((REFERENCE / "R1_g4ltl_ex4").glob("*.fbsdev"))
    project = open_project(r1, SETTINGS)
    dest = tmp_path / ("w" * 60) / r1.name
    copied = project.working_copy(dest)
    assert copied.source_hash() == project.source_hash()


def test_opening_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError) as missing:
        open_project(tmp_path / "missing.fbsdev", SETTINGS)
    assert missing.value.errno == errno.ENOENT
    assert missing.value.strerror == "No such project folder"
    assert missing.value.filename == str(tmp_path / "missing.fbsdev")
    empty = tmp_path / "empty.fbsdev"
    empty.mkdir()
    with pytest.raises(
        ConfigError, match=r"needs exactly one application folder \*\.iecapp\^ \(none\)$"
    ):
        open_project(empty, SETTINGS)
    (empty / "A.iecapp^").mkdir()
    (empty / "B.iecapp^").mkdir()
    (empty / "C.iecapp").write_bytes(b"")  # a file, not a folder: not counted
    with pytest.raises(ConfigError, match=r"\(A\.iecapp\^, B\.iecapp\^\)$"):
        open_project(empty, SETTINGS)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"FUNCTION Fn_Clamp : INT\r\nFn_Clamp := 1;\r\n", "expected END_FUNCTION at the end"),
        (
            b"FUNCTION Other : INT\r\nEND_FUNCTION\r\n",
            "holds FUNCTION Other, expected FUNCTION Fn_Clamp",
        ),
        (
            b"PROGRAM Fn_Clamp\r\nEND_PROGRAM\r\n",
            "holds PROGRAM Fn_Clamp, expected FUNCTION Fn_Clamp",
        ),
        (b"FUNCTION Fn_Clamp : INT\r\n(* \xe9 *)\r\nEND_FUNCTION\r\n", "not UTF-8 text"),
    ],
)
def test_a_source_it_cannot_read_is_a_config_error(
    copy: Path, content: bytes, message: str
) -> None:
    (_app(copy) / "Fn_Clamp.fn.st").write_bytes(content)
    project = open_project(copy, SETTINGS)
    project.resolve("Fn_Clamp")  # resolving needs only the file name
    with pytest.raises(ConfigError, match=rf"^Application\.iecapp\^/Fn_Clamp\.fn\.st: .*{message}"):
        project.read(project.resolve("Fn_Clamp"))


def test_a_child_file_must_hold_its_child(copy: Path) -> None:
    (_app(copy) / "FB_Valve.fb.st^" / "Open.meth.st").write_bytes(b"METHOD Shut\r\nEND_METHOD\r\n")
    where = "Application.iecapp^/FB_Valve.fb.st^/Open.meth.st"
    with pytest.raises(
        ConfigError, match=exact(f"{where}: holds METHOD Shut, expected METHOD Open")
    ):
        open_project(copy, SETTINGS).read(OPEN)


SUPPORTED_TEXT = (
    "(supported: POUs *.fb.st, *.fn.st, *.prg.st with their METHODs *.meth.st and PROPERTYs "
    "*.prop.st; interfaces *.itf with their *.meth and *.prop; DUTs *.alias, *.struct, *.enum, "
    "*.union; GVLs *.gvl; Libraries.json, Libraries.lock.json, TaskConfiguration.json)"
)


@pytest.mark.parametrize(
    "name",
    [
        "FB_Valve.fb.st^/Step.act.st",  # an ACTION (CODESYS 4 cannot create one)
        "FB_Valve.fb.st^/Nested.fb.st",  # a POU inside a container
        "Orphan.fb.st^/M.meth.st",  # a METHOD whose POU file is missing
        "FB_Valve.fb.st^/Sub/M.meth.st",  # a folder inside a container
        "FB_Valve.fb.st^/M.meth",  # an interface's METHOD form in a POU's container
        "I.itf^/M.meth.st",  # an interface with a POU's METHOD form (I.itf exists, below)
        "Fn_Clamp.fn.st^/G.gvl",  # a GVL inside a container
        "GVL_A.gvl.st",  # not the GVL format CODESYS 4 writes
        "notes.txt",  # a stray file
        "Thumbs.db.txt",  # only the exact OS file names are skipped
        "xdesktop.ini",
        "Communication.settings.json",  # settings files count only where CODESYS writes them
        "INCLUDE/Libraries.json",  # the library settings belong directly in the folder
    ],
)
def test_an_object_of_unknown_kind_refuses_the_project(copy: Path, name: str) -> None:
    app = _app(copy)
    (app / "I.itf").write_bytes(b"INTERFACE I\r\nEND_INTERFACE\r\n")
    _append(app / name)
    with pytest.raises(PlatformNotSupported) as refused:
        open_project(copy, SETTINGS)
    assert str(refused.value) == (
        f"{copy} holds objects of a kind mt4plc does not support: Application.iecapp^/{name} "
        + SUPPORTED_TEXT
    )
    assert refused.value.exit_code == 5


@pytest.mark.parametrize(
    "name",
    [
        ".gitkeep",
        ".gitignore",
        ".DS_Store",
        ".fb.st",  # starts with "." like any hidden file: not an object without a name
        ".gvl",
        "Thumbs.db",
        "THUMBS.DB",
        "desktop.ini",
        "Desktop.INI",
        "INCLUDE/.gitkeep",  # in a subfolder too
        "FB_Valve.fb.st^/Thumbs.db",  # and in a POU's ^ folder
    ],
)
def test_os_and_version_control_files_are_skipped_not_refused(copy: Path, name: str) -> None:
    # Phase 4b code review (provisional): such files are not objects; they are neither refused
    # nor read, so the source hash and the declarations do not change.
    before = open_project(copy, SETTINGS)
    _append(_app(copy) / name)
    after = open_project(copy, SETTINGS)
    assert after.source_hash() == before.source_hash()
    assert after.files.keys() == before.files.keys()
    assert after.declarations() == before.declarations()


def test_every_object_of_unknown_kind_is_named_in_path_order(copy: Path) -> None:
    app = _app(copy)
    _append(app / "Z.txt")
    _append(app / "FB_Valve.fb.st^" / "Step.act.st")
    _append(app / ".compileContexts" / "X.act.st")  # a cache folder: not looked at
    with pytest.raises(PlatformNotSupported) as refused:
        open_project(copy, SETTINGS)
    named = re.search(r"support: (.*) \(supported", str(refused.value))
    assert named is not None
    assert named.group(1) == (
        "Application.iecapp^/FB_Valve.fb.st^/Step.act.st, Application.iecapp^/Z.txt"
    )


def test_interfaces_dut_and_gvl_objects_are_read_but_not_pous(copy: Path) -> None:
    app = _app(copy)
    (app / "I_Valve.itf").write_bytes(b"INTERFACE I_Valve\r\nEND_INTERFACE\r\n")
    (app / "I_Valve.itf^").mkdir()
    (app / "I_Valve.itf^" / "Open.meth").write_bytes(b"METHOD Open : BOOL\r\nEND_METHOD\r\n")
    (app / "I_Valve.itf^" / "IsOpen.PROP").write_bytes(b"PROPERTY IsOpen : BOOL\r\n")
    (app / "G.gvl").write_bytes(b"NAMESPACE G\r\nVAR_GLOBAL\r\nEND_VAR\r\nEND_NAMESPACE\r\n")
    project = open_project(copy, SETTINGS)
    for name in ("I_Valve", "Open", "IsOpen", "G"):
        with pytest.raises(UnknownName):
            project.resolve(name)
    assert project.children(VALVE) == (IS_OPEN, OPEN)
    assert "Application.iecapp^/I_Valve.itf^/Open.meth" in project.files
    assert "Application.iecapp^/I_Valve.itf^/IsOpen.PROP" in project.files


@pytest.mark.parametrize("name", ["I_Valve.itf^/Open.meth", "I_Valve.itf^/IsOpen.prop"])
def test_the_source_hash_covers_an_interfaces_children(copy: Path, name: str) -> None:
    app = _app(copy)
    _append(app / "I_Valve.itf")
    _append(app / "I_Valve.itf^" / "Open.meth")
    _append(app / "I_Valve.itf^" / "IsOpen.prop")
    first = open_project(copy, SETTINGS).source_hash()
    _append(app / name)
    assert open_project(copy, SETTINGS).source_hash() != first


# ---------------------------------------------------------------------- config rule 3


def _target(fb: str = "FB_Valve", test: str | None = "TS_Valve") -> Target:
    return Target(fb=fb, test=test, plan=None if test else "plan.csv")


def test_rule_3_accepts_the_r6_suites() -> None:
    project = open_project(R6, SETTINGS)
    validate_target(project, _target())
    validate_target(project, _target("fb_pump", "ts_pump"))  # names compare case-insensitively
    validate_target(project, _target(test=None))  # a plan target has no test FB yet


def test_rule_3_takes_the_last_part_of_a_qualified_base(copy: Path) -> None:
    _suite(copy, "EXTENDS Lib.CoUnit.FB_TestSuite", "VAR sut : FB_Valve; END_VAR")
    validate_target(open_project(copy, SETTINGS), _target())


def _suite(copy: Path, header: str, declarations: str) -> None:
    text = f"FUNCTION_BLOCK TS_Valve {header}\r\n{declarations}\r\nEND_FUNCTION_BLOCK\r\n"
    (_app(copy) / "TS_Valve.fb.st").write_bytes(text.encode())


@pytest.mark.parametrize(
    ("header", "declarations", "message"),
    [
        (
            "",
            "VAR sut : FB_Valve; END_VAR",
            "test TS_Valve must extend FB_TestSuite (CoUnit); it extends nothing",
        ),
        (
            "EXTENDS CoUnit.FB_Other",
            "VAR sut : FB_Valve; END_VAR",
            "test TS_Valve must extend FB_TestSuite (CoUnit); it extends CoUnit.FB_Other",
        ),
        (
            "EXTENDS FB_TestSuite",
            "VAR x : INT; END_VAR",
            "test TS_Valve declares 0 instances of FB_Valve; it needs exactly one",
        ),
        (
            "EXTENDS FB_TestSuite",
            "VAR_INPUT a : FB_Valve; END_VAR VAR_OUTPUT b : fb_valve; END_VAR",
            "test TS_Valve declares 2 instances of FB_Valve (a, b); it needs exactly one",
        ),
        (
            "EXTENDS FB_TestSuite",
            "VAR a : ARRAY [0..1] OF FB_Valve; END_VAR",
            "test TS_Valve declares 0 instances of FB_Valve; it needs exactly one",
        ),
    ],
)
def test_rule_3_violations(copy: Path, header: str, declarations: str, message: str) -> None:
    _suite(copy, header, declarations)
    with pytest.raises(ConfigError, match=exact(message)):
        validate_target(open_project(copy, SETTINGS), _target())


@pytest.mark.parametrize(
    "declarations",
    [
        "VAR_IN_OUT s : FB_Valve; END_VAR",
        "VAR_OUTPUT s : FB_Valve; END_VAR",
        "VAR_TEMP s : FB_Valve; END_VAR",
    ],
)
def test_rule_3_counts_an_instance_in_any_section(copy: Path, declarations: str) -> None:
    _suite(copy, "EXTENDS fb_testsuite", declarations)
    validate_target(open_project(copy, SETTINGS), _target())


def test_settings_are_kept_for_the_working_copy(tmp_path: Path) -> None:
    settings = PlatformSettings()
    copied = open_project(R6, settings).working_copy(tmp_path / "w")
    assert copied.settings is settings


# ---------------------------------------------------------------------- declarations (phase 5)

R3 = REFERENCE / "R3_ft_avg" / "human_plcbead_FT_AVG_enhanced.fbsdev"


def test_declarations_are_the_type_objects() -> None:
    # R3's application folder holds DELAY.fb.st, FT_AVG.fb.st, FT_AVG_Tests.fb.st (+ ^ methods),
    # INC1.fn.st, PLC_PRG.prg.st, oscat_delay_buf.alias and settings files: only the alias is a
    # declaration (its text read off the fixture file).
    (alias,) = open_project(R3, SETTINGS).declarations()
    assert alias == "TYPE oscat_delay_buf :\r\n\tARRAY [0..31]   OF REAL;\r\nEND_TYPE\r\n"
    assert open_project(R6, SETTINGS).declarations() == ()


def test_declarations_are_the_dut_and_gvl_objects_in_path_order(copy: Path) -> None:
    app = _app(copy)
    (app / "B_Types.alias").write_bytes(b"TYPE B : INT; END_TYPE")
    (app / "Lib").mkdir()
    gvl = b"NAMESPACE G\r\nVAR_GLOBAL\r\nEND_VAR\r\nEND_NAMESPACE\r\n"
    (app / "Lib" / "G.GVL").write_bytes(gvl)
    (app / "Lib" / "Nested.fn.st").write_bytes(b"FUNCTION Nested : INT\r\nEND_FUNCTION\r\n")
    (app / "E.enum").write_bytes(b"TYPE E : (a, b); END_TYPE")
    (app / "S.struct").write_bytes(b"TYPE S : STRUCT x : INT; END_STRUCT END_TYPE")
    (app / "U.union").write_bytes(b"TYPE U : UNION x : INT; END_UNION END_TYPE")
    (app / "I.itf").write_bytes(b"INTERFACE I\r\nEND_INTERFACE\r\n")  # an interface: not one
    (copy / "Outside.alias").write_bytes(b"TYPE Y : INT; END_TYPE")  # outside the application
    # sorted by path: B_Types.alias < E.enum < Lib/G.GVL < S.struct < U.union
    assert open_project(copy, SETTINGS).declarations() == (
        "TYPE B : INT; END_TYPE",
        "TYPE E : (a, b); END_TYPE",
        "NAMESPACE G\r\nVAR_GLOBAL\r\nEND_VAR\r\nEND_NAMESPACE\r\n",
        "TYPE S : STRUCT x : INT; END_STRUCT END_TYPE",
        "TYPE U : UNION x : INT; END_UNION END_TYPE",
    )


def test_a_declaration_it_cannot_read_is_a_config_error(copy: Path) -> None:
    (_app(copy) / "Bad.alias").write_bytes(b"TYPE \xe9 END_TYPE")
    with pytest.raises(ConfigError, match=r"^Application\.iecapp\^/Bad\.alias: not UTF-8 text"):
        open_project(copy, SETTINGS).declarations()


# ---------------------------------------------------------------------- SampleObjects (phase 4b)

SAMPLE = REFERENCE / "SampleObjects" / "SampleObjects.fbsdev"
SAMPLE_APP = SAMPLE / "Application.iecapp^"
SAMPLE_DECLARATIONS = (
    "sampleAlias.alias",
    "sampleEnumeration.enum",
    "sampleGVL.gvl",
    "sampleStructure.struct",
    "sampleUnion.union",
)


def test_sample_objects_has_two_pous_and_five_declarations() -> None:
    project = open_project(SAMPLE, SETTINGS)
    assert [p.ref for p in project.pous] == [
        SourceRef("PLC_PRG", "PLC_PRG.prg.st"),
        SourceRef("sampleFB", "sampleFB.fb.st"),
    ]
    for name in ("sampleGVL", "sampleEnumeration", "sampleStructure", "sampleUnion", "sampleAlias"):
        with pytest.raises(UnknownName):
            project.resolve(name)
    # in path order, as stored (read off the fixture files)
    assert project.declarations() == tuple(
        (SAMPLE_APP / name).read_bytes().decode("utf-8") for name in SAMPLE_DECLARATIONS
    )
    assert project.declarations()[2].startswith(
        "{attribute 'qualified_only'}\nNAMESPACE sampleGVL\nVAR_GLOBAL\n"
    )


@pytest.mark.parametrize("name", SAMPLE_DECLARATIONS)
def test_the_source_hash_covers_each_declaration_of_sample_objects(
    tmp_path: Path, name: str
) -> None:
    copy = Path(shutil.copytree(SAMPLE, tmp_path / "SampleObjects.fbsdev"))
    first = open_project(copy, SETTINGS).source_hash()
    assert first == open_project(SAMPLE, SETTINGS).source_hash()
    _append(_app(copy) / name)
    assert open_project(copy, SETTINGS).source_hash() != first


def test_sample_objects_interface_uses_the_declared_types() -> None:
    project = open_project(SAMPLE, SETTINGS)
    interface = project.interface(project.resolve("sampleFB"))
    assert interface.inputs == (
        Variable("request", "INT"),
        Variable("mode", "sampleEnumeration"),
    )
    assert interface.outputs == (
        Variable("result", "sampleAlias"),
        Variable("data", "sampleStructure"),
    )


def test_sample_objects_candidates_are_in_the_pous_only() -> None:
    # Positions counted by hand in the fixture files (1-based line and column).
    project = open_project(SAMPLE, SETTINGS)
    found = {}
    for name in ("sampleFB", "PLC_PRG"):
        source = project.read(project.resolve(name))
        found[name] = [
            (c.text, c.line, c.col)
            for c in find_candidates(source.text, source.body, OPERATOR_TEXTS)
        ]
    assert found["sampleFB"] == [
        ("AND", 14, 22),
        ("=", 14, 31),
        (">", 15, 16),
        ("+", 18, 27),
        ("+", 20, 30),
        ("+", 21, 30),
        (">=", 22, 27),
    ]
    assert found["PLC_PRG"] == [("+", 8, 20), (">", 9, 12), ("*", 12, 23)]
