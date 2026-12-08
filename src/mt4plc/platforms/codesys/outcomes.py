"""What the tools report, turned into mt4plc results: per-test verdicts, diagnostics, versions.

* :func:`evaluate` reads the CoUnit xUnit report of one ``MUT_RUNNER`` execution. Target ``k``
  (1-based, the order of the run's suites) has the baseline suite instance
  ``fbTestSuiteReal_T<k>`` and one instance ``fbTestSuiteMutant_<id>_T<k>`` per mutant it
  evaluates (plan §3.3a); CoUnit names a suite ``<device>.Application.MUT_RUNNER.<instance>``.
  A test is a ``<testcase>``; it fails when it has a ``<failure>`` (or an ``<error>``) child.
  Kills are qualified by the evaluating test FB: ``<test FB>.<test case name>`` (plan §3.3a).
* :func:`diagnostics` reads c4-cli's messages and their locations, and :func:`gate_errors` maps
  them to the mutants whose generated objects (``<POU>_Mut_<id>``, ``<helper>_HMut_<id>``) they
  point into. This replaces the copied ``classify_mutant_build_errors`` in the gate: that one
  starts a diagnostic only at a line with a word such as ``error`` or ``not defined``, and c4-cli's
  type errors (``Cannot convert type 'UDINT' to type 'TIME'``, recorded on R4) have none.
* :func:`code_generator` and :func:`inventory` read a version and the object inventory.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from mt4plc.model import MutantResult, MutantStatus
from mt4plc.textfile import ENCODING

_SUITE = re.compile(r"(?:^|\.)fbTestSuite(?:Real|Mutant_(m_[0-9a-f]{8}))_T([0-9]+)$")
_MUTANT_OBJECT = re.compile(r"(?i)_H?Mut_(m_[0-9a-f]{8})(?![0-9a-f])")
# c4-cli locations: "<path> (<line>, <column>, length: <n>)" (line 1-based, column 0-based), and
# "Related position <path>". c4-cli wraps its output at exactly WRAP columns.
_POSITION = re.compile(r"(?P<path>\S.*?) \((?P<line>\d+), (?P<col>\d+), length: \d+\)\s*$")
_RELATED = "Related position "
WRAP = 80
_CODE_GENERATOR = re.compile(r"Code generator:\s*([^,\s]+),\s*Version=([0-9][0-9.]*[0-9])")


@dataclass(frozen=True)
class RunTarget:
    """One target of a run: its test FB and the mutants it evaluates, in ``MUT_RUNNER`` order."""

    test_fb: str
    mutant_ids: tuple[str, ...]


@dataclass(frozen=True)
class Evaluation:
    baseline: dict[str, bool]  # test FB -> its unmutated suite passed
    failures: dict[str, tuple[str, ...]]  # test FB -> failed baseline tests, or why there is none
    results: dict[str, MutantResult]  # mutant id -> verdict
    missing: tuple[str, ...] = field(default=())  # mutants with no complete result


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _cases(path: Path) -> dict[tuple[str | None, int], list[tuple[str, bool]]]:
    """(mutant id or None for the baseline, target number) -> [(test name, failed)]."""
    suites: dict[tuple[str | None, int], list[tuple[str, bool]]] = {}
    for case in ET.parse(path).getroot().iter():
        if _local(case.tag) != "testcase":
            continue
        match = _SUITE.search(case.attrib.get("classname", ""))
        if match is None:
            continue
        failed = any(_local(child.tag) in {"failure", "error"} for child in case)
        key = (match.group(1), int(match.group(2)))
        suites.setdefault(key, []).append((case.attrib.get("name", "?"), failed))
    return suites


def evaluate(path: Path, targets: Sequence[RunTarget]) -> Evaluation:
    """Per-target baselines and per-mutant verdicts from the xUnit report at ``path``.

    A baseline passes when its suite has at least one test and none failed. A mutant is ``dead``
    when a test of any evaluating suite fails, ``live`` when all of them ran and passed. A mutant
    one of whose suites is missing from the report gets no verdict and is listed in ``missing``.
    """
    suites = _cases(path)
    baseline: dict[str, bool] = {}
    failures: dict[str, tuple[str, ...]] = {}
    for number, target in enumerate(targets, start=1):
        cases = suites.get((None, number))
        failed: tuple[str, ...]
        if not cases:
            passed, failed = False, ("no result for the unmutated tests",)
        else:
            failed = tuple(name for name, bad in cases if bad)
            passed = not failed
        baseline[target.test_fb] = baseline.get(target.test_fb, True) and passed
        failures[target.test_fb] = failures.get(target.test_fb, ()) + failed

    evaluated: dict[str, list[str]] = {}
    kills: dict[str, list[str]] = {}
    incomplete: set[str] = set()
    for number, target in enumerate(targets, start=1):
        for mutant_id in target.mutant_ids:
            cases = suites.get((mutant_id, number))
            if not cases:
                incomplete.add(mutant_id)
                continue
            evaluated.setdefault(mutant_id, []).append(target.test_fb)
            kills.setdefault(mutant_id, []).extend(
                f"{target.test_fb}.{name}" for name, bad in cases if bad
            )
    results: dict[str, MutantResult] = {}
    for mutant_id, by in evaluated.items():
        if mutant_id in incomplete:
            continue
        killing = tuple(kills[mutant_id])
        status = MutantStatus.DEAD if killing else MutantStatus.LIVE
        results[mutant_id] = MutantResult(status, tuple(by), killing)
    return Evaluation(baseline, failures, results, tuple(sorted(incomplete)))


@dataclass(frozen=True)
class Diagnostic:
    """One c4-cli message with its locations (``<path> (<line>, <column>, length: <n>)``)."""

    message: str
    locations: tuple[str, ...]

    @property
    def mutant_ids(self) -> frozenset[str]:
        """The mutants whose generated objects (``..._Mut_<id>``) the locations point into."""
        return frozenset(
            match.group(1).lower()
            for location in self.locations
            for match in _MUTANT_OBJECT.finditer(location)
        )

    def __str__(self) -> str:
        where = _POSITION.search(self.locations[0]) if self.locations else None
        if where is None:
            return self.message
        name = re.split(r"[\\/]", where.group("path"))[-1]
        return f"{name} line {where.group('line')}: {self.message}"


def _logical_lines(output: str) -> list[str]:
    """c4-cli's lines with its wrapping undone (it wraps at exactly ``WRAP`` columns)."""
    lines: list[str] = []
    previous = 0
    for raw in output.splitlines():
        if lines and previous == WRAP:
            lines[-1] += raw
        else:
            lines.append(raw)
        previous = len(raw)
    return lines


