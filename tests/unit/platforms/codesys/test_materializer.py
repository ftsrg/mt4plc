"""Clean-room tests of ``platforms.codesys.materializer`` (docs/contracts/codesys-materializer.md).

The adapter is a stand-in with the two methods the contract names. The layout is R6's (a copy in
``tmp_path`` where a test changes files). Expected values come from the contract and from hand
calculations in each test; the records are compared with ``conversion.convert_source_file`` (the
contract's definition of ``records``).
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mt4plc.platforms.codesys.conversion import Codesys4ConversionError, convert_source_file
from mt4plc.platforms.codesys.layout import Codesys4ProjectLayout, discover_codesys4_project
from mt4plc.platforms.codesys.materializer import Codesys4Materializer, MaterializationResult
from mt4plc.platforms.codesys.scriptengine import ScriptBuilder

R6_FBSDEV = (
    Path(__file__).parents[3] / "fixtures" / "reference" / "R6_handmade" / "R6_handmade.fbsdev"
)
N_SOURCES = 16  # R6: the files under Application.iecapp^ (layout contract: every .st file)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    destination = tmp_path / "src" / "R6.fbsdev"
    shutil.copytree(R6_FBSDEV, destination)
    return destination


@pytest.fixture
def layout(project: Path) -> Codesys4ProjectLayout:
    return discover_codesys4_project(project)


class SpyBuilder:
    """Records the call of ``build_materialize_project_script`` and returns a fixed script."""

    def __init__(self, script: str = "SCRIPT-FROM-SPY") -> None:
        self.script = script
        self.calls: list[dict[str, Any]] = []

    def build_materialize_project_script(
        self,
        project_path: str,
        conversion_log_path: str,
        device_name: str | None,
        device_type: int | None,
        device_id: str | None,
        device_version: str | None,
        library_ids: Any,
        library_placeholders: Any,
        task_groups: Any,
        objects: Any,
    ) -> str:
        self.calls.append(
            {
                "project_path": project_path,
                "conversion_log_path": conversion_log_path,
                "device_name": device_name,
                "device_type": device_type,
                "device_id": device_id,
                "device_version": device_version,
                "library_ids": library_ids,
                "library_placeholders": library_placeholders,
                "task_groups": task_groups,
                "objects": objects,
            }
        )
        return self.script


class FakeAdapter:
    """The two adapter methods the contract names; ``_run_script`` creates the project file."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.run_error: Exception | None = None
        self.validate_error: Exception | None = None
        self.folder_at_run: list[str] | None = None

    def _run_script(self, *, project_path: Any, script_content: str, step_name: str) -> None:
        self.calls.append(
            ("run", {"project_path": project_path, "script": script_content, "step": step_name})
        )
        self.folder_at_run = sorted(p.name for p in Path(project_path).parent.iterdir())
        if self.run_error is not None:
            raise self.run_error
        Path(project_path).write_text("a 3.5 project", encoding="utf-8")

    def validate_project_build(self, project: Any, messages: Any, inventory: Any) -> None:
        self.calls.append(("validate", (Path(project), Path(messages), Path(inventory))))
        if self.validate_error is not None:
            raise self.validate_error

    @property
    def kinds(self) -> list[str]:
        return [kind for kind, _ in self.calls]


def _materialize(
    layout: Codesys4ProjectLayout,
    adapter: FakeAdapter,
    out: Path,
    *,
    builder: Any = None,
) -> MaterializationResult:
    return Codesys4Materializer(builder).materialize(
        adapter,  # type: ignore[arg-type]
        layout,
        out / "p.project",
        out / "conversion.log",
        out / "build.log",
        out / "inventory.txt",
    )


