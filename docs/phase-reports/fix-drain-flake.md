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

## Mutation rerun (triager)

A targeted run, as asked: only the mutants of `Codesys35Adapter._run_script` and of `_Drain`
(`__init__`, `_read`, `collect`; the fix changed only `_Drain`), on 8d49c67, one job, in WSL. No
CODESYS run. No threshold, pragma, exclusion row or snapshot changed.

### WSL steps

The worktree guard refuses `git fetch` inside WSL, so the tree came in by `tar`:

1. `git archive HEAD` of this worktree (8d49c67) to a tar file (committed files only, so
   `docs/schemas` is included).
2. `~/mt4plc-mutate/fix-drain-flake`: a copy of `~/mt4plc-mutate/checkpoint6-gates` (its
   `mutants/` cache), with everything but `mutants/` deleted (the copied `.venv` pointed at the
   old clone), then the tar extracted.
3. `uv sync --frozen --group mutation`; `tools/gates.py fresh-stats mutants` (`4118 tests
   forgotten`); mutmut then printed `Found 4124 new or changed tests, rerunning stats
   collection` and traced every test again.
4. `prlimit --core=1:1 mutmut run --max-children 1` with the globs
   `mt4plc.platforms.codesys.scriptengine.xǁCodesys35Adapterǁ_run_script__mutmut_*` and
   `mt4plc.platforms.codesys.scriptengine.xǁ_Drainǁ*`. I stopped this run once by mistake after
   1824 s (218 mutants decided) and ran the 199 still unchecked by exact name (5991 s; the
   `_Drain` mutants that break a reader are slow). Each mutant was run once in all.
5. `tools/gates.py suspicious` and one rerun of those 17 by name (98 s), as `tools/mutate_wsl.sh`
   does; `mutmut results --all true`.

Before the first run, no mutmut or pytest process was alive in WSL.

### The unmutated code in mutmut's order

mutmut's stats map 109 tests to `_run_script`. In mutmut's order (by duration, `--rootdir=.
--tb=native -x -q -p no:randomly -p no:random-order ... --snapshot-warn-unused`, from `mutants/`,
`MUTANT_UNDER_TEST` empty):

| Setup | Runs | Failed |
|---|---:|---:|
| 1 process | 1 | 0 |
| 4 processes in parallel (as before the fix, 7 of 8 failed) | 20 (5 rounds) | 0 |

Each run: `109 passed` in 70-76 s. mutmut's own clean-test run and stats collection also passed.
The flake is gone in this setup.

### Result

417 mutants: **381 killed, 19 survived, 17 suspicious** (the suspicious ones again on rerun).

| Function | Killed | Survived | Suspicious |
|---|---:|---:|---:|
| `Codesys35Adapter._run_script` | 350 | 13 | 3 |
| `_Drain.__init__` | 4 | 3 | 5 |
| `_Drain._read` | 22 | 3 | 9 |
| `_Drain.collect` | 5 | 0 | 0 |

### False kills

- **Mutant 317 (S-U6 item 6) now survives**, as expected (author decision 2026-12-12). It was the
  one false kill seen: the checkpoint6-gates run counted it as killed.
