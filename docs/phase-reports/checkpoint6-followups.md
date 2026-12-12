# Checkpoint 6 follow-ups

Branch `checkpoint6-followups`, from main `ce2065f`. These are the author's answers of 2026-12-12
(TODO.md, "Decided") that were marked "to do" for the builder. No CODESYS run was made. The
mutation gate was not run (out of scope for this package).

## Items

1. **`verify` also takes stale equivalents** (answer (a)). `app/verify._select` takes a mutant
   whose verdict in the selected scope is live, as before, or a stale `equivalent`. Its target
   is chosen among the owners whose own verdict is live, as before. When there is none (a stale
   equivalent), it is chosen among the owners whose own verdict is the stale equivalent, and
   only then among all owners. Unchanged: the METHOD/PROPERTY skip, `refuse_unsupported` first,
   and the `--target` scope. Text changes:
   - the module and `_select` docstrings;
   - the `--mutants` help ("live ones, and stale equivalents to refresh");
   - the `--target` help ("live or stale-equivalent in these targets' scope");
   - the `--mutants` usage error, now "verify analyses live mutants and stale equivalents only"
     (the three tests that check it now expect the new text);
   - the `mark_live` docstring in `tests/support.py`.

   `--mutants` accepts only the value `live`, not mutant ids. So "explicit `--mutants` naming
   such a mutant" is read as an explicit `--mutants live`, which two of the new tests pass.

   New tests in `tests/unit/app/test_verify_scope.py`. Expected values are worked by hand from
   the fake platform's kills and `model/status.py`:
   - a stale equivalent of a dead mutant is analysed again and comes out equivalent and fresh;
   - when that new analysis finds a counterexample instead, the run's kill shows again (dead,
     stale);
   - a stale equivalent of a live mutant is analysed again;
   - a fresh equivalent is not;
   - a stale equivalent in FB_Conveyor's scope only is not taken with `--target FB_Pump`, and is
     taken with `--target FB_Conveyor`;
   - it is analysed against the target whose own verdict is stale (FB_Pump), not against the
     first owner that reaches the POU (FB_Conveyor).

   Checks that the tests catch the old behaviour:
   - With the old `verify.py` restored, five of the six fail. The fresh-equivalent test passes,
     as it should.
   - Changing `live or stale or owners` to `live or owners` by hand makes the target-choice test
     fail.
2. **Fresh mutmut stats** (answer (a)). How it is done is provisional, agreed with the
   coordinator: TODO item "Fresh mutmut stats: emptied durations, not a moved file".
   `tools/gates.py fresh-stats mutants` runs from `tools/mutate_wsl.sh` before `mutmut run`. It
   copies `mutants/mutmut-stats.json` to `mutmut-stats.json.prev`, empties its
   `duration_by_test` and keeps every other key. The noxfile docstring and the script header
   describe the flow.

   **Why the file is not moved aside.** This comes from reading mutmut 3.10.0's source in the
   WSL clone.
   - Without a stats file, `collect_or_load_stats` takes its full-run path. That path skips
     three functions:
     - `_forget_tests_in_changed_files` resets every cached verdict of a function that an edited
       test file covered;
     - `_reset_results_for_test_changes` reruns survived and no-tests mutants that new tests now
       reach;
     - `_apply_config_change_invalidation` resets cached verdicts after a config change.
   - Without those resets, cached verdicts would never be invalidated by test changes:
     - a kill by a test that has since been dropped (for example the five `FB_Maß` tests) would
       still count, which loosens the gate;
     - a triager's new killing test would go unseen;
     - the TODO's false survivors would stay cached.
   - mutmut lists the tests it has stats for as the keys of `duration_by_test`
     (`runners/harness.collected_test_names`). With that object empty, every test counts as new,
     and mutmut traces all of them again on the incremental path, which keeps the three resets.
   - Side effect: on every run, the survived and no-tests mutants of every function that some
     test reaches are rerun. Killed results stay cached.
   - Not yet seen in a real run. The first `nox -s mutate` should print "Found <all> new or
     changed tests, rerunning stats collection".

   Tests in `tests/tools/test_gates.py`, on a stats file written by hand:
   - the durations are emptied, and the other keys and a byte-for-byte `.prev` copy are kept;
   - only the last `.prev` is kept;
   - with no stats file, nothing is written;
   - an unknown format raises and leaves the file as it was;
   - `main` passes the command through.

   The bash script has no unit test, and had none before: it needs WSL, uv and mutmut on a clone,
   and `tests/tools/` tests only the Python tools. The step that can go wrong is now in Python
   and is tested. The script gains one line that calls it, checked with `bash -n`.
