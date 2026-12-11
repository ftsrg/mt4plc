"""app/workspace.py: the files under ``.mt4plc`` and the services a use case works with.

Every test in this folder runs with the text-file defaults of a Windows machine
(tests/conftest.py: ``windows_text_defaults``), so a file written or read without an explicit
encoding or newline shows up here whatever the OS of the test run is.
"""

from __future__ import annotations

import dataclasses
import errno
import hashlib
import json
import os
import pathlib
from datetime import UTC, timedelta
from typing import TYPE_CHECKING

import pytest

from mt4plc.app.workspace import Services, Workspace, open_workspace, rendered_hash
from mt4plc.config import Target
from mt4plc.errors import UsageError
from mt4plc.model import Exclusion, Mutant, PlanRecord, Session, SourceRef
from mt4plc.model.session import session_to_json
from mt4plc.plans import Manifest, TestPlan, read_csv
from mt4plc.platforms.base import RenderedTests
from tests.platforms.fake import FAKE, FakeRenderer
from tests.support import PLAN_CSV, PLAN_TOML, PUMP_ST, exact, write_project

if TYPE_CHECKING:
    from pathlib import Path

    from mt4plc.platforms.base import Project
    from tests.unit.app.conftest import Env

HEX = "ab" * 32
MANIFEST = Manifest(
    plan_id=f"sha256:{HEX}",
    renderer="fake/trivial@1",
    test_fb="TS_X",
    cases={"case_é": ("TS_X.Test_é",), "b": ("TS_X.Test_b",)},
    semantics={"kill_rule": "a rule"},
    files=(),
)


def _workspace(env: Env) -> Workspace:
    return open_workspace(env.config, env.services)


# ---------------------------------------------------------------------- services


def test_the_default_clock_is_utc() -> None:
    now = Services().now()
    assert now.tzinfo is UTC
    assert now.utcoffset() == timedelta(0)


# ---------------------------------------------------------------------- session file


def test_the_session_file_is_two_space_indented_json_with_lf_endings(env: Env) -> None:
    ws = _workspace(env)
    ws.save_session(Session("fake", "sha256:ignored"))
    config_hash = ws.config.config_hash
    assert (env.root / ".mt4plc" / "session.json").read_bytes() == (
        "{\n"
        '  "schema": "mt4plc.session/2",\n'
        '  "platform": "fake",\n'
        f'  "config_hash": "{config_hash}",\n'
        '  "checks": [],\n'
        '  "plans": [],\n'
        '  "mutants": [],\n'
        '  "runs": [],\n'
        '  "analyses": [],\n'
        '  "plan_checks": []\n'
        "}\n"
    ).encode("ascii")


def test_saving_twice_keeps_the_state_folder_and_leaves_no_temporary_file(env: Env) -> None:
    ws = _workspace(env)
    ws.save_session(Session("fake", "c"))
    ws.save_session(Session("fake", "c"))
    assert sorted(p.name for p in (env.root / ".mt4plc").iterdir()) == ["session.json"]


def test_the_session_is_read_as_utf8_whatever_the_locale(env: Env) -> None:
    mutant = Mutant(
        "m_1", SourceRef("FB_Conveyor", "conveyor.st"), 10, 18, "LCR", "AND", "OR",
        Exclusion("überläuft → hängt"),
    )  # fmt: skip
    session = Session("fake", "c").with_mutants([mutant])
    # An editor may save the file with raw UTF-8 characters instead of \u escapes.
    raw = json.dumps(session_to_json(session), ensure_ascii=False).encode("utf-8")
    state = env.root / ".mt4plc"
    state.mkdir()
    (state / "session.json").write_bytes(raw)
    loaded = _workspace(env).load_session()
    assert loaded.mutants[0].excluded == Exclusion("überläuft → hängt")


# ---------------------------------------------------------------------- plan files


def test_a_plan_is_read_as_utf8_whatever_the_locale(env: Env, tmp_path: Path) -> None:
    path = env.root / "plan.csv"
    path.write_bytes("t1,s1,i,FB_A.Name,Größe → 5\nt1,s1,o,FB_A.Out,überläuft\n".encode())
    plan = _workspace(env).read_plan(path)
    assert [row.value for row in plan.rows] == ["Größe → 5", "überläuft"]


def test_an_unreadable_plan_gives_the_system_message(env: Env) -> None:
    missing = env.root / "missing.csv"
    expected = f"cannot read the plan {missing}: {os.strerror(errno.ENOENT)}"
    with pytest.raises(UsageError, match=exact(expected)):
        _workspace(env).read_plan(missing)


def test_a_plan_read_with_an_origin_keeps_it(env: Env) -> None:
    path = env.root / "plan.csv"
    path.write_text(PLAN_CSV, encoding="utf-8")
    origin = {"source": "llm", "model": "m"}
    assert _workspace(env).read_plan(path, origin).origin == origin
    assert _workspace(env).read_plan(path).origin == {"source": "human"}


