# ADR 0009: `check` comes before any mutation work; one harness checks every target

- Status: accepted
- Date: 2026-12-06 (plan); 2026-12-10 (one harness for all targets; a faulting baseline is a failed
  baseline); 2026-12-11 (`check --timeout`)
- Source: plan §1 goal 3, §3.3; [`TODO.md`](../../TODO.md) "Decided" 2026-12-10 (checkpoint 3-5,
  "Phase 4") and 2026-12-10/11 (`check --timeout`)

## Context

Mutation results are worthless when the unmutated project does not compile, convert or pass its
own tests. On CODESYS a failure found late costs a full run.

## Decision

- `check` compiles the project, converts and builds it, and (by default) runs the unmutated tests
  of **all** targets once: one harness with every target's baseline suite, one PLC run
  (`Runner.check(suites, project, *, baseline, timeout_s)`).
- The check record holds the source hash, the config hash, the plan ids it covered, versions, the
  object inventory, per-stage timings and messages.
- `mutants generate` and `run` refuse to start without a passed check of the current sources,
  config and plans, and name the command to run: exit 2 when there is no such check, 4 when it
  failed, 3 when its baseline failed. `check` itself exits 4 when it fails and 3 when the baseline
  fails.
- A passed check is cached: `check` on unchanged sources reuses it. A check without baseline
  (`--no-baseline`) is reused only when no baseline is asked for.
- A PLC runtime fault during the baseline is a failed baseline (`baseline_ok = false`, exit 3).
- `check --timeout` bounds the baseline PLC run (default 60 s), as `run --timeout` bounds a run.

## Consequences

- Every contract-tested platform must refuse `prepare` without a valid check (`require_check`).
- Editing a source, the config or a configured plan asks for a new `check` before the next
  `generate` or `run`.
- `run --plan` checks the plan's rendered suite separately and caches that check in
  `plan_checks` ([ADR 0016](0016-run-plan-overrides-for-one-run.md)).
