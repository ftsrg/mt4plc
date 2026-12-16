"""Per-package gates for `nox` (plan §6.2, §6.3). Standard library only.

``python tools/gates.py coverage <coverage.json> --min 95 <package> ...``
    Branch coverage per package from coverage.py's JSON report: (covered lines + covered
    branches) / (statements + branches), the measure coverage.py reports with ``--cov-branch``.
    A package with no measured code passes and is shown as ``no code``.

``python tools/gates.py mutation <results.txt> --min 85 [<package> ...]``
    Mutation score per package from ``mutmut results --all true``. Detected: killed, timeout,
    segfault. Not detected: survived, no tests, suspicious. Skipped mutants are not scored.
    *Provisional:* timeouts count as detected (a mutant that hangs the tests is noticed).
    A mutant left ``not checked`` means the run is incomplete, and the gate fails.
    Without packages, every package with mutants is gated.

``python tools/gates.py patterns <package> ...``
    The mutmut name patterns of the packages, one per line (``tools/mutate_wsl.sh`` passes them to
    ``mutmut run``).

``python tools/gates.py fresh-stats <mutants dir>``
    Makes the next ``mutmut run`` collect fresh stats (which tests reach which function) while
    the cached mutant results stay (author, checkpoint 6, 2026-12-12; provisional, TODO.md "Fresh
    mutmut stats"). ``tools/mutate_wsl.sh`` calls it before each run. See :func:`fresh_stats`.

The package ``core`` is the top-level modules of ``mt4plc`` listed in ``CORE_MODULES``
(``textfile.py``, ``errors.py``): the coverage and the mutation gate treat them as one package.

Exit code 1 when a gate fails, 0 otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DETECTED = frozenset({"killed", "timeout", "segfault"})
UNDETECTED = frozenset({"survived", "no tests", "suspicious"})
NOT_SCORED = frozenset({"skipped"})
INCOMPLETE = "not checked"
# The top-level modules of src/mt4plc that are covered and mutated, as the package "core". Not in
# the list: __init__.py and __main__.py (no code inside functions), sysinfo.py (not mutated, see
# do_not_mutate in pyproject.toml). tests/tools/test_gates.py checks the list against the folder.
CORE = "core"
CORE_MODULES = ("errors", "textfile")
RESULT_LINE = re.compile(r"^\s*(?P<name>mt4plc\.\S+__mutmut_\d+):\s*(?P<status>.+?)\s*$")


# ====================================================================== coverage


@dataclass
class Coverage:
    statements: int = 0
    covered_lines: int = 0
    branches: int = 0
    covered_branches: int = 0

    @property
    def percent(self) -> float | None:
        total = self.statements + self.branches
        if total == 0:
            return None
        return 100.0 * (self.covered_lines + self.covered_branches) / total


def _group(name: str) -> str:
    """``errors`` -> ``core`` (a top-level module of the list); a package or other module as is."""
    return CORE if name in CORE_MODULES else name


def package_of_file(path: str) -> str | None:
    """``src/mt4plc/app/run.py`` -> ``app``; ``src/mt4plc/errors.py`` -> ``core``."""
    parts = path.replace("\\", "/").split("/")
    if "mt4plc" not in parts:
        return None
    last = len(parts) - 1 - parts[::-1].index("mt4plc")  # the package, not a folder above it
    rest = parts[last + 1 :]
    return _group(rest[0].removesuffix(".py")) if rest else None


def coverage_by_package(report: Mapping[str, Any]) -> dict[str, Coverage]:
    files = report.get("files")
    if not isinstance(files, dict):
        raise ValueError("not a coverage.py JSON report: no 'files'")
    result: dict[str, Coverage] = {}
    for path, data in files.items():
        package = package_of_file(path)
        if package is None:
            continue
        summary = data["summary"]
        cov = result.setdefault(package, Coverage())
        cov.statements += summary["num_statements"]
        cov.covered_lines += summary["covered_lines"]
        cov.branches += summary.get("num_branches", 0)
        cov.covered_branches += summary.get("covered_branches", 0)
    return result


def coverage_gate(report: Mapping[str, Any], packages: list[str], minimum: float) -> list[str]:
    """Report lines; a line starting with ``FAIL`` fails the gate."""
    found = coverage_by_package(report)
    lines = []
    for package in packages:
        percent = found.get(package, Coverage()).percent
        if percent is None:
            lines.append(f"ok    {package:<10} no code")
        elif percent < minimum:
            lines.append(f"FAIL  {package:<10} {percent:6.2f} % < {minimum:g} %")
        else:
            lines.append(f"ok    {package:<10} {percent:6.2f} %")
    return lines


# ====================================================================== mutation


@dataclass
class Mutation:
    counts: Counter[str] = field(default_factory=Counter)
    survivors: list[str] = field(default_factory=list)

    @property
    def detected(self) -> int:
        return sum(self.counts[s] for s in DETECTED)

    @property
    def scored(self) -> int:
        return self.detected + sum(self.counts[s] for s in UNDETECTED)

    @property
    def percent(self) -> float | None:
        return 100.0 * self.detected / self.scored if self.scored else None


def package_of_mutant(name: str) -> str:
    """``mt4plc.app.a.x_f__mutmut_1`` -> ``app``; ``mt4plc.errors.x_g__mutmut_1`` -> ``core``."""
    return _group(name.split(".")[1])


def mutmut_patterns(packages: list[str]) -> list[str]:
    """The ``mutmut run`` name patterns of the packages: ``app`` -> ``mt4plc.app.*``."""
    modules = [m for package in packages for m in (CORE_MODULES if package == CORE else (package,))]
    return [f"mt4plc.{module}.*" for module in modules]


def parse_results(text: str) -> dict[str, Mutation]:
    result: dict[str, Mutation] = {}
    for line in text.splitlines():
        match = RESULT_LINE.match(line)
        if match is None:
            continue
        name, status = match.group("name"), match.group("status")
        known = DETECTED | UNDETECTED | NOT_SCORED | {INCOMPLETE}
        if status not in known:
            raise ValueError(f"unknown mutmut status {status!r} for {name}")
        entry = result.setdefault(package_of_mutant(name), Mutation())
        entry.counts[status] += 1
        if status in UNDETECTED:
            entry.survivors.append(f"{name}: {status}")
    return result


def suspicious_mutants(text: str) -> list[str]:
    """Names of the mutants a ``mutmut results`` listing reports as ``suspicious`` (to be rerun)."""
    names = []
    for line in text.splitlines():
        match = RESULT_LINE.match(line)
        if match is not None and match.group("status") == "suspicious":
            names.append(match.group("name"))
    return names


def mutation_gate(text: str, packages: list[str], minimum: float) -> list[str]:
    found = parse_results(text)
    lines = []
    for package in packages or sorted(found):
        entry = found.get(package, Mutation())
        percent = entry.percent
        counts = ", ".join(f"{k} {v}" for k, v in sorted(entry.counts.items()))
        if entry.counts[INCOMPLETE]:
            lines.append(f"FAIL  {package:<10} incomplete run ({counts})")
        elif percent is None:
            lines.append(f"ok    {package:<10} no mutants")
        elif percent < minimum:
            lines.append(f"FAIL  {package:<10} {percent:6.2f} % < {minimum:g} % ({counts})")
        else:
            lines.append(f"ok    {package:<10} {percent:6.2f} % ({counts})")
        lines.extend(f"      survivor {s}" for s in entry.survivors)
    return lines


# ====================================================================== mutmut stats

STATS_FILE = "mutmut-stats.json"
PREVIOUS_SUFFIX = ".prev"
DURATIONS = "duration_by_test"


def fresh_stats(mutants_dir: Path) -> str:
    """Make the next ``mutmut run`` trace every test again; returns a line for the log.

    Copies ``<mutants dir>/mutmut-stats.json`` to ``mutmut-stats.json.prev`` (byte for byte,
    replacing the previous copy), then empties its ``duration_by_test`` and keeps every other key.

    Why not move the file aside (provisional, TODO.md "Fresh mutmut stats"): mutmut 3.10 lists
    the tests it has stats for as the keys of ``duration_by_test``
    (``runners/harness.collected_test_names``), so with none listed every test is new and is
    traced again (``collect_or_load_stats``, incremental path). That path still resets the
    cached verdicts that test and config changes may have made wrong
    (``_forget_tests_in_changed_files``, ``_reset_results_for_test_changes``,
    ``_apply_config_change_invalidation``). Without the file, mutmut takes its full-run path,
    which skips all three and keeps every cached verdict: a kill by a test since removed would
    still count.

    No stats file yet: nothing to do (mutmut collects them in full). A file that is not a JSON
    object with ``duration_by_test`` raises ``ValueError`` and is left as it is.
    """
    stats = mutants_dir / STATS_FILE
    if not stats.is_file():
        return f"fresh-stats: no {STATS_FILE} yet; mutmut collects the stats in full"
    raw = stats.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get(DURATIONS), dict):
        raise ValueError(f"{stats}: no {DURATIONS!r} object; not the mutmut 3.10 stats format")
    traced = len(data[DURATIONS])
    (mutants_dir / (STATS_FILE + PREVIOUS_SUFFIX)).write_bytes(raw)
    data[DURATIONS] = {}
    stats.write_text(json.dumps(data), encoding="utf-8", newline="\n")
    return (
        f"fresh-stats: {traced} tests forgotten; mutmut traces every test again "
        f"(previous stats in {STATS_FILE}{PREVIOUS_SUFFIX})"
    )


# ====================================================================== entry point


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments[:1] == ["fresh-stats"] and len(arguments) == 2:
        print(fresh_stats(Path(arguments[1])))
        return 0
    if arguments[:1] == ["patterns"]:
        for pattern in mutmut_patterns(arguments[1:]):
            print(pattern)
        return 0
    parser = argparse.ArgumentParser(prog="gates")
    parser.add_argument("gate", choices=["coverage", "mutation", "suspicious"])
    parser.add_argument("report", type=Path)
    parser.add_argument("--min", type=float, dest="minimum")
    parser.add_argument("packages", nargs="*")
    # Intermixed: the packages may follow --min on every 3.12.x (3.12.3 in WSL needs it).
    args = parser.parse_intermixed_args(arguments)
    text = args.report.read_text(encoding="utf-8")
    if args.gate == "suspicious":
        # Names only, one per line, for `mutmut run` (tools/mutate_wsl.sh).
        for name in suspicious_mutants(text):
            print(name)
        return 0
    if args.minimum is None:
        parser.error(f"{args.gate}: --min is required")
    if args.gate == "coverage":
        if not args.packages:
            parser.error("coverage: name the packages to gate")
        lines = coverage_gate(json.loads(text), args.packages, args.minimum)
        title = f"branch coverage per package (gate {args.minimum:g} %)"
    else:
        lines = mutation_gate(text, args.packages, args.minimum)
        title = f"mutation score per package (gate {args.minimum:g} %)"
    print(title)
    for line in lines:
        print(line)
    failed = any(line.startswith("FAIL") for line in lines)
    print("gate FAILED" if failed else "gate passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