- **No other false kill can be seen in the old results.** `~/mt4plc-mutate/checkpoint6-gates`
  holds a `_run_script` result only for 317 (the other 365 were not run there). The last results
  for all `_run_script` and `_Drain` mutants are in `~/mt4plc-mutate/phase-4b-codesys` (meta file
  of 2026-12-12 08:36; `_run_script`'s hash is the same as now, so the numbers match). Compared
  with them, no mutant went from killed to survived. 66 went from survived to killed (the later
  clean-room tests), 4 from timeout to killed, and 17 from killed to suspicious (below). The 13
  `_run_script` survivors of now were survivors there too.

### Survivors (19)

**Left on purpose (1).** `_run_script` 317: marker `read_text(encoding=ENCODING)` -> `None`
(S-U6 item 6, not tested by author decision 2026-12-12).

**Equivalent, argued before (10).** The same mutants as in `docs/phase-reports/cleanup-checkpoint3.md`
(their numbers there are 4 lower for `_run_script`) and `docs/phase-reports/phase-4.md`. Copied
code: no pragma, no exclusion row, as before.

| Mutant | Change | Why no input tells it apart |
|---|---|---|
| `_run_script` 16 | `("_", "-")` -> `("XX_XX", "-")` | A `_` that is not kept is replaced by `_`. |
| `_run_script` 131 | `splitlines()[:2]` -> `[:3]` | The third line is always the error hook's `def` line, which holds neither `coding` nor `utf-8` (S-U4). |
| `_run_script` 219 | `... if headless else cmd` -> `if headless or True` | `headless` is always true: `--noUI` is always appended. |
| `_run_script` 221 | `headless and profile_name` -> `or` | As 219. |
| `_run_script` 270 | internal `CalledProcessError(..., command, ...)` -> `None` | The error is turned into a `RuntimeError` built from its code and streams only. |
| `_run_script` 338 | as 270, on the marker path | As 270. |
| `_run_script` 325 | `script_error = ""` -> `None` | Only tested for truth, and replaced when the file exists. |
| `_Drain._read` 2 | `cast(io.TextIOWrapper, ...)` -> `cast(None, ...)` | `cast` returns its argument unchanged at run time. |
| `_Drain._read` 7 | `cast(io.BufferedReader, ...)` -> `cast(None, ...)` | As 2. |
| `_Drain._read` 24 | `read1(8192)` -> `read1(8193)` | Only the chunk size; the incremental decoder gives the same text for any split (contract: "Equivalent (no clause)"). |

**Killable, copied code: new contract clauses (8)**, in `docs/contracts/codesys-scriptengine.md`,
section "Mutation triage clauses (fix-drain-flake rerun)", for the clean-room tester:

| Clause | Mutants | Why they survive |
|---|---|---|
| **S-U11** the result after a marker with code 0 | `_run_script` 345 (`args` -> `None`), 347 (`stdout` -> `None`), 348 (`stderr` -> `None`), 351, 352 (an argument dropped) | `_run_script` has two `return CompletedProcess(...)`. S-U6 item 1's test checks the one for "exit 0 without a marker". The one after a `0` marker is checked only by Windows-only tests (and those check only `returncode`). Checked: S-U6 item 1's test passes with each of the five active. |
| **S-U12** S-T10 must be seen by mutmut | `_Drain.__init__` 7 (`daemon=None`), 10 (`daemon` dropped), 11 (`daemon=False`) | `test_reader_threads_do_not_keep_python_alive` fails with each of the three active (checked, `1 failed in 20.4 s` each). But it calls `_Drain` only in its child process, so mutmut's stats never map it to `_Drain` and mutmut does not run it for them. |

### Suspicious (17): killed, but the fix makes mutmut's worker crash

`_Drain.__init__` 5, 6, 8, 9, 12 (thread `target`/`args` broken, no readers), `_Drain._read` 1, 3,
4, 5, 9, 10, 14, 15, 16 (`text`, `pipe` or the decoder broken) and `_run_script` 234, 240, 243
(`text=True` -> `None`/dropped/`False`: byte streams, which have no `.buffer`). Each makes the
reader fail **before** the `try` whose `finally` now closes the stream. I emulated mutmut's worker
for `_Drain._read` 16: the first test fails (a kill), pytest stops (`-x`), and then the unclosed
streams raise `ResourceWarning`s in pytest's own `pytest_unconfigure`
(`ExceptionGroup: multiple unraisable exception warnings`); the worker exits 35 ("suspicious").
In the old results all 17 were killed, because `collect` then closed the stream of an ended
reader. Run directly, the tests fail for these mutants (checked for `_read` 16 and `_run_script`
240). `tools/gates.py` counts `suspicious` as undetected, so the next full run will count 17
more undetected `platforms` mutants (about 0.3 points; the gate is 85 %).

Not changed (copied module). **Proposal** (TODO.md, new item): start the `try` at the top of
`_read`, so that the stream is also closed when the setup fails. Then these 17 are killed again.

### The schema-test note

The clean-room tester's 9 failures in `tests/unit/report/test_report_schema.py` come from the
copy only. The test reads `docs/schemas/report-1.schema.json` relative to the repository, and
`~/mt4plc-mutate/fix-drain-flake-repro` has no `docs/` folder: there the file fails 9 of 9. In
this rerun's clone (`git archive`, with `docs/schemas`) it passes 9 of 9. mutmut copies the folder
into `mutants/` (`also_copy = ["docs/schemas"]`).

### Commits (triager)

| Commit | What |
|---|---|
| 1463a7e | contract S-U11 and S-U12 |
| (this) | TODO.md: the flake item ticked, two new items; this section |

### For the author

1. The flake is fixed: 0 of 21 ordered runs failed, and 317 shows as a survivor.
2. 17 mutants that the tests kill now show as suspicious, because a reader that fails before its
   `try` leaves its stream open (TODO.md item; proposal: move the `try` up, copied code).
3. 8 killable survivors go to the clean-room tester: S-U11 (5) and S-U12 (3).
4. The `platforms` score of 96.42 % stays the gate evidence until the next full run. These results
   suggest it held no `_run_script` false kills.
