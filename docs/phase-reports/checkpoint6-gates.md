# Checkpoint 6 gates: pragmas, exclusion rows and tests the author decided on

Branch `checkpoint6-gates`, from main `97b8e4a`. This branch carries out the author's checkpoint 6
answers of 2026-12-12 (TODO.md, "Decided") that were marked "to do" for the triager. No CODESYS
run was made.

**This was a targeted mutation run, not a full-package one** (coordinator, on the author's
instruction). Only the mutants of the functions this branch touches were run: the code under the
removed pragmas, the functions the dropped tests covered, and all of `app/verify.py` (changed in
4027b22 and here). The package scores of the last full runs (`platforms` 96.42 %, `app` 100 %,
`plcverif` 99.82 %, `core` 100 %; `docs/phase-reports/phase-4b.md` and
`mutate-app-after-phase6.md`) stay the gate evidence.

## What was removed

### Pragmas and exclusion rows (commit d36684e)

| Row | Where | Pragma removed |
|---|---|---|
| 1 | `mutation/ids.py` `identity_key`, `ensure_ascii=False` | line pragma |
| 2 | `mutation/ids.py` `identity_key`, the `":"` of `separators` | line pragma |
| 3 | `mutation/ids.py` `mutant_id`, `key.encode("utf-8")` | line pragma |
| 4 | `model/source.py` `sha256_text`, `text.encode("utf-8")` | line pragma |
| 5 | `config/load.py` `parse_config`, `data.decode("utf-8")` | line pragma |
| 6 | `app/workspace.py` `save_session`, `with_suffix(".json.tmp")` | line pragma |
| 7 | `app/workspace.py` `save_session`, `encoding=ENCODING` | line pragma |
| 8 | `app/workspace.py` `save_rendered`, manifest `encoding=ENCODING` | line pragma |
| 10 | `app/check.py` `init`, the `ws.config.config_hash` argument | line pragma |
| 13 | `app/verify.py` `verify_plcverif`, `summary.json` `encoding=ENCODING` | line pragma |
| 53 | `platforms/codesys/harness.py` `_copy_library_cache`, the `robocopy` block | `start` / `end` block |
| 54 | `platforms/codesys/scriptengine.py` `_kill_tree`, the `taskkill` call | `start` / `end` block |
| 55 | `platforms/codesys/lock.py` `_try_lock`, `_unlock`, `seek(0)` and `msvcrt.locking` | 4 line pragmas |

That makes 13 rows and 20 pragma comments. Only the comments were removed. `ruff format` then
joined the two `msvcrt.locking(...)` calls onto one line each, and the `harness.py` module
docstring no longer lists the `robocopy` block among its pragmas. `docs/mutation-exclusions.md`
loses the 13 rows. Row 9's argument no longer says "as in 7": it now gives the ASCII argument in
full. The intro no longer says "or code the mutation run cannot execute, rows 53-55". A new
paragraph records the removal.

Rows 9, 20, 22 and 50-52 stay, and so do their pragmas. In `lock.py`, `_try_lock` and `_unlock`
keep their `# pragma: no cover - OS lock primitive`, because the decision covers mutation pragmas
only.

`harness.py`, `scriptengine.py` and `lock.py` are copied modules. Removing a mutation pragma
there is a gate annotation going back to the copied text, not a behaviour change. It is listed
here as a change beyond §9.0 for completeness.

### Tests dropped

| Commit | Test | File |
|---|---|---|
| 3bde6eb | `test_su6_item6_contrived_a_marker_with_an_arabic_indic_digit_is_read_as_utf8` | `tests/unit/platforms/codesys/test_scriptengine_triage_checkpoint3.py` |
| 3bde6eb | `test_mu2_contrived_a_manifest_with_a_non_ascii_value_is_read_as_utf8_and_reused` | `tests/unit/platforms/codesys/test_materializer_triage_checkpoint3.py` (also its unused `_manifest` import; the module docstring updated) |
| ff29f68 | `test_hashes_are_kept_per_target_name_folded_with_upper` | `tests/unit/app/test_jobs.py` |
| ff29f68 | `test_analysis_targets_are_folded_with_upper` | `tests/unit/app/test_reporting.py` |
| ff29f68 | `test_history_targets_fold_names_with_upper_as_target_lookups_do` | `tests/unit/model/test_status.py` |
| ff29f68 | `test_recorded_tests_fold_target_names_with_upper` | `tests/unit/model/test_status.py` |