3. **Fixture leftovers** (answers (b) and (c)).
   - (b) `tests/test_fixtures_clean.py` fails when anything under `tests/fixtures` is a
     generated folder or file, and its message names each one.
     - Folders: `.library-cache`, `.compileContexts`, `.bootapp`, `.intermediate`.
     - Files: `*.precompilecache`, `*.compileinfo`, `*.bootinfo*`, `*.opt`.
     - The list joins AGENTS.md's never-copy list, `.gitignore`, and the folders the harness
       leaves out of a copy.
     - `Devices/.devDesc-cache` is not flagged: R1-R5 keep it on purpose (phase 0 fixtures
       report).

     Shown failing in three ways:
     - in the test, on a copy of R6 with a `.library-cache` (the folder is named, not its
       content);
     - on temp trees, one for each name;
     - once by hand on the real fixture, with an empty
       `R6_handmade.fbsdev/Application.iecapp^/.compileContexts`. The message read: "...tests\fixtures
       holds generated CODESYS build output:
       reference/R6_handmade/R6_handmade.fbsdev/Application.iecapp^/.compileContexts. A build ran
       inside a fixture: delete these, and copy the fixture to build/ before building it
       (AGENTS.md, CODESYS)."

     After that folder was removed, the test passes on the real fixtures. The test copies only
     R6, not all of `tests/fixtures`: under `%TEMP%`, R1's paths go past MAX_PATH (WinError 206).
   - (c) AGENTS.md, under "CODESYS": never build inside `tests/fixtures`; copy the fixture to
     `build/` first. This is the only AGENTS.md change.
4. **`plcservice` contract wording.** This is a doc change only, in
   `docs/contracts/codesys-plcservice.md`; no code changed.
   - (1) P-V1: `check` of the stop/start commands is pinned only as falsy, because dropping
     `check=False` is equivalent.
   - (2) A new "Polling" paragraph:
     - there is no sleep before the first poll;
     - a poll that sees the wanted status ends the phase without a sleep;
     - the extra query and the final query follow at once;
     - the only other sleep is the settle sleep.
   - (3) P-V2: a failing status query logs one warning per query, right before the line that
     reports that status. Worked example: when every query fails, 242 warnings come before the
     `ToolFailure`.
   - (4) The UTF-8 decoding belongs to the test stand-in. The module names no encoding; the
     real `subprocess.run` with `text=True` uses the locale's encoding.

## Commits

| Commit | Item |
|---|---|
| `4027b22` | 1: verify takes stale equivalents |
| `91fec62` | 4: plcservice contract wording |
| `d0969ca` | 2: fresh mutmut stats (with its TODO items) |
| `a61d72b` | 3b: fixture leftovers test |
| `21232e4` | 3c: AGENTS.md rule |
| `74de49a` | TODO ticks |

## Snapshots

None changed. No snapshot holds the changed help or messages, and the snapshot tests pass
unchanged.

## Gates

No threshold, pragma, exclusion or accepted snapshot was changed. The three usage-error tests in
`test_verify.py` now expect the new message and are as strict as before.

## nox -s tests

Run on `74de49a` (all the items above). The report adds nothing the tests read.

```
Contracts: 3 kept, 0 broken.
TOTAL                                           6373     30   1848     16    99%
Required test coverage of 90% reached. Total coverage: 99.42%
20 snapshots passed.
========== 4192 passed, 4 skipped, 2 deselected in 604.13s (0:10:04) ==========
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
nox > Session tests was successful in 10 minutes.
```
