# Contract: `mt4plc.platforms.codesys.layout` (copied, plan §9.0)

Reads a CODESYS 4 project folder (`<name>.fbsdev`) as the copied conversion, materializer and
harness need it: its source files with object metadata, its device, libraries and tasks. It does
not give mutation positions (that is `project.py`, the `Project` protocol).

Source: the old tool, `adapters/codesys4_project.py` at the pinned commit. Changes: typing only.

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
  name without the suffix. Any other `.st` file has kind `unknown` and its stem as name.
- `parent_object_name`: for a file inside a `<file>^` folder, the object name of `<file>`
  (`FB_Valve.fb.st^/Open.meth.st` -> parent `FB_Valve`); `None` for a top-level object.
- `declarations`: for `.alias`, `(("TYPE", name),)` from a `TYPE <name> :` line (empty if none);
  otherwise every `PROGRAM|FUNCTION_BLOCK|FUNCTION|INTERFACE|METHOD|PROPERTY <name>` header at the
  start of a line (case-insensitive kind, upper-cased in the result). More than one is an error.
- `folder_path`: the folders between the application folder and the file.
- Text is read as UTF-8 with an optional BOM.

**Device** (`Devices/DeviceTree.json`): `deviceName`, `identification.type` (int),
`identification.id`, `identification.version`. A missing key or a wrong type is an error.

**Libraries** (`Libraries.json`, `references` object): every reference with
`"$type": "ManagedLibrary"` gives its `libraryId` (a non-empty string, else an error), in order;
every `"$type": "Placeholder"` gives `(placeholder, resolution)`; the only known resolution is
`Standard` -> `"Standard, * (System)"`; any other placeholder is an error.

**Tasks** (`TaskConfiguration.json`): `taskGroups` is a list of objects with a non-empty
`groupName` and a `tasks` object; each task has `type` in `Cyclic`, `Freewheeling`, `Event`,
`ExternalEvent`, `Status`, `ParentSynchron`, integer `interval` (microseconds, > 0, a whole number
of milliseconds) and `priority` (> 0), `calls` (a list of non-empty names, default empty), and
optional `watchdogEnable` (default false), `watchdogTime` and `watchdogSensitivity` (integers
>= 0, default 0). Anything else is an error. Each group becomes
`{"name": <groupName>, "tasks": {<task>: {"type", "interval_ms", "priority", "calls" (tuple),
"watchdog_enable", "watchdog_time", "watchdog_sensitivity"}}}`.

**Exactly one application folder:** any folder named `*.iecapp^` anywhere under the project root
counts; zero or several is an error. `folder_path` leaves out the `^` folders (a METHOD of a
top-level FB has `folder_path == ()`).

## Fixtures

- `tests/fixtures/reference/R6_handmade/R6_handmade.fbsdev`: FBs with a METHOD and a PROPERTY in
  `FB_Valve.fb.st^`, test suites with METHOD children, functions, a program; device
  `CODESYS_Control_Win_V3_x64_v3_5_21_5` (type 4096, id `0000 0004`, version 3.5.21.50);
  libraries: the `Standard` placeholder and the CoUnit managed library; one cyclic task
  `DefaultTask` (interval 200000, calls `PLC_PRG`).
- `tests/fixtures/reference/R1_*` .. `R5_*`: single-FB projects (R1-R5 sources from the campaign).
- Error cases need small hand-made projects in `tmp_path`.
