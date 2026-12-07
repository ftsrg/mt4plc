"""Test plans (plan §3.4): a Koziolek-style CSV, never a test itself.

*Provisional (phase 1).* Only the plain format is read: headerless rows of
``testN, stateK, i|o, fb_name.var, value``, with CSV quoting. The quirks listed in plan §3.4
(``n(x)`` repetition, arrays, scientific notation without a decimal point) arrive in phase 3.
"""

from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Mapping
from dataclasses import dataclass, field

DIRECTIONS = ("i", "o")
ORIGIN_SOURCES = ("llm", "plcverif", "human")


class PlanFormatError(ValueError):
    """The plan text is not a valid test plan."""


@dataclass(frozen=True)
class PlanRow:
    case: str
    state: str
    direction: str
    variable: str
    value: str

    @property
    def fb(self) -> str:
        return self.variable.partition(".")[0]

    @property
    def var(self) -> str:
        return self.variable.partition(".")[2]

    def fields(self) -> tuple[str, str, str, str, str]:
        return (self.case, self.state, self.direction, self.variable, self.value)


@dataclass(frozen=True)
class TestPlan:
    """A test plan for one FB. Its id hashes the normalized rows, not the origin."""

    __test__ = False  # not a pytest test class

    rows: tuple[PlanRow, ...]
    origin: Mapping[str, str] = field(default_factory=lambda: {"source": "human"})

    def __post_init__(self) -> None:
        if not self.rows:
            raise PlanFormatError("a test plan needs at least one row")
        fbs = {row.fb.upper() for row in self.rows}
        if len(fbs) != 1:
            raise PlanFormatError(f"a test plan covers one FB; found {sorted(fbs)}")

    @property
    def id(self) -> str:
        return "sha256:" + hashlib.sha256(write_csv(self.rows).encode("utf-8")).hexdigest()

    @property
    def short_id(self) -> str:
        """The first 8 hex digits of the id (used in rendered test FB names)."""
        return self.id.removeprefix("sha256:")[:8]

    @property
    def target(self) -> str:
        return self.rows[0].fb

    @property
    def cases(self) -> tuple[str, ...]:
        """Plan case names, in order of first appearance."""
        return tuple(dict.fromkeys(row.case for row in self.rows))

    def rows_of(self, case: str) -> tuple[PlanRow, ...]:
        return tuple(row for row in self.rows if row.case == case)


def read_csv(text: str) -> tuple[PlanRow, ...]:
    """Parse plan rows. Blank lines are skipped; every field is stripped."""
    rows: list[PlanRow] = []
    for number, record in enumerate(csv.reader(io.StringIO(text)), start=1):
        fields = [f.strip() for f in record]
        if not any(fields):
            continue
        if len(fields) != 5:
            raise PlanFormatError(f"line {number}: expected 5 fields, found {len(fields)}")
        case, state, direction, variable, value = fields
        if direction not in DIRECTIONS:
            raise PlanFormatError(f"line {number}: direction must be 'i' or 'o', not {direction!r}")
        if "." not in variable:
            raise PlanFormatError(f"line {number}: variable {variable!r} is not 'fb_name.var'")
        rows.append(PlanRow(case, state, direction, variable, value))
    return tuple(rows)


def write_csv(rows: tuple[PlanRow, ...]) -> str:
    """Write rows in the same headerless format (LF line endings)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in rows:
        writer.writerow(row.fields())
    return out.getvalue()


def parse_origin(text: str) -> dict[str, str]:
    """``llm:<model>[:<prompt>]``, ``plcverif[:<job>]`` or ``human`` (provisional syntax)."""
    source, _, rest = text.partition(":")
    if source not in ORIGIN_SOURCES:
        raise PlanFormatError(f"origin must start with one of {', '.join(ORIGIN_SOURCES)}")
    origin = {"source": source}
    if source == "llm":
        model, _, prompt = rest.partition(":")
        if not model:
            raise PlanFormatError("an llm origin needs a model: llm:<model>[:<prompt>]")
        origin["model"] = model
        if prompt:
            origin["prompt"] = prompt
    elif source == "plcverif" and rest:
        origin["job"] = rest
    elif source == "human" and rest:
        raise PlanFormatError("a human origin takes no detail")
    return origin


def merge(first: TestPlan, second: TestPlan) -> TestPlan:
    """Rows of ``first``, then the rows of ``second`` not already present (plan §3.4).

    *Provisional:* rows are deduplicated as whole rows; case names are kept as they are.
    """
    if first.target.upper() != second.target.upper():
        raise PlanFormatError(
            f"cannot merge plans for different FBs ({first.target}, {second.target})"
        )
    seen = set(first.rows)
    rows = list(first.rows)
    for row in second.rows:
        if row not in seen:
            seen.add(row)
            rows.append(row)
    return TestPlan(tuple(rows))  # the origin is TestPlan's default, "human" (open question 11)
