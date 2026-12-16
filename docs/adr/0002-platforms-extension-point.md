# ADR 0002: Platforms are the extension point

- Status: accepted
- Date: 2026-12-06 (plan); 2026-12-07 (checkpoint 1: the registry is a lazy read-only mapping)
- Source: plan §1 goal 1 and 6, §3.2, §7; [`TODO.md`](../../TODO.md) "Decided" 2026-12-06 and
  2026-12-07 (checkpoint 1)

## Context

A project is either a CODESYS project or a plain IEC 61131-3 (MatIEC) project. The two differ in
source format, test code and execution. MatIEC comes in release 2, and release 1 must make it easy
to add without touching the core.

## Decision

- A project has exactly **one platform**, set in `mt4plc.toml` (`[project] platform`). Nothing
  converts between platforms or compares them. The word "kind" is not used.
- A platform is a `Platform` value in `platforms/base.py`: `name`, `settings` (the `[<platform>]`
  section schema), `open_project` (a `Project`), `renderer` (a `TestRenderer`), `runner` (a
  `Runner`), plus two optional hooks, `validate_target` and `refuse_unsupported`.
- Everything else is shared: candidate finding, operators, mutant ids, `apply`, plans, PLCverif,
  session, reports, CLI.
- The registry `PLATFORMS` maps a name to `"<module>:<attribute>"` and imports the platform on
  first use, so `platforms/base.py` never imports a platform package.
- `PLANNED` lists recognised but unsupported platforms. In release 1 `matiec` is rejected before
  any other validation, with its message and exit code 5.
- The extension point is kept honest by a test-only `fake` platform (`tests/platforms/fake.py`,
  never registered), the contract tests in `tests/contract/`, and an import-linter rule that
  nothing outside `platforms/codesys/` imports from it.

## Consequences

- Release 2 adds `platforms/matiec/` and moves `matiec` from `PLANNED` to `PLATFORMS`
  ([`docs/adding-a-platform.md`](../adding-a-platform.md)).
- Platform-specific names (CoUnit, `.fb.st`, the harness) must not appear in the core.
- Some protocol members were added after the plan (`Project.children`, `Project.declarations`,
  `Platform.validate_target`, `Platform.refuse_unsupported`); they are marked provisional in
  `platforms/base.py`.
- A user cannot select the `fake` platform from a config file; it exists for tests only.
