# Gate clean-up after checkpoint 3 (work package B)

Branch `cleanup-checkpoint3`, from main `bdec3aa`. Author's decisions of 2026-12-10 (TODO.md). No
CODESYS run was made. The mutation gate was not run. Which mutants a pragma hides was checked with
a static comparison of mutmut 3.10's mutant list with and without the pragmas (WSL, no tests run).

Round 2 (same day): the author decided that **no `# pragma: no mutate` may hide a mutant that a test
kills or could kill**. mutmut skips a mutant when the node it changes starts on a pragma line, and
also when the mutant removes or replaces a node that contains such a node (a pragma on an argument
line also hides the call's `... = None`, `f(None, ...)` and dropped-argument mutants; a pragma on a
literal hides its `"XX...XX"` mutant). The round-1 pragmas hid such mutants; they were removed except
where every hidden mutant is equivalent, dead, or cannot run under WSL.

## Final state of the pragmas (rows 50-55 of `docs/mutation-exclusions.md`)

| Row | Where | Hides only |
|---|---|---|
| 50 | `conversion._declaration_end` `return 0` | `return 1` (equivalent) |
| 51 | `harness._implementation_body` `return ""` | `"XXXX"` (dead branch) |
| 52 | `harness._with_terminator`: `itf` and `prg` bodies, the `prop` branch, the `raise` | dead branches (only `"fb"`, `"meth"` are passed) |
| 53 | `harness._copy_library_cache`, the robocopy body (`start`/`end` region; the `if os.name == "nt"` header stays in the run) | Windows-only code |
| 54 | `scriptengine._kill_tree`, the `taskkill` statement (same shape) | Windows-only code |
| 55 | `lock._try_lock`/`_unlock`, `seek(0)` and `msvcrt.locking(...)` | Windows-only code |