def _manifest(out: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((out / "p.manifest.json").read_text(encoding="utf-8"))
    return manifest


# ----------------------------------------------------------------------------- small interface


def test_manifest_version_is_two() -> None:
    assert Codesys4Materializer.MANIFEST_VERSION == 2


def test_manifest_path_is_next_to_the_project_named_after_its_stem(tmp_path: Path) -> None:
    assert (
        Codesys4Materializer.manifest_path(tmp_path / "a" / "proj.project")
        == tmp_path / "a" / "proj.manifest.json"
    )
    assert (
        Codesys4Materializer.manifest_path(str(tmp_path / "x.project"))
        == tmp_path / "x.manifest.json"
    )
    # only the last suffix is the project's: dots in the stem stay
    assert (
        Codesys4Materializer.manifest_path(tmp_path / "my.proj.project")
        == tmp_path / "my.proj.manifest.json"
    )


@given(stem=st.text(alphabet="abcXYZ019_-", min_size=1, max_size=12))
def test_manifest_path_property(stem: str) -> None:
    folder = Path(os.path.abspath("some")) / "folder"
    assert (
        Codesys4Materializer.manifest_path(folder / f"{stem}.project")
        == folder / f"{stem}.manifest.json"
    )


def test_materialization_result_is_frozen_with_reused_false_by_default(tmp_path: Path) -> None:
    result = MaterializationResult(tmp_path / "p", tmp_path / "c", 3)
    assert result.reused is False
    assert (result.project_path, result.conversion_log_path, result.object_count) == (
        tmp_path / "p",
        tmp_path / "c",
        3,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.object_count = 4  # type: ignore[misc]
    assert MaterializationResult(tmp_path / "p", tmp_path / "c", 3) == result


# ----------------------------------------------------------------------------- prepare


class TestPrepare:
    @pytest.mark.parametrize("field", ["device_name", "device_type", "device_id", "device_version"])
    def test_missing_device_metadata_is_a_value_error(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, field: str
    ) -> None:
        changes: dict[str, Any] = {field: None}
        incomplete = dataclasses.replace(layout, **changes)
        with pytest.raises(
            ValueError, match="CODESYS 4 project does not provide complete device metadata"
        ):
            Codesys4Materializer().prepare(incomplete, tmp_path / "p.project", tmp_path / "c.log")

    def test_records_are_the_conversion_of_every_source_in_order(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        _, _, records = Codesys4Materializer().prepare(
            layout, tmp_path / "p.project", tmp_path / "c.log"
        )
        expected = tuple(
            convert_source_file(source, source.path.read_text(encoding="utf-8"))
            for source in layout.source_files
        )
        assert len(records) == N_SOURCES
        assert records == expected

    def test_text_is_read_as_utf8_with_an_optional_bom(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        target = next(s for s in layout.source_files if s.object_name == "Fn_Clamp")
        raw = target.path.read_bytes()
        target.path.write_bytes(b"\xef\xbb\xbf" + raw)
        _, _, records = Codesys4Materializer().prepare(
            layout, tmp_path / "p.project", tmp_path / "c.log"
        )
        record = next(r for r in records if r.source.object_name == "Fn_Clamp")
        assert record.declaration.startswith("FUNCTION Fn_Clamp")  # no BOM in the text
        assert record.return_type == "INT"

    def test_a_non_ascii_character_is_read_as_utf8(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        target = next(s for s in layout.source_files if s.object_name == "Fn_Clamp")
        target.path.write_text(
            target.path.read_text(encoding="utf-8").replace(
                "END_FUNCTION", "(* é中 *)\nEND_FUNCTION"
            ),
            encoding="utf-8",
        )
        _, _, records = Codesys4Materializer().prepare(
            layout, tmp_path / "p.project", tmp_path / "c.log"
        )
        record = next(r for r in records if r.source.object_name == "Fn_Clamp")
        assert "é中" in record.implementation

    def test_a_conversion_error_propagates(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        target = next(s for s in layout.source_files if s.object_name == "Fn_Clamp")
        target.path.write_text("// no header here\nx := 1;\n", encoding="utf-8")
        with pytest.raises(Codesys4ConversionError):
            Codesys4Materializer().prepare(layout, tmp_path / "p.project", tmp_path / "c.log")

    def test_the_builder_gets_absolute_paths_the_layout_and_the_records(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        spy = SpyBuilder("THE-SCRIPT")
        script, log, records = Codesys4Materializer(spy).prepare(  # type: ignore[arg-type]
            layout, Path("out") / "p.project", Path("logs") / "c.log"
        )
        assert script == "THE-SCRIPT"
        (call,) = spy.calls
        assert Path(call["project_path"]) == tmp_path / "out" / "p.project"
        assert Path(call["conversion_log_path"]) == tmp_path / "logs" / "c.log"
        assert Path(call["project_path"]).is_absolute()
        assert Path(call["conversion_log_path"]).is_absolute()
        assert log == tmp_path / "logs" / "c.log"
        assert (
            call["device_name"],
            call["device_type"],
            call["device_id"],
            call["device_version"],
        ) == (
            "CODESYS_Control_Win_V3_x64_v3_5_21_5",
            4096,
            "0000 0004",
            "3.5.21.50",
        )
        assert tuple(call["library_ids"]) == layout.library_ids
        assert tuple(call["library_placeholders"]) == layout.library_placeholders
        assert tuple(call["task_groups"]) == layout.task_groups
        assert tuple(call["objects"]) == records

    def test_parent_folders_of_both_paths_are_created(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        out = tmp_path / "a" / "b" / "p.project"
        log = tmp_path / "c" / "d" / "e" / "conv.log"
        Codesys4Materializer(SpyBuilder()).prepare(layout, out, log)  # type: ignore[arg-type]
        assert out.parent.is_dir()
        assert log.parent.is_dir()
        assert not out.exists()
        assert not log.exists()

    def test_the_default_builder_is_the_script_builder(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        script, _, _ = Codesys4Materializer().prepare(
            layout, tmp_path / "p.project", tmp_path / "c.log"
        )
        assert isinstance(script, str)
        assert repr(str(tmp_path / "p.project")) in script
        assert repr(str(tmp_path / "c.log")) in script
        assert script == ScriptBuilder().build_materialize_project_script(
            str(tmp_path / "p.project"),
            str(tmp_path / "c.log"),
            layout.device_name,
            layout.device_type,
            layout.device_id,
            layout.device_version,
            layout.library_ids,
            layout.library_placeholders,
            layout.task_groups,
            Codesys4Materializer().prepare(layout, tmp_path / "p.project", tmp_path / "c.log")[2],
        )


# ----------------------------------------------------------------------------- materialize


class TestMaterialize:
    def test_a_first_run_converts_builds_and_writes_the_manifest(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        out = tmp_path / "out"
        spy = SpyBuilder("JOB-SCRIPT")
        result = _materialize(layout, adapter, out, builder=spy)
        assert adapter.kinds == ["run", "validate"]  # the script first, then the build
        _, run = adapter.calls[0]
        assert Path(run["project_path"]) == out / "p.project"
        assert run["script"] == "JOB-SCRIPT"
        assert run["step"] == "materialize"
        _, (project, messages, inventory) = adapter.calls[1]
        assert (project, messages, inventory) == (
            out / "p.project",
            out / "build.log",
            out / "inventory.txt",
        )
        assert result == MaterializationResult(
            out / "p.project", out / "conversion.log", N_SOURCES, reused=False
        )
        manifest = _manifest(out)
        assert manifest["manifest_version"] == 2
        assert Path(manifest["project_path"]) == out / "p.project"
        assert Path(manifest["conversion_log_path"]) == out / "conversion.log"
        assert Path(manifest["build_log_path"]) == out / "build.log"
        assert manifest["object_count"] == N_SOURCES
        assert isinstance(manifest["source_hash"], str)
        assert manifest["source_hash"]

    def test_string_paths_are_accepted(self, layout: Codesys4ProjectLayout, tmp_path: Path) -> None:
        adapter = FakeAdapter()
        result = Codesys4Materializer(SpyBuilder()).materialize(  # type: ignore[arg-type]
            adapter,  # type: ignore[arg-type]
            layout,
            str(tmp_path / "p.project"),
            str(tmp_path / "c.log"),
            str(tmp_path / "b.log"),
            str(tmp_path / "i.txt"),
        )
        assert result.project_path == tmp_path / "p.project"
        assert result.conversion_log_path == tmp_path / "c.log"

    def test_incomplete_device_metadata_stops_before_anything_runs(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        with pytest.raises(ValueError, match="complete device metadata"):
            _materialize(dataclasses.replace(layout, device_id=None), adapter, tmp_path)
        assert adapter.calls == []

    def test_a_second_run_with_the_same_sources_reuses_the_project(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path, builder=SpyBuilder())
        adapter.calls.clear()
        again = _materialize(layout, adapter, tmp_path, builder=SpyBuilder())
        assert adapter.calls == []  # nothing runs
        assert again == MaterializationResult(
            tmp_path / "p.project", tmp_path / "conversion.log", N_SOURCES, True
        )

    def test_the_object_count_of_a_reuse_comes_from_the_manifest(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        manifest = _manifest(tmp_path)
        manifest["object_count"] = 777
        (tmp_path / "p.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        assert _materialize(layout, adapter, tmp_path).object_count == 777
        assert adapter.kinds == ["run", "validate"]

    def test_a_missing_project_file_is_not_reused(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        (tmp_path / "p.project").unlink()
        result = _materialize(layout, adapter, tmp_path)
        assert result.reused is False
        assert adapter.kinds == ["run", "validate", "run", "validate"]

    def test_a_manifest_of_another_version_is_not_reused(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        manifest = _manifest(tmp_path)
        manifest["manifest_version"] = 1
        (tmp_path / "p.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        assert _materialize(layout, adapter, tmp_path).reused is False
        assert _manifest(tmp_path)["manifest_version"] == 2  # rewritten

    def test_a_missing_manifest_is_not_reused(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        (tmp_path / "p.manifest.json").unlink()
        assert _materialize(layout, adapter, tmp_path).reused is False

    def test_a_manifest_with_another_hash_is_not_reused(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        manifest = _manifest(tmp_path)
        manifest["source_hash"] = "0" * len(manifest["source_hash"])
        (tmp_path / "p.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        assert _materialize(layout, adapter, tmp_path).reused is False

    def test_an_unreadable_manifest_is_not_reused(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        # The contract does not say what a damaged manifest means; the safe reading is "run again".
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        (tmp_path / "p.manifest.json").write_text("{ not json", encoding="utf-8")
        assert _materialize(layout, adapter, tmp_path).reused is False

    def test_only_the_tool_owned_files_of_a_previous_project_are_removed(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        out = tmp_path / "out"
        out.mkdir()
        for name in (
            "p.project",
            "p-1.opt",
            "p-abc.opt",
            "p.~u",
            "p.manifest.json",
            # not the tool's: must survive
            "p2.project",
            "other.project",
            "other-1.opt",
            "p.opt",
            "p.txt",
            "notes.md",
            "build.log",
        ):
            (out / name).write_text("old", encoding="utf-8")
        (out / "p-dir.opt").mkdir()  # a folder is not a file of the tool either
        adapter = FakeAdapter()
        _materialize(layout, adapter, out)
        assert adapter.folder_at_run == sorted(
            [
                "p2.project",
                "other.project",
                "other-1.opt",
                "p.opt",
                "p.txt",
                "notes.md",
                "build.log",
                "p-dir.opt",
            ]
        )

    def test_a_changed_source_materializes_again_and_removes_the_old_project(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        target = next(s for s in layout.source_files if s.object_name == "Fn_Clamp")
        target.path.write_bytes(target.path.read_bytes() + b"\r\n// changed\r\n")
        result = _materialize(layout, adapter, tmp_path)
        assert result.reused is False
        assert adapter.kinds == ["run", "validate", "run", "validate"]
        assert "p.project" not in (adapter.folder_at_run or [])  # removed before the second run

    def test_a_failing_conversion_script_propagates_and_leaves_no_manifest(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        adapter.run_error = RuntimeError("script exploded")
        with pytest.raises(RuntimeError, match="script exploded"):
            _materialize(layout, adapter, tmp_path)
        assert adapter.kinds == ["run"]  # no build after a failed conversion
        assert not (tmp_path / "p.manifest.json").exists()

    def test_a_failing_build_propagates_and_leaves_no_manifest(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        adapter.validate_error = RuntimeError("build has 3 errors")
        with pytest.raises(RuntimeError, match="build has 3 errors"):
            _materialize(layout, adapter, tmp_path)
        assert not (tmp_path / "p.manifest.json").exists()
        adapter.validate_error = None
        assert (
            _materialize(layout, adapter, tmp_path).reused is False
        )  # so the next call tries again


# ----------------------------------------------------------------------------- source_hash


def _hash_of(layout: Codesys4ProjectLayout, tmp_path: Path, name: str) -> str:
    out = tmp_path / name
    _materialize(layout, FakeAdapter(), out)
    return str(_manifest(out)["source_hash"])


class TestSourceHash:
    def test_it_is_stable(self, layout: Codesys4ProjectLayout, tmp_path: Path) -> None:
        assert _hash_of(layout, tmp_path, "one") == _hash_of(layout, tmp_path, "two")

    def test_it_does_not_depend_on_where_the_project_is(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        # paths are relative to the project root; the output location is not part of the hash
        elsewhere = tmp_path / "elsewhere" / "deeper" / "R6.fbsdev"
        shutil.copytree(R6_FBSDEV, elsewhere)
        assert _hash_of(discover_codesys4_project(elsewhere), tmp_path, "b") == _hash_of(
            layout, tmp_path, "a"
        )

    def test_dict_key_order_does_not_matter(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        # contract: the task groups are hashed as JSON with sorted keys
        reordered = tuple(
            {
                "tasks": {
                    name: dict(reversed(list(task.items())))
                    for name, task in group["tasks"].items()  # type: ignore[attr-defined]
                },
                "name": group["name"],
            }
            for group in layout.task_groups
        )
        assert reordered != ()
        assert list(reordered[0]) != list(layout.task_groups[0])
        assert _hash_of(
            dataclasses.replace(layout, task_groups=reordered), tmp_path, "r"
        ) == _hash_of(layout, tmp_path, "o")

    @pytest.mark.parametrize(
        ("label", "change"),
        [
            ("device_name", lambda lay: {"device_name": lay.device_name + "X"}),
            ("device_type", lambda lay: {"device_type": lay.device_type + 1}),
            ("device_id", lambda lay: {"device_id": "0000 0005"}),
            ("device_version", lambda lay: {"device_version": "3.5.22.30"}),
            ("library_ids", lambda lay: {"library_ids": (*lay.library_ids, "Extra Lib, 1.0 (x)")}),
            ("library_ids_removed", lambda lay: {"library_ids": ()}),
            (
                "placeholders",
                lambda lay: {
                    "library_placeholders": (*lay.library_placeholders, ("Other", "Other, * (X)"))
                },
            ),
            (
                "task_groups",
                lambda lay: {
                    "task_groups": (
                        {
                            "name": "IEC-Tasks",
                            "tasks": {
                                "DefaultTask": {
                                    **lay.task_groups[0]["tasks"]["DefaultTask"],
                                    "interval_ms": 7,
                                }
                            },
                        },
                    )
                },
            ),
        ],
    )
    def test_a_change_of_a_field_it_covers_changes_the_hash(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, label: str, change: Any
    ) -> None:
        changed = dataclasses.replace(layout, **change(layout))
        assert _hash_of(changed, tmp_path, "changed") != _hash_of(layout, tmp_path, "base"), label

    @pytest.mark.parametrize(
        "edit",
        [
            lambda raw: raw + b"\r\n",
            lambda raw: raw.replace(b"Lo", b"Lx", 1),
            lambda raw: b"\xef\xbb\xbf" + raw,  # a BOM is a different file
            lambda raw: raw.replace(b"\r\n", b"\n"),  # so are other line endings
        ],
    )
    def test_the_bytes_of_a_source_file_change_the_hash(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, edit: Any
    ) -> None:
        base = _hash_of(layout, tmp_path, "base")
        target = next(s for s in layout.source_files if s.object_name == "Fn_Clamp")
        target.path.write_bytes(edit(target.path.read_bytes()))
        assert _hash_of(layout, tmp_path, "edited") != base

    def test_the_relative_path_of_a_source_changes_the_hash(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        sources = list(layout.source_files)
        index = next(i for i, s in enumerate(sources) if s.object_name == "Fn_Clamp")
        sources[index] = dataclasses.replace(
            sources[index], relative_path=Path("Elsewhere") / "Fn_Clamp.fn.st"
        )
        moved = dataclasses.replace(layout, source_files=tuple(sources))
        assert _hash_of(moved, tmp_path, "m") != _hash_of(layout, tmp_path, "b")

    def test_the_order_of_the_records_changes_the_hash(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        swapped = dataclasses.replace(layout, source_files=tuple(reversed(layout.source_files)))
        assert _hash_of(swapped, tmp_path, "s") != _hash_of(layout, tmp_path, "b")

    def test_a_change_makes_a_new_materialization(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        changed = dataclasses.replace(layout, device_version="3.5.22.30")
        assert _materialize(changed, adapter, tmp_path).reused is False
        assert _manifest(tmp_path)["source_hash"] == _hash_of(changed, tmp_path, "other")
        assert _materialize(changed, adapter, tmp_path).reused is True


def test_cwd_does_not_matter_for_relative_output_paths(
    layout: Codesys4ProjectLayout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    adapter = FakeAdapter()
    result = Codesys4Materializer(SpyBuilder()).materialize(  # type: ignore[arg-type]
        adapter,  # type: ignore[arg-type]
        layout,
        "rel/p.project",
        "rel/c.log",
        "rel/b.log",
        "rel/i.txt",
    )
    assert os.path.isabs(result.project_path)
    assert result.project_path == tmp_path / "rel" / "p.project"
    _, run = adapter.calls[0]
    assert Path(run["project_path"]) == tmp_path / "rel" / "p.project"


# ----------------------------------------------------------------------------- the manifest


class TestDamagedManifest:
    """Contract: a damaged manifest means rebuild, never an error."""

    def _damage_and_run(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, content: bytes
    ) -> tuple[FakeAdapter, MaterializationResult]:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        (tmp_path / "p.manifest.json").write_bytes(content)
        adapter.calls.clear()
        return adapter, _materialize(layout, adapter, tmp_path)

    @pytest.mark.parametrize(
        "content",
        [
            b"{ not json",
            b"",
            b"\xff\xfe\x00\x01",  # not UTF-8 (rebuild since the second review)
            b"[]",
            b"[1, 2]",
            b'[{"manifest_version": 2}]',
            b'"a string"',
            b"5",
            b"null",
            b"true",
            b"{}",
            b'{"manifest_version": 2}',
            b'{"manifest_version": 2, "source_hash": 5}',
            b'{"source_hash": "abc"}',
        ],
    )
    def test_it_is_rebuilt(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, content: bytes
    ) -> None:
        adapter, result = self._damage_and_run(layout, tmp_path, content)
        assert result.reused is False
        assert adapter.kinds == ["run", "validate"]
        assert _manifest(tmp_path)["manifest_version"] == 2  # and a good manifest is written
        assert _materialize(layout, adapter, tmp_path).reused is True  # ... which is then reused

    def test_a_manifest_that_is_a_json_list_is_not_an_attribute_error(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        # fixed after the clean-room review: a list raised AttributeError
        _, result = self._damage_and_run(layout, tmp_path, b'["manifest_version", 2]')
        assert result.reused is False


class TestObjectCountOfAReuse:
    """Contract: `int(manifest["object_count"])`, or the number of records when the key is
    missing; it is not checked against the records."""

    def _reuse(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, value: Any, *, drop: bool
    ) -> Any:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        manifest = _manifest(tmp_path)
        if drop:
            del manifest["object_count"]
        else:
            manifest["object_count"] = value
        (tmp_path / "p.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        adapter.calls.clear()
        result = _materialize(layout, adapter, tmp_path)
        assert adapter.calls == []  # reused
        return result

    @pytest.mark.parametrize(
        ("value", "expected"), [(5, 5), ("5", 5), (5.9, 5), (0, 0), (True, 1), ("007", 7)]
    )
    def test_the_value_is_converted_with_int(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, value: Any, expected: int
    ) -> None:
        result = self._reuse(layout, tmp_path, value, drop=False)
        assert result.reused is True
        assert result.object_count == expected
        assert type(result.object_count) is int

    def test_a_missing_key_is_the_number_of_records(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        result = self._reuse(layout, tmp_path, None, drop=True)
        assert result.reused is True
        assert result.object_count == N_SOURCES

    @pytest.mark.parametrize(
        ("value", "error"), [("abc", ValueError), (None, TypeError), ([1], TypeError)]
    )
    def test_a_value_int_rejects_is_an_error_of_materialize(
        self, layout: Codesys4ProjectLayout, tmp_path: Path, value: Any, error: type[Exception]
    ) -> None:
        # the quirk is documented (copy-first): not "a damaged manifest", so no rebuild
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        manifest = _manifest(tmp_path)
        manifest["object_count"] = value
        (tmp_path / "p.manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        adapter.calls.clear()
        with pytest.raises(error):
            _materialize(layout, adapter, tmp_path)
        assert adapter.calls == []

    def test_a_written_manifest_counts_the_records(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        _materialize(layout, FakeAdapter(), tmp_path)
        assert _manifest(tmp_path)["object_count"] == N_SOURCES


class TestManifestFile:
    def test_json_with_indent_two_in_utf8_with_lf_and_no_final_newline(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        _materialize(layout, FakeAdapter(), tmp_path)
        raw = (tmp_path / "p.manifest.json").read_bytes()
        data = json.loads(raw.decode("utf-8"))
        assert raw == json.dumps(data, indent=2).encode("utf-8")  # hand-built: indent 2, no \n
        assert b"\r" not in raw
        assert not raw.endswith(b"\n")
        assert raw.startswith(b'{\n  "')

    def test_the_six_keys_and_their_values(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        out = tmp_path / "out"
        _materialize(layout, FakeAdapter(), out)
        manifest = _manifest(out)
        assert set(manifest) == {
            "manifest_version",
            "project_path",
            "source_hash",
            "object_count",
            "conversion_log_path",
            "build_log_path",
        }

    def test_after_a_failed_rebuild_there_is_no_manifest_and_the_next_call_rebuilds(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        target = next(s for s in layout.source_files if s.object_name == "Fn_Clamp")
        original = target.path.read_bytes()
        target.path.write_bytes(original + b"\n// changed\n")
        adapter.validate_error = RuntimeError("build has 1 error")
        with pytest.raises(RuntimeError, match="build has 1 error"):
            _materialize(layout, adapter, tmp_path)
        assert not (tmp_path / "p.manifest.json").exists()  # the old one is gone as well
        adapter.validate_error = None
        target.path.write_bytes(original)  # back to the first sources: still a rebuild
        adapter.calls.clear()
        assert _materialize(layout, adapter, tmp_path).reused is False
        assert adapter.kinds == ["run", "validate"]


class TestSourceHashFormat:
    def test_it_is_a_sha256_hex_digest(self, layout: Codesys4ProjectLayout, tmp_path: Path) -> None:
        _materialize(layout, FakeAdapter(), tmp_path)
        assert re.fullmatch(r"[0-9a-f]{64}", _manifest(tmp_path)["source_hash"])

    def test_files_that_are_not_records_do_not_change_it(
        self, layout: Codesys4ProjectLayout, project: Path, tmp_path: Path
    ) -> None:
        # contract: "Nothing else is covered: other files of the project ... do not change the hash"
        adapter = FakeAdapter()
        _materialize(layout, adapter, tmp_path)
        (project / "README.txt").write_text("not a source", encoding="utf-8")
        (project / "Application.iecapp^" / "notes.txt").write_text("x", encoding="utf-8")
        (project / "ProjectInfo.json.bak").write_text("{}", encoding="utf-8")
        again = discover_codesys4_project(project)
        assert len(again.source_files) == len(layout.source_files)
        adapter.calls.clear()
        assert _materialize(again, adapter, tmp_path).reused is True


class TestSourceHashByHand:
    """The digest the contract defines, computed here from its text."""

    @staticmethod
    def _expected(layout: Codesys4ProjectLayout) -> str:
        head = json.dumps(
            {
                "device": (
                    layout.device_name,
                    layout.device_type,
                    layout.device_id,
                    layout.device_version,
                ),
                "libraries": layout.library_ids,
                "placeholders": layout.library_placeholders,
                "tasks": layout.task_groups,
            },
            sort_keys=True,
            default=list,
        )
        digest = hashlib.sha256()
        digest.update(head.encode("utf-8"))
        for source in layout.source_files:
            digest.update(str(source.relative_path).encode("utf-8"))
            digest.update(source.path.read_bytes())
        return digest.hexdigest()

    def test_the_manifest_holds_the_digest_of_the_contracts_input(
        self, layout: Codesys4ProjectLayout, tmp_path: Path
    ) -> None:
        _materialize(layout, FakeAdapter(), tmp_path)
        assert _manifest(tmp_path)["source_hash"] == self._expected(layout)

    def test_a_small_hand_built_layout(self, layout: Codesys4ProjectLayout, tmp_path: Path) -> None:
        small = dataclasses.replace(
            layout,
            device_name="Dev",
            device_type=4096,
            device_id="0000 0004",
            device_version="3.5.1.0",
            library_ids=("Lib A, 1.0 (X)",),
            library_placeholders=(("Core", "Core, * (X)"),),
            task_groups=(),
            source_files=layout.source_files[:2],
        )
        head = (
            '{"device": ["Dev", 4096, "0000 0004", "3.5.1.0"], "libraries": ["Lib A, 1.0 (X)"], '
            '"placeholders": [["Core", "Core, * (X)"]], "tasks": []}'
        )
        digest = hashlib.sha256(head.encode("utf-8"))
        for source in small.source_files:
            digest.update(str(source.relative_path).encode("utf-8"))
            digest.update(source.path.read_bytes())
        _materialize(small, FakeAdapter(), tmp_path)
        assert _manifest(tmp_path)["source_hash"] == digest.hexdigest()
