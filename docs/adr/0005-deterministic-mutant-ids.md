# ADR 0005: Mutant ids are deterministic hashes

- Status: accepted
- Date: 2026-12-06
- Source: plan §3.5, §4 ("Mutant identity across regeneration: No, use deterministic hash ids")

## Context

The old tool gave each mutant a UUID and kept a reuse table of identity tuples, so that
regenerating mutants kept their history. The table was fragile and part of a session format that
mixed config, environment and state.

## Decision

- A mutant id is `m_` plus the first 8 hex digits of the SHA-256 of its identity
  `(pou, file, child, line, col, operator, original, replacement)`, written as compact JSON
  (`mutation/ids.py`).
- Regenerating unchanged sources gives the same ids. Two different mutants with the same id are
  refused (`IdCollision`), never merged.
- Each mutant also records the hash of its source file (`file_hash`); it is not part of the id.

## Consequences

- `mutants generate` can run again at any time; existing mutants keep their ids and exclusions.
- A mutant whose token moves or changes gets a new id. The old one is `obsolete`: never run, not
  scored, its history kept (provisional; `model/mutant.py`).
- Ids are short and safe to use in CODESYS object names (`<FB>_Mut_<id>`) and on the command line
  (`--mutant m_3f9a1c2e`).
