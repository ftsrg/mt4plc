# Contract: `mt4plc.platforms.codesys.layout` (copied, plan §9.0)

Reads a CODESYS 4 project folder (`<name>.fbsdev`) as the copied conversion, materializer and
harness need it: its source files with object metadata, its device, libraries and tasks. It does
not give mutation positions (that is `project.py`, the `Project` protocol).

Source: the old tool, `adapters/codesys4_project.py` at the pinned commit. Changes: typing; one
fix after the clean-room review (a `TaskConfiguration.json` that is not an object is a
`Codesys4ProjectError`).

## Interface

- `discover_codesys4_project(path) -> Codesys4ProjectLayout`
  - `path` is a `*.fbsdev` folder, or a folder that holds exactly one `*.fbsdev` folder.
  - Raises `Codesys4ProjectError` (a `ValueError`) when no project folder is found, when the
    folder holds zero or several `*.fbsdev` folders, when the project has not exactly one
    application folder `*.iecapp^`, when one source file declares more than one POU/object, when
    two source files define the same object under the same parent, and when `Devices/DeviceTree.json`,
    `Libraries.json` or `TaskConfiguration.json` is present but malformed (see below).
- `Codesys4ProjectLayout` (frozen): `project_root`, `application_root` (the `*.iecapp^` folder;
  also `application_path`), `source_files`, `libraries_path`, `libraries_lock_path`,
  `task_configuration_path`, `device_tree_path` (each `None` when the file is absent),
  `device_name`, `device_type` (int), `device_id` (str), `device_version` (str) (all `None`
  without `Devices/DeviceTree.json`), `library_ids`, `library_placeholders`, `task_groups`.
- `Codesys4SourceFile` (frozen): `path` (absolute), `relative_path` (to the project root),
  `object_name`, `object_kind`, `parent_object_name`, `declarations`, `folder_path`.
- `to_extended_path(p) -> Path`: on Windows, the absolute path with the `\\?\` prefix (added
  once; a path that already has it, or `//?/`, is returned unchanged). Elsewhere `Path(p)`.
- `to_normal_path(p) -> Path`: the path without a `\\?\` or `//?/` prefix.
- `Codesys4ProjectError(ValueError)`.

## Behaviour

**Source files.** Every file under the application folder (at any depth, `^` child folders
included) whose suffix is `.st`, `.itf`, `.meth`, `.prop` or `.alias`, except inside the folders
`.bootapp`, `.compileContexts`, `.intermediate`, `.library-cache`. Sorted by path.

- `object_name` / `object_kind` come from the file name: the suffixes `.alias`, `.prg.st`,
  `.fb.st`, `.fn.st`, `.itf.st`, `.meth.st`, `.prop.st`, `.itf`, `.meth`, `.prop` give the kinds
  `alias`, `prg`, `fb`, `fn`, `itf`, `meth`, `prop`, `itf`, `meth`, `prop`; the name is the file
  name without the suffix. Any other `.st` file has kind `unknown` and its stem (the name without
  the last suffix only) as name: `Globals.gvl.st` -> name `Globals.gvl`, kind `unknown`.
- Two source files with the same object name under the same parent are an error **whatever their
  kinds** (`X.fb.st` and `X.fn.st`, or `X.prg.st` and `X.st`, side by side).
- `parent_object_name`: for a file inside a `<file>^` folder, the object name of `<file>`
  (`FB_Valve.fb.st^/Open.meth.st` -> parent `FB_Valve`); `None` for a top-level object.
- `declarations`: for `.alias`, `(("TYPE", name),)` from the **first** `TYPE <name> :` line
  (empty if none; further `TYPE` lines are ignored, no error);
  otherwise every `PROGRAM|FUNCTION_BLOCK|FUNCTION|INTERFACE|METHOD|PROPERTY <name>` header at the
  start of a line (case-insensitive kind, upper-cased in the result). More than one is an error.
- `folder_path`: the folders between the application folder and the file.
- Text is read as UTF-8 with an optional BOM.

**JSON files** (`DeviceTree.json`, `Libraries.json`, `TaskConfiguration.json`) are read as UTF-8
**without** a BOM. Quirk (kept, copy-first): a file starting with a UTF-8 BOM does not parse and is
a `Codesys4ProjectError` (CODESYS 4 writes these files without one). Malformed JSON, or a top-level
value that is not an object, is a `Codesys4ProjectError` for each of the three files. A missing
file is not an error: no `DeviceTree.json` gives `None` for all device fields (the materializer
then refuses the project), no `Libraries.json` no libraries or placeholders, no
`TaskConfiguration.json` `task_groups == ()`.

**Device** (`Devices/DeviceTree.json`): a missing `deviceName`, `identification`,
`identification.type`, `.id` or `.version` key is an error, and so is a `type` that `int()`
rejects (e.g. `"abc"`, `null`, an object). Quirk (kept, copy-first): the values are converted,
not type-checked: `device_name` is `deviceName` as it is (any JSON value, `null` and numbers
included; the materializer then refuses a `None` name); `device_type = int(type)` (so `"4096"` ->
4096, `1.5` -> 1, `true` -> 1); `device_id = str(id)` and `device_version = str(version)` (so `7`
-> `"7"`).

