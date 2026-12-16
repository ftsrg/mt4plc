"""Platform contract tests (plan §3.2): every platform, the fake one included, must pass them.

* name resolution: configured names resolve to exactly one POU, case-insensitively; unknown names
  raise ``UnknownName``;
* position round-trip: every mutant position points at its original token in the text the
  project returned, and apply then undo gives the text back byte for byte;
* ``declarations()`` (phase 5, provisional) gives the data types outside the POUs, never a POU,
  the same each time; a project without data types gives none;
* every plan case maps to at least one rendered test in the manifest;
* ``prepare`` refuses to run without a valid check.

CODESYS runs on the R6 fixture. Its project reader (phase 2), renderer (phase 3) and runner
(phase 4) are there. The runner drives the real tools, so the runner cases on ``codesys`` carry
the ``codesys`` marker: they run with ``pytest -m codesys`` under ``tools/codesys_lock.py``.
"""

from __future__ import annotations

import contextlib
import dataclasses
import re
import shutil
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import load_config
from mt4plc.model.source import line_at
from mt4plc.mutation import apply, generate, mutated_line, undo
from mt4plc.plans import PlanRow, TestPlan
from mt4plc.platforms.base import PLATFORMS, CheckRequired, RunPlan, Suite, TestRef, UnknownName
from tests.device_cache import DeviceCacheError, fill
from tests.platforms.fake import FAKE
from tests.support import write_project

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from mt4plc.config import Config
    from mt4plc.platforms.base import Platform, Project

R6 = Path(__file__).parents[1] / "fixtures" / "reference" / "R6_handmade" / "mt4plc.toml"
# The platforms again, with the codesys case marked as needing the real tools (for runner cases).
WITH_TOOLS = [
    pytest.param("fake", id="fake"),
    pytest.param("codesys", id="codesys", marks=pytest.mark.codesys),
]


BUILD = Path(__file__).parents[2] / "build"


@contextlib.contextmanager
def _r6_copy() -> Iterator[Path]:
    """R6 copied to a fresh folder under the repository's ``build/``, its device cache filled
    where CODESYS is installed; the folder is removed afterwards.

    The fixtures carry no device descriptions (tests/device_cache.py); the runner cases build
    the project, so they need them. Without CODESYS the cache stays empty, which only the
    ``codesys``-marked cases notice. ``build/``, not ``tmp_path``: the copy must stay inside the
    repository, where mt4plc finds the machine settings (config/env.py).
    """
    BUILD.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="contract-r6-", dir=BUILD))
    try:
        copy = Path(
            shutil.copytree(R6.parent, folder / "R6", ignore=shutil.ignore_patterns(".mt4plc"))
        )
        with contextlib.suppress(DeviceCacheError):
            fill(copy / "R6_handmade.fbsdev")
        yield copy / R6.name
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture(params=[pytest.param("fake", id="fake"), pytest.param("codesys", id="codesys")])
def config(
    request: pytest.FixtureRequest, tmp_path: Path, platforms: Mapping[str, Platform]
) -> Iterator[Config]:
    name: str = request.param
    assert name == "fake" or name in PLATFORMS  # the fake platform is never registered
    with contextlib.ExitStack() as stack:
        path = write_project(tmp_path) if name == "fake" else stack.enter_context(_r6_copy())
        loaded = load_config(path, platforms)
        assert loaded.platform.name == name
        yield loaded


def _open(config: Config) -> tuple[Platform, Project]:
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
    refs = [
        part
        for target in config.targets
        for name in target.mutated_pous
        for part in (project.resolve(name), *project.children(project.resolve(name)))
    ]
    for ref in refs:  # every mutated POU with its children (METHODs, PROPERTYs)
        source = project.read(ref)
        copied = copy.read(ref)
        assert copied.text == source.text
        for mutant in generate(source, config.mutation.operators):
            line = line_at(source.text, mutant.line)
            start = mutant.col - 1
            assert line[start : start + len(mutant.original)] == mutant.original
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


R3 = Path(__file__).parents[1] / "fixtures" / "reference" / "R3_ft_avg" / "mt4plc.toml"
# A data type in a source file of its own, for the fake platform.
FAKE_TYPE = "TYPE T_Buffer :\nSTRUCT\n    Size : INT;\nEND_STRUCT\nEND_TYPE\n"
_TYPE_NAME = re.compile(r"(?i)^\s*TYPE\s+(\w+)")


@pytest.fixture(params=[pytest.param("fake", id="fake"), pytest.param("codesys", id="codesys")])
def declared(
    request: pytest.FixtureRequest, tmp_path: Path, platforms: Mapping[str, Platform]
) -> tuple[Config, set[str]]:
    """A project with one data type outside every POU, and that type's name."""
    if request.param == "fake":
        config_path = write_project(tmp_path)
        (tmp_path / "src" / "types.st").write_bytes(FAKE_TYPE.encode())
        return load_config(config_path, platforms), {"T_BUFFER"}
    return load_config(R3, platforms), {"OSCAT_DELAY_BUF"}  # its .alias object


def test_declarations_are_the_sources_that_are_no_pous(declared: tuple[Config, set[str]]) -> None:
    """``Project.declarations()`` (phase 5, provisional): the data types, not the POUs."""
    config, names = declared
    _, project = _open(config)
    found = project.declarations()
    assert isinstance(found, tuple)
    assert all(isinstance(text, str) for text in found)
    assert project.declarations() == found  # the same texts in the same order each time
    typed = {m.group(1).upper() for text in found if (m := _TYPE_NAME.match(text))}
    assert typed == names
    pou_texts = {
        project.read(project.resolve(name)).pou_text()
        for target in config.targets
        for name in target.mutated_pous
    }
    assert not pou_texts & set(found)  # no POU is a declaration


def test_a_project_without_data_types_has_no_declarations(config: Config) -> None:
    _, project = _open(config)  # the fake sample and R6 have none
    assert project.declarations() == ()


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


@pytest.mark.parametrize("config", WITH_TOOLS, indirect=True)
def test_one_check_covers_every_target(config: Config) -> None:
    # Phase 4b: Runner.check takes every target's suite; its baseline verdict covers them all.
    platform, project = _open(config)
    suites = []
    for target in config.targets:
        assert target.test is not None
        suites.append(Suite(target, TestRef(project.resolve(target.test).pou)))
    assert len(suites) == 2  # both references have two targets
    record = platform.runner.check(tuple(suites), project)
    assert record.ok is True
    assert record.source_hash == project.source_hash()
    assert record.baseline_ok is True  # the unmutated tests of both references pass
    assert record.messages == ()


@pytest.mark.parametrize("config", WITH_TOOLS, indirect=True)
def test_prepare_requires_a_check(config: Config, tmp_path: Path) -> None:
    platform, project = _open(config)
    target = config.targets[0]
    assert target.test is not None
    suite = Suite(target, TestRef(project.resolve(target.test).pou))
    run = RunPlan(project, tmp_path / "work", None, (suite,), (), {})
    with pytest.raises(CheckRequired):
        platform.runner.prepare(run)
    record = platform.runner.check((suite,), project, baseline=False)
    stale = dataclasses.replace(record, source_hash="sha256:other")
    with pytest.raises(CheckRequired):
        platform.runner.prepare(RunPlan(project, tmp_path / "work", stale, (suite,), (), {}))
