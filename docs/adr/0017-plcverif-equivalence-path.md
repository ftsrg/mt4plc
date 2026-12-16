# ADR 0017: PLCverif checks equivalence of live mutants, and writes counterexamples as plans

- Status: accepted (the owner rule for shared POUs is provisional)
- Date: 2026-12-06 (plan); 2026-12-10 (live only, transitive helpers, `--target`, METHOD/PROPERTY
  skipped, staleness, run lock); 2026-12-12 (stale equivalents; GVL/DUT refusal; positional-call
  rewrite and reserved names kept)
- Source: plan §1 goal 7, §3.4, §3.5, §4 (PLCverif row), §9.0; [`TODO.md`](../../TODO.md)
  "Decided" 2026-12-10 (checkpoint 3-5, "Phase 5"), 2026-12-12; "Phase 5" and "Phase 5b" items

## Context

Live mutants may be equivalent: no test can kill them. PLCverif with NuSMV can prove two FBs
equivalent, or give a counterexample trace. The old tool and the campaign have a working comparison
harness, CLI wrapper, report reader and outcome classifier.

## Decision

- `verify plcverif` analyses the mutants whose verdict in scope is `live`, or a stale
  `equivalent`. Mutants in a METHOD or PROPERTY are skipped with a message.
- Each mutant is judged by its effect on a **target FB**: the original FB against a renamed copy
  with the mutant applied, in the copied comparison harness. A helper mutant is judged
  transitively: every POU on a call path from the target to the helper gets a mutant copy.
- A mutant is analysed against one owner: the target whose FB is its POU, else the first owner (in
  config order) that reaches the POU; `--target` restricts the owners. The result counts for that
  target only.
- Outcomes are the campaign's classes: `equivalent`, `counterexample`, and the error classes
  (`parse_error`, `nusmv_timeout`, `source_generation_error`, ...). An `equivalent` overrides that
  target's run verdict until its sources hash changes ([ADR 0008](0008-staleness-by-recorded-hashes.md)).
- Counterexamples of one target form a `TestPlan` with origin `plcverif`. `--emit-plan` writes it
  to `.mt4plc/plans/` and records it, ready for `plan render` and `run --plan`.
- Sources are adapted for PLCverif's STEP 7 parser: aliases inlined, reserved names renamed,
  positional calls of the job's own functions given parameter names.
- The command holds the project's run lock; it does not use CODESYS.

## Consequences

- PLCverif is optional: nothing else needs it. Its paths come from `MT4PLC_PLCVERIF` and
  `MT4PLC_NUSMV`.
- PLCverif may report a counterexample for a helper two calls deep that no CoUnit test can observe
  (the CoUnit harness reaches only direct calls).
- R3 stays `parse_error`: PLCverif's CLI does not resolve standard functions such as `LIMIT`.
- Projects with GVLs or non-alias DUTs are refused (exit 5) until PLCverif rewrites GVLs.
