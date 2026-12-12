# ADR 0019: mt4plc itself is mutation-tested with mutmut 3 in WSL

- Status: accepted
- Date: 2026-12-06 (plan decision 2); 2026-12-12 (fresh mutmut stats on every run)
- Source: plan §6.3, §6.4, §8 decision 2; [`TODO.md`](../../TODO.md) "Decided" 2026-12-06 and
  2026-12-12

## Context

A mutation testing tool should have well-tested code itself; bugs in it would distort the PLC
results. mutmut 3 needs `fork()`, which native Windows lacks. There is no CI yet; all gates run on
the author's Windows machine.

## Decision

- mutmut 3 runs inside WSL (`Ubuntu-24.04`), on a clone of the current branch's committed HEAD in
  the WSL filesystem, started from Windows by `nox -s mutate`. There is no fallback tool.
- Mutated: `config`, `model`, `analysis` (not the generated parser), `mutation`, `plans`, `app`,
  `report`, `plcverif`, the top-level modules (`core`), and the pure parts of `platforms`. Not
  mutated: the generated parser, the IronPython scripts, the subprocess wrapper
  (`platforms/codesys/backend.py`), the CLI wiring, `sysinfo.py`.
- Gate: at least 85 % per mutated package. Survivors are killed, justified as equivalent (with a
  reason, in [`docs/mutation-exclusions.md`](../mutation-exclusions.md) or the phase report), or
  removed by simplifying the code. No pragma may hide a mutant a test could kill.
- mutmut collects fresh test stats on every run (`tools/gates.py fresh-stats`).

## Consequences

- Only committed code is mutated; uncommitted changes are ignored with a warning.
- The code being mutated must run on Linux; Windows-only branches are tested with patched modules
  where that is safe.
- With CI on Linux later, mutmut no longer needs WSL.
