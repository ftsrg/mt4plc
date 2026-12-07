from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from mt4plc.app import Services
from mt4plc.model import SourceRef
from mt4plc.mutation import mutant_id
from tests.support import write_project

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from mt4plc.app import Event
    from mt4plc.platforms.base import Platform

NOW = datetime(2026, 12, 7, 10, 0, 0, tzinfo=UTC)
PID = 4242
HOST = "test-host"


@dataclass
class Env:
    config: Path
    services: Services
    events: list[Event] = field(default_factory=list)

    @property
    def root(self) -> Path:
        return self.config.parent


def make_services(platforms: Mapping[str, Platform], events: list[Event]) -> Services:
    return Services(
        platforms=platforms,
        on_event=events.append,
        now=lambda: NOW,
        pid=PID,
        host=HOST,
        is_alive=lambda pid: pid == PID,
    )


@pytest.fixture(autouse=True)
def _windows_files(windows_text_defaults: None) -> None:
    """Every app test runs with a Windows machine's text file defaults (see tests/conftest.py)."""


@pytest.fixture
def env(tmp_path: Path, platforms: Mapping[str, Platform]) -> Env:
    """The two-target sample project (tests/support.py) with injected services."""
    events: list[Event] = []
    return Env(write_project(tmp_path), make_services(platforms, events), events)


CONVEYOR = SourceRef("FB_Conveyor", "conveyor.st")
SCALE = SourceRef("Fn_Scale", "conveyor.st")
PUMP = SourceRef("FB_Pump", "pump.st")

# Mutants of the sample project with the default config (skip_division_mod = true), worked out by
# hand in tests/support.py: (ref, line, col, operator, original, replacement).
LINE10 = [
    (CONVEYOR, 10, 18, "LCR", "AND", "OR"),
    (CONVEYOR, 10, 18, "LCR", "AND", "XOR"),
    (CONVEYOR, 10, 28, "ROR", ">", ">="),
    (CONVEYOR, 10, 28, "ROR", ">", "<="),
]
LINE11 = [(CONVEYOR, 11, 26, "AOR", "+", "-"), (CONVEYOR, 11, 26, "AOR", "+", "*")]
SCALE18 = [(SCALE, 18, 15, "AOR", "*", "+"), (SCALE, 18, 15, "AOR", "*", "-")]
PUMP8 = [(PUMP, 8, 24, "ROR", ">=", ">"), (PUMP, 8, 24, "ROR", ">=", "<")]
PUMP9 = [(PUMP, 9, 17, "AOR", "-", "+"), (PUMP, 9, 17, "AOR", "-", "*")]


def ids(rows: list[tuple[SourceRef, int, int, str, str, str]]) -> list[str]:
    return [mutant_id(*row) for row in rows]
