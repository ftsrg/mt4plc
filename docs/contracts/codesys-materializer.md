# Contract: `mt4plc.platforms.codesys.materializer` (copied, plan §9.0)

Turns a CODESYS 4 project (as `layout` reads it) into a CODESYS 3.5 project in one Script Engine
pass, then builds it. The 3.5 project is created from scratch (no base project is needed).

Source: the old tool, `adapters/codesys4_materializer.py` at the pinned commit. Changes: imports;
`materialize` takes `inventory_path` (passed to the build, which writes the object inventory of
the check record, plan §3.3); fixes after the clean-room review: the manifest is written with LF,
and a manifest that is JSON but not an object, or not UTF-8, means rebuild.

## Interface

- `Codesys4Materializer(script_builder=None)` (default `ScriptBuilder()`); `MANIFEST_VERSION = 2`.
- `.prepare(layout, output_project, conversion_log_path) -> (script, conversion_log, records)`:
  - `ValueError("CODESYS 4 project does not provide complete device metadata")` when any of
    `device_name`, `device_type`, `device_id`, `device_version` is `None`.
  - `records` = `conversion.convert_source_file(source, text)` for every `layout.source_files`
    entry, in order (text read as UTF-8 with optional BOM); conversion errors propagate.
  - `script` = `ScriptBuilder.build_materialize_project_script(...)` with the absolute output
    path, the absolute conversion log path, the layout's device, libraries, placeholders and
    task groups, and the records. Creates the parent folders of both paths.
- `.materialize(adapter, layout, output_project, conversion_log_path, build_log_path,
  inventory_path) -> MaterializationResult`:
  1. `prepare`.
  2. **Reuse**: when `output_project` is a file and its manifest (`<output_project stem>
     .manifest.json` next to it) is a file holding a JSON object with `manifest_version == 2`
     and the same `source_hash`, nothing runs; the result has `reused=True` and
     `object_count = int(manifest["object_count"])`, or the number of records when the key is
     missing. Quirk (kept, copy-first): `object_count` is not checked against the records; a
     string such as `"5"` gives 5, and a value `int()` rejects (`"abc"`, `null`) raises
     `ValueError` / `TypeError` from `materialize`.
     **A damaged manifest means rebuild**, never an error: unreadable (`OSError`), not UTF-8
     (fixed after the second clean-room review: it raised `UnicodeDecodeError`), not valid JSON,
     or valid JSON that is not an object (fixed after the first review: a list raised
     `AttributeError`), a missing or different `manifest_version` or `source_hash`.
  3. Else removes the tool-owned files of a previous project (`<stem>.project`, `<stem>-*.opt`,
     `<stem>.~u`, `<stem>.manifest.json` in that folder; nothing else), runs the script with
     `adapter._run_script(project_path=output, script_content=script, step_name="materialize")`,
     then `adapter.validate_project_build(output, build_log_path, inventory_path)` (errors
     propagate), and writes the manifest: `manifest_version`, `project_path`, `source_hash`,
     `object_count` (the number of records), `conversion_log_path`, `build_log_path` (JSON with
     indent 2, UTF-8, LF line endings, no final newline). When the script or the build fails, no
     manifest is written, so the next call rebuilds.
- `.manifest_path(output_project) -> Path` (class method): the path above.
- `MaterializationResult` (frozen): `project_path`, `conversion_log_path`, `object_count`,
  `reused=False`.

`source_hash` is the SHA-256 hex digest of: the device fields, library ids, placeholders and
task groups (as JSON with sorted keys), then, per record in order, the source's relative path
(UTF-8) and the file's bytes. Any change to those makes a new materialization. The exact input,
fed in this order with no separators:
1. `json.dumps({"device": (layout.device_name, layout.device_type, layout.device_id,
   layout.device_version), "libraries": layout.library_ids, "placeholders":
   layout.library_placeholders, "tasks": layout.task_groups}, sort_keys=True,
   default=list).encode("utf-8")` (Python's default separators `", "` / `": "`, ASCII escapes;
   tuples become arrays);
2. per record of `layout.source_files` order: `str(record.source.relative_path).encode("utf-8")`
   (the platform's separator, `\` on Windows), then the raw bytes of `record.source.path` (BOM
   and line endings included). Nothing else is
covered: other files of the project (e.g. other keys of the JSON files), the mt4plc version and
the script templates do not change the hash (`MANIFEST_VERSION` is raised by hand for that).

`adapter` is a `scriptengine.Codesys35Adapter` or a stand-in with `_run_script(project_path=...,
script_content=..., step_name=...)` and `validate_project_build(project, messages, inventory)`.

## Fixtures

- R6 and R1-R5 (`tests/fixtures/reference/*`) as layouts; `prepare` needs no CODESYS.
- Recorded `conversion.log` / `c3_build.log` of the old tool on R1-R5
  (`tests/fixtures/reference/RECORDED_OUTPUTS.md` section 2), and the phase 4 R6 logs
  (`tests/fixtures/codesys_outputs/SOURCE.md`).
- A real materialization is a `pytest -m codesys` test under `tools/codesys_lock.py`.

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.

- **M-T1 (exact error text).** Missing device metadata is `ValueError` with exactly the text
  `CODESYS 4 project does not provide complete device metadata` (test with `==` or an anchored
  match: a substring match also accepts a longer text).
- **M-T2 (`default=list` in the hash).** Values in the layout's metadata that JSON cannot encode
  but that are iterable are hashed as lists: a hand-built layout whose task group holds
  `{"calls": frozenset({"PLC_PRG"})}` hashes like the same layout with `{"calls": ["PLC_PRG"]}`
  (no error).

## Checkpoint 3 clean-up

Decided by the author on 2026-12-10 (TODO.md). **No behaviour change and no new clauses.** The text encoding names
are the constants of `mt4plc.textfile` (same values). Clause M-U1: nothing in the interface, the
inputs, the outputs or the error cases above changes; the existing tests pass unchanged.

## Mutation triage clauses (checkpoint 3)

Written by the triager from the clean-up mutation run of 2026-12-11
(`docs/phase-reports/cleanup-checkpoint3.md`, "Mutation gate (triager)"); checked against the
copied code. No code change.

- **M-U2 (the manifest under Windows defaults).** Under `windows_text_defaults`:
  - the manifest written by `materialize` (`<project>.manifest.json`, `json.dumps(manifest,
    indent=2)`) has `\n` line endings and no `\r`;
  - a manifest is read as UTF-8. A reusable manifest (as a first `materialize` wrote it) with an
    extra key holding a non-ASCII value, e.g. `"note": "Łódź"`, is still reused: the second
    `materialize` returns `reused=True` and does not run the build again. Read as cp1252 the same bytes would not decode
    (`Ł` is `C5 81` in UTF-8, and `81` is undefined in cp1252), so the manifest would count as
    damaged and the project would be built again. The text is contrived (mt4plc writes the
    manifest in ASCII). **This read half is not tested by author decision 2026-12-12**
    (checkpoint 6): the test was dropped and its mutant is a survivor left on purpose
    (`docs/phase-reports/checkpoint6-gates.md`).
