"""Snapshots of the CoUnit suites rendered from the campaign plans of R1-R5 (plan §6.1).

One snapshot per reference project: the manifest, then every rendered file. Every new or changed
snapshot is listed in the phase report for the author's review. (The suites also equal the
campaign's recorded ones: test_renderer.py.)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc.config import Target
from mt4plc.plans import TestPlan, read_csv
from mt4plc.platforms.codesys import CODESYS, CodesysSettings
from mt4plc.platforms.codesys.project import open_project

if TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

REFERENCE = Path(__file__).parents[3] / "fixtures" / "reference"
SETTINGS = CodesysSettings(gateway="Gateway-1", device="0001")

PROJECTS = [
    ("R1_g4ltl_ex4", "G4LTL_Example_IndustrialAutomation_Example4"),
    ("R2_gen_bit", "GEN_BIT"),
    ("R3_ft_avg", "FT_AVG"),
    ("R4_gen_sin", "GEN_SIN"),
    ("R5_dec_to_hex", "DEC_TO_HEX"),
]


@pytest.mark.parametrize(("folder", "fb"), PROJECTS, ids=[p[0][:2] for p in PROJECTS])
def test_rendered_suite(folder: str, fb: str, snapshot: SnapshotAssertion) -> None:
    csv_file = next((REFERENCE / folder).glob("*_passed.csv"))
    plan = TestPlan(read_csv(csv_file.read_text(encoding="utf-8")))
    project = open_project(next((REFERENCE / folder).glob("*.fbsdev")), SETTINGS)
    rendered = CODESYS.renderer.render(plan, Target(fb, plan="plan.csv"), project)
    manifest = rendered.manifest.to_json()
    # The full hash looks like a secret; test_renderer.py checks the id and the suite names.
    assert manifest["plan_id"] == plan.id
    manifest["plan_id"] = "<the plan's id>"
    parts = [json.dumps(manifest, indent=2)]
    parts += [f"=== {name}\n{rendered.files[name]}" for name in sorted(rendered.files)]
    # The 8 hex digits of the id in the names are replaced too (the long names look like secrets).
    assert "\n".join(parts).replace(plan.short_id, "<short id>") == snapshot
