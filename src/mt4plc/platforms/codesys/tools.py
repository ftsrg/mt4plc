"""The machine's CODESYS tools and PLC login, from the environment and ``.env`` (plan §3.1).

Keys (``.env.example``): ``MT4PLC_C4CLI`` (c4-cli), ``MT4PLC_CODESYS35`` (the CODESYS 3.5
executable), ``MT4PLC_PLC_SERVICE`` (the CODESYS Control Win service name),
``MT4PLC_PLC_SYSTRAY`` (its systray binary; optional), ``MT4PLC_CODESYS_USER`` and
``MT4PLC_CODESYS_PASSWORD`` (the PLC login; optional, no login is attempted without a user).

The login reaches the Script Engine job only through the environment of the CODESYS child process
(plan §3.3), never through the script text or a job file, and is redacted from every message.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from mt4plc.config.env import Env, redact
from mt4plc.errors import ConfigError

C4CLI = "MT4PLC_C4CLI"
CODESYS35 = "MT4PLC_CODESYS35"
PLC_SERVICE = "MT4PLC_PLC_SERVICE"
PLC_SYSTRAY = "MT4PLC_PLC_SYSTRAY"
USER = "MT4PLC_CODESYS_USER"
PASSWORD = "MT4PLC_CODESYS_PASSWORD"  # pragma: allowlist secret - a variable name


@dataclass(frozen=True)
class CodesysTools:
    """Where the tools are, and the environment the CODESYS 3.5 child process gets."""

    c4cli: Path
    codesys35: Path
    plc_service: str
    plc_systray: Path | None
    child_env: Mapping[str, str] = field(repr=False)
    secrets: tuple[str, ...] = field(repr=False, default=())

    @property
    def login(self) -> bool:
        """Whether the run script logs in with a user (``MT4PLC_CODESYS_USER`` is set)."""
        return bool(self.child_env.get(USER))

    def redact(self, text: str) -> str:
        return redact(text, self.secrets)


def _existing_file(env: Env, key: str, what: str) -> Path:
    path = Path(env.require(key, what))
    if not path.is_file():
        raise ConfigError(f"{what}: {key} names {path}, which is not a file")
    return path


def codesys_tools(env: Env, base: Mapping[str, str]) -> CodesysTools:
    """The tools named in ``env``; ``base`` is the environment the child process starts from.

    Raises :class:`ConfigError` for a missing key or a tool path that is not a file.
    """
    c4cli = _existing_file(env, C4CLI, "c4-cli (CODESYS 4 compiler)")
    codesys35 = _existing_file(env, CODESYS35, "CODESYS 3.5")
    service = env.require(PLC_SERVICE, "the virtual PLC service")
    systray = Path(env[PLC_SYSTRAY]) if env.get(PLC_SYSTRAY) else None
    child = dict(base)
    for key in (USER, PASSWORD):
        child.pop(key, None)
        if env.get(key):
            child[key] = env[key]
    password = env.get(PASSWORD) or ""
    return CodesysTools(
        c4cli=c4cli,
        codesys35=codesys35,
        plc_service=service,
        plc_systray=systray,
        child_env=child,
        secrets=(password,) if password else (),
    )
