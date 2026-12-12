# ADR 0014: Runtime faults fail the run; `--timeout` bounds the PLC run

- Status: accepted
- Date: 2026-12-10 (runtime faults, `run --timeout`, baseline faults); 2026-12-11
  (`check --timeout`); 2026-12-12 (a `RUNTIME ERROR` without exception state blames no one)
- Source: plan §3.3, §3.3a "Why selection also helps with hangs"; [`TODO.md`](../../TODO.md)
  "Decided" 2026-12-10 (checkpoint 3-5, "Phase 4"), 2026-12-10/11, 2026-12-12; "Phase 4" items "R5's
  hang and runtime faults", "Runtime faults", "`run --timeout`"

## Context

All mutants of a run share one PLC application ([ADR 0011](0011-counit-harness-and-mut-runner.md)).
A mutant that indexes an array out of range puts the PLC application into the exception state, and
no xUnit report is written: no mutant of the run gets a verdict. The campaign excluded such
mutants by hand.

## Decision

- A PLC exception state (bit 32 of `OperatingState`) during `run` fails the run with exit 4. The
  message names the state and says how to go on: with one mutant, exclude it
  (`mt4plc mutants exclude <id> --reason "PLC runtime fault"`); with several, find it with
  single-mutant runs (`mt4plc run --mutant <id>`) first.
- The same fault during the baseline of `check` is a failed baseline (exit 3).
- A PLC that does not answer in time in any other state is a tool failure that blames neither a
  mutant nor the tests (exit 4, "run again").
- A run in which a mutant or a baseline suite has no complete result fails as a whole (exit 4).
- `run --timeout SECONDS` and `check --timeout SECONDS` bound the PLC run (default 60 s); the value
  is rounded up to whole seconds. A value that is not a positive number exits 2.
- Release 1 has no automatic bisection and no splitting into batches.

## Consequences

- On R3 and R5 the user excludes the faulting mutants once; later runs then complete.
- A per-mutant timeout reported by a runner counts as killed (checkpoint 1, 2026-12-07).
- `--batch-size` and bisection stay in `TODO.md` ("Large selections and hangs").
