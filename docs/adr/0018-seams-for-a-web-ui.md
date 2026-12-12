# ADR 0018: Seams for a later web UI: use cases, events, a run lock, a report model with a schema

- Status: accepted
- Date: 2026-12-06 (plan); 2026-12-07 (checkpoint 1: report schema `/0` until phase 6, then `/1`)
- Source: plan §3.8; [`TODO.md`](../../TODO.md) "Decided" 2026-12-07 (checkpoint 1), open item
  "Web UI (later release)"

## Context

A web UI is not part of release 1 but must be addable later as a second front end, without
touching the core. CODESYS runs take minutes to hours, so a front end needs progress, and must not
start two runs at once.

## Decision

1. **All behaviour lives in `app/` use cases.** `cli/` only parses arguments and prints. Each use
   case takes the config path and `Services` (platform registry, `on_event`, clock, process
   identity) and returns a result with `to_json()`. import-linter forbids `app/` from importing
   `cli/`.
2. **Progress is a stream of structured events** (`stage_started`, `stage_finished`,
   `mutant_result`, `log`). The CLI prints them as text on stderr, or as JSON lines on stdout with
   `--json-events`.
3. **One long command per project at a time**, enforced by `.mt4plc/run.lock` (pid, command, start
   time, host). A lock left by a dead process on the same host is detected as stale and replaced.
4. **Report data is separate from rendering.** `report/` builds a typed model; console text, JSON
   and HTML are renderers of it. The JSON form has a versioned schema,
   [`docs/schemas/report-1.schema.json`](../schemas/report-1.schema.json) (`mt4plc.report/1`).

## Consequences

- With `--json`, stdout carries exactly one JSON document (the result, or `{"error": ...}`).
- A later UI (for example a local server bound to `127.0.0.1`) can call the same use cases,
  forward the events, and consume exactly what `report --json` prints.
- A change to the report JSON needs a new schema version.