# ---------------------------------------------------------------------- rendered plans


def _rendered(files: dict[str, str]) -> RenderedTests:
    return RenderedTests(files=files, manifest=MANIFEST)


FILES = {
    "TS_X.st": "FUNCTION_BLOCK TS_X\r\n(* ö → ü *)\nEND_FUNCTION_BLOCK\r\n",
    "sub/one.st": "one\n",
    "sub/two.st": "two\r\n",
}


def test_save_rendered_writes_the_files_byte_for_byte(env: Env) -> None:
    ws = _workspace(env)
    relative = ws.save_rendered(_rendered(FILES))
    folder = env.root / ".mt4plc" / "rendered" / HEX
    assert relative == f".mt4plc/rendered/{HEX}/manifest.json"
    for name, text in FILES.items():
        assert (folder / "files" / name).read_bytes() == text.encode("utf-8")


def test_save_rendered_writes_the_manifest(env: Env) -> None:
    ws = _workspace(env)
    ws.save_rendered(_rendered(FILES))
    folder = env.root / ".mt4plc" / "rendered" / HEX
    assert (folder / "manifest.json").read_bytes() == (
        "{\n"
        '  "schema": "mt4plc.manifest/1",\n'
        f'  "plan_id": "sha256:{HEX}",\n'
        '  "renderer": "fake/trivial@1",\n'
        '  "test_fb": "TS_X",\n'
        '  "semantics": {\n'
        '    "kill_rule": "a rule"\n'
        "  },\n"
        '  "cases": {\n'
        '    "case_\\u00e9": [\n'
        '      "TS_X.Test_\\u00e9"\n'
        "    ],\n"
        '    "b": [\n'
        '      "TS_X.Test_b"\n'
        "    ]\n"
        "  },\n"
        '  "files": [\n'
        '    "TS_X.st",\n'
        '    "sub/one.st",\n'
        '    "sub/two.st"\n'
        "  ]\n"
        "}\n"
    ).encode("ascii")


def test_load_rendered_round_trips_and_reads_utf8(env: Env) -> None:
    ws = _workspace(env)
    assert ws.load_rendered(f"sha256:{HEX}") is None
    ws.save_rendered(_rendered(FILES))
    loaded = ws.load_rendered(f"sha256:{HEX}")
    assert loaded is not None
    assert dict(loaded.files) == FILES
    assert loaded.manifest == dataclasses.replace(MANIFEST, files=tuple(sorted(FILES)))
    # A manifest saved by another tool may hold raw UTF-8 characters.
    folder = env.root / ".mt4plc" / "rendered" / HEX
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    (folder / "manifest.json").write_bytes(json.dumps(manifest, ensure_ascii=False).encode("utf-8"))
    again = ws.load_rendered(f"sha256:{HEX}")
    assert again is not None
    assert "case_é" in again.manifest.cases


def test_all_rendered_lists_every_plan_folder(env: Env) -> None:
    ws = _workspace(env)
    assert ws.all_rendered() == []
    ws.save_rendered(_rendered({"a.st": "a\n"}))
    other = dataclasses.replace(MANIFEST, plan_id="sha256:" + "cd" * 32, test_fb="TS_Y")
    ws.save_rendered(RenderedTests({"b.st": "b\n"}, other))
    assert [r.manifest.test_fb for r in ws.all_rendered()] == ["TS_X", "TS_Y"]


def test_rendered_hash_covers_names_and_texts_in_path_order() -> None:
    rendered = _rendered({"b.st": "2", "a.st": "1"})
    expected = "sha256:" + hashlib.sha256(b"a.st\x001\x00b.st\x002\x00").hexdigest()
    assert rendered_hash(rendered) == expected
    assert rendered_hash(_rendered({"a.st": "1", "b.st": "2"})) == expected


# ---------------------------------------------------------------------- render


PLAN = TestPlan(read_csv(PLAN_CSV))
TARGET = Target("FB_Conveyor", ("Fn_Scale",), plan="plans/conveyor.csv")


class _SpyRenderer(FakeRenderer):
    def __init__(self) -> None:
        self.projects: list[Project] = []

    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        self.projects.append(project)
        return super().render(plan, target, project)


def test_render_hands_the_project_to_the_renderer(env: Env) -> None:
    spy = _SpyRenderer()
    platforms = {**env.services.platforms, "fake": dataclasses.replace(FAKE, renderer=spy)}
    services = dataclasses.replace(env.services, platforms=platforms)
    ws = open_workspace(env.config, services)
    ws.render(PLAN, TARGET, Session("fake", "c"), path="plans/conveyor.csv")
    assert spy.projects == [ws.project]
    # Rendered every time (the output depends on the project, not only on the plan id).
    ws.render(PLAN, TARGET, Session("fake", "c"), path="plans/conveyor.csv")
    assert len(spy.projects) == 2


