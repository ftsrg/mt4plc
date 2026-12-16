# ADR 0016: `run --plan` overrides a target's tests for one run, and does not change its verdicts

- Status: accepted
- Date: 2026-12-11; confirmed 2026-12-12 (checkpoint 6)
- Source: plan §3.6 (`run ... [--plan <id>]`); [`TODO.md`](../../TODO.md) "Decided" 2026-12-11
  and 2026-12-12; "Phase 6" items on `run --plan`

## Context

The intended loop is: an LLM or PLCverif writes a plan, the plan is rendered into tests, and those
tests are tried against the mutants. A user wants to compare plans without editing the config each
time.

## Decision

- `run --plan PLAN` (a plan file, or the id or id prefix of an imported plan) evaluates the plan's
  target with the tests rendered from that plan, **for this run only**. The config is not changed.
- Without `--target`, only the plan's target is run. With `--target`, the plan's target must be
  among them (else exit 2); the other targets keep their configured tests.
- The plan's tests are checked first (compile and baseline, as `check` does). That check is kept in
  the session (`plan_checks`) per sources, config and plan; a failed one is not reused.
- The run records the plan per target and the override. Its verdicts are **not** the target's own
  verdicts and do not change the target's scores; the report's "tests and plans" table scores every
  test FB and plan side by side.

## Consequences

- Plans can be compared on the same mutants without losing the configured tests' verdicts.
- A plan that should count goes into the config (`plan = ...`), and then `check` and `run` as
  usual.
- On `codesys`, the check of a new plan is one more CODESYS job.
