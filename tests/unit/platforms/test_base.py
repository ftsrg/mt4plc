"""platforms/base.py: the registry (plan §3.2) and the check-before-prepare guard."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from mt4plc.config import Target
from mt4plc.errors import EXIT_USAGE
from mt4plc.model import CheckRecord
from mt4plc.plans import PlanRow, TestPlan
from mt4plc.platforms.base import (
    PLANNED,
    PLATFORMS,
    CheckRequired,
    Platform,
    PlatformRegistry,
    PreparedRun,
    RunPlan,
    TestRef,
    require_check,
)
from mt4plc.platforms.codesys import CODESYS, CodesysSettings
from tests.platforms.fake import FAKE, FakeProject


def test_release_1_registry() -> None:
    assert list(PLATFORMS) == ["codesys"]
    assert len(PLATFORMS) == 1
    assert PLATFORMS["codesys"] is CODESYS
    assert CODESYS.settings is CodesysSettings


def test_matiec_is_planned_with_the_plan_message() -> None:
    assert PLANNED == {"matiec": "MatIEC projects are not supported yet (planned for release 2)."}


def test_fake_is_never_registered() -> None:
    assert "fake" not in PLATFORMS
    assert "fake" not in PLANNED


def test_registry_loads_lazily_and_caches() -> None:
    registry = PlatformRegistry({"fake": "tests.platforms.fake:FAKE"})
    assert "fake" in registry
    assert registry["fake"] is FAKE
    assert registry["fake"] is registry["fake"]
    with pytest.raises(KeyError):
        registry["matiec"]


def test_registry_refuses_a_wrong_object(monkeypatch: pytest.MonkeyPatch) -> None:
    module = sys.modules["tests.platforms.fake"]
    monkeypatch.setattr(module, "NOT_A_PLATFORM", object(), raising=False)
    registry = PlatformRegistry(
        {"fake": "tests.platforms.fake:NOT_A_PLATFORM", "codesys": "tests.platforms.fake:FAKE"}
    )
    with pytest.raises(TypeError, match="is not the 'fake' platform"):
        registry["fake"]
    with pytest.raises(TypeError, match="is not the 'codesys' platform"):
        registry["codesys"]  # a Platform, but with another name


def test_platform_is_a_frozen_record() -> None:
    assert isinstance(FAKE, Platform)
    with pytest.raises(AttributeError):
        FAKE.name = "other"  # type: ignore[misc]


def _plan(project: FakeProject, check: CheckRecord | None) -> RunPlan:
    return RunPlan(
        project=project,
        workdir=Path("unused"),
        check=check,
        suites=(),
        mutants=(),
        evaluators={},
    )


def test_require_check() -> None:
    project = FakeProject({"a.st": "FUNCTION_BLOCK A\nEND_FUNCTION_BLOCK\n"})
    current = project.source_hash()
    require_check(_plan(project, CheckRecord(current, True, True)))
    require_check(_plan(project, CheckRecord(current, True, None)))
    for check in (
        None,
        CheckRecord("sha256:old", True, True),
        CheckRecord(current, False, None),
        CheckRecord(current, True, False),
    ):
        with pytest.raises(CheckRequired) as info:
            require_check(_plan(project, check))
        assert str(info.value) == (
            "no valid check for the current sources; run `mt4plc check` first"
        )
        assert info.value.exit_code == EXIT_USAGE


def test_codesys_parts_arrive_in_later_phases() -> None:
    """Each stub names the phase that implements it (plan §5: reader 2, renderer 3, runner 4)."""
    project = FakeProject({"a.st": "FUNCTION_BLOCK A\nEND_FUNCTION_BLOCK\n"})
    target = Target("A", test="TS_A")
    plan = TestPlan((PlanRow("c1", "s1", "i", "A.x", "1"),))
    calls: list[tuple[Callable[[], object], str]] = [
        (
            lambda: CODESYS.open_project(Path("x"), CodesysSettings("Gateway-1", "0001")),
            "the codesys project reader arrives in phase 2",
        ),
        (
            lambda: CODESYS.renderer.render(plan, target, project),
            "the CoUnit renderer arrives in phase 3",
        ),
        (
            lambda: CODESYS.runner.check(target, TestRef("TS_A"), project),
            "the codesys runner arrives in phase 4",
        ),
        (
            lambda: CODESYS.runner.prepare(_plan(project, None)),
            "the codesys runner arrives in phase 4",
        ),
        (
            lambda: CODESYS.runner.execute(PreparedRun(_plan(project, None))),
            "the codesys runner arrives in phase 4",
        ),
    ]
    for call, message in calls:
        with pytest.raises(NotImplementedError) as info:
            call()
        assert str(info.value) == message
