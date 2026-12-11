"""
CoUnit test result parser for xUnit XML format.

Copied (plan §9.0, copy-first) from the old tool, ``adapters/result_parser.py`` at the commit
pinned in ``docs/reference-pins.md``. Changes:

* imports and names; trailing whitespace removed;
* the outcome enum is local (mt4plc's ``MutantStatus`` has no ``error``);
* mutant ids are mt4plc's (``m_`` plus 8 hex digits), and a suite instance belongs to one target
  of the run (approved multi-target change, plan §3.3a): the baseline suite of target ``k`` is
  ``fbTestSuiteReal_T<k>``, the suite of mutant ``<id>`` for target ``k`` is
  ``fbTestSuiteMutant_<id>_T<k>``. Results are keyed by ``(mutant id, k)``;
* the baseline check is per target: :class:`CoUnitBaselineFailure` lists the failed tests of each
  target, and ``check_baseline=False`` returns the mutant outcomes without it;
* checkpoint 3 (no change of behaviour): the namespace strip of a tag is one helper,
  ``_local_name``, written with ``rpartition`` (``tag.rsplit("}", 1)[-1]`` had mutants that no
  input can tell apart, and a pragma would have hidden killable ones with them).
"""

import re
import xml.etree.ElementTree as ET
from enum import StrEnum


def _local_name(tag: str) -> str:
    """An element's tag without its ``{namespace}`` prefix."""
    return tag.rpartition("}")[2]


class MutantStatus(StrEnum):
    """Outcome of one mutant suite: all tests passed, a test failed, or a test errored."""

    LIVE = "live"
    DEAD = "dead"
    ERROR = "error"


_MUTANT_SUITE = re.compile(r"fbTestSuiteMutant_(m_[0-9a-f]{8})_T([0-9]+)(?![0-9A-Za-z_])")
_BASELINE_SUITE = re.compile(r"fbTestSuiteReal_T([0-9]+)(?![0-9A-Za-z_])")


class CoUnitBaselineFailure(RuntimeError):
    """Raised when the unmutated test suite contains failed test cases."""

    def __init__(self, failures: dict[int, tuple[str, ...]]) -> None:
        self.failures = failures
        count = sum(len(names) for names in failures.values())
        super().__init__(
            "Original CoUnit test suite failed; mutation results are invalid. "
            f"{count} baseline test(s) failed: "
            + "; ".join(
                f"T{target}: {failure}"
                for target, names in sorted(failures.items())
                for failure in names
            )
        )


class CoUnitResultParser:
    """
    Parses CoUnit test result XML files.

    CoUnit is a unit testing framework for CODESYS that outputs
    test results in xUnit XML format.
    """

    def parse_xunit_report(self, xml_file_path: str) -> dict[tuple[str, int], bool]:
        """
        Parse CoUnit xUnit XML report.

        Args:
            xml_file_path: Path to coUnit_xunit_testresults.xml

        Returns:
            Dictionary mapping (mutant id, target) to test pass/fail status
            (True = tests passed = mutant survived, False = tests failed = mutant killed)
        """
        statuses = self.parse_xunit_statuses(xml_file_path)
        return {
            key: status is MutantStatus.LIVE
            for key, status in statuses.items()
        }

    def parse_xunit_statuses(
        self, xml_file_path: str, check_baseline: bool = True
    ) -> dict[tuple[str, int], MutantStatus]:
        """Parse mutant outcomes after validating the unmutated test suite.

        A failure in ``fbTestSuiteReal`` is a pre-existing test failure, not
        evidence that a mutant was killed.  Rejecting the complete result set
        prevents those failures from contaminating the mutation score.
        """
        root = ET.parse(xml_file_path).getroot()
        if check_baseline:
            baseline_failures = self._baseline_failures(root)
            if baseline_failures:
                raise CoUnitBaselineFailure(baseline_failures)

        results: dict[tuple[str, int], MutantStatus] = {}
        for testcase in root.iter():
            if _local_name(testcase.tag) != "testcase":
                continue
            name = testcase.attrib.get("classname", "")
            match = _MUTANT_SUITE.search(name)
            if match is None:
                continue

            key = (match.group(1).lower(), int(match.group(2)))
            has_error = any(
                _local_name(child.tag) == "error"
                for child in testcase
            )
            failed = has_error or any(
                _local_name(child.tag) == "failure"
                for child in testcase
            )
            outcome = (
                MutantStatus.ERROR
                if has_error
                else MutantStatus.DEAD
                if failed
                else MutantStatus.LIVE
            )

            if key not in results:
                results[key] = outcome
            else:
                previous = results[key]
                if MutantStatus.ERROR in {previous, outcome}:
                    results[key] = MutantStatus.ERROR
                elif MutantStatus.DEAD in {previous, outcome}:
                    results[key] = MutantStatus.DEAD
                else:
                    results[key] = MutantStatus.LIVE
        return results

    def baseline_targets(self, xml_file_path: str) -> set[int]:
        """The targets whose baseline suite appears in the report."""
        root = ET.parse(xml_file_path).getroot()
        found: set[int] = set()
        for testcase in root.iter():
            if _local_name(testcase.tag) != "testcase":
                continue
            match = _BASELINE_SUITE.search(testcase.attrib.get("classname", ""))
            if match is not None:
                found.add(int(match.group(1)))
        return found

    def baseline_failures(self, xml_file_path: str) -> dict[int, tuple[str, ...]]:
        """Failed test names/messages of the real test suite, by target."""
        return self._baseline_failures(ET.parse(xml_file_path).getroot())

    @staticmethod
    def _baseline_failures(root: ET.Element) -> dict[int, tuple[str, ...]]:
        """Return failed test names/messages from the real test suite."""
        failures: dict[int, list[str]] = {}
        for testcase in root.iter():
            if _local_name(testcase.tag) != "testcase":
                continue
            classname = testcase.attrib.get("classname", "")
            match = _BASELINE_SUITE.search(classname)
            if match is None:
                continue
            failed = testcase.find("./failure") is not None
            errored = testcase.find("./error") is not None
            if not (failed or errored):
                continue
            name = testcase.attrib.get("name", "<unnamed test>")
            detail = testcase.find("./error")
            if detail is None:
                detail = testcase.find("./failure")
            message = detail.attrib.get("message", "") if detail is not None else ""
            failures.setdefault(int(match.group(1)), []).append(
                f"{name}: {message}" if message else name
            )
        return {target: tuple(names) for target, names in failures.items()}
