# ADR 0007: Several targets per project; a run evaluates a selection; verdicts are scoped per target

- Status: accepted
- Date: 2026-12-06 (targets and selection); 2026-12-10 (verdicts per target); 2026-12-11, confirmed
  2026-12-12 (the overall verdict rule)
- Source: plan §3.3a; [`TODO.md`](../../TODO.md) "Decided" 2026-12-06, 2026-12-10 (checkpoint 3-5,
  "Shared POUs: a `--target` option with scoped verdicts"), 2026-12-11 and 2026-12-12; "Phase 6"
  items on the overall verdict and target scores

## Context

A project usually holds several FBs worth testing, and helpers shared by them. A CODESYS run costs
minutes (conversion, build, PLC run), so mutation-testing everything at once and then rechecking
single FBs or mutants must be cheap to express.

## Decision

- A config has any number of `[[target]]` entries. A target **owns** its `fb` and its
  `mutate_helpers`. A POU owned by several targets gives **one** mutant per mutation point, not one
  per target.
- `mutants generate` creates the mutants of every target (or of `--target ...`).
- `run` evaluates a **selection**: filters `--target`, `--pou`, `--mutant` / `--mutants-from`,
  `--status`, `--operator` combine with AND; no filter selects every mutant that is not excluded
  (obsolete ones never). `mutants list` and `report` take the same filters.
- One run is one harness, one build and one PLC execution, however many targets it touches.
- A mutant in POU *P* is evaluated by the tests of every selected target that owns *P*. Each such
  target gets its **own verdict** (session schema 2, `by_target`).
- The **overall verdict** (`model/status.combine`): dead if any target's verdict is dead; else
  live if any is live; else compile_error if any is; else equivalent if all are; else never-run.
- A mutant's verdict for a target comes from the latest run that evaluated it with that target's
  tests. Mutants outside a run's selection keep their earlier verdicts.
- A target's report score uses its own verdicts; the project score uses the overall verdict.

## Consequences

- `run --target FB_Valve` rechecks one FB without touching the verdicts other targets gave.
- A shared helper mutant killed only by another target's tests is live in this target's scope and
  counts as live in its score.
- If a target's baseline fails during a run, the mutants it evaluates get no verdict from that run
  and the command exits 3.
- Splitting one selection over several CODESYS runs (`--batch-size`) and automatic bisection of a
  hanging run are not in release 1 (`TODO.md`, "Large selections and hangs").
