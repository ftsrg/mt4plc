from __future__ import annotations

from mt4plc.model import Mutant, MutantStatus, Position, SourceRef
from mt4plc.model.mutant import RUN_STATUSES


def test_status_values_are_the_cli_spellings() -> None:
    # plan §3.3a: --status live|dead|stale|never-run|compile_error|...
    assert [s.value for s in MutantStatus] == [
        "never-run",
        "live",
        "dead",
        "compile_error",
        "equivalent",
        "excluded",
        "obsolete",  # provisional (review finding 7)
    ]


def test_run_statuses() -> None:
    assert {MutantStatus.LIVE, MutantStatus.DEAD, MutantStatus.COMPILE_ERROR} == RUN_STATUSES


def test_mutant_pou_and_position() -> None:
    mutant = Mutant("m_1", SourceRef("FB_A", "a.st", "Open"), 12, 9, "ROR", ">", ">=")
    assert mutant.pou == "FB_A"
    assert mutant.position == Position(12, 9)
    assert mutant.excluded is None
