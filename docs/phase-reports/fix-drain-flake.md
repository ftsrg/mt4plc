# Fix: the `_Drain` `ResourceWarning` flake

Branch `fix-drain-flake`, from main `3d89cbf`. Author decision 2026-12-12: "fix the flake first"
(TODO.md item "A `ResourceWarning` flake gives false kills in `scriptengine._run_script`", found
by the checkpoint 6 triager, `docs/phase-reports/checkpoint6-gates.md`, "For the author" item 1).
No CODESYS run, no mutmut run.

## Cause

`_Drain.collect` (copied `src/mt4plc/platforms/codesys/scriptengine.py`) joined each reader for
`JOIN_SECONDS` and closed the stream only if the reader had ended. A reader still blocked (some
process still held the pipe) kept its stream, and nothing ever closed it. When that reader ended
later, the last reference to the stream went away and the garbage collector raised
`ResourceWarning: unclosed file <_io.TextIOWrapper ...>` in whatever code ran at that moment.
Under `filterwarnings = ["error"]` pytest failed the test that happened to be running.

Which test leaves the reader behind: an instrumented copy (scratch only, in WSL) logged each
reader still alive after `collect`. In mutmut's `_run_script` order under 4 parallel runs, every
run logged both readers of one test:
`test_scriptengine_triage_checkpoint3.py::TestSU6TimingAndTheMarker::test_the_timeout_check_is_greater_or_equal_to_the_deadline`.
It sets `SCRIPT_TIMEOUT_SECONDS = 0` with a constant clock, so `_run_script` kills the process
right after starting it. On POSIX the stand-in runs under `/bin/sh` (S-T7). When the kill lands
before the stand-in has read its parent's pid, its `hang()` never sees the parent go away. It
then hangs for its full 60 s holding the pipes. About 60 s later the readers end and the warning
fires. In mutmut's order that is
`TestSU6Traceback::test_the_error_file_is_read_as_utf8_with_replacement[timeout]` (test 107 of
109, at about 63 s). This matches the triager's observation. It depends on load: one process at a
time it showed once in 5 runs (and that run overlapped another pytest run in WSL); with 4
parallel runs, as mutmut runs them, almost always.

## Fix

- `_Drain._read` closes its stream in a `finally`, when the reader ends: at the end of the
  stream, and also if reading fails.
- `collect` only joins the readers (up to `JOIN_SECONDS` each, as before). It no longer closes
  streams, and `readers` holds the threads only (it held `(thread, stream)` pairs for that
  close).
- A timeout still does not wait for a grandchild that holds the pipe: `collect` returns after
  `JOIN_SECONDS` per reader, unchanged (S-T6).

Commit c393bf3. `ruff`, `ruff format`, `mypy` pass.

## Change beyond §9.0

| Module | Change | Reason |
|---|---|---|
| `platforms/codesys/scriptengine.py` (`_Drain._read`, `_Drain.__init__`, `_Drain.collect`) | the reader closes its stream in a `finally`; `collect` no longer closes streams; `readers` is a list of threads | the flake above: an unclosed stream left to a daemon thread raised a `ResourceWarning` in unrelated tests and gave false kills in `_run_script`'s mutation results; author decision 2026-12-12 |

The module docstring lists the change with the other fixes.

## Contract clause

**S-U10** in `docs/contracts/codesys-scriptengine.md`, section "Checkpoint 6 fix: the readers
close their streams" (commit dafe148):
- each reader closes its stream when it ends;
- with no grandchild, both streams are closed when `collect` returns;
- with a grandchild holding the pipes, both streams are closed within a few seconds after it
  ends, without anything else closing them;
- no `ResourceWarning` escapes (a separate-process check, as S-T10, per S-U9).

No test was written here (copied code): the clean-room tester writes it from S-U10.

## Reproduction

