"""The real tool steps of the codesys runner: c4-cli, CODESYS 3.5 and the virtual PLC.

A subprocess wrapper (plan §6.3: not mutated, listed in ``[tool.mutmut] do_not_mutate``): the
runner's decisions are in ``runner.py`` and tested with a fake :class:`~.runner.Backend`; this
module is exercised by the ``pytest -m codesys`` tests and the phase 4 runs. :func:`tool_backend`
is the factory the ``codesys`` platform gives its runner (moved here from ``runner.py`` in phase
4b, so that the mutated runner holds no code that only the real tools reach). The two parts that
decide something without a tool, :func:`run_logged` (a failing tool command, a timeout or a
command that cannot start is a :class:`ToolFailure`) and :func:`installation_versions`, are unit
tested.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path

from mt4plc.config.env import load_env
from mt4plc.errors import ToolFailure
from mt4plc.platforms.codesys.c4cli import Codesys4Cli, Codesys4CliError
from mt4plc.platforms.codesys.layout import discover_codesys4_project
from mt4plc.platforms.codesys.materializer import Codesys4Materializer
from mt4plc.platforms.codesys.outcomes import code_generator, inventory
from mt4plc.platforms.codesys.plcservice import PlcService
from mt4plc.platforms.codesys.project import CodesysProject
from mt4plc.platforms.codesys.runner import APPLICATION, Backend, Compiled
from mt4plc.platforms.codesys.scriptengine import Codesys35Adapter
from mt4plc.platforms.codesys.tools import codesys_tools


class ToolBackend:  # pragma: no cover - drives the real tools; exercised by `pytest -m codesys`
    """c4-cli, CODESYS 3.5 and the virtual PLC, as configured in the environment and ``.env``."""

    def __init__(self, project: CodesysProject, environ: Mapping[str, str]) -> None:
        self.gateway: str = getattr(project.settings, "gateway")  # noqa: B009 - CodesysSettings
        self.device: str = getattr(project.settings, "device")  # noqa: B009 - CodesysSettings
        self.tools = codesys_tools(load_env(project.root.parent, environ), environ)

    def _adapter(self) -> Codesys35Adapter:
        return Codesys35Adapter(
            str(self.tools.codesys35), env=self.tools.child_env, secrets=self.tools.secrets
        )

    def restore(self, project_root: Path, log: Path) -> None:
        command = [
            str(self.tools.c4cli),
            "library",
            "restore",
            str(project_root / "Application.iecapp"),
        ]
        run_logged(command, log, "c4-cli library restore", 900)

    def compile(self, project_root: Path, out: Path, log: Path) -> Compiled:
        try:
            result = Codesys4Cli(self.tools.c4cli, timeout_seconds=900).compile(
                project_root / APPLICATION, out, log
            )
        except Codesys4CliError as error:
            raise ToolFailure(str(error)) from None
        return Compiled(result.success, result.stdout + "\n" + result.stderr, log)

    def materialize(self, project_root: Path, project35: Path, logs: Path) -> tuple[str, ...]:
        adapter = self._adapter()
        stem = project35.parent.name
        inventory_path = logs / f"{stem}_inventory.txt"
        try:
            Codesys4Materializer().materialize(
                adapter,
                discover_codesys4_project(project_root),
                project35,
                logs / f"{stem}_conversion.log",
                logs / f"{stem}_build.log",
                inventory_path,
            )
        except (RuntimeError, ValueError, OSError) as error:
            raise ToolFailure(self.tools.redact(f"CODESYS 3.5 build failed: {error}")) from None
        return inventory(inventory_path) if inventory_path.is_file() else ()

    def restart_plc(self) -> None:
        service = PlcService(self.tools.plc_service, self.tools.plc_systray)
        if not service.restart_codesys_control_service():
            raise ToolFailure(f"the virtual PLC service {self.tools.plc_service} did not start")

    def execute(self, project35: Path, result: Path, messages: Path, run_s: int) -> None:
        adapter = self._adapter()
        try:
            adapter.run_campaign_in_project(
                str(project35),
                ["MUT_RUNNER"],
                self.gateway,
                self.device,
                str(result),
                with_credentials=self.tools.login,
                messages_path=str(messages),
                run_seconds=run_s,
            )
        except (RuntimeError, ValueError, OSError) as error:
            raise ToolFailure(self.tools.redact(f"the PLC run failed: {error}")) from None

    def versions(self, compiled: Compiled) -> dict[str, str]:
        found = installation_versions(self.tools.codesys35)
        generator = code_generator(compiled.output)
        if generator:
            found["c4cli_code_generator"] = generator
        return found


def tool_backend(project: CodesysProject) -> Backend:  # pragma: no cover - the real tools
    """The runner's backend factory: the real tools, configured from this process's environment."""
    return ToolBackend(project, os.environ)


def run_logged(
    command: list[str],
    log: Path,
    what: str,
    timeout_s: float,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> None:
    """Run a tool command and write its output to ``log``; any failure is a :class:`ToolFailure`.

    Failures: the command exits non-zero, cannot be started (``OSError``) or runs past
    ``timeout_s`` (``TimeoutExpired``).
    """
    try:
        completed = run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        raise ToolFailure(f"{what} did not finish within {timeout_s:.0f} s") from None
    except OSError as error:
        raise ToolFailure(f"{what} could not be started: {error}") from None
    log.write_text(completed.stdout + completed.stderr, encoding="utf-8")
    if completed.returncode != 0:
        raise ToolFailure(f"{what} failed ({completed.returncode}); see {log}")


def installation_versions(codesys35: Path) -> dict[str, str]:
    """The CODESYS 3.5 version and profile, read from the installation's folder layout.

    For ``<install>\\CODESYS\\Common\\CODESYS.exe`` the version is the name of ``<install>`` and
    the profile is the only ``*.profile.xml`` in ``<install>\\CODESYS\\Profiles`` (none or several:
    no profile). A path too short for that layout gives what it can (``C:\\CODESYS.exe``: ``{}``).
    """
    found: dict[str, str] = {}
    parents = codesys35.parents
    if len(parents) > 2 and parents[2].name:
        found["codesys35"] = parents[2].name
    if len(parents) > 1:
        profiles = sorted(
            p.name.removesuffix(".profile.xml")
            for p in (parents[1] / "Profiles").glob("*.profile.xml")
        )
        if len(profiles) == 1:
            found["codesys35_profile"] = profiles[0]
    return found