class _ProjectDependentRenderer(FakeRenderer):
    """Renders a file whose text depends on a setting that stands for the FB's interface."""

    def __init__(self) -> None:
        self.interface = "TIME"

    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        rendered = super().render(plan, target, project)
        files = {
            name: f"{text}(* Ramp : {self.interface} *)\n" for name, text in rendered.files.items()
        }
        return RenderedTests(files=files, manifest=rendered.manifest)


def test_a_changed_interface_renders_the_plan_again(env: Env) -> None:
    renderer = _ProjectDependentRenderer()
    platforms = {**env.services.platforms, "fake": dataclasses.replace(FAKE, renderer=renderer)}
    ws = open_workspace(env.config, dataclasses.replace(env.services, platforms=platforms))
    first, session = ws.render(PLAN, TARGET, Session("fake", "c"), path="plans/conveyor.csv")
    (name,) = first.files
    assert first.files[name].endswith("(* Ramp : TIME *)\n")
    renderer.interface = "INT"
    second, _ = ws.render(PLAN, TARGET, session, path="plans/conveyor.csv")
    assert second.files[name].endswith("(* Ramp : INT *)\n")
    # What is stored, and so what the run's staleness hash is made of, is the new rendering.
    stored = ws.load_rendered(PLAN.id)
    assert stored is not None
    assert stored.files == second.files
    assert rendered_hash(stored) != rendered_hash(first)
    assert ws.pou_hash(first.manifest.test_fb) == rendered_hash(stored)