Rows 53-55 are the exception to the rule: their mutants are killable by Windows tests, but mutmut
runs in WSL and cannot run them (the author's earlier decision for Windows-only branches). **The
author may overrule.** Removed: round-1 rows 50-52 (counit P1/P3/P4), 53-80 except as above, and old
row 11 (`platforms/base.py`).

## Survivors left on purpose (equivalent mutants with no pragma and no row)

- `counit.sanitize_test_method_name`: `encode("UTF-8")` (same codec). `format_iec_literal`: `target_type or "XXXX"`
  (the default is only compared with type names); hex pattern `[0-9a-fa-f]`, `[0-9A-FA-F]`, `0X(...)`
  (the call has `flags=re.IGNORECASE`).
- `platforms/base.PlatformRegistry.__getitem__` (old row 11): `location.rpartition(":")` (a location has one colon).
- `c4cli.compile`: `build complete -- 0 errors\b` and the upper-case form (call has `re.IGNORECASE`);
  `has_error = None` (only tested for truth).
- `conversion`: the lower-cased pattern of the TYPE, FUNCTION, `_declaration_end` VAR-block and
  END_PROPERTY patterns (4 mutants; `(?i)` makes the case irrelevant). *Corrected by the triager:* the
  list said 8, with the upper-cased flag letters; `(?IS)` and the like raise `re.error` ("unknown
  extension ?I"), so those 4 are killed.
- `harness`: the lower-cased pattern of the shadow-suite header, `_rename_in_bodies`' `declared`,
  `_interface_variables`, `_implementation_body` (two patterns), `_last_end_var`,
  `_is_function_source`, and the upper-cased shadow-suite header pattern (it has no inline flags; the
  call passes `re.IGNORECASE`) (*corrected by the triager*: the upper-cased inline flags are killed, as
  for `conversion`); `in_section = None`, `scheduled = None`, `found = None`
  (only tested for truth); `split(":=")` and `split(":=", 2)` in `_interface_variables` (element 0 is
  the same for any maxsplit); the literal mutants `"XXitfXX"`, `"ITF"`, `"XXprgXX"`, `"PRG"` of the
  `_with_terminator` headers.
- `layout`: `rglob(None)` (adds the `.fbsdev` root, which the name filter drops); the lower-cased TYPE
  alias pattern (*corrected by the triager*: the upper-cased flag is killed); `lstrip("XX.XX")` (no
  object suffix has an `X` after its dot); `task.get("watchdogEnable", None)` and (*added by the
  triager*) `task.get("watchdogEnable")` under `bool(...)`.
- `scriptengine._render_template`: `sorted(key=None)`, dropped `key`, `reverse=False`/`None`, dropped
  `reverse` (no marker is a prefix of another, so the order of the alternatives is irrelevant);
  `cast(None, stream)` and `cast(None, text.buffer)` (`cast` does nothing at run time; the string
  arguments became the classes `io.TextIOWrapper`/`io.BufferedReader`, which leaves only these two);
  `read1(8193)` (the size changes how a stream is chunked, not what is read).

## 1. counit P1-P6 (commit bbd127f, then round 2)

P2, P5, P6: simplifications of the copy (`counit.py` docstring and contract). P1, P3, P4 were pragmas
in round 1; in round 2 they became survivors left on purpose (see above), the pragmas, rows 50-52
and the `no_type` variable are gone; the docstring and `counit.md` say so.

## 2. Gate covers the top-level modules

`core` entry (`textfile.py`, `errors.py`) in `noxfile.py`, `tools/gates.py`, `tools/mutate_wsl.sh`
and the coverage gate; `tests/tools/test_gates.py` extended; `ENCODING_SIG = "utf-8-sig"` added to
`textfile.py` with a test. The mutation gate was not run.

## 3. Changes to copied code (list)

- `encoding="utf-8"` / `"utf-8-sig"` / `.encode("utf-8")` of `harness`, `layout`, `materializer`,
  `c4cli`, `scriptengine` use `mt4plc.textfile.ENCODING` / `ENCODING_SIG` (same values; precedent:
  `docs/mutation-exclusions.md` "Not a pragma: the ENCODING constant"; `encoding=None` and the dropped
  argument stay mutated). Existing practice in `app/`; no logic is moved.
- `results._local_name(tag)` = `tag.rpartition("}")[2]` replaces five `tag.rsplit("}", 1)[-1]` (same
  result; every mutant killable by a namespaced or an un-namespaced tag; no pragma).
- `scriptengine._Drain._read`: `cast(io.TextIOWrapper, ...)` / `cast(io.BufferedReader, ...)` instead
  of the string forms (same at run time; mypy passes).
- Simplifications, no behaviour change: harness `in_section = True` (was `not stripped.startswith("END_VAR")`,
  always true there; H-U7); layout `_infer_parent_object_name` loses a trailing no-op `continue` (L-U3).
- c4cli: `classify_mutant_build_errors`, `_MUTANT_ID`, `_ERROR_MESSAGE` deleted with their tests and
  contract section.
- **H-U1** (beyond §9.0): `MUT_RUNNER` state 12 emits `RIGHT(name, n) = '<instance>'` instead of
  `FIND(name, '<instance>') > 0`. **L-U1** (beyond §9.0): the "same parent" message names both files by
  `relative_path`.

## 4. `MUT_RUNNER` FIND quirk

Via `_suite_name_is`; contract H-U1. Pinned-text changes (no `.ambr` snapshots): 7 state-12 lines in
`test_harness_triage.py` and one renamed/updated test in `test_harness.py`. **The compiled effect is not
verified** (phase 4b R6 check; TODO item).

## 5. H-U2 (tester's finding): decision (a), the contract wording was wrong

Source `...END_VAR\n\n  x := 1;\n  end_Function_Block  \n\n  y := 2;\nEND_FUNCTION_BLOCK\n`: the clause
said the line is "emptied" (giving `"\n  x := 1;\n\n\n  y := 3;\n"`); the code gives
`"\n  x := 1;\n\n  y := 3;\n"`. The cause is the copied pattern `^\s*END_FUNCTION_BLOCK\s*$` with
`re.MULTILINE`: `\s*` also eats the blank lines above, and the trailing `\s*` eats everything up to the
last line break of the whitespace after the word. Both ends are whitespace the pattern matches on
purpose; the text is only the body of a generated `Call` METHOD, so the extra or missing blank line has no
effect on the program. A fix would be a change beyond §9.0 for nothing, so **the contract now says what
the code does** (H-U2: the rule, four worked examples checked by running the code, and: with no
`END_VAR` the header line is part of the body). **The tester's test
`test_an_end_function_block_line_in_the_body_is_emptied_in_any_case` must change**: expect
`"\n  x := 1;\n\n  y := 3;\n"` and drop the `xfail`. I did not edit it.

Other wording points from the tester: H-U6 now says `copy_native_project` uses `shutil`/`pathlib`, not
`os.path`, and the module's only use of `os` is `os.name` in `_copy_library_cache`, so a namespace with
only `name` is enough; L-U1 says the layout's order is `sorted()` of the absolute `Path` objects
(`PurePath` ordering), not of strings, and which pair is reported.

## 6. Other open points of the triage clauses

H-U3, H-U4, H-U5, L-U2, the L-T2 example: written as found. L-T3 mixed paths: fixed as L-U1.

## Contract clauses

harness H-U1 to H-U7; layout L-U1 to L-U4; c4cli, conversion (V-U1), materializer (M-U1), results
(R-U1), scriptengine (S-U1), counit: "no behaviour change" notes.

## TODO.md

Checked off: top-level gate scope, classifier, open points in the triage clauses. Added: the state-12
compile check; **older exclusion rows 1-8, 10, 13 hide killable mutants** (not touched: other packages'
files; options and recommendation in the item).

## `nox -s tests`

(output below)

```
9 snapshots passed.
=========================== short test summary info ===========================
SKIPPED [1] tests\unit\app\test_runlock.py:289: an open file cannot be removed on Windows
SKIPPED [1] tests\unit\platforms\codesys\test_layout.py:879: elsewhere the path is returned as it is
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:549: the POSIX stand-in
SKIPPED [1] tests\unit\platforms\codesys\test_scriptengine_triage.py:554: the POSIX stand-in
XFAIL tests/unit/platforms/codesys/test_harness_checkpoint3.py::TestHU2CallBody::test_an_end_function_block_line_in_the_body_is_emptied_in_any_case - H-U2: the line is emptied and the blank line after it kept, but the code gives one blank line where the contract gives two (see the report)
==== 3405 passed, 4 skipped, 1 deselected, 1 xfailed in 305.65s (0:05:05) =====
nox > python tools/gates.py coverage '<USERPROFILE>\Egyetem\mt4plc\.claude\worktrees\agent-abd59c5b61a3f86d4\build\coverage.json' --min 95 config model analysis mutation plans app report plcverif core
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
ok    core       100.00 %
gate passed
nox > Session tests was successful in 5 minutes.
exit=0
```

Run on Windows (5 minutes), round 2, after all edits except this report.

## Mutation gate (triager)

`nox -s mutate -- platforms core` in WSL, one job (`MT4PLC_MUTATE_JOBS=1`), on a fresh clone
(`~/mt4plc-mutate/cleanup-checkpoint3`; there was no stale `mutmut-stats.json`; the stats file of
run 1 was moved aside as `mutants/mutmut-stats.json.before-run2` and kept). No other mutation run
was active in WSL when each run started. Logs: `build/mutate-triager-run<n>.log`, the survivors
and their diffs: `build/survivors-run2.txt`, `build/survivors-run2-diffs.txt` (git-ignored). No
CODESYS run.

### Runs

1. **bd9da61**: mutmut's clean test run failed. Hypothesis' `differing_executors` health check
   failed on the `@given` *method*
   `TestHU1StateTwelveMatchesTheEndOfTheName.test_every_instance_has_exactly_one_right_condition_of_its_own_length`
   (`test_harness_checkpoint3.py`, the clean-room tests of H-U1). mutmut runs pytest several
   times in one process, which is what that check catches. The fix is the one of phase 4
   (758041d): the method moves to module level, unchanged apart from `self` (**3ce4db2**; a
   change to a clean-room test file, no assertion, strategy or setting changed).
2. **3ce4db2**: passed, 3 hours. One suspicious mutant, rerun once and decided.

   ```text
   mutation score per package (gate 85 %)
   ok    platforms   96.59 % (killed 5549, survived 197, timeout 31)
   ok    core       100.00 % (killed 14)
   gate passed
   ```

   `platforms` was 93.78 % (killed 5640, survived 376, timeout 31) at the end of phase 4. The
   pragmas removed in round 2 put their mutants back into the run (most are killed). The deleted
   classifier and the `ENCODING` constants took mutants out (the `"UTF-8"` spelling mutants are
   no longer generated). The clean-room tests of H-U1 to H-U7 and L-U1, L-U2 kill more.
3. **53e67fd**, to confirm f746d44. The incremental `nox -s mutate -- platforms core` started to
   recheck many unchanged mutants (about an hour in, survivors still 191). It was stopped,
   because the phase 4b and 5b triagers were waiting for WSL. Then in the same clone,
   `mutmut run --max-children 1 "mt4plc.platforms.codesys.lock.*"` and the gate script on
   `mutmut results --all true` (every other mutant keeps its stored result; none is `not
   checked`):

   ```text
   mutation score per package (gate 85 %)
   ok    platforms   96.69 % (killed 5555, survived 191, timeout 31)
   ok    core       100.00 % (killed 14)
   gate passed
   ```

   All 68 `lock` mutants are killed. The 191 survivors are exactly run 2's survivors without
   the six `lock` ones.

### The survivors left on purpose

The list above matched the run except for three points, now corrected in the list:
- `conversion`: 4 mutants, not 8;
- the "upper-cased flag letters" of `conversion`, `harness` and `layout` raise `re.error` and are
  killed;
- `layout._task_groups` 141 (dropped default, the same as `None`) was missing.

The run also has equivalent mutants that the list does not name. Most were already argued in the
phase 4 report and were never pragmas, so the round-2 list did not cover them. They are below
under "equivalent".

### All 197 survivors of run 2

| Module | Survivors | Killed by a test here | Clause (clean-room tester) | Equivalent, left on purpose |
| --- | --- | --- | --- | --- |
| `lock` (new) | 6 | 6 (f746d44) | | |
| `outcomes`, `runner` (new) | 3 | | | 3 |
| `scriptengine` | 99 | | 82 | 17 |
| `harness` | 46 | | 21 | 25 |
| `c4cli` | 12 | | 2 | 10 |
| `layout` | 9 | | 4 | 5 |
| `results` | 7 | | | 7 |
| `counit` | 5 | | 1 | 4 |
| `materializer` | 5 | | 3 | 2 |
| `conversion` | 4 | | | 4 |
| `base` | 1 | | | 1 |
| **total** | **197** | **6** | **113** | **78** |

**New code, killed** (f746d44, `tests/unit/platforms/codesys/test_lock.py`): `lock._try_lock` and
`_unlock` 2, 3 (`sys.platform == "win32"` -> `"XXwin32XX"`/`"WIN32"`) and 4 (the byte count 1 ->
2). The tests replace the module's `sys` with `platform="win32"` and use a stand-in `msvcrt` that
records `locking(fd, mode, nbytes)` and the file offset. The expected range is
`tools/codesys_lock.py`'s (1 byte at offset 0, `LK_NBLCK`/`LK_UNLCK`), which the module says it
shares. Each of the three mutant kinds was checked by hand: the tests fail on the mutated code.
These tests also run the `msvcrt` calls that row 55 excludes; see "For the author".

**New code, equivalent** (no pragma, because it would also hide killable mutants of the same
line; `TODO.md` "Three new-code equivalent survivors"):
- `outcomes.diagnostics` 7, `while index <= len(lines)`: at `index == len(lines)`, `_locations`
  finds nothing and the loop ends without output;
- `runner.CodesysRunner._original` 42, `_Original(None, False, ...)`: the folder is read only in
  `_baseline`, which runs only for a compiled original;
- `runner._tool_backend` 2, `ToolBackend(project, None)`: `no cover`. The move into `backend.py`
  was decided on 2026-12-10, but it is not done here, because phase 4b changes `runner.py`.

**Copied code, clauses** (113 mutants; `docs/contracts/codesys-*.md` and `counit.md`, section
"Mutation triage clauses (checkpoint 3)"; ef4a83c, 53e67fd):

| Clause | Mutants |
| --- | --- |
| H-U8 encoding/LF of the interface's `.itf`, variable `.prop`, METHOD `.meth`, PROPERTY `.prop`; the copies' variable `.prop.st`; helper copies' children; `MUT_RUNNER` | `_write_interface_from_pou` 11, 14, 25, 28, 75, 78, 90, 91, 93, 94; `_write_pou_copy` 75, 78; `generate_native_artifacts` 145, 146, 148, 149; `write_runner` 101, 104 |
| H-U9 a user `Call`/`FB_Init` never replaces the interface's generated file | `_write_interface_from_pou` 68 |
| H-U10 the token search only where the whole token fits (`ß` -> `SS`) | `_mutated_source` 26, 27 |
| L-U5 the JSON metadata files read as UTF-8 | `_device_metadata` 23, `_library_ids` 4, `_library_placeholders` 4, `_task_groups` 4 |
| C-U1 c4-cli output decoded as UTF-8 | `compile` 37, 44 |
| M-U2 the manifest: LF on write, UTF-8 on read | `materialize` 79, 82; `_read_reusable_manifest` 8 |
| CU-U1 `sanitize_iec_identifier` strips only `_` | `sanitize_iec_identifier` 23 (phase 4 killed it by chance through a Hypothesis test) |
| S-U2 `_kill_tree` on `nt`, testable on POSIX | `_kill_tree` 2, 3 |
| S-U3 script file name and the exact text added to the script | `_run_script` 15, 42, 54, 69, 72, 88, 96, 106, 116, 117, 122, 123, 124, 125 |
| S-U4 the exact coding-line rule (a quirk: a temp path with `coding` and `utf-8`) | `_run_script` 130-136 |
| S-U5 exact profile error and `Executing:` log line | `_run_script` 185, 188, 189, 204, 205, 206 |
| S-U6 results and failures exactly (both streams, tracebacks on the three paths, UTF-8 with `replace`, 0.25 s poll, the `>=` timeout, the marker as UTF-8) | `_run_script` 252, 255-261, 263, 264, 281, 285, 288-294, 296, 297, 308, 313, 322, 324-332, 335, 336, 339-341, 343, 344, 347, 348, 351 |
| S-U7 the built-in `open` under Windows defaults (script file, recovered-build text) | `_run_script` 143, 144, 147, 148; `validate_project_build` 37, 40 |
| S-U8 the templates read as UTF-8 | `_load_template` 3 |
| S-U9 the S-T10 child must import the code under test | `_Drain.__init__` 7, 10, 11 |

S-U4 corrects the contract's "the coding line is always added" for one case, as found. S-U6
item 6 and the read half of M-U2 need contrived inputs; the author may prefer to leave those two
mutants as survivors (`TODO.md`).

**Copied code, equivalent** (75, no pragma or row; the code is copied, and a pragma would hide
killable mutants of the same line):
- the 42 listed in "Survivors left on purpose" above (`base` 1; `c4cli` 3; `conversion` 4;
  `counit` 4; `harness` 17; `layout` 5; `scriptengine` `_render_template` 5, `_Drain._read` 3);
- `c4cli.compile` 36, 43, 49 (`text=None`/dropped/`False`: `encoding` is given, which opens the
  pipes in text mode anyway); 40, 47 (`check=None`/dropped: the default `False`); 64, 66 (a `\n`
  also when one stream is empty: it only adds an empty line at one end, and `_DIAGNOSTIC` and the
  `Build complete` search match whole non-empty lines);
- `harness._write_interface_from_pou` 33, 36, 47, 50 and `_write_pou_copy` 115, 118
  (`encoding=None`/dropped on the fixed ASCII texts of `Call.meth`/`FB_Init.meth`: every encoding
  Python picks is an ASCII superset, as in rows 7-9); `schedule_runner` 48, 51 (the same, on
  `json.dumps(..., indent=2)` output, which escapes non-ASCII);
- `materializer.materialize` 78, 81 (the same, on the manifest's `json.dumps` output);
- `results` `parse_xunit_statuses` 20, `baseline_targets` 17, `_baseline_failures` 14
  (`classname` default `"XXXX"`: neither suite pattern matches it, and the name is used for
  nothing else); `_baseline_failures` 56, 65 (`detail` is never `None` there), 58, 60 (a `None`
  message is as falsy as `""`, and it is only used when truthy);
- `scriptengine._run_script` 12 (`"_"` not kept: it is replaced by `"_"`), 127 (`[:3]`: the third
  line is always the hook's `def` line, which holds neither word), 215, 217 (`headless` is always
  true, since `--noUI` is always appended), 266, 334 (`cmd=None` of the internal
  `CalledProcessError`, which is turned into a `RuntimeError` without its `cmd`), 321
  (`script_error = None`: only tested for truth, and replaced when the file exists);
  `build_run_campaign_script` 47 (`credentials_block = None`: `re.sub` with a function that
  returns `None` inserts nothing, the same as `""`; checked); `run_campaign_in_project` 73
  (`check_baseline=None`, the same as `False`).

### Exclusions and pragmas

None added, none removed, none changed (`docs/mutation-exclusions.md` unchanged). No threshold
changed. No snapshot added or changed.

### Commits (triager)

- 3ce4db2 tests/harness checkpoint 3: H-U1 Hypothesis test at module level, not a class method
- f746d44 tests/lock: the Windows byte-range lock with a stand-in msvcrt (runs in WSL too)
- ef4a83c docs/contracts: mutation triage clauses (checkpoint 3) for the clean-room tester
- 53e67fd docs/contracts/layout: clause L-U5 (JSON metadata read as UTF-8), checkpoint 3 triage
- (this commit) docs: mutation gate section of the clean-up report; TODO items

### For the author

- **Rows 53-55 now hide mutants that WSL tests kill or can kill.** The H-U6 tests run the
  robocopy block in WSL. f746d44 runs the `msvcrt` calls. S-U2's tests will run the `taskkill`
  call. Their premise ("never executed in WSL") no longer holds. Recommendation: drop the three
  pragmas and rows once the S-U2 tests exist (`TODO.md`). Not changed: the brief keeps rows 53-55.
- Copied-code redundancies that show up as equivalent mutants (`_run_script`'s `headless`,
  `results`' `detail is not None`): proposals in `TODO.md`, nothing changed.
- `_tool_backend` into `backend.py` (decided 2026-12-10) and the `_original` constructor:
  for whoever owns `runner.py` after phase 4b.
- With the clauses' tests written, at most 113 more `platforms` mutants are killed. The gate
  passes already.
