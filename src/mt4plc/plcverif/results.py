"""Parsing PLCverif counterexamples into mutation-test input traces.

Copied (plan §9.0) from the old tool, ``src/plcmutation/adapters/plcverif_results.py`` at the pin
in ``docs/reference-pins.md``. Changes: ``write_csv`` is gone (plans are written by
``mt4plc.plans``; counterexamples become :class:`mt4plc.plans.TestPlan` objects in
:mod:`mt4plc.plcverif.analyse`), and ``merge_csv_files`` became :func:`merge_traces`, the same
merge on rows in memory instead of CSV files. The unused ``pou_name`` arguments are kept. The
contract is ``docs/contracts/plcverif.results.md``.

Phase 5b simplifications (no behaviour change; they remove equivalent mutants P1 to P4 of the
phase 5 triage): the result pattern is written in lower case with an inline ``(?i)`` instead of
``re.IGNORECASE``; the state check reads ``not beginnings or len(beginnings) != len(endings)``;
the variable name is ``rpartition(".")[2]``; ``parse_counterexample_file`` no longer passes its
unused ``pou_name`` on.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

from mt4plc.textfile import ENCODING


class PlcverifResultError(ValueError):
    """Raised when a PLCverif counterexample cannot be mapped to test rows."""


def parse_verification_result(html: str) -> str:
    """Return PLCverif's normalized verification result."""
    match = re.search(r"(?i)<td[^>]*>\s*result:\s*</td>\s*<td[^>]*>\s*<b>\s*([^<]+)", html)
    if match is None:
        raise PlcverifResultError("PLCverif report is missing its verification result")
    result = " ".join(match.group(1).split()).casefold()
    if result not in {"satisfied", "violated", "unknown"}:
        raise PlcverifResultError(f"Unsupported PLCverif verification result: {result}")
    return result


@dataclass(frozen=True)
class CounterexampleRow:
    """One variable value at one counterexample state."""

    test_name: str
    state_name: str
    direction: str
    variable: str
    value: str

    def as_csv_row(self) -> tuple[str, str, str, str, str]:
        return (
            self.test_name,
            self.state_name,
            self.direction,
            self.variable,
            self.value,
        )


class _TableParser(HTMLParser):
    """Collect HTML table rows while retaining cell text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._row is not None and self._cell is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_counterexample_html(
    html: str,
    *,
    test_name: str,
    pou_name: str | None = None,
    sut_name: str = "sut",
) -> tuple[CounterexampleRow, ...]:
    """Parse PLCverif's counterexample table into headerless CSV records."""
    if not test_name.strip():
        raise ValueError("Counterexample test name must not be empty")

    parser = _TableParser()
    parser.feed(html)
    header_index = next(
        (
            index
            for index, row in enumerate(parser.rows)
            if len(row) >= 3 and row[1].casefold() == "variable"
        ),
        None,
    )
    if header_index is None:
        raise PlcverifResultError("PLCverif counterexample table is missing its header")

    header = parser.rows[header_index]
    cycle_columns = [
        (index, "i")
        for index, cell in enumerate(header[2:], start=2)
        if cell.casefold().startswith("beginning of cycle")
    ]
    cycle_columns.extend(
        (index, "o")
        for index, cell in enumerate(header[2:], start=2)
        if cell.casefold().startswith("end of cycle")
    )
    cycle_columns.sort()
    beginnings = {
        cycle_number: column
        for cycle_number, (column, _direction) in enumerate(
            item for item in cycle_columns if item[1] == "i"
        )
    }
    endings = {
        cycle_number: column
        for cycle_number, (column, _direction) in enumerate(
            item for item in cycle_columns if item[1] == "o"
        )
    }
    if not beginnings or len(beginnings) != len(endings):
        raise PlcverifResultError("PLCverif counterexample table has no states")

    records: list[CounterexampleRow] = []
    for row in parser.rows[header_index + 1 :]:
        if len(row) < 3 or row[1].casefold() == "variable":
            continue
        direction = row[0].casefold()
        if not direction.startswith(("input", "output")):
            continue
        variable = row[1].removeprefix("instance.")
        if not variable:
            raise PlcverifResultError("PLCverif counterexample contains an unnamed variable")
        is_original = variable.startswith("original.")
        if direction.startswith("output") and not is_original:
            continue
        variable_name = variable.rpartition(".")[2]
        variable_name = f"{sut_name}.{variable_name}"
        selected_columns = beginnings if direction.startswith("input") else endings
        for state_index, column in selected_columns.items():
            if column >= len(row):
                raise PlcverifResultError(
                    "PLCverif counterexample row has fewer values than its header"
                )
            records.append(
                CounterexampleRow(
                    test_name=test_name,
                    state_name=f"state{state_index}",
                    direction=direction[0],
                    variable=variable_name,
                    value=_normalize_value(row[column]),
                )
            )
    if not records:
        raise PlcverifResultError("PLCverif counterexample table contains no I/O variables")
    return tuple(
        sorted(
            records,
            key=lambda row: (int(row.state_name.removeprefix("state")), row.direction),
        )
    )


def parse_counterexample_file(
    report_path: str | Path,
    *,
    test_name: str,
    pou_name: str | None = None,
    sut_name: str = "sut",
) -> tuple[CounterexampleRow, ...]:
    """Read and parse one PLCverif HTML report."""
    path = Path(report_path)
    if not path.is_file():
        raise FileNotFoundError(f"PLCverif report not found: {path}")
    return parse_counterexample_html(
        path.read_text(encoding=ENCODING),
        test_name=test_name,
        sut_name=sut_name,
    )


def merge_traces(rows: Sequence[CounterexampleRow]) -> tuple[CounterexampleRow, ...]:
    """Merge traces and remove tests with identical complete traces.

    Each test (``test_name``) is one trace. Tests whose sorted ``(state, direction, variable,
    value)`` rows are identical are kept once, named ``mutants_<a>__<b>...`` after all of them
    (a ``mutant-`` prefix is dropped). Formerly ``merge_csv_files``, which read and wrote CSV
    files; this works on rows.
    """
    if not rows:
        raise ValueError("At least one trace row is required")

    by_test: dict[str, list[CounterexampleRow]] = {}
    for row in rows:
        by_test.setdefault(row.test_name, []).append(row)
    unique: dict[tuple[tuple[str, str, str, str], ...], list[CounterexampleRow]] = {}
    names: dict[tuple[tuple[str, str, str, str], ...], list[str]] = {}
    for test_rows in by_test.values():
        signature = tuple(
            (row.state_name, row.direction, row.variable, row.value)
            for row in sorted(test_rows, key=_row_sort_key)
        )
        unique.setdefault(signature, sorted(test_rows, key=_row_sort_key))
        names.setdefault(signature, []).append(test_rows[0].test_name)

    merged: list[CounterexampleRow] = []
    for signature, test_rows in sorted(
        unique.items(),
        key=lambda item: item[1][0].test_name,
    ):
        merged.extend(
            CounterexampleRow(
                test_name="mutants_"
                + "__".join(name.removeprefix("mutant-") for name in names[signature]),
                state_name=row.state_name,
                direction=row.direction,
                variable=row.variable,
                value=row.value,
            )
            for row in test_rows
        )
    return tuple(merged)


def _row_sort_key(row: CounterexampleRow) -> tuple[int, str, str]:
    return (
        int(row.state_name.removeprefix("state")),
        row.direction,
        row.variable,
    )


def _normalize_value(value: str) -> str:
    normalized = value.strip()
    if normalized.casefold() == "true":
        return "TRUE"
    if normalized.casefold() == "false":
        return "FALSE"
    return normalized
