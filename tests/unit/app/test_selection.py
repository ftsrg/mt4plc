"""app/selection.py: filters combine with AND; no filter selects everything (plan §3.3a)."""

from __future__ import annotations

import pytest

from mt4plc.app.selection import STATUS_VALUES, Selection, owners_of, read_ids
from mt4plc.config import Target
from mt4plc.model import Mutant, MutantStatus, SourceRef, Verdict
from tests.support import exact

FB_A = Target("FB_A", ("Fn_Shared",), test="TS_A")
FB_B = Target("FB_B", ("Fn_Shared",), test="TS_B")
TARGETS = (FB_A, FB_B)
SHARED = Mutant("m_1", SourceRef("Fn_Shared", "s.st"), 1, 1, "AOR", "+", "-")
ONLY_A = Mutant("m_2", SourceRef("FB_A", "a.st"), 1, 1, "ROR", ">", ">=")
LIVE = Verdict(MutantStatus.LIVE)
STALE_DEAD = Verdict(MutantStatus.DEAD, stale=True)


def test_status_values() -> None:
    assert STATUS_VALUES == (
        "never-run",
        "live",
        "dead",
        "compile_error",
        "equivalent",
        "excluded",
        "obsolete",
        "stale",
    )


def test_no_filter_selects_everything() -> None:
    selection = Selection()
    assert selection.matches(SHARED, LIVE, TARGETS)
    assert selection.matches(ONLY_A, STALE_DEAD, (FB_A,))
    assert selection.selected_targets(TARGETS) == TARGETS
    assert selection.to_json() == {}


def test_owners() -> None:
    assert owners_of("fn_shared", TARGETS) == (FB_A, FB_B)
    assert owners_of("FB_A", TARGETS) == (FB_A,)
    assert owners_of("TS_A", TARGETS) == ()


def test_target_filter_selects_mutants_the_targets_evaluate() -> None:
    selection = Selection(targets=("fb_b",))
    assert selection.matches(SHARED, LIVE, owners_of(SHARED.pou, TARGETS))
    assert not selection.matches(ONLY_A, LIVE, owners_of(ONLY_A.pou, TARGETS))
    assert selection.selected_targets(TARGETS) == (FB_B,)


@pytest.mark.parametrize(
    ("selection", "shared", "only_a"),
    [
        (Selection(pous=("fn_shared",)), True, False),
        (Selection(mutants=("m_2",)), False, True),
        (Selection(mutants=("M_2",)), False, False),  # ids are exact
        (Selection(operators=("ror",)), False, True),
        (Selection(operators=("AOR", "ROR")), True, True),
        (Selection(pous=("FB_A",), operators=("AOR",)), False, False),  # AND
    ],
)
def test_filters(selection: Selection, shared: bool, only_a: bool) -> None:
    assert selection.matches(SHARED, LIVE, TARGETS) is shared
    assert selection.matches(ONLY_A, LIVE, (FB_A,)) is only_a


def test_status_filter() -> None:
    assert Selection(statuses=("live",)).matches(SHARED, LIVE, TARGETS)
    assert not Selection(statuses=("dead",)).matches(SHARED, LIVE, TARGETS)
    # A stale verdict matches "stale" and its own status.
    assert Selection(statuses=("stale",)).matches(SHARED, STALE_DEAD, TARGETS)
    assert Selection(statuses=("dead",)).matches(SHARED, STALE_DEAD, TARGETS)
    assert not Selection(statuses=("stale",)).matches(SHARED, LIVE, TARGETS)
    assert Selection(statuses=("stale", "live")).matches(SHARED, LIVE, TARGETS)


def test_unknown_status() -> None:
    with pytest.raises(ValueError, match="unknown status 'zombie'"):
        Selection(statuses=("zombie",))


def test_to_json_lists_only_the_filters_that_are_set() -> None:
    selection = Selection(targets=("FB_A",), statuses=("live", "stale"))
    assert selection.to_json() == {"target": ("FB_A",), "status": ("live", "stale")}
    full = Selection(("T",), ("P",), ("m_1",), ("live",), ("ROR",)).to_json()
    assert list(full) == ["target", "pou", "mutant", "status", "operator"]


def test_read_ids() -> None:
    text = "m_1\n\n  m_2  # the hang\n# comment only\nm_3\r\n"
    assert read_ids(text) == ("m_1", "m_2", "m_3")
    assert read_ids("") == ()


def test_unknown_status_message_lists_the_valid_ones() -> None:
    message = (
        "unknown status 'zombie'; valid: never-run, live, dead, compile_error, equivalent, "
        "excluded, obsolete, stale"
    )
    with pytest.raises(ValueError, match=exact(message)):
        Selection(statuses=("zombie",))


def test_read_ids_stops_a_line_at_its_first_hash() -> None:
    assert read_ids("m_1 # a # b\nm_2#c#d\n#m_3 # e\n") == ("m_1", "m_2")
