# ADR 0011: The CoUnit harness: interface, wrapper, shadow suite, one `MUT_RUNNER` per run

- Status: accepted
- Date: 2026-12-06 (design kept); 2026-12-06 (several targets in one `MUT_RUNNER`); 2026-12-07
  (METHODs and PROPERTYs; helper mutants reach direct calls only); 2026-12-10 (`<helper>_HMut_<id>`,
  exact suite names in state 12)
- Source: plan §3.3a "Harness for several targets", §4 (test harness row), §8, §9.0;
  [`TODO.md`](../../TODO.md) "Decided" 2026-12-06, 2026-12-07 and 2026-12-10 (checkpoint 3-5,
  "Phase 4")

## Context

Building and running a CODESYS project takes minutes, so all mutants of a run must live in one
application. The old tool had a harness that does this and works on CODESYS.

## Decision

The old harness is copied (`platforms/codesys/harness.py`, contract
[`codesys-harness.md`](../contracts/codesys-harness.md)) and stays inside `platforms/codesys/`; it
is not part of the platform interface. In a **copy** of the project, for each target of the run:

- an interface (ITF) of the FB under test;
- a wrapper of the real FB that implements the interface;
- one renamed copy of the FB per mutant, `<FB>_Mut_<id>`, implementing the interface;
- a renamed copy of each mutated helper, `<helper>_HMut_<id>`, called from that FB copy;
- a shadow test suite: the user's CoUnit test FB rewritten to call the FB through the interface.

One `MUT_RUNNER` program instantiates every target's baseline suite (`fbTestSuiteReal_T<k>`) and one
suite per (mutant, evaluating target) (`fbTestSuiteMutant_<id>_T<k>`), and is scheduled in the
project's task. CoUnit writes one xUnit report, which is parsed into per-test verdicts.

Approved changes to the copied code: several targets in one `MUT_RUNNER`; the user's METHODs and
PROPERTYs carried on the interface, wrapper and mutant copies; `_HMut_` helper copies; suites matched
by the end of their name in `MUT_RUNNER` state 12.

## Consequences

- One run is one build and one PLC execution, whatever the selection.
- A mutant that hangs or faults the PLC fails the whole run ([ADR 0014](0014-runtime-faults-and-run-timeout.md)).
- Helper mutants reach only **direct** calls from the FB under test; an FB instance nested inside
  it still calls the original helper. This is a known release 1 limitation.
- The `matiec` platform designs its own harness behind the same `Runner` interface.
