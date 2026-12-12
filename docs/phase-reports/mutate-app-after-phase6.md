# Mutation run of `app` after the phase 6 / phase 4b merge

The triager ran this on branch `mutate-app-after-phase6`, from `main` at d377e3c.

**Why.** Phase 6 was mutation-tested at 7fd435c, before it merged main (phase 4b). The merge
(9993006) and its adaptation changed `app/run.py` and `app/verify.py`, and these files have not
been mutated since:

- `check_override` now calls `Runner.check((suite,), project, baseline=True, timeout_s=...)`;
- `run()` starts with `require_timeout`;
- `verify_plcverif` calls `refuse_unsupported` before `_select` with `--target`.

The new `app/check.py` came from main and is also in this run.

No CODESYS run. No gate was loosened: no threshold, pragma, exclusion row, snapshot or
`do_not_mutate` entry changed.

## Run

`MT4PLC_MUTATE_JOBS=1 WSLENV=MT4PLC_MUTATE_JOBS uv run nox -s mutate -- app`. Before the run, no
mutmut or pytest process was alive in WSL.

- **Clone.** A new clone, `~/mt4plc-mutate/mutate-app-after-phase6`. It had no `mutants/` folder,
  so there was no stale `mutmut-stats.json` to move aside. mutmut collected new stats in this run:
  `mutants/mutmut-stats.json` is dated 10:22.
- **Duration.** 29 minutes.
- **Suspicious mutants.** None, so there was no rerun.
- **Logs.** `build/mutate-app-run1.log` and `build/tests-mutate-app-after-phase6.log`
  (git-ignored).

```text
mutate: d377e3c Merge cleanroom-plcservice-pv: clean-room tests of plcservice clauses P-V1, P-V2, P-V5, P-V6
mutation score per package (gate 85 %)
ok    app        100.00 % (killed 2457)
gate passed
nox > Session mutate was successful in 29 minutes.
```

Every mutant was killed: no survivor, no timeout, no "no tests".

## Coverage of the merge

I compared the mutant count of each function with phase 6's run 3 (7fd435c, 2488 `app` mutants,
all killed). Only the functions the merge changed differ:

| Function | 7fd435c | d377e3c | Why |
| --- | ---: | ---: | --- |
| `check.check` | 113 | 108 | phase 4b's `check.py` |
| `check.merge_checks` | 37 | removed | phase 4b's `check.py` |
| `check.require_timeout` | none | 7 | phase 4b's `check.py` |
| `run.run` | 138 | 141 | `require_timeout(timeout_s)`, `timeout_s=` passed on |
| `verify.verify_plcverif` | 218 | 219 | `refuse_unsupported(ws.project)` |

2488 − 5 − 37 + 7 + 3 + 1 = 2457.

- `run.check_override` keeps its 51 mutants, because the new `check` call has the same number of
  arguments.
- `run._require_override_ok` has 11 mutants.

All of these mutants are killed.

## Survivors

None, so there are no new survivors and no survivors from earlier reports to match. Nothing was
added or simplified.

## `nox -s tests` (d377e3c, unchanged code)

```text
Contracts: 3 kept, 0 broken.
20 snapshots passed.
4167 passed, 4 skipped, 2 deselected in 448.90s (0:07:28)
Required test coverage of 90% reached. Total coverage: 99.42%
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.86 %
ok    report     100.00 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 8 minutes.
```

## For the author

`app/run.py` has a partial branch at line 216 (`216->exit`). It is in `_require_override_ok`, at
`if record.baseline_ok is False:`. The branch where the condition is false is never taken: the
only caller, `run`, calls the helper only when `not record.ok or record.baseline_ok is False`.

The branch was already uncovered before this run: phase 6 reports `run.py` at 99 %. It has no
surviving mutant.

To remove it, the second `if` could become an unconditional `raise`. Then the helper would depend
on its caller's guard, so I left the code as it is. Decide whether to change it.
