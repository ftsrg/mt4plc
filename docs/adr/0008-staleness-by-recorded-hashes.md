# ADR 0008: Verdicts record the hashes of what they were made on, and go stale

- Status: accepted
- Date: 2026-12-06 (run verdicts); 2026-12-10 (analyses: one hash over the job's sources)
- Source: plan §3.3a "Verdicts across runs", §3.5; [`TODO.md`](../../TODO.md) "Phase 5" item
  "Staleness of analyses" (done in phase 6) and "Decided" 2026-12-10 (checkpoint 3-5, phase 5)

## Context

Verdicts are kept across runs ([ADR 0006](0006-append-only-session.md)). When the user edits a POU
or a test FB, old verdicts may no longer hold. Rerunning everything after every edit is too slow
on CODESYS.

## Decision

- Every run records the hash of each POU it mutated or used as a target FB, and of each test FB it
  used (`pou_hashes`, `test_fb_hashes`). A POU with METHODs or PROPERTYs is hashed together with
  them.
- A run verdict of target *T* is **stale** when the mutated POU, *T*'s FB or the evaluating test FB
  has another hash now, or *T* is now evaluated by another test FB, or *T* is no longer
  configured.
- An analysis result records one hash over every source of its PLCverif job (`sources_hash`). An
  `equivalent` verdict is stale when the job built from the current sources has another hash.
- `stale` is a flag, not a status. Reports can score `current` (stale verdicts counted but not
  scored) or `last-known` (stale verdicts scored), and say which (`report --scores`).
- `run --status stale` reruns exactly the stale verdicts; `verify plcverif` also takes stale
  `equivalent` verdicts (author, 2026-12-12).

## Consequences

- Computing the status needs the current project (hashes, and the PLCverif job for analyses), so
  `mutants list` and `report` open the project.
- Staleness is separate from the check cache: mutation work needs a valid check of the current
  sources ([ADR 0009](0009-check-before-mutate.md)), and the stale flags show which verdicts to
  redo.
