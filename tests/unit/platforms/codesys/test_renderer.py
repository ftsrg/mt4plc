"""platforms/codesys/renderer.py: a plan becomes a CoUnit suite, its methods and a manifest.

Expected values come from the recorded campaign suites in the R1-R5 fixtures (the campaign's
own rendering of the same plans), from the plan (§3.4), or are worked out by hand from
docs/contracts/counit.md.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from mt4plc.config import Target
from mt4plc.errors import ConfigError
from mt4plc.plans import PlanRow, TestPlan, read_csv
from mt4plc.platforms.base import UnknownName
from mt4plc.platforms.codesys import CODESYS, CodesysSettings
from mt4plc.platforms.codesys.project import open_project
from mt4plc.platforms.codesys.renderer import RENDERER, CounitRenderer, method_names
from tests.platforms.fake import FakeProject

REFERENCE = Path(__file__).parents[3] / "fixtures" / "reference"
SETTINGS = CodesysSettings(gateway="Gateway-1", device="0001")
APP = "Application.iecapp^"

# (fixture folder, plan CSV, FB under test, number of plan cases)
PROJECTS = [
    ("R1_g4ltl_ex4", "G4LTL_Example_IndustrialAutomation_Example4", 8),
    ("R2_gen_bit", "GEN_BIT", 12),
    ("R3_ft_avg", "FT_AVG", 14),
    ("R4_gen_sin", "GEN_SIN", 6),
    ("R5_dec_to_hex", "DEC_TO_HEX", 17),
]


def fixture_plan(folder: str) -> TestPlan:
    csv_file = next((REFERENCE / folder).glob("*_passed.csv"))
    return TestPlan(read_csv(csv_file.read_text(encoding="utf-8")))


def fixture_project(folder: str) -> tuple[Path, Path]:
    project = next((REFERENCE / folder).glob("*.fbsdev"))
    return project, project / APP


@pytest.mark.parametrize(("folder", "fb", "cases"), PROJECTS)
def test_the_rendered_suite_equals_the_campaigns_recorded_one(
    folder: str, fb: str, cases: int
) -> None:
    root, recorded_app = fixture_project(folder)
    plan = fixture_plan(folder)
    rendered = CounitRenderer().render(
        plan, Target(fb, plan=f"{folder}.csv"), open_project(root, SETTINGS)
    )
    suite = f"TS_{fb}_{plan.short_id}"
    assert rendered.manifest.test_fb == suite
    recorded_suite = recorded_app / f"{fb}_Tests.fb.st"
    recorded = recorded_suite.read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert rendered.files[f"{APP}/{suite}.fb.st"] == recorded.replace(f"{fb}_Tests", suite)
    methods = {
        f"{APP}/{suite}.fb.st^/{path.name}": path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        for path in (recorded_app / f"{fb}_Tests.fb.st^").glob("*.meth.st")
    }
    assert len(methods) == cases
    assert {k: v for k, v in rendered.files.items() if k.endswith(".meth.st")} == methods


@pytest.mark.parametrize(("folder", "fb", "cases"), PROJECTS)
def test_the_manifest_maps_every_case_to_its_method(folder: str, fb: str, cases: int) -> None:
    root, _ = fixture_project(folder)
    plan = fixture_plan(folder)
    rendered = CounitRenderer().render(
        plan, Target(fb, plan=f"{folder}.csv"), open_project(root, SETTINGS)
    )
    manifest = rendered.manifest
    suite = f"TS_{fb}_{plan.short_id}"
    assert manifest.plan_id == plan.id
    assert manifest.renderer == "codesys/counit@1" == RENDERER
    assert manifest.files == tuple(sorted(rendered.files))
    assert len(plan.cases) == cases
    # The plans name their cases test0, test1, ...: the methods are Test0, Test1, ...
    assert dict(manifest.cases) == {c: (f"{suite}.{c.capitalize()}",) for c in plan.cases}
    assert list(manifest.cases) == list(plan.cases)
    assert set(manifest.semantics) == {
        "mapping",
        "init",
        "cycle",
        "inputs",
        "outputs",
        "real_comparison",
        "time",
    }
    assert manifest.case_of(f"{suite}.Test1") == "test1"


def test_files_are_project_relative_lf_only_and_utf8() -> None:
    root, _ = fixture_project("R4_gen_sin")
    plan = fixture_plan("R4_gen_sin")
    rendered = CounitRenderer().render(
        plan, Target("GEN_SIN", plan="p.csv"), open_project(root, SETTINGS)
    )
    suite = rendered.manifest.test_fb
    assert suite == f"TS_GEN_SIN_{plan.short_id}"
    assert sorted(rendered.files) == [
        f"{APP}/{suite}.fb.st",
        *(f"{APP}/{suite}.fb.st^/Test{n}.meth.st" for n in range(6)),
    ]
    assert all("\r" not in text for text in rendered.files.values())
    assert all(text.endswith("\n") for text in rendered.files.values())


def test_rendering_writes_nothing_and_is_deterministic(tmp_path: Path) -> None:
    root = tmp_path / "R4.fbsdev"
    shutil.copytree(fixture_project("R4_gen_sin")[0], root)
    project = open_project(root, SETTINGS)
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    hash_before = project.source_hash()
    plan = fixture_plan("R4_gen_sin")
    target = Target("GEN_SIN", plan="p.csv")
    first = CounitRenderer().render(plan, target, project)
    second = CounitRenderer().render(plan, target, project)
    assert first == second
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == before
    assert project.source_hash() == hash_before


def test_the_codesys_platform_uses_this_renderer() -> None:
    assert isinstance(CODESYS.renderer, CounitRenderer)


# ====================================================================== errors


def test_a_plan_for_another_fb_is_refused() -> None:
    root, _ = fixture_project("R4_gen_sin")
    plan = fixture_plan("R4_gen_sin")
    with pytest.raises(ConfigError, match="the plan is for GEN_SIN, but the target is GEN_BIT"):
        CounitRenderer().render(plan, Target("GEN_BIT", plan="p.csv"), open_project(root, SETTINGS))


def test_the_fb_must_be_in_the_project() -> None:
    root, _ = fixture_project("R4_gen_sin")
    plan = TestPlan((PlanRow("t", "s", "i", "No_Such_Fb.x", "1"),))
    with pytest.raises(UnknownName):
        CounitRenderer().render(
            plan, Target("No_Such_Fb", plan="p.csv"), open_project(root, SETTINGS)
        )


def test_only_codesys_projects_are_rendered_into() -> None:
    plan = TestPlan((PlanRow("t", "s", "i", "A.x", "1"),))
    project = FakeProject({"a.st": "FUNCTION_BLOCK A\nEND_FUNCTION_BLOCK\n"})
    with pytest.raises(TypeError, match=r"^the codesys renderer renders into CODESYS 4 projects$"):
        CounitRenderer().render(plan, Target("A", plan="p.csv"), project)


def test_the_fb_name_is_spelled_as_the_project_spells_it() -> None:
    root, _ = fixture_project("R4_gen_sin")
    plan = TestPlan((PlanRow("t", "s", "o", "gen_sin.Q", "TRUE"),))
    rendered = CounitRenderer().render(
        plan, Target("gen_sin", plan="p.csv"), open_project(root, SETTINGS)
    )
    assert rendered.manifest.test_fb == f"TS_GEN_SIN_{plan.short_id}"
    suite_text = rendered.files[f"{APP}/{rendered.manifest.test_fb}.fb.st"]
    assert "\tsut: GEN_SIN;\n" in suite_text


# ====================================================================== method names


@pytest.mark.parametrize(
    ("cases", "names"),
    [
        (["test0", "test1", "test10"], ["Test0", "Test1", "Test10"]),
        (["Test3"], ["Test3"]),
        (["login"], ["Test_Login"]),
        (["start stop"], ["Test_Start_stop"]),
        (["a-b", "a_b"], ["Test_A_b", "m_" + hashlib.md5(b"a_b").hexdigest()[:8]]),
        (["5"], ["Test_Var_5"]),
        (["tEST_x"], ["TEST_x"]),
        (["testé"], ["Test"]),  # a non-ASCII letter becomes _ and the edge _ is dropped
    ],
)
def test_method_names(cases: list[str], names: list[str]) -> None:
    assert list(method_names(cases).values()) == names
    assert list(method_names(cases)) == cases


def test_a_long_case_name_gets_the_hash_name() -> None:
    short = "test_" + "x" * 19  # 24 characters: still fine
    long = "test_" + "x" * 20  # 25 characters
    names = method_names([short, long])
    assert names[short] == "Test_" + "x" * 19
    assert names[long] == "m_" + hashlib.md5(long.encode()).hexdigest()[:8]


def test_names_that_differ_only_in_case_get_distinct_methods() -> None:
    names = method_names(["Test1", "TEST1"])
    assert names["Test1"] == "Test1"
    assert names["TEST1"] == "m_" + hashlib.md5(b"TEST1").hexdigest()[:8]


# ====================================================================== interface use

IO_FB = """\
FUNCTION_BLOCK FB_IO
VAR_INPUT
    Count : INT;
    Data : ARRAY [0..3] OF INT;
    Limit : REAL;
