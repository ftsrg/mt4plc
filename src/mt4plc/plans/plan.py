"""Test plans (plan §3.4): a Koziolek-style CSV, never a test itself.

The format is headerless: one row per line, ``testN, stateK, i|o, fb_name.var, value``.

* ``testN`` is a **plan case**; its rows are consecutive states of one test. ``stateK`` orders
  them (``----`` or ``state0`` for a single state). ``i`` rows set an input, ``o`` rows are the
  expected outputs of that state.
* Fields are separated by commas and stripped; CSV quoting is honoured. A value may contain commas
  without quotes (``[1, 2, 3]``): everything after the fourth comma is the value.
* The value is normalized (:mod:`mt4plc.plans.values`): quotes around it are dropped, ``n(x)``
  repetitions in arrays are expanded, scientific notation without a decimal point gets one.
* PLCverif's counterexample output uses the same format.

Public API (stable; phase 5 builds plans from counterexamples with it):

* :class:`PlanRow` ``(case, state, direction, variable, value)``: one normalized row; building one
  from raw text (an unstripped field, a ``1e5`` value) normalizes it, and raises
  :class:`PlanFormatError` when the direction or the variable is not valid.
* :class:`TestPlan` ``(rows, origin)``: ``id`` (hash of the normalized rows, ``sha256:<hex>``),
  ``short_id``, ``target`` (the FB), ``cases``, ``rows_of(case)``; ``origin`` is a string map:
  ``{"source": "llm"|"plcverif"|"human"|"merge", ...}`` (see :func:`parse_origin`).
* :func:`read_csv` / :func:`write_csv`: text <-> rows; ``read_csv(write_csv(rows)) == rows`` for
  normalized rows.
* :func:`merge`: the plans' test cases without the duplicates (see there).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from mt4plc.plans.errors import PlanFormatError
from mt4plc.plans.values import normalize_value

DIRECTIONS = ("i", "o")
ORIGIN_SOURCES = ("llm", "plcverif", "human", "merge")
PLAN_ID = re.compile(r"sha256:[0-9a-f]{64}")
FIELDS = 5

__all__ = [
    "DIRECTIONS",
    "ORIGIN_SOURCES",
    "PlanFormatError",
    "PlanRow",
    "TestPlan",
    "merge",
    "origin_text",
    "parse_origin",
    "read_csv",
    "write_csv",
]


@dataclass(frozen=True)
class PlanRow:
    case: str
    state: str
    direction: str
    variable: str
    value: str

    def __post_init__(self) -> None:
        # Normalizing is idempotent, so rows read back from a file stay as they are.
        set_ = object.__setattr__
        set_(self, "case", self.case.strip())
        set_(self, "state", self.state.strip())
        set_(self, "direction", self.direction.strip())
        set_(self, "variable", self.variable.strip())
        if not self.case:
            raise PlanFormatError("the test case name is empty")
        if self.direction not in DIRECTIONS:
            raise PlanFormatError(f"direction must be 'i' or 'o', not {self.direction!r}")
        fb, dot, var = self.variable.partition(".")
        if not (fb.strip() and dot and var.strip()):
            raise PlanFormatError(f"variable {self.variable!r} is not 'fb_name.var'")
        value = normalize_value(self.value)
        if not value:
            raise PlanFormatError(f"{self.variable}: the value is empty")
        set_(self, "value", value)

    @property
    def fb(self) -> str:
        return self.variable.partition(".")[0]

    @property
    def var(self) -> str:
        return self.variable.partition(".")[2]

    def fields(self) -> tuple[str, str, str, str, str]:
        return (self.case, self.state, self.direction, self.variable, self.value)

    def body(self) -> tuple[str, str, str, str]:
        """Every column except the case name (what ``merge`` compares)."""
        return (self.state, self.direction, self.variable, self.value)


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
    """Parse plan rows. Blank lines are skipped; every field is stripped; values are normalized.

    A row has at least five fields; the fifth and any after it are the value, joined by commas
    (an unquoted array such as ``[1, 2, 3]``).
    """
    rows: list[PlanRow] = []
    reader = csv.reader(io.StringIO(text.removeprefix("﻿")))
    for record in reader:
        if not any(f.strip() for f in record):
            continue
        if len(record) < FIELDS:
            raise PlanFormatError(f"line {reader.line_num}: expected 5 fields, found {len(record)}")
        case, state, direction, variable = record[:4]
        try:
            rows.append(PlanRow(case, state, direction, variable, ",".join(record[4:])))
        except PlanFormatError as error:
            raise PlanFormatError(f"line {reader.line_num}: {error}") from None
    return tuple(rows)


def write_csv(rows: Sequence[PlanRow]) -> str:
    """Write rows in the same headerless format (LF line endings)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for row in rows:
        writer.writerow(row.fields())
    return out.getvalue()