The WSL folder `~/mt4plc-mutate/fix-drain-flake-repro` holds a plain copy of the tree (the
worktree guard refused a git fetch inside WSL, so `src`, `tests`, `pyproject.toml`, `uv.lock`,
`noxfile.py` and `tools` were copied with `tar`, then `uv sync --frozen`). Only
`scriptengine.py` was swapped between runs: main's (`git show 3d89cbf:...`) for "before", the
branch's for "after". The test list is mutmut's for `Codesys35Adapter._run_script`: 109 tests,
sorted by duration, from `~/mt4plc-mutate/checkpoint6-gates/mutants/mutmut-stats.json`, as mutmut
orders them. Each run is `pytest -q -x -p no:randomly -p no:cacheprovider <the 109 node ids>`.

| Setup | Before (main 3d89cbf) | After (c393bf3) |
|---|---|---|
| 1 process at a time, the 109 tests | 1 of 3 failed (run 3, which overlapped another pytest run in WSL; the same failure) | not run |
| 1 process at a time, the 7 scriptengine/runner test files | 0 of 2 failed | not run |
| **4 parallel processes** (mutmut's `--max-children 4`), the 109 tests | **7 of 8 failed** (each `1 failed, 106 passed`, at `TestSU6Traceback::...[timeout]`, `ResourceWarning: unclosed file <_io.TextIOWrapper name=11/13 ...>`) | **0 of 40 failed with that warning** |
| same, instrumented (before only) | 4 of 4 failed; leaked readers: 8, all from the test named above | |

One "after" run of the 40 failed on a different warning: `ResourceWarning: unclosed scandir
iterator <posix.ScandirIterator ...>`. That object is not one the readers hold, and the run's log
was lost (it was written to a temp folder). The next 32 runs, with logs kept, all passed, so the
warning was not reproduced. It is noted in the TODO.md item, not chased here.

Mechanism, directly (scratch probe, WSL, `python -W error::ResourceWarning`): a child whose
grandchild holds the pipes for 3 s, `JOIN_SECONDS = 0.5`, wait 5 s, drop the references,
`gc.collect()`:

| | Streams closed after the grandchild ended | stderr |
|---|---|---|
| before | `False False` | `Exception ignored in: <_io.FileIO name=3 ...>` ... `ResourceWarning: unclosed file <_io.TextIOWrapper name=3 encoding='UTF-8'>` (and name=5) |
| after | `True True` | nothing |

## nox summary

`uv run nox -s tests` on dafe148 (Windows; the code is c393bf3's):

```
nox > python tools/check_pragmas.py
nox > lint-imports
Contracts: 3 kept, 0 broken.
TOTAL                                           6373     30   1846     16    99%
Required test coverage of 90% reached. Total coverage: 99.42%
20 snapshots passed.
========= 4186 passed, 4 skipped, 2 deselected in 1787.19s (0:29:47) ==========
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
nox > Session tests was successful in 30 minutes.
```

The same counts as on checkpoint 6 (4186 passed, 4 skipped). The branch count is 1846 instead of
1848: the two branches of the removed `if not reader.is_alive()` in `collect`. The wall time
(30 min, against 12 min on checkpoint 6) includes a stall of about 20 minutes during
`test_harness.py`, in which pytest used about 80 s of CPU (the machine, not the tests, was slow then).
`test_harness.py` does not use `_Drain`; the `scriptengine` test files ran at their usual pace.

## Commits

| Commit | What |
|---|---|
| c393bf3 | `scriptengine`: each `_Drain` reader closes its stream when it ends |
| dafe148 | contract S-U10 |
| (this) | TODO.md item updated; this report |

## For the author / next steps

1. The clean-room tester writes the S-U10 test.
2. Then a triager reruns the `_run_script` mutants (and the `_Drain` ones). Mutant 317 (S-U6
   item 6, not tested by decision) should then show as a survivor, not a false kill.
3. The S-T6 test (`test_scriptengine_drain.py`) closes `process.stdout`/`stderr` in its own
   `finally`, after killing the grandchild. Now the reader may be closing the same stream at the
   same time. Closing twice is harmless. A thread switch inside `TextIOWrapper.close` could in
   principle raise `ValueError: I/O operation on closed file` in one of the two closers. It was
   not seen in any run here. It is test code, for the clean-room tester to judge (the test's
   close is no longer needed).
