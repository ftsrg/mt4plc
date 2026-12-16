"""Errors that end a command, each with its exit code (plan §3.6).

Exit codes: 0 ok; 2 usage/config; 3 invalid baseline; 4 tool failure; 5 platform not supported yet.
"""

from __future__ import annotations

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_BASELINE = 3
EXIT_TOOL = 4
EXIT_PLATFORM_NOT_SUPPORTED = 5


class Mt4plcError(Exception):
    """Base class: a command stops with ``str(error)`` as its message and ``exit_code``."""

    exit_code: int = EXIT_USAGE


class UsageError(Mt4plcError):
    """The command was used wrongly, or its preconditions are not met."""

    exit_code = EXIT_USAGE


class ConfigError(Mt4plcError):
    """``mt4plc.toml`` is invalid, or names objects the project does not have."""

    exit_code = EXIT_USAGE


class PlatformNotSupported(Mt4plcError):
    """The platform is recognised but not supported in this release (``matiec`` in release 1).

    Also: the project holds objects of a kind the platform does not support (phase 4b; a CODESYS
    project with an object of unknown kind).
    """

    exit_code = EXIT_PLATFORM_NOT_SUPPORTED


class BaselineFailed(Mt4plcError):
    """The unmutated tests did not pass, so the results cannot be trusted."""

    exit_code = EXIT_BASELINE


class ToolFailure(Mt4plcError):
    """An external tool (or the platform behind it) failed or is unavailable."""

    exit_code = EXIT_TOOL
