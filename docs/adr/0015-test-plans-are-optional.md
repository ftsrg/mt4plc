# ADR 0015: Test plans are optional, never tests, and each platform renders them

- Status: accepted
- Date: 2026-12-06
- Source: plan §1 goal 2a and 5, the vocabulary box in §1, §3.4; [`TODO.md`](../../TODO.md)
  "Decided" 2026-12-06 (plans optional; a plan is never a test) and 2026-12-10 (checkpoint 3-5,
  "Phase 3": merge, naming, store, strict reader)

## Context

Koziolek et al. describe tests as a headerless CSV of states (`testN, stateK, i|o, fb.var, value`)
produced by an LLM. PLCverif counterexamples have the same shape. The two target runtimes
interpret such a table differently (cycle mapping, REAL comparison, elapsed time). Most users have
hand-written CoUnit tests and no CSV.

## Decision

- A **test plan** is never a test. Its `testN` groups are **plan cases**. **Tests** are platform
  code: on `codesys` the methods of a CoUnit test FB.
- Plans are **optional**. `init`, `check`, `mutants generate`, `run`, `verify plcverif` and
  `report` work without any plan; the core assumes no plan or manifest exists. The e2e tests run
  the whole pipeline without a plan.
- A plan's id is a hash of its normalized rows. One reader/writer handles the format and its
  quirks, strictly (a short row is refused). `plan merge` drops a case whose rows equal another
  case's.
- Each platform has exactly one renderer. `codesys` renders a CoUnit test FB `TS_<fb>_<short id>`
  with one method per plan case, into the store `.mt4plc/rendered/<plan hex>/`, never into the
  user's sources. A `manifest.json` maps each plan case to its tests and records the renderer, its
  version and its semantics.
- A target names exactly one of `test` (a test FB in the project) or `plan` (a plan file).

## Consequences

- Verdicts and kills always belong to tests; the manifest traces a kill back to its plan case.
- Rendering depends on the FB's interface, so it is done every time a plan is used, and the store
  is rewritten when the result differs.
- The `matiec` renderer (release 2) renders one test FB per plan case with its own semantics.
