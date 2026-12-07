"""The ``codesys`` platform (release 1): CODESYS 4 projects, CoUnit tests, CODESYS 3.5 execution.

The project reader (``project.py``, phase 2) reads CODESYS 4 ``.fbsdev`` projects and checks the
platform's part of config rule 3. The CoUnit renderer arrives in phase 3 and the runner in phase
4; until then their entry points raise ``NotImplementedError``, and the contract tests mark those
``codesys`` cases as expected failures (strict, so that the marker must be removed once the phase
lands).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.platforms.base import Platform, PlatformSettings
from mt4plc.platforms.codesys.project import open_project, validate_target

if TYPE_CHECKING:
    from mt4plc.config.schema import Target
    from mt4plc.model import CheckRecord
    from mt4plc.plans import TestPlan
    from mt4plc.platforms.base import (
        PreparedRun,
        Project,
        RenderedTests,
        RunPlan,
        RunResult,
        TestRef,
    )


@dataclass(frozen=True)
class CodesysSettings(PlatformSettings):
    """``[codesys]``: where the virtual PLC is. No credentials and no tool paths (plan §3.1)."""

    gateway: str
    device: str


class CounitRenderer:
    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        raise NotImplementedError("the CoUnit renderer arrives in phase 3")


class CodesysRunner:
    def check(
        self,
        target: Target,
        tests: TestRef,
        project: Project,
        *,
        baseline: bool = True,  # pragma: no mutate - a stub that only raises; default is unused
    ) -> CheckRecord:
        raise NotImplementedError("the codesys runner arrives in phase 4")

    def prepare(self, run: RunPlan) -> PreparedRun:
        raise NotImplementedError("the codesys runner arrives in phase 4")

    def execute(self, prepared: PreparedRun) -> RunResult:
        raise NotImplementedError("the codesys runner arrives in phase 4")


CODESYS = Platform(
    name="codesys",
    settings=CodesysSettings,
    open_project=open_project,
    renderer=CounitRenderer(),
    runner=CodesysRunner(),
    validate_target=validate_target,
)