The "five `FB_Maß` tests" were four test functions. They killed five mutants, two of them in
`history_targets`.

Contracts (3bde6eb):

- S-U6 item 6 (`docs/contracts/codesys-scriptengine.md`) is marked **"Not tested by author
  decision 2026-12-12"**.
- The read half of M-U2 (`docs/contracts/codesys-materializer.md`) is marked **"This read half is
  not tested by author decision 2026-12-12"**.

## Mutation runs

### How the runs were made

The runs follow the steps of `tools/mutate_wsl.sh` in a scratch script, with mutant-name globs
in place of packages:

1. fetch the branch into the WSL clone;
2. `checkout --force --detach`, then `clean -x -e mutants -e .venv`;
3. `uv sync --frozen --group mutation`;
4. `tools/gates.py fresh-stats mutants`;
5. `prlimit --core=1:1 mutmut run --max-children 1 <globs>`;
6. `mutmut results --all true`.

The run used one job. Before the first run, no mutmut or pytest process was alive in WSL.

The clone is `~/mt4plc-mutate/checkpoint6-gates`, a copy of `mutate-app-after-phase6` (at
d377e3c). Its copied `.venv` still pointed at the old clone, so I deleted the venv and `uv sync`
rebuilt it. mutmut reruns every mutant that is named explicitly, so the copied cache saved only
the generation of unchanged files.

The globs:

```
mt4plc.mutation.ids.x_identity_key__mutmut_*        mt4plc.mutation.ids.x_mutant_id__mutmut_*
mt4plc.model.source.x_sha256_text__mutmut_*         mt4plc.config.load.x_parse_config__mutmut_*
mt4plc.app.workspace.x*save_session__mutmut_*       mt4plc.app.workspace.x*save_rendered__mutmut_*
mt4plc.app.check.x_init__mutmut_*                   mt4plc.app.verify.*
mt4plc.platforms.codesys.harness.x__copy_library_cache__mutmut_*
mt4plc.platforms.codesys.scriptengine.x__kill_tree__mutmut_*
mt4plc.platforms.codesys.lock.x__try_lock__mutmut_*  mt4plc.platforms.codesys.lock.x__unlock__mutmut_*
mt4plc.model.status.x_history_targets__mutmut_*     mt4plc.model.status.x_recorded_tests__mutmut_*
mt4plc.app.reporting.x__analyses__mutmut_*          mt4plc.app.jobs.x*JobHashes*__call____mutmut_*
mt4plc.platforms.codesys.materializer.x*_read_reusable_manifest__mutmut_*
mt4plc.platforms.codesys.scriptengine.x*_run_script__mutmut_317    (run 4 only: the S-U6 item 6 mutant)
```

| Run | Commit | Result |
|---|---|---|
| 1 | d36684e | **Aborted.** mutmut's clean-test run failed on `test_runner.py::test_each_run_has_its_own_work_folder_and_a_rerun_starts_fresh` with a `ResourceWarning` (unclosed pipe; see "For the author", item 1). The venv was also the stale copy. |
| 2 | d36684e | 945 mutants: 927 killed, 18 survived (98.10 %); 1027 s |
| 3 | f0b85a2 | **Aborted.** Stats collection failed on `test_scriptengine.py::TestStepNameAndScriptFile::test_the_step_name_is_sanitized[-script]`, with the same `ResourceWarning`. |
| 4 | f0b85a2 | **942 mutants: 925 killed, 17 survived (98.20 %)**; 1098 s |

Run 2 had one more survivor: `verify._own` 3, the dropped `None` default of `next(...)`.
`_select` asks `_own` only about owners of the mutant, and `verdicts()` combines one verdict per
owner in the same scope, each naming its target. So the default was never taken.

- **Simplified** (f0b85a2, new code): `_own` returns a `Verdict` with no default. `_is` takes a
  `Verdict`, because its `None` check was dead for the same reason. No behaviour change.
- That removed 4 mutants, which is why `verify` went from 467 to 463.

