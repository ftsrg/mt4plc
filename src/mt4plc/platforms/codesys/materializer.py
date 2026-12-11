"""CODESYS 4 to CODESYS 3.5 throwaway-project materialization.

Copied (plan §9.0, copy-first) from the old tool, ``adapters/codesys4_materializer.py`` at the
commit pinned in ``docs/reference-pins.md``. Changes: imports; typing (``adapter`` is the copied
``Codesys35Adapter``); ``materialize`` takes ``inventory_path`` and passes it to the build
validation, which writes the object inventory of the check record there (plan §3.3). Fix
(phase 4 clean-room review): the manifest is written with LF line endings (CRLF under Windows
text defaults before; mt4plc writes no CR, phase 1); a manifest that is JSON but not an object
is treated as damaged (rebuild) instead of raising ``AttributeError``, and so is one that is not
UTF-8 (it raised ``UnicodeDecodeError``).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mt4plc.platforms.codesys.conversion import Codesys35ObjectSource, convert_source_file
from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectLayout,
    to_extended_path,
    to_normal_path,
)
from mt4plc.platforms.codesys.scriptengine import Codesys35Adapter, ScriptBuilder
from mt4plc.textfile import ENCODING, ENCODING_SIG


@dataclass(frozen=True)
class MaterializationResult:
    project_path: Path
    conversion_log_path: Path
    object_count: int
    reused: bool = False


class Codesys4Materializer:
    """Prepare a retained CODESYS 3.5 project from a native CODESYS 4 copy."""

    MANIFEST_VERSION = 2

    def __init__(
        self,
        script_builder: ScriptBuilder | None = None,
    ):
        self.script_builder = script_builder or ScriptBuilder()

    def prepare(
        self,
        layout: Codesys4ProjectLayout,
        output_project: str | Path,
        conversion_log_path: str | Path,
    ) -> tuple[str, Path, tuple[Codesys35ObjectSource, ...]]:
        """Build a from-scratch one-pass Script Engine materialization."""
        required_metadata = (
            layout.device_name,
            layout.device_type,
            layout.device_id,
            layout.device_version,
        )
        if any(value is None for value in required_metadata):
            raise ValueError(
                "CODESYS 4 project does not provide complete device metadata"
            )
        output = to_normal_path(Path(output_project).resolve())
        to_extended_path(output).parent.mkdir(parents=True, exist_ok=True)

        records = tuple(
            convert_source_file(
                source,
                to_extended_path(source.path).read_text(encoding=ENCODING_SIG),
            )
            for source in layout.source_files
        )
        conversion_log = to_normal_path(Path(conversion_log_path).resolve())
        to_extended_path(conversion_log).parent.mkdir(parents=True, exist_ok=True)
        script = self.script_builder.build_materialize_project_script(
            project_path=str(output),
            conversion_log_path=str(conversion_log),
            device_name=layout.device_name,
            device_type=layout.device_type,
            device_id=layout.device_id,
            device_version=layout.device_version,
            library_ids=layout.library_ids,
            library_placeholders=layout.library_placeholders,
            task_groups=layout.task_groups,
            objects=records,
        )
        return script, conversion_log, records

    @classmethod
    def manifest_path(cls, output_project: str | Path) -> Path:
        """Return the persisted manifest path for a materialized project."""
        return to_normal_path(Path(output_project).resolve()).with_suffix(".manifest.json")

    @classmethod
    def _source_hash(
        cls,
        layout: Codesys4ProjectLayout,
        records: tuple[Codesys35ObjectSource, ...],
    ) -> str:
        digest = hashlib.sha256()
        metadata = {
            "device": (
                layout.device_name,
                layout.device_type,
                layout.device_id,
                layout.device_version,
            ),
            "libraries": layout.library_ids,
            "placeholders": layout.library_placeholders,
            "tasks": layout.task_groups,
        }
        digest.update(
            json.dumps(metadata, sort_keys=True, default=list).encode(ENCODING)
        )
        for record in records:
            digest.update(str(record.source.relative_path).encode(ENCODING))
            digest.update(to_extended_path(record.source.path).read_bytes())
        return digest.hexdigest()

    @classmethod
    def _read_reusable_manifest(
        cls,
        layout: Codesys4ProjectLayout,
        output_project: Path,
        records: tuple[Codesys35ObjectSource, ...],
    ) -> dict[str, Any] | None:
        manifest_path = cls.manifest_path(output_project)
        if not output_project.is_file() or not manifest_path.is_file():
            return None
        try:
            manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding=ENCODING))
        except (OSError, ValueError):  # ValueError: not UTF-8 (UnicodeDecodeError), not JSON
            return None
        if not isinstance(manifest, dict):  # damaged: valid JSON, but not a manifest
            return None
        if (
            manifest.get("manifest_version") != cls.MANIFEST_VERSION
            or manifest.get("source_hash") != cls._source_hash(layout, records)
        ):
            return None
        return manifest

    @staticmethod
    def _remove_existing_project_artifacts(output_project: Path) -> None:
        """Remove only the tool-owned project and same-basename CODESYS sidecars."""
        candidates = {output_project}
        candidates.update(output_project.parent.glob(output_project.stem + "-*.opt"))
        candidates.update(
            output_project.parent / name
            for name in (
                output_project.stem + ".~u",
                output_project.stem + ".manifest.json",
            )
        )
        for candidate in candidates:
            if candidate.is_file():
                candidate.unlink()

    def materialize(
        self,
        adapter: Codesys35Adapter,
        layout: Codesys4ProjectLayout,
        output_project: str | Path,
        conversion_log_path: str | Path,
        build_log_path: str | Path,
        inventory_path: str | Path,
    ) -> MaterializationResult:
        """Reuse or create a retained project and validate its build."""
        script, conversion_log, records = self.prepare(
            layout,
            output_project,
            conversion_log_path,
        )
        output = to_normal_path(Path(output_project).resolve())
        reusable = self._read_reusable_manifest(layout, output, records)
        if reusable is not None:
            return MaterializationResult(
                project_path=output,
                conversion_log_path=conversion_log,
                object_count=int(reusable.get("object_count", len(records))),
                reused=True,
            )

        self._remove_existing_project_artifacts(output)
        adapter._run_script(
            project_path=str(output),
            script_content=script,
            step_name="materialize",
        )
        build_log = to_normal_path(Path(build_log_path).resolve())
        adapter.validate_project_build(str(output), str(build_log), str(inventory_path))
        manifest = {
            "manifest_version": self.MANIFEST_VERSION,
            "project_path": str(output),
            "source_hash": self._source_hash(layout, records),
            "object_count": len(records),
            "conversion_log_path": str(conversion_log),
            "build_log_path": str(build_log),
        }
        self.manifest_path(output).write_text(
            json.dumps(manifest, indent=2),
            encoding=ENCODING, newline="\n",
        )
        return MaterializationResult(
            project_path=output,
            conversion_log_path=conversion_log,
            object_count=len(records),
        )
