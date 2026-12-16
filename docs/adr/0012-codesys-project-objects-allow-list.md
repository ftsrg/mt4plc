# ADR 0012: CODESYS 4 projects: an allow-list of objects; unsupported kinds are refused

- Status: accepted
- Date: 2026-12-07 (source hash as an allow-list); 2026-12-10 (object kinds, no ACTIONs, GVLs and
  DUTs refused in the 3.5 build); 2026-12-12 (OS files skipped; GVL/DUT build after release 1)
- Source: [`TODO.md`](../../TODO.md) "Decided" 2026-12-07 (source hash), 2026-12-10 (checkpoint
  3-5, "Phase 4"), 2026-12-10/11 (GVLs and DUTs refused for now), 2026-12-12 (checkpoint 6);
  "Phase 4b" items

## Context

The check cache and staleness ([ADR 0008](0008-staleness-by-recorded-hashes.md),
[ADR 0009](0009-check-before-mutate.md)) need a source hash that changes when, and only when, the
compiled project changes. A CODESYS 4 project folder also holds caches, build output and
connection settings. Some object kinds cannot be carried into the CODESYS 3.5 build yet, and
CODESYS 4 cannot create ACTIONs.

## Decision

- The source hash covers an **allow-list**: `Application.iecapp`, the POU files (`*.fb.st`,
  `*.fn.st`, `*.prg.st`) with their METHODs and PROPERTYs, interfaces (`*.itf` with `*.meth` /
  `*.prop`), DUTs (`*.alias`, `*.struct`, `*.enum`, `*.union`), GVLs (`*.gvl`), and
  `Libraries.json`, `Libraries.lock.json`, `TaskConfiguration.json`. Connection settings are
  covered by `[codesys]` in the config hash instead.
- Files and folders whose name starts with `.`, `Thumbs.db` and `desktop.ini` are skipped.
- Any other object in the application folder is of **unknown kind**: every command refuses the
  project (exit 5) and names the objects. There is no ACTION support.
- GVLs and non-alias DUTs are read, hashed and given to PLCverif's declarations, but `check`, `run`
  and `verify` refuse a project holding them (exit 5) until the 3.5 build carries them.

## Consequences

- Editing a library or task setting asks for a new check; editing `Communication.settings.json`
  does not.
- A project with a GVL or a struct cannot be mutation-tested in release 1 (`TODO.md`, "Carry GVLs
  and DUTs in the CODESYS 3.5 build").
