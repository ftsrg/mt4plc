"""The recorded xUnit report of the first real R6 run against R6's hand-worked verdicts.

The report (``tests/fixtures/codesys_outputs/counit_r6_run_all.xml``, SOURCE.md) is what the virtual
PLC wrote for one run of both targets with every R6 mutant but the compile error. Every expected
value comes from ``tests/fixtures/reference/R6_handmade/expected.toml``, worked out by hand in
phase 0: status, the suites that evaluate a mutant, and the tests that kill it.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from mt4plc.app.mutants import target_mutants
from mt4plc.config import load_config
from mt4plc.model import Mutant, MutantStatus
from mt4plc.platforms.base import PLATFORMS
from mt4plc.platforms.codesys.outcomes import RunTarget, evaluate

FIXTURES = Path(__file__).parents[3] / "fixtures"
R6 = FIXTURES / "reference" / "R6_handmade"
REPORT = FIXTURES / "codesys_outputs" / "counit_r6_run_all.xml"


type Key = tuple[str, str, int, int, str, str]


def _key(pou: str, file: str, line: int, col: int, original: str, replacement: str) -> Key:
    return (pou, file, line, col, original, replacement)


def _setup() -> tuple[list[RunTarget], dict[str, dict[str, Any]]]:
    """The run's targets (mutant ids in generation order) and the expected entry of each id."""
    config = load_config(R6 / "mt4plc.toml", PLATFORMS)
    project = config.platform.open_project(config.project_path, config.settings)
    expected = tomllib.loads((R6 / "expected.toml").read_text(encoding="utf-8"))
    by_key: dict[Key, dict[str, Any]] = {
        _key(e["pou"], e["file"], e["line"], e["col"], e["original"], e["replacement"]): e
        for e in expected["mutant"]
    }

    def entry(m: Mutant) -> dict[str, Any]:
        return by_key[_key(m.pou, m.ref.file, m.line, m.col, m.original, m.replacement)]

    targets: list[RunTarget] = []
    entries: dict[str, dict[str, Any]] = {}
    for target in config.targets:
        assert target.test is not None  # R6 names a test FB for both targets
        ids = []
        for mutant in target_mutants(project, target, config.mutation):
            entries[mutant.id] = entry(mutant)
            if entry(mutant)["status"] != "compile_error":  # removed by the gate, not in the run
                ids.append(mutant.id)
        targets.append(RunTarget(target.test, tuple(ids)))
    return targets, entries


def test_recorded_r6_run_matches_the_hand_worked_verdicts() -> None:
    targets, entries = _setup()
    result = evaluate(REPORT, targets)

    assert result.baseline == {"TS_Valve": True, "TS_Pump": True}
    assert result.missing == ()
    in_run = {i for t in targets for i in t.mutant_ids}
    assert set(result.results) == in_run
    assert len(in_run) == 28  # 29 mutants, one compile error (B9)
    for mutant_id, verdict in result.results.items():
        want = entries[mutant_id]
        assert verdict.status == MutantStatus(want["status"]), want["label"]
        assert sorted(verdict.evaluated_by) == sorted(want["evaluated_by"]), want["label"]
        assert sorted(verdict.killing_tests) == sorted(want["killed_by"]), want["label"]


def test_recorded_r6_run_counts() -> None:
    targets, _ = _setup()
    statuses = [r.status for r in evaluate(REPORT, targets).results.values()]
    # expected.toml [counts]: 22 dead, 6 live (plus the compile error, not in the report)
    assert statuses.count(MutantStatus.DEAD) == 22
    assert statuses.count(MutantStatus.LIVE) == 6