**Libraries** (`Libraries.json`, `references` object; missing `references`: no libraries): every
reference with `"$type": "ManagedLibrary"` gives its `libraryId` (a non-empty string, else an
error), in order; every `"$type": "Placeholder"` gives `(placeholder, resolution)`; the only known
resolution is `Standard` -> `"Standard, * (System)"`; any other placeholder is an error. A
reference with any other or no `$type` is ignored. `references` that is not an object (`null`
included), or a reference that is not an object, is an error.

**Tasks** (`TaskConfiguration.json`): `taskGroups` (missing: no groups, `task_groups == ()`;
present but not a list, `null` included: `Codesys4ProjectError`, "taskGroups must be an array") is a
list of objects with a non-empty string `groupName`; `tasks` is an object of tasks (missing:
the group has no tasks, quirk kept, copy-first); each task has `type` in `Cyclic`,
`Freewheeling`, `Event`, `ExternalEvent`, `Status`, `ParentSynchron`, integer `interval`
(microseconds, > 0, a whole number of milliseconds) and `priority` (> 0), `calls` (a list of
non-empty strings, default empty), and optional `watchdogTime` and `watchdogSensitivity`
(integers >= 0, default 0). Anything else is an error (JSON `true`/`false` pass as the integers
1/0 there, a Python `bool` being an `int`). Quirk (kept, copy-first):
`watchdogEnable` is not type-checked; `watchdog_enable` is its truth value (`bool(value)`,
default false), so `"yes"` gives `True` and `0` / `""` give `False`. A `TaskConfiguration.json`
whose top level is not an object (`[]`, `null`) is a `Codesys4ProjectError` (fixed after the
clean-room review; it raised `AttributeError`). Each group becomes
`{"name": <groupName>, "tasks": {<task>: {"type", "interval_ms", "priority", "calls" (tuple),
"watchdog_enable", "watchdog_time", "watchdog_sensitivity"}}}`.

**Exactly one application folder:** any folder named `*.iecapp^` anywhere under the project root
counts; zero or several is an error. `folder_path` leaves out the `^` folders (a METHOD of a
top-level FB has `folder_path == ()`).

**Coverage note** (answer to the clean-room question on line 253 / branch `245->253`): the parent
lookup walks up from the file and stops at the first folder ending in `.iecapp^` (top level,
`None`) or `^` (that object). The final `return None` after the walk runs only for a file with
no such ancestor; discovery takes source files only from inside the application folder, so this
line cannot be reached through `discover_codesys4_project` (dead through the public interface,
kept as copied). The nearest `^` folder wins, so in `FB.fb.st^/M.meth.st^/X.st` the parent is
`M`.

## Fixtures

- `tests/fixtures/reference/R6_handmade/R6_handmade.fbsdev`: FBs with a METHOD and a PROPERTY in
  `FB_Valve.fb.st^`, test suites with METHOD children, functions, a program; device
  `CODESYS_Control_Win_V3_x64_v3_5_21_5` (type 4096, id `0000 0004`, version 3.5.21.50);
  libraries: the `Standard` placeholder and the CoUnit managed library; one cyclic task
  `DefaultTask` (interval 200000, calls `PLC_PRG`).
- `tests/fixtures/reference/R1_*` .. `R5_*`: single-FB projects (R1-R5 sources from the campaign).
- Error cases need small hand-made projects in `tmp_path`.

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.

- **L-T1 (`to_normal_path` on every system).** `to_normal_path` is string handling only and
  behaves the same on every OS, so its tests need not be Windows-only: `str(p)` starting with
  `\?\` or `//?/` loses exactly those 4 characters (`Path("\\?\C:\x")` gives the path
  `C:\x`, `Path("//?/C:/x")` gives `C:/x`; on POSIX both are single-name paths, compare
  `str(...)`), any other path is returned unchanged (`Path("/a/b")`, `Path("C:/a")`).
- **L-T2 (`to_extended_path`, the Windows branch).** The branch depends only on `os.name ==
  "nt"`, `str(p)` and `os.path.abspath`: with the module's `os` replaced for the call by an
  object with `name = "nt"` and the host's `path` (e.g. `monkeypatch.setattr(layout, "os",
  types.SimpleNamespace(name="nt", path=os.path))`; setting the global `os.name` would also
  change pathlib, so do not),
  `to_extended_path("/x/y")` is `Path("\\?\\" + os.path.abspath("/x/y"))`, and a path whose
  text starts with `\?\` or `//?/` is returned as `Path(text)` unchanged. With any other
  `os.name` the path is returned as `Path(p)`.