def test_an_unchanged_rendering_does_not_rewrite_the_store(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = _workspace(env)
    ws.render(PLAN, TARGET, Session("fake", "c"), path="plans/conveyor.csv")

    def fail(self: Workspace, rendered: RenderedTests) -> str:
        raise AssertionError("the store was written again")

    monkeypatch.setattr(Workspace, "save_rendered", fail)
    _, session = ws.render(PLAN, TARGET, Session("fake", "c"), path="plans/conveyor.csv")
    record = session.plan(PLAN.id)
    assert record is not None
    assert record.rendered is not None
    assert (
        record.rendered.manifest
        == f".mt4plc/rendered/{PLAN.id.removeprefix('sha256:')}/manifest.json"
    )


def test_a_failed_save_leaves_no_half_written_store(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws = _workspace(env)

    def boom(src: object, dst: object) -> None:
        raise OSError(errno.ENOSPC, "no space left")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="no space left"):
        ws.save_rendered(_rendered(FILES))
    monkeypatch.undo()
    root = env.root / ".mt4plc" / "rendered"
    assert list(root.iterdir()) == []  # neither the plan's folder nor the hidden staging one
    assert ws.load_rendered(f"sha256:{HEX}") is None
    assert ws.all_rendered() == []


def test_a_save_that_fails_before_any_folder_exists_raises_its_own_error(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The clean-up of the staging folder must not replace the error when there is nothing to
    # clean up yet.
    ws = _workspace(env)

    def boom(self: object, *args: object, **kwargs: object) -> None:
        raise OSError(errno.ENOSPC, "no space left")

    monkeypatch.setattr(pathlib.Path, "mkdir", boom)
    with pytest.raises(OSError, match="no space left") as raised:
        ws.save_rendered(_rendered(FILES))
    assert raised.value.errno == errno.ENOSPC
    monkeypatch.undo()
    assert ws.load_rendered(f"sha256:{HEX}") is None


def test_an_invalid_store_is_reported_with_its_plain_path(env: Env) -> None:
    ws = _workspace(env)
    ws.save_rendered(_rendered(FILES))
    (env.root / ".mt4plc" / "rendered" / HEX / "manifest.json").write_bytes(b"{")
    shown = ws.rendered_dir(f"sha256:{HEX}") / "manifest.json"  # as the user's paths are written
    with pytest.raises(UsageError) as raised:
        ws.load_rendered(f"sha256:{HEX}")
    assert str(raised.value).startswith(f"{shown} is not a valid rendered plan: ")
    assert "\\\\?\\" not in str(raised.value)


def test_a_leftover_staging_folder_is_not_a_rendered_plan(env: Env) -> None:
    ws = _workspace(env)
    ws.save_rendered(_rendered({"a.st": "a\n"}))
    staging = env.root / ".mt4plc" / "rendered" / f".{HEX}.new"
    staging.mkdir()
    (staging / "manifest.json").write_bytes(
        (env.root / ".mt4plc" / "rendered" / HEX / "manifest.json").read_bytes()
    )
    assert [r.manifest.test_fb for r in ws.all_rendered()] == ["TS_X"]
    # Saving again replaces a stale staging folder: nothing of it reaches the store.
    (staging / "files").mkdir()
    (staging / "files" / "stale.st").write_bytes(b"stale\n")
    ws.save_rendered(_rendered({"a.st": "b\n"}))
    assert not staging.exists()
    final = env.root / ".mt4plc" / "rendered" / HEX
    assert sorted(p.name for p in (final / "files").iterdir()) == ["a.st"]
    loaded = ws.load_rendered(f"sha256:{HEX}")
    assert loaded is not None
    assert dict(loaded.files) == {"a.st": "b\n"}


def test_the_store_works_below_a_folder_that_makes_paths_longer_than_260(
    tmp_path: Path, platforms: dict[str, object]
) -> None:
    pad = "d" * max(1, 150 - len(str(tmp_path)))
    root = tmp_path / pad
    root.mkdir()
    from tests.unit.app.conftest import make_services

    config = write_project(root, PLAN_TOML, plan=True)
    ws = open_workspace(config, make_services(platforms, []))  # type: ignore[arg-type]
    long_name = "x" * 90 + ".st"
    manifest = dataclasses.replace(MANIFEST, plan_id=f"sha256:{HEX}")
    rendered = RenderedTests({f"sub/{long_name}": "a\n"}, manifest)
    relative = ws.save_rendered(rendered)
    assert len(str(root / relative)) + len(f"files/sub/{long_name}") > 260
    assert relative == f".mt4plc/rendered/{HEX}/manifest.json"
    loaded = ws.load_rendered(f"sha256:{HEX}")
    assert loaded is not None
    assert dict(loaded.files) == {f"sub/{long_name}": "a\n"}
    assert [r.manifest.test_fb for r in ws.all_rendered()] == ["TS_X"]


def test_render_keeps_the_recorded_origin_and_records_the_file_it_read(env: Env) -> None:
    known = PlanRecord(
        PLAN.id, "elsewhere/p.csv", "FB_Conveyor", {"source": "llm", "model": "gpt-x"}
    )
    ws = _workspace(env)
    session = Session("fake", "c").with_plan(known)
    _, session = ws.render(PLAN, TARGET, session, path="plans/conveyor.csv")
    record = session.plan(PLAN.id)
    assert record is not None
    assert record.path == "plans/conveyor.csv"  # the file the plan was read from now
    assert record.origin == {"source": "llm", "model": "gpt-x"}
    assert record.id == PLAN.id
    assert record.target == "FB_Conveyor"
    assert record.rendered is not None
    assert record.rendered.renderer == "fake/trivial@1"


def test_render_of_an_unknown_plan_records_the_given_path_and_the_plans_origin(
    env: Env,
) -> None:
    origin = {"source": "llm", "model": "m"}
    plan = TestPlan(read_csv(PLAN_CSV), origin=origin)
    _, session = _workspace(env).render(plan, TARGET, Session("fake", "c"), path="p.csv")
    record = session.plan(plan.id)
    assert record is not None
    assert record.path == "p.csv"
    assert record.origin == origin


# ---------------------------------------------------------------------- current test FBs


def test_current_test_fbs_of_targets_with_a_test_fb(env: Env) -> None:
    text = env.config.read_text(encoding="utf-8")
    env.config.write_text(text.replace('"TS_Pump"', '"ts_pump"'), encoding="utf-8", newline="\n")
    # The name as the project spells it (the run records that one too).
    assert _workspace(env).current_test_fbs() == {
        "FB_Conveyor": "TS_Conveyor",
        "FB_Pump": "TS_Pump",
    }
    pump = env.root / "src" / "pump.st"
    pump.write_text(PUMP_ST.replace("TS_Pump", "TS_Other"), encoding="utf-8", newline="\n")
    assert _workspace(env).current_test_fbs() == {"FB_Conveyor": "TS_Conveyor", "FB_Pump": None}


def test_current_test_fbs_of_a_target_with_a_plan(env: Env) -> None:
    config = write_project(env.root, PLAN_TOML, plan=True)
    plan_file = env.root / "plans" / "conveyor.csv"
    ws = open_workspace(config, env.services)
    assert ws.current_test_fbs() == {"FB_Conveyor": None}  # not rendered yet
    ws.render(PLAN, TARGET, Session("fake", "c"), path="plans/conveyor.csv")
    assert ws.current_test_fbs() == {"FB_Conveyor": f"TS_FB_Conveyor_{PLAN.short_id}"}
    plan_file.write_text("only,three,fields\n", encoding="utf-8", newline="\n")
    assert ws.current_test_fbs() == {"FB_Conveyor": None}  # the plan is invalid
    plan_file.unlink()
    assert ws.current_test_fbs() == {"FB_Conveyor": None}  # the plan is gone