### Result per function (run 4, f0b85a2)

| Function | Killed | Survived |
|---|---:|---:|
| `mutation.ids.identity_key` | 8 | 2 |
| `mutation.ids.mutant_id` | 19 | 1 |
| `model.source.sha256_text` | 8 | 1 |
| `config.load.parse_config` | 79 | 1 |
| `app.workspace.Workspace.save_session` | 25 | 3 |
| `app.workspace.Workspace.save_rendered` | 61 | 2 |
| `app.check.init` | 36 | 1 |
| `app.verify` (whole module, 13 functions) | 461 | 2 |
| `platforms.codesys.harness._copy_library_cache` (row 53) | 64 | 0 |
| `platforms.codesys.scriptengine._kill_tree` (row 54) | 21 | 0 |
| `platforms.codesys.lock._try_lock` (row 55) | 19 | 0 |
| `platforms.codesys.lock._unlock` (row 55) | 16 | 0 |
| `model.status.history_targets` | 23 | 0 |
| `model.status.recorded_tests` | 9 | 1 |
| `app.reporting._analyses` | 34 | 1 |
| `app.jobs.JobHashes.__call__` | 20 | 1 |
| `platforms.codesys.materializer._read_reusable_manifest` | 21 | 1 |
| `platforms.codesys.scriptengine._run_script` 317 (S-U6 item 6) | 1 (false kill, see below) | 0 |
| **Total** | **925** | **17** |

By package, for the mutants run:

- `app`: 637 killed, 10 survived;
- `mutation`: 27 killed, 3 survived;
- `model`: 40 killed, 2 survived;
- `config`: 79 killed, 1 survived;
- `platforms`: 142 killed, 1 survived (plus the false kill).

Every survivor is one of the author's survivors left on purpose (next section). There is no
other survivor, and no "no tests" or timeout.

- **Rows 53-55:** all 120 mutants of the four functions are killed in WSL.
- **No new clauses:** no copied-code mutant needed a new contract clause.

### Survivors left on purpose

**Decision 2: the equivalents that rows 1-8, 10 and 13 were written for (13 mutants).** None of
these has a pragma any more, by the author's decision: each row's pragma also hid killable
mutants, which are now in the run and killed.

The killed collateral:

- `identity_key`: `separators=None`, dropped arguments, `ensure_ascii=True`;
- `mutant_id` and `sha256_text`: `data = None`, `encode(None)`;
- `parse_config`: `text = None`, `decode(None)`;
- `save_session`: `tmp = None`, `with_suffix(None)`, `"XX.json.tmpXX"`;
- `init`: `Session(...)` with the argument dropped.

| # | Mutant | Change | Why no input can tell it apart |
|---|---|---|---|
| 1 | `mutation.ids.x_identity_key__mutmut_4` | `ensure_ascii=False` -> `None` | `json.dumps` tests `ensure_ascii` for truthiness only; `None` and `False` select the same encoder. (old row 1) |
| 2 | `mutation.ids.x_identity_key__mutmut_9` | `":"` -> `"XX:XX"` | The key separator of `separators`. The identity is a JSON array, which has no key/value pair, so the key separator is never written. (old row 2) |
| 3 | `mutation.ids.x_mutant_id__mutmut_17` | `encode("utf-8")` -> `"UTF-8"` | Codec names are looked up case-insensitively (`codecs.lookup`): the same codec. (old row 3) |
| 4 | `model.source.x_sha256_text__mutmut_4` | `encode("utf-8")` -> `"UTF-8"` | As 3. (old row 4) |
| 5 | `config.load.x_parse_config__mutmut_5` | `decode("utf-8")` -> `"UTF-8"` | As 3. (old row 5) |
| 6 | `app.workspace.xǁWorkspaceǁsave_session__mutmut_8` | `with_suffix(".json.tmp")` -> `".JSON.TMP"` | The temporary file is written in full, then `os.replace`d over `session.json` before the method returns. Nothing reads its name; any spelling gives the same `session.json`. (old row 6) |
| 7 | `app.workspace.xǁWorkspaceǁsave_session__mutmut_19` | `encoding=ENCODING` -> `None` | The text is `json.dumps(...)` with its default `ensure_ascii=True` plus `"\n"`: pure ASCII. Every encoding Python may pick (UTF-8, a Windows ANSI code page, the Linux locale; also cp1252 under `windows_text_defaults`) is an ASCII superset, so the bytes are the same. (old row 7) |
| 8 | `app.workspace.xǁWorkspaceǁsave_session__mutmut_22` | `encoding=ENCODING` dropped | As 7. (old row 7) |
| 9 | `app.workspace.xǁWorkspaceǁsave_rendered__mutmut_32` | manifest `encoding=ENCODING` -> `None` | The manifest is `json.dumps(manifest.to_json(), indent=2) + "\n"`: pure ASCII, as 7. (old row 8) |
| 10 | `app.workspace.xǁWorkspaceǁsave_rendered__mutmut_35` | manifest `encoding=ENCODING` dropped | As 9. (old row 8) |
| 11 | `app.check.x_init__mutmut_16` | `Session(..., ws.config.config_hash)` -> `None` | `init` hands the session to `save_session`, which replaces `config_hash` by `config.config_hash` (`with_config_hash`) before anything is written or returned. (old row 10) |
| 12 | `app.verify.x_verify_plcverif__mutmut_190` | `summary.json` `encoding=ENCODING` -> `None` | `json.dumps(items, indent=2) + "\n"` escapes every non-ASCII character in the classifier details (`\uXXXX`): pure ASCII, as 7. (old row 13) |
| 13 | `app.verify.x_verify_plcverif__mutmut_193` | `summary.json` `encoding=ENCODING` dropped | As 12. (old row 13) |