- **L-T3 (exact error texts).** `Codesys4ProjectError` messages: `CODESYS 4 project directory not
  found: <path>`; `Expected exactly one .fbsdev directory in <resolved>, found <n>`; `Expected
  exactly one CODESYS 4 application directory under <project_root>, found <n>`; `Multiple
  POU/object declarations are not supported in one source file: <relative_path> (<kind> <name>,
  <kind> <name>)` (each declaration as `<kind> <name>`, joined by `, `); `Object '<name>' is
  represented by multiple source files in the same parent: <previous relative_path> and
  <relative_path>` (both relative to the project root, see L-U1);
  and the wrapped JSON errors `Invalid CODESYS 4 device metadata: <path>: <reason>`, `Invalid
  CODESYS 4 library metadata: <path>: <reason>`, `Invalid CODESYS 4 task configuration: <path>:
  <reason>`, where `<reason>` is one of (exact): `managed library reference has no libraryId`,
  `placeholder library reference has no placeholder`, `no CODESYS 3.5 default resolution is known
  for placeholder '<p>'`, `taskGroups must be an array`, `task group must be an object`, `task
  group has no groupName`, `task group tasks must be an object`, `task must have a string name and
  object value`, `invalid task fields: <task>` (also for a non-`int` interval or priority: the type check comes
  first, L-U2), `invalid task interval or priority: <task>`,
  `invalid task watchdog settings: <task>`, `task interval is not a whole number of milliseconds:
  <task>`. Test them with `==` or an anchored match (a substring match also accepts a longer
  text).
- **L-T4 (validation cases).** A placeholder reference whose `placeholder` is `""` or not a
  string (e.g. `5`) is `placeholder library reference has no placeholder`. A task whose value is
  not an object (`"tasks": {"T": 5}`) is `task must have a string name and object value`. An
  interval of `1` (µs) passes the positivity check and fails as `task interval is not a whole
  number of milliseconds: <task>`. `interval_ms` is an `int` (`interval // 1000`: `20000` gives
  `20`, `type(...) is int`).

## Checkpoint 3 clean-up

Decided by the author on 2026-12-10 (TODO.md). **The change beyond §9.0** is L-U1; L-U2 states
behaviour as found; L-U3 and L-U4 record a simplification and the encoding constants (no change of
behaviour).

- **L-U1 (the "same parent" message names both files by their relative path; change beyond
  §9.0).** The message is `Object '<name>' is represented by multiple source files in the same
  parent: <A> and <B>`, where `<A>` is the `relative_path` of the file that came first in the
  layout's order and `<B>` the `relative_path` of the second, both as `str(Path)` relative to the
  project root (no `\\?\` prefix, no absolute path, on every OS). The copied code printed `<A>` as
  the absolute path (with the `\\?\` prefix on Windows) and `<B>` as relative. Which pair of files
  is reported is unchanged: `<B>` is the first file, in the layout's order, whose key (parent
  object, object name) was already seen, and `<A>` the earlier file with that key. The layout's
  order is `sorted()` of the absolute `Path` objects of the files (`PurePath` ordering, component
  by component, case-insensitive on Windows), not of their strings; the sort key is the absolute
  path, the printed paths are the relative ones.
  Example: a project with `Application.iecapp^/X.fb.st` and `Application.iecapp^/X.fn.st` (relative
  to the `*.fbsdev` folder, which is the project root) gives `Object 'X' is represented by multiple
  source files in the same parent: Application.iecapp^/X.fb.st and Application.iecapp^/X.fn.st`
  (the platform's separators; `str(Path(...))`).
- **L-U2 (reason of an invalid interval or priority, L-T3).** A task whose `interval` or
  `priority` is not an `int` (a string, a float, `null`)
  is `invalid task fields: <task>`, not `invalid task interval or priority: <task>`: the check
  that the fields have the right types is made first. `invalid task interval or priority: <task>`
  is for `int` values that are not positive (see L-T4 for the exact cases).
- **L-U3 (simplification, no behaviour change).** `_infer_parent_object_name` had a branch
  `if parent.name == source_path.parent.name: continue` as the last statement of the loop body;
  a `continue` there does nothing, so it is removed. The L-T clauses and the existing tests are
  unchanged.
- **L-U4 (encoding constants).** The text encoding names are the constants of `mt4plc.textfile`
  (same values).

## Mutation triage clauses (checkpoint 3)

Written by the triager from the clean-up mutation run of 2026-12-11
(`docs/phase-reports/cleanup-checkpoint3.md`, "Mutation gate (triager)"); checked against the
copied code. No code change.

- **L-U5 (the JSON metadata files are read as UTF-8).** `Devices/DeviceTree.json`,
  `Libraries.json` and `TaskConfiguration.json` are read as UTF-8, also under
  `windows_text_defaults`. A non-ASCII value comes out unchanged: a `deviceName` `Łódź`, a
  `ManagedLibrary` `libraryId` `Łódź, 1.0 (x)`, a task named `Łódź`. A `Placeholder`
  reference is read from the same `Libraries.json`, so a file with a known placeholder and a
  second reference holding `Łódź` gives that placeholder's resolution. Read as cp1252, the
  same bytes do not decode (`Ł` is `C5 81` in UTF-8, and `81` is undefined in cp1252), and the
  layout would raise `Codesys4ProjectError`. The existing test with non-ASCII text covers only the
  `.st` sources.
