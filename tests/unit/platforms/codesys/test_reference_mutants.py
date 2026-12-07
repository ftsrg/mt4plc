"""mt4plc's mutants of the reference projects R1-R6 against the campaign and the R6 hand list.

Every expected value comes from the fixtures' ``expected.toml`` (schema in
tests/fixtures/reference/EXPECTED.md): R1-R5 from the measurement campaign, R6 worked out by hand.
The comparison is per mutant (POU, file, position, operator, tokens), per operator and per POU,
and through the campaign UUIDs: every campaign mutant is exactly one mt4plc mutant.
"""

from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path
from typing import Any

import pytest

from mt4plc.app.mutants import target_mutants
from mt4plc.config import load_config, validate_objects
from mt4plc.model import Mutant
from mt4plc.platforms.base import PLATFORMS

REFERENCE = Path(__file__).parents[3] / "fixtures" / "reference"
FIXTURES = sorted(p.name for p in REFERENCE.glob("R[1-6]_*"))
CAMPAIGN = [f for f in FIXTURES if not f.startswith("R6")]

type Key = tuple[str, str, int, int, str, str, str]


def _expected(fixture: str) -> dict[str, Any]:
    return tomllib.loads((REFERENCE / fixture / "expected.toml").read_text(encoding="utf-8"))


def _mutants(fixture: str, *, skip_division_mod: bool | None = None) -> dict[str, Mutant]:
    """mt4plc's mutants of every target, by id (a helper shared by two targets counts once)."""
    config = load_config(REFERENCE / fixture / "mt4plc.toml", PLATFORMS)
    project = config.platform.open_project(config.project_path, config.settings)
    validate_objects(config, project)  # config rules 2, 3 and 6 hold for every reference
    mutation = config.mutation
    if skip_division_mod is not None:
        mutation = dataclasses.replace(mutation, skip_division_mod=skip_division_mod)
    found: dict[str, Mutant] = {}
    for target in config.targets:
        for mutant in target_mutants(project, target, mutation):
            assert found.setdefault(mutant.id, mutant) == mutant
    return found


def _key(m: Mutant) -> Key:
    return (m.pou, m.ref.file, m.line, m.col, m.operator, m.original, m.replacement)


def _expected_key(entry: dict[str, Any]) -> Key:
    return (
        entry["pou"],
        entry["file"],
        entry["line"],
        entry["col"],
        entry["operator"],
        entry["original"],
        entry["replacement"],
    )


@pytest.mark.parametrize("fixture", FIXTURES)
def test_the_mutants_are_the_expected_ones(fixture: str) -> None:
    expected = _expected(fixture)
    ours = sorted(_key(m) for m in _mutants(fixture).values())
    assert ours == sorted(_expected_key(e) for e in expected["mutant"])
    assert len(ours) == expected["counts"]["total"]


@pytest.mark.parametrize("fixture", FIXTURES)
def test_counts_per_operator_and_per_pou(fixture: str) -> None:
    counts = _expected(fixture)["counts"]
    ours = list(_mutants(fixture).values())
    for operator, entry in counts["by_operator"].items():
        assert sum(m.operator == operator for m in ours) == entry["total"], operator
    for pou, entry in counts["by_pou"].items():
        assert sum(m.pou == pou for m in ours) == entry["total"], pou
    assert sum(entry["total"] for entry in counts["by_operator"].values()) == len(ours)


@pytest.mark.parametrize("fixture", FIXTURES)
def test_children_of_a_pou_are_named_in_its_mutants(fixture: str) -> None:
    expected = {(e["file"], e.get("child")) for e in _expected(fixture)["mutant"]}
    assert {(m.ref.file, m.ref.child) for m in _mutants(fixture).values()} == expected


@pytest.mark.parametrize("fixture", CAMPAIGN)
def test_every_campaign_uuid_is_exactly_one_mutant(fixture: str) -> None:
    expected = _expected(fixture)
    by_key = {_key(m): m.id for m in _mutants(fixture).values()}
    uuids = {e["campaign_uuid"]: by_key[_expected_key(e)] for e in expected["mutant"]}
    assert len(uuids) == len(expected["mutant"])
    assert sorted(uuids.values()) == sorted(by_key.values())  # one to one


@pytest.mark.parametrize("fixture", CAMPAIGN)
def test_campaign_exclusions_carry_over_through_the_uuid_map(fixture: str) -> None:
    expected = _expected(fixture)
    by_uuid = {e["campaign_uuid"]: e for e in expected["mutant"]}
    excluded = expected.get("excluded", [])
    assert len(excluded) == expected["counts"]["excluded"]
    keys = {_key(m) for m in _mutants(fixture).values()}
    for entry in excluded:
        mutant = by_uuid[entry["campaign_uuid"]]
        assert mutant["status"] == "excluded"
        assert (entry["line"], entry["col"], entry["original"], entry["replacement"]) == (
            mutant["line"],
            mutant["col"],
            mutant["original"],
            mutant["replacement"],
        )
        assert _expected_key(mutant) in keys


@pytest.mark.parametrize("fixture", CAMPAIGN)
def test_stored_columns_differ_only_where_the_old_tool_stripped_a_line(fixture: str) -> None:
    for entry in _expected(fixture)["mutant"]:
        assert entry["campaign_line"] == entry["line"]
        assert (entry["campaign_column"] == entry["col"]) == ("column_note" not in entry)


def test_r2_without_skip_division_mod_is_the_other_campaign_run() -> None:
    expected = _expected("R2_gen_bit")
    variant = expected["variants"]["skip_division_mod_false"]
    ours = _mutants("R2_gen_bit", skip_division_mod=False)
    assert len(ours) == variant["counts"]["total"]  # 29
    for operator, entry in variant["counts"]["by_operator"].items():
        assert sum(m.operator == operator for m in ours.values()) == entry["total"], operator
    assert sorted(_key(m) for m in ours.values()) == sorted(
        _expected_key(e) for e in variant["mutant"]
    )
    # The 25 of the default run are the same mutants; 4 exist only without the skip.
    main = {e["campaign_uuid"] for e in expected["mutant"]}
    assert {e["same_as"] for e in variant["mutant"]} - {""} == main
    only = [e for e in variant["mutant"] if not e["same_as"]]
    assert sorted(e["replacement"] for e in only) == ["/", "/", "MOD", "MOD"]


def test_r6_without_skip_division_mod() -> None:
    expected = _expected("R6_handmade")
    variant = expected["variants"]["skip_division_mod_false"]
    ours = _mutants("R6_handmade", skip_division_mod=False)
    assert len(ours) == variant["counts"]["total"]  # 33
    for operator, entry in variant["counts"]["by_operator"].items():
        assert sum(m.operator == operator for m in ours.values()) == entry["total"], operator
    listed = [*expected["mutant"], *variant["mutant"]]
    assert sorted(_key(m) for m in ours.values()) == sorted(_expected_key(e) for e in listed)
