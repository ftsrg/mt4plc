from __future__ import annotations

import io
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest

from mt4plc.cli.main import main
from mt4plc.platforms.base import PLATFORMS
from tests.platforms.fake import FAKE

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from mt4plc.platforms.base import Platform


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
