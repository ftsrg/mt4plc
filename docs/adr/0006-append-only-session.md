# ADR 0006: The session is append-only; status is derived; schema 2 migrates schema 1

- Status: accepted
- Date: 2026-12-06 (plan); 2026-12-12 (schema 2 migration confirmed, checkpoint 6)
- Source: plan §3.5; [`TODO.md`](../../TODO.md) "Phase 6" item "Session schema 2: old sessions are
  migrated, not refused" and "Decided" 2026-12-12

## Context

The old tool saved state, config and environment in one `latest.json` and made a timestamped copy
on every save. History was hard to read, and a recheck of one FB could overwrite other verdicts.

## Decision

- The session is one file, `.mt4plc/session.json`, next to the config. Config and session are
  separate.
- History is **appended**: checks, runs, analyses and plan checks are only added. Mutants are added
  when generated; an exclusion is recorded on the mutant.
- A mutant's current status is **derived** from the history (`model/status.py`): the latest run
  that included it, per target; overridden by an `equivalent` analysis; overridden by an
  exclusion; `obsolete` overrides the exclusion. `stale` is a flag on top
  ([ADR 0008](0008-staleness-by-recorded-hashes.md)).
- Schema `mt4plc.session/2` (phase 6) adds per-target run results, the plans a run used, the
  `run --plan` override, per-target analyses with a sources hash, and `plan_checks`.
- A `mt4plc.session/1` file is migrated when read and written back as `/2` at the next save.
- Every read-change-write holds `.mt4plc/session.lock`; long work holds `.mt4plc/run.lock`.

## Consequences

- Rechecking one FB or one mutant never changes the other verdicts.
- The file grows with every run; there are no timestamped copies.
- Schema 1 analyses have no sources hash, so they are always stale after the migration; `verify`
  again refreshes them.
