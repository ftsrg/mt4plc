"""Platform contract tests (plan §3.2): every platform, the fake one included, must pass them.

* name resolution: configured names resolve to exactly one POU, case-insensitively; unknown names
  raise ``UnknownName``;
* position round-trip: every mutant position points at its original token in the text the
  project returned, and apply then undo gives the text back byte for byte;
* every plan case maps to at least one rendered test in the manifest;
* ``prepare`` refuses to run without a valid check.

CODESYS runs on the R6 fixture. Its project reader, renderer and runner arrive in phases 2 to 4, so
its cases are strict xfails on ``NotImplementedError`` until then (a pass would fail the xfail and
remind whoever implements it to drop the mark).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import load_config
from mt4plc.model.source import line_at
from mt4plc.mutation import apply, generate, mutated_line, undo
from mt4plc.plans import PlanRow, TestPlan
from mt4plc.platforms.base import PLATFORMS, CheckRequired, RunPlan, Suite, TestRef, UnknownName
from tests.platforms.fake import FAKE
from tests.support import write_project

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mt4plc.config import Config
    from mt4plc.platforms.base import Platform, Project

R6 = Path(__file__).parents[1] / "fixtures" / "reference" / "R6_handmade" / "mt4plc.toml"
NOT_YET = pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="phases 2 to 4")


@pytest.fixture(
    params=[
        pytest.param("fake", id="fake"),
        pytest.param("codesys", id="codesys", marks=NOT_YET),
    ]
)
def config(
    request: pytest.FixtureRequest, tmp_path: Path, platforms: Mapping[str, Platform]
) -> Config:
    name: str = request.param
    assert name == "fake" or name in PLATFORMS  # the fake platform is never registered
    loaded = load_config(write_project(tmp_path) if name == "fake" else R6, platforms)
    assert loaded.platform.name == name
    return loaded


def _open(config: Config) -> tuple[Platform, Project]:
    """Opened inside each test, so a NotImplementedError is the test's own xfail."""
    platform = config.platform
    return platform, platform.open_project(config.project_path, config.settings)


def test_fake_is_not_a_release_platform() -> None:
    assert "fake" not in PLATFORMS
    assert FAKE.name == "fake"


def test_name_resolution(config: Config) -> None:
    _, project = _open(config)
    for target in config.targets:
        names = [target.fb, *target.mutate_helpers, *([target.test] if target.test else [])]
        for name in names:
            ref = project.resolve(name)
            assert ref.pou.upper() == name.upper()
            assert project.resolve(name.lower()) == ref
            assert project.resolve(name.upper()) == ref
            assert project.read(ref).ref == ref
    with pytest.raises(UnknownName):
        project.resolve("No_Such_Pou_Anywhere")


def test_position_round_trip(config: Config, tmp_path: Path) -> None:
    _, project = _open(config)
    copy = project.working_copy(tmp_path / "copy")
    seen = 0
    for target in config.targets:
        for name in target.mutated_pous:
            source = project.read(project.resolve(name))
            copied = copy.read(copy.resolve(name))
            assert copied.text == source.text
            for mutant in generate(source, config.mutation.operators):
                line = line_at(source.text, mutant.line)
                start = mutant.col - 1
                assert line[start : start + len(mutant.original)].upper() == mutant.original
                mutated = apply(source.text, mutant)
                changed = line_at(mutated, mutant.line)
                assert changed[start : start + len(mutant.replacement)] == mutant.replacement
                assert undo(mutated, mutant) == source.text
                # Plan §3.2: the mutated line from apply equals the line in the working copy.
                in_copy = line_at(apply(copied.text, mutant), mutant.line)
                assert in_copy == mutated_line(source.text, mutant)
                seen += 1
    assert seen > 0
    assert copy.source_hash() == project.source_hash()


def _plan_for(project: Project, fb: str) -> TestPlan:
    """A two-case plan over the target's own interface (platform-neutral)."""
    interface = project.interface(project.resolve(fb))
    assert interface.inputs
    assert interface.outputs
    rows = [
        PlanRow(case, "state1", direction, f"{fb}.{var.name}", "0")
        for case in ("c1", "c2")
        for direction, var in [("i", interface.inputs[0]), ("o", interface.outputs[0])]
    ]
    return TestPlan(tuple(rows))


def test_every_plan_case_maps_to_a_rendered_test(config: Config) -> None:
    platform, project = _open(config)
    target = config.targets[0]
    plan = _plan_for(project, target.fb)
    rendered = platform.renderer.render(plan, target, project)
    manifest = rendered.manifest
    assert manifest.plan_id == plan.id
    assert set(manifest.cases) == set(plan.cases)
    for case in plan.cases:
        assert len(manifest.cases[case]) >= 1
    assert set(manifest.files) == set(rendered.files)
    assert manifest.test_fb


def test_prepare_requires_a_check(config: Config, tmp_path: Path) -> None:
    platform, project = _open(config)
    target = config.targets[0]
    assert target.test is not None
    suite = Suite(target, TestRef(project.resolve(target.test).pou))
    run = RunPlan(project, tmp_path / "work", None, (suite,), (), {})
    with pytest.raises(CheckRequired):
        platform.runner.prepare(run)
    record = platform.runner.check(target, suite.tests, project, baseline=False)
    stale = dataclasses.replace(record, source_hash="sha256:other")
    with pytest.raises(CheckRequired):
        platform.runner.prepare(RunPlan(project, tmp_path / "work", stale, (suite,), (), {}))