def parse_origin(text: str) -> dict[str, str]:
    """``llm:<model>[:<prompt>]``, ``plcverif[:<job>]``, ``human`` or ``merge:<id>,<id>...``.

    *Provisional syntax* (TODO.md). ``merge`` names the ids of the plans that were merged.
    """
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
    elif source == "merge":
        ids = rest.split(",")
        if not all(PLAN_ID.fullmatch(i) for i in ids):
            raise PlanFormatError("a merge origin lists plan ids: merge:sha256:<hex>,sha256:<hex>")
        origin["plans"] = rest
    return origin


def origin_text(origin: Mapping[str, str]) -> str:
    """The text :func:`parse_origin` reads back into ``origin`` (for the origins it can produce)."""
    parts = [origin["source"]]
    if origin["source"] == "llm":
        parts.append(origin["model"])
        if "prompt" in origin:
            parts.append(origin["prompt"])
    elif origin["source"] == "plcverif" and "job" in origin:
        parts.append(origin["job"])
    elif origin["source"] == "merge":
        parts.append(origin["plans"])
    return ":".join(parts)


def _fresh_case(case: str, taken: set[str]) -> str:
    """``case`` with its trailing number swapped for the smallest free one (``test0``: ``test2``)"""
    stem = case.rstrip("0123456789")
    number = 0
    while f"{stem}{number}" in taken:
        number += 1
    return f"{stem}{number}"


def merge(first: TestPlan, second: TestPlan, *more: TestPlan) -> TestPlan:
    """The test cases of the plans, in order, without the duplicate ones (plan §3.4).

    A test case is a group of rows (the rows of one ``testN``, in file order). A case is dropped
    when an earlier case has the same rows in the same order, identical in every column except the
    case name (author decision, TODO.md). A case whose name is already taken by a different case is
    renamed (:func:`_fresh_case`), so the merged plan has unique case names.

    The origin records the ids of the merged plans (``{"source": "merge", "plans": "<id>,<id>"}``).
    All plans must be for the same FB (names compared case-insensitively).
    """
    plans = (first, second, *more)
    for plan in plans[1:]:
        if first.target.upper() != plan.target.upper():
            raise PlanFormatError(
                f"cannot merge plans for different FBs ({first.target}, {plan.target})"
            )
    seen: set[tuple[tuple[str, str, str, str], ...]] = set()
    names: set[str] = set()
    # Every input name is reserved, so a renamed case never takes the name of a later case that
    # keeps its own: the names of kept cases stay stable.
    reserved = {case for plan in plans for case in plan.cases}
    rows: list[PlanRow] = []
    for plan in plans:
        for case in plan.cases:
            group = plan.rows_of(case)
            key = tuple(row.body() for row in group)
            if key in seen:
                continue
            seen.add(key)
            name = case if case not in names else _fresh_case(case, names | reserved)
            names.add(name)
            rows.extend(PlanRow(name, *row.body()) for row in group)
    ids = ",".join(dict.fromkeys(plan.id for plan in plans))
    return TestPlan(tuple(rows), origin={"source": "merge", "plans": ids})