END_VAR
VAR_IN_OUT
    Io : INT;
    Spare : REAL;
END_VAR
VAR_OUTPUT
    Total : INT;
END_VAR

Total := Count;
END_FUNCTION_BLOCK
"""


@pytest.fixture
def io_project(tmp_path: Path) -> Path:
    root = tmp_path / "IO.fbsdev"
    (root / APP).mkdir(parents=True)
    (root / "Application.iecapp").write_text("{}", encoding="utf-8")
    (root / APP / "FB_IO.fb.st").write_text(IO_FB, encoding="utf-8", newline="\n")
    return root


def test_in_out_and_array_inputs_go_through_suite_variables(io_project: Path) -> None:
    plan = TestPlan(
        read_csv(
            "case1,s1,i,FB_IO.Count,3\n"
            "case1,s1,i,FB_IO.Data,[1, 2, 3, 4]\n"
            "case1,s1,i,FB_IO.Io,7\n"
            "case1,s1,o,FB_IO.Total,3\n"
        )
    )
    rendered = CounitRenderer().render(
        plan, Target("FB_IO", plan="p.csv"), open_project(io_project, SETTINGS)
    )
    suite = f"TS_FB_IO_{plan.short_id}"
    # The case is called case1: its method is Test_Case1.
    assert list(rendered.manifest.cases) == ["case1"]
    assert rendered.manifest.cases["case1"] == (f"{suite}.Test_Case1",)
    assert rendered.files[f"{APP}/{suite}.fb.st"] == (
        f"FUNCTION_BLOCK {suite} EXTENDS CoUnit.FB_TestSuite\n"
        "VAR_INPUT\n"
        "\tsut: FB_IO;\n"
        "END_VAR\n"
        "VAR_OUTPUT\n"
        "END_VAR\n"
        "VAR\n"
        "\tData_Test_Case1_s1 : ARRAY [0..3] OF INT := [1,2,3,4];\n"
        "\tIo_Test_Case1_s1 : INT := 7;\n"
        "\tSPARE_Test_Case1_s1 : REAL;\n"
        "END_VAR\n"
        "\n"
        "Test_Case1();\n"
        "\n"
        "END_FUNCTION_BLOCK\n"
    )
    method = rendered.files[f"{APP}/{suite}.fb.st^/Test_Case1.meth.st"]
    assert method == (
        "METHOD Test_Case1\n"
        "VAR_INPUT\n"
        "END_VAR\n"
        "\n"
        "CoUnit.TEST('Test_Case1');\n"
        "\n"
        "sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);\n"
        "\n"
        "// --- Cycle 0 (s1) ---\n"
        "// Arrange: Inputs\n"
        "sut.Count := 3;\n"
        "sut.Data := Data_Test_Case1_s1;\n"
        "\n"
        "// Act\n"
        "sut(Io := Io_Test_Case1_s1, SPARE := SPARE_Test_Case1_s1);\n"
        "\n"
        "// Assert: Outputs\n"
        "AssertEquals_INT(3, sut.Total, 'Test_Case1 [s1] failed for Total');\n"
        "\n"
        "CoUnit.TEST_FINISHED();\n"
        "\n"
        "END_METHOD\n"
    )


def test_a_real_output_uses_a_tolerance(io_project: Path) -> None:
    plan = TestPlan((PlanRow("test1", "----", "o", "FB_IO.Limit", "2.5"),))
    rendered = CounitRenderer().render(
        plan, Target("FB_IO", plan="p.csv"), open_project(io_project, SETTINGS)
    )
    method = rendered.files[f"{APP}/{rendered.manifest.test_fb}.fb.st^/Test1.meth.st"]
    assert "AssertEquals_REAL(2.5, sut.Limit, 0.0001, 'Test1 failed for Limit');\n" in method