**Decision 3: the two contrived-input clauses (2 mutants).** Both are killable, but only with
contrived non-ASCII content in a file that mt4plc writes in ASCII. The author dropped the tests.

| # | Mutant | Change | Why it is left |
|---|---|---|---|
| 14 | `platforms.codesys.materializer.xǁCodesys4Materializerǁ_read_reusable_manifest__mutmut_8` | manifest `read_text(encoding=ENCODING)` -> `None` | The read half of M-U2. Only a manifest with a non-ASCII value tells cp1252 from UTF-8, and `materialize` writes it in ASCII (`json.dumps` default). Not tested by author decision. |
| 15 | `platforms.codesys.scriptengine.xǁCodesys35Adapterǁ_run_script__mutmut_317` | marker `read_text(encoding=ENCODING)` -> `None` | S-U6 item 6. The marker holds the digits the generated script writes (`str(code)`, `'0'`, `'1'`), which are ASCII. Not tested by author decision. **mutmut reports this mutant as killed, but the kill is false.** No test kills it: the whole suite (`tests/unit tests/contract tests/e2e`) passes with it active. mutmut runs this function's tests in duration order with `-x`. In that order, after 106 tests pass, `TestSU6Traceback::test_the_error_file_is_read_as_utf8_with_replacement[timeout]` fails on the **original** code too, with the `ResourceWarning` of item 1 below. Checked three times: in mutmut's rerun, and in my own run of the same test list with the mutant on and with it off. |

**Decision 4: the case-folding mutants (3 mutants).**

| # | Mutant | Change | Why it is left |
|---|---|---|---|
| 16 | `model.status.x_recorded_tests__mutmut_9` | `fb.upper()` -> `fb.lower()` in the dedup key | For ASCII names, `upper()` and `lower()` fold the same pairs together. They differ only for names such as `FB_Maß` / `FB_MASS`. IEC identifiers are ASCII, but the session does not check that. The tests were dropped by author decision, and there is no pragma: the line has killable mutants. |
| 17 | `app.reporting.x__analyses__mutmut_19` | `result.target.upper()` -> `.lower()` in the key | As 16. |
| 18 | `app.jobs.xǁJobHashesǁ__call____mutmut_2` | `target.upper()` -> `.lower()` in the cache key | As 16. |

Of decision 4's "five" mutants, only three survive. The two `history_targets` mutants (12 and 22,
`.lower()` in one of its two loops) are killed by the ASCII test
`test_history_targets_lists_each_target_once_in_first_seen_order`. When only one loop folds with
`lower()`, a run's `"FB_B"` and an analysis's `"fb_b"` get two different keys, so `FB_B` is listed
twice. (I checked this by running the test file with mutant 12 active.)

