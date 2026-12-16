"""The ``codesys`` platform (release 1): CODESYS 4 projects, CoUnit tests, CODESYS 3.5 execution.

The project reader (``project.py``, phase 2) reads CODESYS 4 ``.fbsdev`` projects and checks the
platform's part of config rule 3. The CoUnit renderer (``renderer.py``, phase 3) renders plans.
The runner (``runner.py``, phase 4) compiles, builds and runs on c4-cli, CODESYS 3.5 and the
virtual PLC.
"""

from __future__ import annotations

from dataclasses import dataclass

from mt4plc.platforms.base import Platform, PlatformSettings
from mt4plc.platforms.codesys.backend import tool_backend
from mt4plc.platforms.codesys.project import open_project, validate_target
from mt4plc.platforms.codesys.renderer import CounitRenderer
from mt4plc.platforms.codesys.runner import CodesysRunner, refuse_unbuilt


@dataclass(frozen=True)
class CodesysSettings(PlatformSettings):
    """``[codesys]``: where the virtual PLC is. No credentials and no tool paths (plan §3.1)."""

    gateway: str
    device: str


CODESYS = Platform(
    name="codesys",
    settings=CodesysSettings,
    open_project=open_project,
    renderer=CounitRenderer(),
    runner=CodesysRunner(tool_backend),
    validate_target=validate_target,
    refuse_unsupported=refuse_unbuilt,
)
