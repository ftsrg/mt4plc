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

from mt4plc.errors import ToolFailure
from mt4plc.model import MutantResult, MutantStatus
from mt4plc.textfile import ENCODING

_SUITE = re.compile(r"(?:^|\.)fbTestSuite(?:Real|Mutant_(m_[0-9a-f]{8}))_T([0-9]+)$")
_MUTANT_OBJECT = re.compile(r"(?i)_H?Mut_(m_[0-9a-f]{8})(?![0-9a-f])")
# c4-cli locations: "<path> (<line>, <column>, length: <n>)" (line 1-based, column 0-based), and
# "Related position <path>". c4-cli wraps its output at WRAP columns: at a blank where it can
# (the blank stays at the end of the line), inside a word longer than a line otherwise.
_POSITION = re.compile(r"(?P<path>\S.*?)\s*\((?P<line>\d+),\s*(?P<col>\d+),\s*length:\s*\d+\)\s*$")
_POSITION_END = re.compile(r"\(\d+,\s*\d+,\s*length:\s*\d+\)\s*$")
_PATH_START = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")
_RELATED = "Related position "
WRAP = 80
MAX_LOCATION_LINES = 12  # a location path of up to about 900 characters
# "Build complete -- <n> errors, <m> warnings": c4-cli's own count.
_SUMMARY = re.compile(r"(?i)Build complete -- (\d+) errors?, (\d+) warnings?")
_NOT_AN_ERROR = "will be reported in future versions"
_CODE_GENERATOR = re.compile(r"Code generator:\s*([^,\s]+),\s*Version=([0-9][0-9.]*[0-9])")
UNNAMED = "?"  # the name of a <testcase> without a name attribute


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
    no_baseline: tuple[str, ...] = field(default=())  # test FBs whose baseline suite has no result


# Why a baseline failed when the report has no suite for it (the run may have ended too early).
NO_BASELINE_RESULT = "no result for the unmutated tests"


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]


def _cases(path: Path) -> dict[tuple[str | None, int], list[tuple[str, bool]]]:
    """(mutant id or None for the baseline, target number) -> [(test name, failed)]."""
    suites: dict[tuple[str | None, int], list[tuple[str, bool]]] = {}
    for case in ET.parse(path).getroot().iter():
        if _local(case.tag) != "testcase":
            continue
        classname = case.attrib.get("classname")
        match = None if classname is None else _SUITE.search(classname)
        if match is None:
            continue
        failed = any(_local(child.tag) in {"failure", "error"} for child in case)
        key = (match.group(1), int(match.group(2)))
        suites.setdefault(key, []).append((case.attrib.get("name", UNNAMED), failed))
    return suites


def evaluate(path: Path, targets: Sequence[RunTarget]) -> Evaluation:
    """Per-target baselines and per-mutant verdicts from the xUnit report at ``path``.

    A baseline passes when its suite has at least one test and none failed. A mutant is ``dead``
    when a test of any evaluating suite fails, ``live`` when all of them ran and passed. A mutant
    one of whose suites is missing from the report gets no verdict and is listed in ``missing``.
    A target whose baseline suite is missing fails its baseline with :data:`NO_BASELINE_RESULT`,
    and its test FB is listed in ``no_baseline`` (in target order).
    """
    suites = _cases(path)
    baseline: dict[str, bool] = {}
    failures: dict[str, tuple[str, ...]] = {}
    no_baseline: list[str] = []
    for number, target in enumerate(targets, start=1):
        cases = suites.get((None, number))
        failed: tuple[str, ...]
        if not cases:
            passed, failed = False, (NO_BASELINE_RESULT,)
            no_baseline.append(target.test_fb)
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
    return Evaluation(
        baseline, failures, results, tuple(sorted(incomplete)), tuple(dict.fromkeys(no_baseline))
    )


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


def _location_end(lines: Sequence[str], start: int) -> int | None:
    """The index after the location that starts at ``lines[start]``, or ``None`` if none does.

    A location starts on a line that begins with a drive (``C:\\``) or ``\\\\`` and takes the
    following lines until the text joined so far ends with ``(<line>, <column>, length: <n>)``.
    No line length is assumed: c4-cli word-wraps, and breaks a word longer than a line anywhere.
    A following line that starts a location of its own (a drive, ``\\\\`` or ``Related
    position``) ends the search: the location started at ``start`` is then not one.
    """
    if not _PATH_START.match(lines[start]):
        return None
    window = lines[start : start + MAX_LOCATION_LINES]
    for count, line in enumerate(window, start=1):
        if count > 1 and (_PATH_START.match(line) or line.startswith(_RELATED)):
            return None
        if _POSITION_END.search("".join(window[:count])):
            return start + count
    return None


def _locations(lines: Sequence[str], start: int) -> tuple[list[str], int]:
    """The locations starting at ``lines[start]`` (each joined to one line), and the next index."""
    found: list[str] = []
    index = start
    while index < len(lines):
        if lines[index].startswith(_RELATED):
            found.append(lines[index])
            index += 1
            continue
        end = _location_end(lines, index)
        if end is None:
            break
        found.append("".join(lines[index:end]))
        index = end
    return found, index


def _continues(line: str, following: str) -> bool:
    """Whether ``following`` is the wrapped rest of ``line`` (its first word did not fit)."""
    first_word = following.partition(" ")[0]
    return len(line.rstrip()) + 1 + len(first_word) > WRAP


def diagnostics(output: str) -> tuple[Diagnostic, ...]:
    """The diagnostics in c4-cli's output: each message directly followed by its locations.

    Lines that no location follows (progress, summaries, versions) are not diagnostics. A location
    may span several lines (:func:`_location_end`); a ``Related position <path>`` line is a
    location too. The message is the line before the first location, joined with the lines before
    it that wrap into it (never reaching back into the previous diagnostic).
    """
    lines = output.splitlines()
    found: list[Diagnostic] = []
    floor = 0  # the first line after the previous diagnostic's locations
    index = 0
    while index < len(lines):
        locations, after = _locations(lines, index)
        if not locations:
            index += 1
            continue
        if index > floor:
            first = index - 1
            while first > floor and _continues(lines[first - 1], lines[first]):
                first -= 1
            message = "".join(lines[first:index]).strip()
            found.append(Diagnostic(message, tuple(locations)))
        floor = index = after
    return tuple(found)


def gate_errors(output: str) -> tuple[dict[str, tuple[str, ...]], tuple[str, ...]]:
    """Mutant id -> its errors, and the errors in no mutant (the c4-cli gate).

    An error belongs to every mutant whose generated object one of its locations points into.
    c4-cli prints no severity on a message line, so a diagnostic is taken as an error unless it
    says it "will be reported in future versions" (a warning, as in the copied classifier). When
    the output has c4-cli's ``Build complete -- <n> errors`` line, the errors read must be exactly
    ``<n>``; otherwise warnings cannot be told from errors and :class:`ToolFailure` is raised, so
    that a warning in code that every mutant copy shares never marks them all ``compile_error``.
    """
    errors = [d for d in diagnostics(output) if _NOT_AN_ERROR not in d.message]
    summary = _SUMMARY.search(output)
    if summary is not None and int(summary.group(1)) != len(errors):
        raise ToolFailure(
            f"c4-cli reported {summary.group(1)} errors and {summary.group(2)} warnings, but "
            f"{len(errors)} messages with a location were read; warnings cannot be told from "
            "errors"
        )
    by_mutant: dict[str, list[str]] = {}
    unmapped: list[str] = []
    for diagnostic in errors:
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
