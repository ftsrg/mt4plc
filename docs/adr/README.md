# Architecture decision records

One record per decided question that shapes mt4plc's architecture (plan §9.4). Each record gives
the context, the decision, its consequences, the date, and the plan section or
[`TODO.md`](../../TODO.md) entry it comes from. Test and gate tweaks have no record; they are in
`TODO.md` and the phase reports.

A new record gets the next number. A record is not edited when a decision changes: a new record
replaces it, and the old one's status says "replaced by ADR NNNN".

| # | Decision | Date |
|---|---|---|
| [0001](0001-clean-rewrite-with-copy-first.md) | A clean rewrite; proven tool-facing code is copied as-is | 2026-12-06 |
| [0002](0002-platforms-extension-point.md) | Platforms are the extension point | 2026-12-06 |
| [0003](0003-config-and-machine-settings.md) | The config names the project; machine settings and secrets live in `.env` | 2026-12-06 |
| [0004](0004-candidates-from-the-antlr-parse-tree.md) | Mutation candidates come from the ANTLR parse tree; the old operator sets are kept | 2026-12-07 |
| [0005](0005-deterministic-mutant-ids.md) | Mutant ids are deterministic hashes | 2026-12-06 |
| [0006](0006-append-only-session.md) | The session is append-only; status is derived; schema 2 migrates schema 1 | 2026-12-06, 2026-12-12 |
| [0007](0007-targets-selection-and-scoped-verdicts.md) | Several targets per project; a run evaluates a selection; verdicts are scoped per target | 2026-12-06 to 2026-12-12 |
| [0008](0008-staleness-by-recorded-hashes.md) | Verdicts record the hashes of what they were made on, and go stale | 2026-12-06, 2026-12-10 |
| [0009](0009-check-before-mutate.md) | `check` comes before any mutation work; one harness checks every target | 2026-12-06, 2026-12-10 |
| [0010](0010-codesys-35-through-the-script-engine.md) | CODESYS 3.5 work goes through the Script Engine; no XML | 2026-12-06 |
| [0011](0011-counit-harness-and-mut-runner.md) | The CoUnit harness: interface, wrapper, shadow suite, one `MUT_RUNNER` per run | 2026-12-06 to 2026-12-10 |
| [0012](0012-codesys-project-objects-allow-list.md) | CODESYS 4 projects: an allow-list of objects; unsupported kinds are refused | 2026-12-07 to 2026-12-12 |
| [0013](0013-codesys-execution-environment.md) | CODESYS execution: one job per machine, a restarted virtual PLC, short work folders | 2026-12-06 to 2026-12-12 |
| [0014](0014-runtime-faults-and-run-timeout.md) | Runtime faults fail the run; `--timeout` bounds the PLC run | 2026-12-10 to 2026-12-12 |
| [0015](0015-test-plans-are-optional.md) | Test plans are optional, never tests, and each platform renders them | 2026-12-06 |
| [0016](0016-run-plan-overrides-for-one-run.md) | `run --plan` overrides a target's tests for one run, and does not change its verdicts | 2026-12-11 |
| [0017](0017-plcverif-equivalence-path.md) | PLCverif checks equivalence of live mutants, and writes counterexamples as plans | 2026-12-06 to 2026-12-12 |
| [0018](0018-seams-for-a-web-ui.md) | Seams for a later web UI: use cases, events, a run lock, a report model with a schema | 2026-12-06 |
| [0019](0019-mutmut-in-wsl.md) | mt4plc itself is mutation-tested with mutmut 3 in WSL | 2026-12-06 |

Template:

```markdown
# ADR NNNN: <decision as a sentence>

- Status: accepted | provisional | replaced by ADR NNNN
- Date: YYYY-MM-DD
- Source: plan §..., TODO.md "Decided" YYYY-MM-DD

## Context
## Decision
## Consequences
```
