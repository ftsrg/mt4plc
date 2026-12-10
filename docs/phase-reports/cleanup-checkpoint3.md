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
- `conversion`: the lower-cased pattern and the upper-cased flag letters of the TYPE, FUNCTION,
  `_declaration_end` VAR-block and END_PROPERTY patterns (8 mutants; `(?i)` makes the case irrelevant).
- `harness`: the same pair (lower-cased pattern, upper-cased flag letters) for the shadow-suite header,
  `_rename_in_bodies`' `declared`, `_interface_variables`, `_implementation_body` (two patterns),
  `_last_end_var`, `_is_function_source`; `in_section = None`, `scheduled = None`, `found = None`
  (only tested for truth); `split(":=")` and `split(":=", 2)` in `_interface_variables` (element 0 is
  the same for any maxsplit); the literal mutants `"XXitfXX"`, `"ITF"`, `"XXprgXX"`, `"PRG"` of the
  `_with_terminator` headers.
- `layout`: `rglob(None)` (adds the `.fbsdev` root, which the name filter drops); the lower-cased TYPE
  alias pattern and upper-cased flag; `lstrip("XX.XX")` (no object suffix has an `X` after its dot);
  `task.get("watchdogEnable", None)` under `bool(...)`.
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
