"""Plan use cases with a merged plan's origin, and ``plan render`` on the codesys platform (R6)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from mt4plc import app
from mt4plc.plans import TestPlan, origin_text, read_csv
from mt4plc.platforms.base import PLATFORMS
from tests.support import PLAN_CSV
from tests.unit.app.conftest import Env, make_services

R6 = Path(__file__).parents[2] / "fixtures" / "reference" / "R6_handmade"
VALVE_PLAN = (
    "test1,----,i,FB_Valve.Cmd,50\n"
    "test1,----,i,FB_Valve.Enable,TRUE\n"
    "test1,----,i,FB_Valve.Ramp,T#10ms\n"
    "test1,----,o,FB_Valve.Position,50\n"
    "test1,----,o,FB_Valve.Settle,T#60ms\n"
)


def test_import_records_the_origin_of_a_merged_plan(env: Env) -> None:
    app.init(env.config, env.services)
    other = PLAN_CSV.replace("Speed,5", "Speed,6")
    (env.root / "a.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    (env.root / "b.csv").write_text(other, encoding="utf-8", newline="\n")
    merged = app.plan_merge([env.root / "a.csv", env.root / "b.csv"], env.root / "m.csv")
    assert merged.origin["plans"].count("sha256:") == 2
    # The origin text the CLI prints is accepted by `plan import --origin`.
    text = origin_text(merged.origin)
    record = app.plan_import(env.config, env.services, path=env.root / "m.csv", origin=text)
    assert record.id == merged.id
    assert record.origin == merged.origin
    data = json.loads((env.root / ".mt4plc" / "session.json").read_text(encoding="utf-8"))
    assert data["plans"] == [
        {
            "id": merged.id,
            "path": "m.csv",
            "target": "FB_Conveyor",
            "origin": {"source": "merge", "plans": merged.origin["plans"]},
            "rendered": None,
        }
    ]


def test_render_a_plan_with_the_codesys_renderer(tmp_path: Path) -> None:
    shutil.copytree(R6 / "R6_handmade.fbsdev", tmp_path / "R6_handmade.fbsdev")
    (tmp_path / "plans").mkdir()
    plan_file = tmp_path / "plans" / "valve.csv"
    plan_file.write_text(VALVE_PLAN, encoding="utf-8", newline="\n")
    config = tmp_path / "mt4plc.toml"
    config.write_text(
        '[project]\nplatform = "codesys"\npath = "R6_handmade.fbsdev"\n\n'
        '[[target]]\nfb = "FB_Valve"\nplan = "plans/valve.csv"\n\n'
        '[codesys]\ngateway = "Gateway-1"\ndevice = "0001"\n',
        encoding="utf-8",
        newline="\n",
    )
    services = make_services(PLATFORMS, [])
    app.init(config, services)
    plan = TestPlan(read_csv(VALVE_PLAN))
    record = app.plan_render(config, services, plan=str(plan_file))
    suite = f"TS_FB_Valve_{plan.short_id}"
    hex_id = plan.id.removeprefix("sha256:")
    assert record.rendered is not None
    assert record.rendered.renderer == "codesys/counit@1"
    assert record.rendered.manifest == f".mt4plc/rendered/{hex_id}/manifest.json"
    stored = tmp_path / ".mt4plc" / "rendered" / hex_id
    manifest = json.loads((stored / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["cases"] == {"test1": [f"{suite}.Test1"]}
    assert manifest["files"] == [
        f"Application.iecapp^/{suite}.fb.st",
        f"Application.iecapp^/{suite}.fb.st^/Test1.meth.st",
    ]
    method = (stored / "files" / f"Application.iecapp^/{suite}.fb.st^/Test1.meth.st").read_bytes()
    text = method.decode("utf-8")
    assert "sut.Cmd := 50;\nsut.Enable := TRUE;\nsut.Ramp := T#10ms;\n" in text
    assert "AssertEquals_INT(50, sut.Position, 'Test1 failed for Position');\n" in text
    assert "AssertEquals_TIME(T#60ms, sut.Settle, 'Test1 failed for Settle');\n" in text
    # The user's project was not written to.
    assert not list((tmp_path / "R6_handmade.fbsdev").rglob("TS_FB_Valve_*"))
    # Rendering again reuses the stored files.
    assert app.plan_render(config, services, plan=str(plan_file)).rendered == record.rendered
