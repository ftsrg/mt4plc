"""app/plans.py and the plan side of app/workspace.py: import, merge, render; runs with a plan.

Plan-project numbers (tests/support.py): the plan renders TS_FB_Conveyor_<short id> with Test_test1
(checks Running, line 10) and Test_test2 (checks Level, line 11, which never compiles). So: line 10
4 dead, line 11 2 compile_error, Fn_Scale line 18 2 live; score 4 / 6.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from mt4plc import app
from mt4plc.app.selection import Selection
from mt4plc.app.workspace import open_workspace
from mt4plc.errors import ConfigError, UsageError
from mt4plc.model import MutantStatus
from mt4plc.model.session import session_from_json
from mt4plc.plans import TestPlan, read_csv
from mt4plc.report import ScoreMode
from tests.support import PLAN_CSV, PLAN_TOML, exact, write_project
from tests.unit.app.conftest import LINE10, LINE11, SCALE18, Env, ids, make_services

if TYPE_CHECKING:
    from collections.abc import Mapping

    from mt4plc.app import Event
    from mt4plc.platforms.base import Platform

PLAN = TestPlan(read_csv(PLAN_CSV))
TEST_FB = f"TS_FB_Conveyor_{PLAN.short_id}"


@pytest.fixture
def plan_env(tmp_path: Path, platforms: Mapping[str, Platform]) -> Env:
    events: list[Event] = []
    config = write_project(tmp_path, PLAN_TOML, plan=True)
    return Env(config, make_services(platforms, events), events)


def _session(env: Env) -> dict[str, object]:
    data = json.loads((env.root / ".mt4plc" / "session.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


# ====================================================================== a target with a plan


def test_check_renders_the_plan_once(plan_env: Env) -> None:
    app.init(plan_env.config, plan_env.services)
    record = app.check(plan_env.config, plan_env.services).record
    assert record.plan_ids == (PLAN.id,)
    assert TEST_FB in record.inventory
    rendered = plan_env.root / ".mt4plc" / "rendered" / PLAN.id.removeprefix("sha256:")
    manifest = json.loads((rendered / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["test_fb"] == TEST_FB
    assert manifest["cases"] == {
        "test1": [f"{TEST_FB}.Test_test1"],
        "test2": [f"{TEST_FB}.Test_test2"],
    }
    assert manifest["files"] == [f"rendered/{TEST_FB}.st"]
    assert (rendered / "files" / "rendered" / f"{TEST_FB}.st").read_text(encoding="utf-8") == (
        f"FUNCTION_BLOCK {TEST_FB}\nTEST Test_test1 CHECKS Running;\n"
        "TEST Test_test2 CHECKS Level;\nEND_FUNCTION_BLOCK\n"
    )
    (plan,) = session_from_json(_session(plan_env)).plans
    assert plan.id == PLAN.id
    assert plan.path == "plans/conveyor.csv"
    assert plan.target == "FB_Conveyor"
    assert plan.origin == {"source": "human"}
    assert plan.rendered is not None
    assert plan.rendered.renderer == "fake/trivial@1"
    assert plan.rendered.manifest == (
        f".mt4plc/rendered/{PLAN.id.removeprefix('sha256:')}/manifest.json"
    )


def test_run_and_report_with_a_plan(plan_env: Env) -> None:
    app.init(plan_env.config, plan_env.services)
    app.check(plan_env.config, plan_env.services)
    assert app.generate_mutants(plan_env.config, plan_env.services).total == 8
    outcome = app.run(plan_env.config, plan_env.services, selection=Selection())
    assert outcome.targets == {"FB_Conveyor": TEST_FB}
    assert outcome.counts == {"dead": 4, "compile_error": 2, "live": 2}
    report = app.report(
        plan_env.config, plan_env.services, selection=Selection(), mode=ScoreMode.CURRENT
    )
    (target,) = report.targets
    assert (target.fb, target.tests) == ("FB_Conveyor", "plan:plans/conveyor.csv")
    assert target.score.score == pytest.approx(4 / 6)
    by_id = {e.mutant.id: e for e in report.mutants}
    for mid in ids(LINE10):
        assert by_id[mid].verdict.killing_tests == (f"{TEST_FB}.Test_test1",)
        assert by_id[mid].plan_cases == (f"{PLAN.id}#test1",)
    for mid in ids(LINE11 + SCALE18):
        assert by_id[mid].plan_cases == ()
    assert [by_id[m].verdict.status for m in ids(SCALE18)] == [MutantStatus.LIVE] * 2


def test_a_changed_plan_needs_a_new_check(plan_env: Env) -> None:
    app.init(plan_env.config, plan_env.services)
    app.check(plan_env.config, plan_env.services)
    plan_file = plan_env.root / "plans" / "conveyor.csv"
    plan_file.write_text(PLAN_CSV.replace("Speed,5", "Speed,6"), encoding="utf-8", newline="\n")
    assert not app.check(plan_env.config, plan_env.services).cached


def test_a_plan_for_another_fb_is_a_config_error(plan_env: Env) -> None:
    plan_file = plan_env.root / "plans" / "conveyor.csv"
    plan_file.write_text(PLAN_CSV.replace("FB_Conveyor.", "FB_Pump."), "utf-8", newline="\n")
    app.init(plan_env.config, plan_env.services)
    with pytest.raises(ConfigError, match="the plan is for FB_Pump, but the target is FB_Conveyor"):
        app.check(plan_env.config, plan_env.services)


def test_an_unreadable_or_invalid_plan(plan_env: Env) -> None:
    app.init(plan_env.config, plan_env.services)
    plan_file = plan_env.root / "plans" / "conveyor.csv"
    plan_file.write_text("only,three,fields\n", encoding="utf-8")
    with pytest.raises(UsageError, match=r"conveyor\.csv: "):
        app.check(plan_env.config, plan_env.services)
    plan_file.unlink()
    with pytest.raises(UsageError, match="cannot read the plan"):
        app.check(plan_env.config, plan_env.services)


def test_a_corrupt_rendered_manifest(plan_env: Env) -> None:
    app.init(plan_env.config, plan_env.services)
    app.check(plan_env.config, plan_env.services)
    app.generate_mutants(plan_env.config, plan_env.services)
    rendered = plan_env.root / ".mt4plc" / "rendered" / PLAN.id.removeprefix("sha256:")
    (rendered / "manifest.json").write_text("{", encoding="utf-8")
    with pytest.raises(UsageError, match="is not a valid rendered plan"):
        app.run(plan_env.config, plan_env.services, selection=Selection())


def test_a_changed_plan_makes_the_verdicts_of_its_target_stale(plan_env: Env) -> None:
    # Review finding 8 (plan §3.3a): the evaluating test FB of FB_Conveyor is now the one rendered
    # from the new plan. The old rendered test FB is unchanged on disk, so only the comparison of
    # the run's test FB with the target's current one shows that the verdicts are stale.
    app.init(plan_env.config, plan_env.services)
    app.check(plan_env.config, plan_env.services)
    app.generate_mutants(plan_env.config, plan_env.services)
    app.run(plan_env.config, plan_env.services, selection=Selection())
    plan_file = plan_env.root / "plans" / "conveyor.csv"
    plan_file.write_text(PLAN_CSV.replace("Speed,5", "Speed,6"), encoding="utf-8", newline="\n")
    stale = Selection(statuses=("stale",))
    # Before the new plan is rendered the target's current test FB is unknown: stale as well.
    assert len(app.list_mutants(plan_env.config, plan_env.services, selection=stale)) == 8
    app.check(plan_env.config, plan_env.services)
    rows = app.list_mutants(plan_env.config, plan_env.services, selection=stale)
    assert [r.mutant.id for r in rows] == ids(LINE10 + LINE11 + SCALE18)
    # Rerunning them with the new plan's test FB makes them current again.
    app.run(plan_env.config, plan_env.services, selection=stale)
    assert app.list_mutants(plan_env.config, plan_env.services, selection=stale) == ()


def test_rendered_test_fb_hashes_make_verdicts_stale(plan_env: Env) -> None:
    app.init(plan_env.config, plan_env.services)
    app.check(plan_env.config, plan_env.services)
    app.generate_mutants(plan_env.config, plan_env.services)
    app.run(plan_env.config, plan_env.services, selection=Selection())
    (run,) = session_from_json(_session(plan_env)).runs
    assert set(run.test_fb_hashes) == {TEST_FB}
    ws = open_workspace(plan_env.config, plan_env.services)
    assert ws.pou_hash(TEST_FB) == run.test_fb_hashes[TEST_FB]
    assert ws.pou_hash("NoSuchPou") is None
    # Editing the rendered file changes the test FB hash: every verdict it gave goes stale.
    rendered = plan_env.root / ".mt4plc" / "rendered" / PLAN.id.removeprefix("sha256:")
    path = rendered / "files" / "rendered" / f"{TEST_FB}.st"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
    stale = app.list_mutants(
        plan_env.config, plan_env.services, selection=Selection(statuses=("stale",))
    )
    assert len(stale) == 8


# ====================================================================== plan import / render


def test_import_records_the_plan_and_its_origin(env: Env) -> None:
    app.init(env.config, env.services)
    (env.root / "p.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    record = app.plan_import(
        env.config, env.services, path=env.root / "p.csv", origin="llm:gpt-x:prompt-3"
    )
    assert record.id == PLAN.id
    assert record.path == "p.csv"
    assert record.target == "FB_Conveyor"
    assert record.origin == {"source": "llm", "model": "gpt-x", "prompt": "prompt-3"}
    assert record.rendered is None
    # Rendering by id prefix (at least 8 hex digits) keeps the recorded path and origin.
    rendered = app.plan_render(env.config, env.services, plan=PLAN.short_id)
    assert rendered.path == "p.csv"
    assert rendered.origin == record.origin
    assert rendered.rendered is not None
    # Importing again keeps the rendering.
    again = app.plan_import(env.config, env.services, path=env.root / "p.csv", origin="human")
    assert again.rendered == rendered.rendered
    assert again.origin == {"source": "human"}


def test_import_from_outside_the_config_folder(
    env: Env, tmp_path_factory: pytest.TempPathFactory
) -> None:
    app.init(env.config, env.services)
    outside = tmp_path_factory.mktemp("elsewhere") / "p.csv"
    outside.write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    record = app.plan_import(env.config, env.services, path=outside, origin="human")
    assert record.path == outside.resolve().as_posix()


def test_a_plan_imported_from_outside_by_a_relative_path_can_be_rendered_later(
    env: Env, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Review finding 5: the path is given relative to the current folder, which is not the config
    # folder. The session must record a path that still finds the file from the config folder.
    app.init(env.config, env.services)
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    (elsewhere / "p.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    monkeypatch.chdir(elsewhere)
    record = app.plan_import(env.config, env.services, path=Path("p.csv"), origin="human")
    assert record.path == (elsewhere / "p.csv").resolve().as_posix()
    rendered = app.plan_render(env.config, env.services, plan=PLAN.short_id)
    assert rendered.path == record.path
    assert rendered.rendered is not None


def test_import_rejects_a_bad_origin(env: Env) -> None:
    with pytest.raises(UsageError, match="--origin: "):
        app.plan_import(env.config, env.services, path=env.root / "p.csv", origin="robot")


def test_render_by_file_path(env: Env) -> None:
    app.init(env.config, env.services)
    (env.root / "p.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    record = app.plan_render(env.config, env.services, plan="p.csv")
    assert record.id == PLAN.id
    assert record.path == "p.csv"  # the file it was rendered from (review finding 6)
    assert record.origin == {"source": "human"}
    assert (env.root / record.rendered.manifest).is_file()  # type: ignore[union-attr]


def test_render_by_id_refuses_a_plan_file_that_changed_since_import(env: Env) -> None:
    # Review finding 6: the file now holds another plan, so the requested id cannot be rendered.
    app.init(env.config, env.services)
    plan_file = env.root / "p.csv"
    plan_file.write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    app.plan_import(env.config, env.services, path=plan_file, origin="llm:gpt-x")
    changed = PLAN_CSV + "test3,state1,i,FB_Conveyor.Start,TRUE\n"
    plan_file.write_text(changed, encoding="utf-8", newline="\n")
    now = TestPlan(read_csv(changed)).id
    message = (
        f"p.csv no longer holds plan {PLAN.id} (it now holds {now}); "
        "import it again or render the file by its path"
    )
    with pytest.raises(UsageError, match=exact(message)):
        app.plan_render(env.config, env.services, plan=PLAN.short_id)
    (plan,) = session_from_json(_session(env)).plans
    assert plan.id == PLAN.id
    assert plan.rendered is None


def test_render_by_path_records_that_path_and_the_imported_origin(env: Env) -> None:
    # Review finding 6: the record names the file that was rendered, not the target's plan path,
    # and keeps the origin recorded at import.
    plan_config = write_project(env.root, PLAN_TOML, plan=True)
    app.init(plan_config, env.services)
    (env.root / "copy.csv").write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    first = app.plan_render(plan_config, env.services, plan="copy.csv")
    assert first.path == "copy.csv"
    assert first.origin == {"source": "human"}
    app.plan_import(plan_config, env.services, path=env.root / "copy.csv", origin="plcverif:j1")
    again = app.plan_render(plan_config, env.services, plan="copy.csv")
    assert again.path == "copy.csv"
    assert again.origin == {"source": "plcverif", "job": "j1"}


@pytest.mark.parametrize("plan", ["sha256:", "1234567", "deadbeefdeadbeef"])
def test_render_needs_a_file_or_one_known_id(env: Env, plan: str) -> None:
    app.init(env.config, env.services)
    with pytest.raises(UsageError, match="is neither a plan file nor the id of exactly one"):
        app.plan_render(env.config, env.services, plan=plan)


def test_render_for_an_unconfigured_target(env: Env) -> None:
    app.init(env.config, env.services)
    (env.root / "p.csv").write_text(PLAN_CSV.replace("FB_Conveyor.", "FB_Other."), "utf-8")
    with pytest.raises(UsageError, match="the plan is for FB_Other, which is not a configured"):
        app.plan_render(env.config, env.services, plan="p.csv")


# ====================================================================== plan merge


def test_merge_writes_the_union_and_needs_no_config(tmp_path: Path) -> None:
    first = tmp_path / "a.csv"
    second = tmp_path / "b.csv"
    third = tmp_path / "c.csv"
    extra = "test3,state1,i,FB_Conveyor.Start,TRUE\n"
    first.write_text(PLAN_CSV, encoding="utf-8", newline="\n")
    # The second file holds test1 again, under another name, and a new case.
    copy = "".join(line for line in PLAN_CSV.splitlines(keepends=True) if line.startswith("test1"))
    second.write_text(copy.replace("test1", "again") + extra, encoding="utf-8", newline="\n")
    third.write_text(extra.replace("test3", "last"), encoding="utf-8", newline="\n")
    out = tmp_path / "merged.csv"
    merged = app.plan_merge([first, second, third], out)
    assert out.read_bytes().decode("utf-8") == PLAN_CSV + extra
    assert merged.cases == ("test1", "test2", "test3")
    ids = [TestPlan(read_csv(p.read_text(encoding="utf-8"))).id for p in (first, second, third)]
    assert merged.origin == {"source": "merge", "plans": ",".join(ids)}


def test_merge_needs_two_files(tmp_path: Path) -> None:
    good = tmp_path / "a.csv"
    good.write_text(PLAN_CSV, encoding="utf-8")
    with pytest.raises(UsageError, match=exact("plan merge needs at least two plan files")):
        app.plan_merge([good], tmp_path / "out.csv")
    assert not (tmp_path / "out.csv").exists()


def test_merge_errors(tmp_path: Path) -> None:
    good = tmp_path / "a.csv"
    good.write_text(PLAN_CSV, encoding="utf-8")
    with pytest.raises(UsageError, match="cannot read"):
        app.plan_merge([good, tmp_path / "missing.csv"], tmp_path / "out.csv")
    bad = tmp_path / "bad.csv"
    bad.write_text("x\n", encoding="utf-8")
    with pytest.raises(UsageError, match=r"bad\.csv: "):
        app.plan_merge([bad, good], tmp_path / "out.csv")
    other = tmp_path / "other.csv"
    other.write_text(PLAN_CSV.replace("FB_Conveyor.", "FB_Pump."), encoding="utf-8")
    with pytest.raises(UsageError):
        app.plan_merge([good, other], tmp_path / "out.csv")
    assert not (tmp_path / "out.csv").exists()


# ====================================================================== triage additions


def test_merge_reads_and_writes_utf8_with_lf_endings(tmp_path: Path) -> None:
    first = tmp_path / "a.csv"
    second = tmp_path / "b.csv"
    first.write_bytes("t1,s1,i,FB_A.Name,Größe\r\nt1,s1,o,FB_A.Out,ok\r\n".encode())
    second.write_bytes(
        "t1,s1,i,FB_A.Name,Größe\nt1,s1,o,FB_A.Out,ok\nt2,s1,o,FB_A.Out,→ überläuft\n".encode()
    )
    out = tmp_path / "merged.csv"
    app.plan_merge([first, second], out)
    assert out.read_bytes() == (
        "t1,s1,i,FB_A.Name,Größe\nt1,s1,o,FB_A.Out,ok\nt2,s1,o,FB_A.Out,→ überläuft\n".encode()
    )


def test_merge_error_messages(tmp_path: Path) -> None:
    good = tmp_path / "a.csv"
    good.write_text(PLAN_CSV, encoding="utf-8")
    missing = tmp_path / "missing.csv"
    with pytest.raises(UsageError, match=exact(f"cannot read {missing}: {os.strerror(2)}")):
        app.plan_merge([good, missing], tmp_path / "out.csv")
    other = tmp_path / "other.csv"
    other.write_text(PLAN_CSV.replace("FB_Conveyor.", "FB_Pump."), encoding="utf-8")
    message = "cannot merge plans for different FBs (FB_Conveyor, FB_Pump)"
    with pytest.raises(UsageError, match=exact(message)):
        app.plan_merge([good, other], tmp_path / "out.csv")


def test_merge_into_a_missing_folder_is_a_usage_error(tmp_path: Path) -> None:
    good = tmp_path / "a.csv"
    good.write_text(PLAN_CSV, encoding="utf-8")
    out = tmp_path / "no_such_folder" / "out.csv"
    with pytest.raises(UsageError, match=exact(f"cannot write {out}: {os.strerror(2)}")):
        app.plan_merge([good, good], out)