def _is_location(line: str) -> bool:
    return bool(_POSITION.search(line)) or line.startswith(_RELATED)


def diagnostics(output: str) -> tuple[Diagnostic, ...]:
    """The diagnostics in c4-cli's output: each message line directly followed by locations.

    Lines that no location follows (progress, summaries, versions) are not diagnostics.
    """
    lines = _logical_lines(output)
    found: list[Diagnostic] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        follow = index + 1
        while follow < len(lines) and _is_location(lines[follow]):
            follow += 1
        if follow > index + 1 and not _is_location(line):
            found.append(Diagnostic(line.strip(), tuple(lines[index + 1 : follow])))
            index = follow
        else:
            index += 1
    return tuple(found)


def gate_errors(output: str) -> tuple[dict[str, tuple[str, ...]], tuple[str, ...]]:
    """Mutant id -> its diagnostics, and the diagnostics in no mutant (the c4-cli gate).

    A diagnostic belongs to every mutant whose generated object one of its locations points into.
    """
    by_mutant: dict[str, list[str]] = {}
    unmapped: list[str] = []
    for diagnostic in diagnostics(output):
        ids = diagnostic.mutant_ids
        if not ids:
            unmapped.append(str(diagnostic))
        for mutant_id in sorted(ids):
            messages = by_mutant.setdefault(mutant_id, [])
            if diagnostic.message not in messages:
                messages.append(diagnostic.message)
    return {k: tuple(v) for k, v in by_mutant.items()}, tuple(unmapped)


def code_generator(output: str) -> str | None:
    """``"<code generator> <version>"`` from c4-cli's output, if it says."""
    match = _CODE_GENERATOR.search(re.sub(r"\s*\n\s*", " ", output))
    return f"{match.group(1)} {match.group(2)}" if match else None


def inventory(path: Path) -> tuple[str, ...]:
    """The object names in an inventory file (one per line, as the build script writes them)."""
    names = (line.strip() for line in path.read_text(encoding=ENCODING).splitlines())
    return tuple(dict.fromkeys(name for name in names if name))
