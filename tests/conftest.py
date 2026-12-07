from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

import pytest

from mt4plc.cli.main import main
from mt4plc.platforms.base import PLATFORMS
from tests.platforms.fake import FAKE

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from mt4plc.platforms.base import Platform


@pytest.fixture
def windows_text_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    r"""Text files opened through ``pathlib`` use the defaults of a Windows machine.

    On Windows a text file opened without ``encoding`` uses the ANSI code page (cp1252 here) and
    one opened for writing without ``newline`` turns ``"\n"`` into ``"\r\n"``. Linux (and the WSL
    mutation clone) uses UTF-8 and no translation, so a missing ``encoding=`` or ``newline=`` in
    the code under test only shows up there if the test runs under these defaults. Binary mode and
    explicit arguments are left alone.
    """
    real_open = Path.open

    def windows_open(
        self: Path,
        mode: str = "r",
        buffering: int = -1,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> IO[Any]:
        if "b" not in mode:
            if encoding in (None, "locale"):  # "locale" is what pathlib passes for None
                encoding = "cp1252"
            if newline is None and any(c in mode for c in "wax"):
                newline = "\r\n"
        return real_open(self, mode, buffering, encoding, errors, newline)

    monkeypatch.setattr(Path, "open", windows_open)


@pytest.fixture
def platforms() -> Mapping[str, Platform]:
    """The release registry plus the test-only fake platform."""
    return {**PLATFORMS, "fake": FAKE}


@dataclass(frozen=True)
class CliResult:
    code: int
    out: str
    err: str

    def json(self) -> Any:
        """stdout as exactly one JSON document."""
        return json.loads(self.out)

    def json_lines(self) -> list[dict[str, object]]:
        """stdout as JSON lines (``--json-events``)."""
        lines = [json.loads(line) for line in self.out.splitlines()]
        assert all(isinstance(line, dict) for line in lines)
        return lines


type Cli = Callable[..., CliResult]


@pytest.fixture
def cli(platforms: Mapping[str, Platform]) -> Cli:
    """Run ``mt4plc`` in-process with the fake platform registered; captures stdout and stderr."""

    def run(*argv: str) -> CliResult:
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), platforms=platforms, stdout=out, stderr=err)
        return CliResult(code, out.getvalue(), err.getvalue())

    return run
