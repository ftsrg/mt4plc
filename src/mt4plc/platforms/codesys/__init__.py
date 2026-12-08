"""The ``codesys`` platform (release 1): CODESYS 4 projects, CoUnit tests, CODESYS 3.5 execution.

The project reader (``project.py``, phase 2) reads CODESYS 4 ``.fbsdev`` projects and checks the
platform's part of config rule 3. The runner (``runner.py``, phase 4) compiles, builds and runs
on c4-cli, CODESYS 3.5 and the virtual PLC. The CoUnit renderer arrives in phase 3; until then its
entry point raises ``NotImplementedError``, and the contract tests mark those ``codesys`` cases as
expected failures (strict, so that the marker must be removed once the phase lands).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.platforms.base import Platform, PlatformSettings
from mt4plc.platforms.codesys.project import open_project, validate_target
from mt4plc.platforms.codesys.runner import CodesysRunner

if TYPE_CHECKING:
    from mt4plc.config.schema import Target
    from mt4plc.plans import TestPlan
    from mt4plc.platforms.base import Project, RenderedTests


@dataclass(frozen=True)
class CodesysSettings(PlatformSettings):
    """``[codesys]``: where the virtual PLC is. No credentials and no tool paths (plan §3.1)."""

    gateway: str
    device: str


class CounitRenderer:
    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        raise NotImplementedError("the CoUnit renderer arrives in phase 3")


CODESYS = Platform(
    name="codesys",
    settings=CodesysSettings,
    open_project=open_project,
    renderer=CounitRenderer(),
    runner=CodesysRunner(),
    validate_target=validate_target,
)
