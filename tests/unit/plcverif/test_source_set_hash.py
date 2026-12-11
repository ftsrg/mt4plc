"""plcverif/sources.py ``source_set_hash`` (new code, phase 6): one hash over a job's sources.

An ``equivalent`` verdict goes stale when this hash changes, so every part of the source set
must count, and equal sets must hash alike.
"""

from __future__ import annotations

import dataclasses
import re

import pytest

from mt4plc.plcverif.sources import SourceSet, source_set_hash

BASE = SourceSet(
    target="T",
    mutant_name="T_Mut_m_1",
    original_text="FUNCTION_BLOCK T\nEND_FUNCTION_BLOCK\n",
    mutant_text="FUNCTION_BLOCK T_Mut_m_1\nEND_FUNCTION_BLOCK\n",
    dependencies=(("dependencies/F.scl", "FUNCTION F : INT\nEND_FUNCTION\n"),),
    names=(("S7_Ok", "Ok"),),
)


def test_the_hash_is_a_sha256_digest() -> None:
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", source_set_hash(BASE))


def test_equal_source_sets_hash_alike() -> None:
    copy = dataclasses.replace(BASE, dependencies=tuple(BASE.dependencies))
    assert source_set_hash(copy) == source_set_hash(BASE)


@pytest.mark.parametrize(
    "change",
    [
        {"target": "U"},
        {"mutant_name": "T_Mut_m_2"},
        {"original_text": "FUNCTION_BLOCK T\n(* x *)\nEND_FUNCTION_BLOCK\n"},
        {"mutant_text": "FUNCTION_BLOCK T_Mut_m_1\n(* x *)\nEND_FUNCTION_BLOCK\n"},
        {"dependencies": (("dependencies/F.scl", "FUNCTION F : DINT\nEND_FUNCTION\n"),)},
        {"dependencies": (("dependencies/G.scl", "FUNCTION F : INT\nEND_FUNCTION\n"),)},
        {"dependencies": ()},
        {"names": ()},
        {"names": (("S7_Ok", "OK"),)},
    ],
)
def test_every_part_counts(change: dict[str, object]) -> None:
    assert source_set_hash(dataclasses.replace(BASE, **change)) != source_set_hash(BASE)  # type: ignore[arg-type]


def test_the_order_of_the_dependencies_counts() -> None:
    """PLCverif gets the dependencies in this order, so another order is another job."""
    two = (("dependencies/A.scl", "a"), ("dependencies/B.scl", "b"))
    first = dataclasses.replace(BASE, dependencies=two)
    second = dataclasses.replace(BASE, dependencies=two[::-1])
    assert source_set_hash(first) != source_set_hash(second)


def test_text_moved_between_parts_changes_the_hash() -> None:
    """The parts are kept apart: the same characters split differently hash differently."""
    first = dataclasses.replace(BASE, original_text="ab", mutant_text="c")
    second = dataclasses.replace(BASE, original_text="a", mutant_text="bc")
    assert source_set_hash(first) != source_set_hash(second)