**Counts per decision:**

- decision 2: 13;
- decision 3: 2 (one of them counted as killed by mutmut, falsely);
- decision 4: 3.

That is 18 survivors left on purpose. mutmut shows 17 of them as survivors.

## Fresh stats: what the first real run showed

- **It works as designed.** On every run, `tools/gates.py fresh-stats mutants` printed `fresh-stats: 4118 tests forgotten; mutmut traces
  every test again (previous stats in mutmut-stats.json.prev)`. mutmut then printed **`Found 4118
  new or changed tests, rerunning stats collection`** and traced the full suite. That took about
  2.5 minutes at one job, inside the 1027-1098 s runs. mutmut also named the 10 test files that
  had changed since the clone's previous run, on its incremental path, so the resets of the
  cached results still happen. It warned that 3 "dependency files" had changed (`pyproject.toml`,
  `tools/mutate_wsl.sh`, `build-mutmut-run.log`) and kept the cached results. That is harmless
  for named mutants, which are always rerun.
- **One flaw.** When a stats collection fails (run 3, the `ResourceWarning` flake), the stats
  file stays emptied. The next `fresh-stats` (run 4) printed `0 tests forgotten` and copied that
  emptied file over `mutmut-stats.json.prev`, so the last good stats were lost. mutmut still
  traced every test again (`Found 4118 new or changed tests`), so the run itself was right. Only
  the `.prev` backup is lost. Possible fix: `fresh-stats` leaves `.prev` alone when the current
  file has no durations (added to the TODO.md item "Fresh mutmut stats").

## Commits

| Commit | What |
|---|---|
| 3bde6eb | drop the two contrived-input tests; S-U6 item 6 and the M-U2 read half marked "not tested by author decision 2026-12-12" |
| ff29f68 | drop the four `FB_Maß` / `FB_MASS` case-folding test functions |
| d36684e | drop the pragmas and exclusion rows 1-8, 10, 13 and 53-55 |
| f0b85a2 | `verify._own`: no `None` default (equivalent mutant, simplified) |
| (this) | TODO.md: four items ticked, the "Fresh mutmut stats" item extended, one new item (the `ResourceWarning` flake); this report |

## nox summary

`uv run nox -s tests` on f0b85a2 (Windows):

```
nox > python tools/check_pragmas.py
nox > lint-imports
Contracts: 3 kept, 0 broken.
TOTAL                                           6373     30   1848     16    99%
Required test coverage of 90% reached. Total coverage: 99.42%
20 snapshots passed.
========== 4186 passed, 4 skipped, 2 deselected in 743.01s (0:12:23) ==========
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
nox > Session tests was successful in 13 minutes.
```

`nox -s mutate` and `nox -s gates` were not run (targeted run, see the top). No threshold,
snapshot or `do_not_mutate` entry changed. No pragma was added; 20 were removed.

## For the author

1. **A `ResourceWarning` flake makes mutmut's `_run_script` results unreliable** (TODO.md item).
   `_Drain.collect` leaves a stream to its daemon reader thread when the thread is still blocked
   (a grandchild holds the pipe). When that thread ends later, the unclosed stream is collected
   during whatever test runs then. Under `filterwarnings = ["error"]`, that test fails.
   - In WSL, this happened in 2 of 4 runs here: the clean-test run and the stats collection.
   - It also makes the **original** code fail this function's tests in mutmut's per-mutant
     order. So any `_run_script` mutant that no earlier test kills is counted as killed.
     Mutant 317 is one such case; the number of others is unknown.
   - The `platforms` score of 96.42 % may therefore contain false kills in `scriptengine`.
   - Proposal (copied module, not changed here): `_read` closes its stream in a `finally` after
     EOF, or the S-U6 timeout tests wait for the reader threads. Then rerun the `_run_script`
     mutants.
2. The `fresh-stats` `.prev` flaw above: TODO.md, "Fresh mutmut stats", extended. It is still
   provisional, for you to confirm.
3. Decision 4 leaves 3 survivors, not 5. Decision 3's S-U6 mutant shows as a (false) kill in
   mutmut's results until item 1 is fixed.
4. `verify._own` / `_is` were simplified in new code (f0b85a2).
