# Phase 5b: PLCverif follow-ups (work package C)

This work ran on branch `phase-5b-plcverif`, created from `main` at bdec3aa. It carries out the
author's phase 5 answers of 2026-12-10 (TODO.md, "Decided", checkpoint 3-5) for the PLCverif
step. No CODESYS runs were made. The PLCverif runs are listed below. `nox -s mutate` was not run
(not part of this package): the mutation effect of the changes is for the triager.

## What was done

1. **Rule 3 quirks of the copied harness** (`plcverif/harness.py`). Fix (a): a whitespace-only
   type or value is refused. Fix (c): a `;` inside a string literal no longer ends the value.
   Quirk (b) is kept: a declaration whose `:=` spans line breaks is still joined into one line.
   These are changes beyond §9.0, with contract clauses HAR-B1 and HAR-B2. The regex stays inside
   the function, so mutmut still reaches it.
2. **METHOD and PROPERTY mutants are left out of verify's selection** (`app/verify.py`). One log
   line names how many live ones were skipped and why: `<n> live mutants in a METHOD or PROPERTY
   skipped: the PLCverif harness compares POU bodies only`. The per-mutant
   `source_generation_error` branch is gone.
3. **`verify --mutants` takes only `live`** (`app/verify.py` `MUTANT_CHOICES`, `cli/main.py` help
   text). `all` and the other statuses are usage errors (exit 2). The message is `--mutants: 'all':
   verify analyses live mutants only`.
4. **R3: normalisation for PLCverif's STEP 7 parser**, as part of the PLCverif step. The new module
   `plcverif/step7.py` is applied by `sources.comparison_set` to all texts of a job together:
   - Type aliases are inlined in type positions (after `:`, `OF` or `TO`). A declaration made only
     of aliases is left out of the job.
   - Names that STEP 7 reserves are renamed `S7_<name>` (`S7<n>_<name>` if that name is taken),
     consistently in every text of the job. `SourceSet.names` maps each new name back, and
     `analyse` uses it for the result's target and for the counterexample rows, so results and
     emitted plans carry the project's names. The reserved set comes from PLCverif's own grammar
     files in the PLCverif jar (`Step7Language.xtext`, `InternalStep7LanguageLexer.g`), not from
     guesses. How it was derived is in the module docstring.
   - Positional calls of the job's own FUNCTIONs get parameter names. This is **provisional**:
     see "R3 findings" below and TODO.md.
5. **P1–P14** (equivalent mutants in the copied PLCverif code). Each was re-checked against the code
   and against mutmut 3.10's generated mutants (the case mutants of raw strings keep `\s`, `\w`
   and `\b`; seen in the WSL mutation cache). Two got a pragma and a row (20, 22). Two stay as
   survivors on purpose (P8, P12; author's decision below). The others were removed by simplifying
   the code without changing behaviour. See "P1–P14" below.
6. **Hypothesis deadline** of `test_harness_structure_invariant`: `deadline=timedelta(seconds=2)`.
   This is a test-setting change: typical examples take 1–33 ms (three runs with
   `--hypothesis-show-statistics`), but the first example has gone over the default 200 ms on a
   loaded machine. 2 s is about 60 times the typical worst case, and still fails an example that
   hangs.
7. **Helper mutants are judged on the target transitively, unlike the CoUnit harness.** This is
   documented in `plcverif/sources.py`'s docstring and in `docs/contracts/plcverif.harness.md`
   ("Scope of the comparison").
8. **TODO.md**: the completed phase 5 items are checked off, and a "Phase 5b" block holds the new
   questions.

## Copied files and changes beyond §9.0

No new file was copied. The copied files changed as follows.

| File | Change | Kind |
|---|---|---|
| `plcverif/harness.py` | Rule 3: HAR-B1 (a whitespace-only type or value is refused) and HAR-B2 (a `;` in a string literal does not end the value) | **behaviour change beyond §9.0** (author-approved fixes (a) and (c)); clauses HAR-B1, HAR-B2 |
| `plcverif/harness.py` | Rules 1 and 2 and the interface pattern are written in lower case with an inline `(?i)` / `(?im)` instead of mixed case under `re.IGNORECASE`; `split(":=", 1)[0]` became `partition(":=")[0]` | simplification, no behaviour change (P12–P14) |
| `plcverif/results.py` | Result pattern in lower case with an inline `(?i)`; `not beginnings or len(beginnings) != len(endings)`; `rpartition(".")[2]`; `parse_counterexample_file` no longer passes the unused `pou_name` on | simplification, no behaviour change (P1–P4) |
| `plcverif/cli.py` | `_text` decodes with `bytes.decode`'s default codec (UTF-8) | simplification, no behaviour change (P5) |
| `plcverif/outcomes.py` | The dead store `detail = ""` is removed; rule 6 uses `findall(...)[-1]` without the `or [""]` fallback; files are opened with `textfile.ENCODING`; two `""` literals carry a pragma, each on a line of its own (rows 20, 22) | simplification, no behaviour change (P6–P11) |
| `tests/unit/plcverif/test_harness.py` (the clean-room tester's file) | The three cases that pin the old rule 3 behaviour are `xfail(strict=True)`, with reason "old rule 3 behaviour, replaced in phase 5b (contract HAR-B1, HAR-B2); the clean-room tester rewrites this test": the `'a;b'` parameter of `test_declaration_rule_cuts_type_and_value_at_the_first_semicolon`, `test_quirk_rule3_a_value_containing_a_semicolon_is_cut_at_the_first_one`, and `test_quirk_rule3_a_whitespace_only_type_or_value_counts_as_not_empty` (4 parameters) | **test change**: 6 xfails until the tester rewrites them |
| `tests/unit/plcverif/test_harness.py` | `@settings(deadline=timedelta(seconds=2))` on `test_harness_structure_invariant` | **test-setting change** (see item 6) |

Each copied module's docstring lists its phase 5b changes.

### Contract clauses (need clean-room tests)

- `docs/contracts/plcverif.harness.md`, section "Phase 5b changes": **HAR-B1**, **HAR-B2**.
- The same contract has a new section, "Scope of the comparison (caller, phase 5b note)". It
  describes the transitive rule and states no testable behaviour of the harness.

The P simplifications change no behaviour, so they need no clause.

## New code (tests written here)

- `src/mt4plc/plcverif/step7.py` (new), tested by `tests/unit/plcverif/test_step7.py`. The expected
  texts were worked out by hand from the module docstring and from R3's recorded sources.
- `src/mt4plc/plcverif/sources.py`: `comparison_set` applies `step7.adapt`. `SourceSet` has a new
  `names` field (default `()`) and a new `project_name()` method. Tests in `test_sources.py`:
  - R3's real `FT_AVG`, `DELAY`, `INC1` and alias. The expected values come from the recorded
    PLCverif errors and from hand rewriting.
  - A hand-written FB `T1` with an output `OK`, both names reserved in STEP 7.
  - The sample `TYPE_A` / `TYPE_B` declarations are now structures instead of aliases. The
    earlier tests used them as opaque declarations, and aliases would now be inlined and left
    out of the job.
- `src/mt4plc/plcverif/analyse.py`: the target and the row variables are mapped back to the
  project's names. Test: `test_names_renamed_for_plcverif_are_mapped_back`, which uses a
  recorded counterexample.
- `src/mt4plc/app/verify.py` and `src/mt4plc/cli/main.py`: live mutants only; METHOD and PROPERTY
  mutants are skipped. The tests use a new helper, `tests/support.py` `mark_live(root, ids=None)`.
  It records a run that leaves the mutants live, so the earlier expectations keep their counts.
  - `test_a_second_analysis_is_appended` now shows that an equivalent mutant is not analysed again
    (11 of 12).
  - `test_a_method_mutant_is_skipped_with_a_message` and
    `test_only_method_mutants_live_means_nothing_to_analyse` replace the earlier
    `source_generation_error` test.
  - `tests/unit/cli/test_cli.py` checks that `--mutants all` exits 2.

Branch coverage of `plcverif` and `app/verify.py` is 100 %.

### Interfaces changed (shared files)

- `SourceSet.names: tuple[tuple[str, str], ...] = ()` and `SourceSet.project_name(name)` (new,
  with a default, so existing callers are unaffected).
- `app.verify.MUTANT_CHOICES == ("live",)`. The `ALL` constant is removed.
- `tests/support.py`: `mark_live` (new).

## R3 findings: the phase 5 diagnosis was wrong

I read PLCverif's STEP 7 grammar from the jar (`cern.plcverif.plc.step7_1.0.0.202606301242.jar`)
and checked it with small PLCverif jobs:
- **`N` is not reserved.** A job that uses `N` as a variable verifies (`violated`, as built).
- **The real cause is positional calls with more than one argument.** The grammar's
  `CallParameter` is either one unnamed expression or a list of named parameters. `INC1(i, N)` and
  `LIMIT(0, N, 32)` therefore give `mismatched input ','` and `missing ';' at 'N'`, the messages
  that phase 5 (and the campaign) saw. The same call with named parameters verifies.
- **The array alias** gives `mismatched input 'ARRAY' expecting 'STRUCT'`, because STEP 7 `TYPE`
  requires `STRUCT`.
- **Standard functions are not resolved by the CLI.** `LIMIT` and `INT_TO_REAL`, named or
  positional, give "The called unit '' is not a valid function or function block". A
  hand-normalised R3 job (alias inlined, all calls named, `LIMIT` replaced) still fails on
  `INT_TO_REAL`.

So mt4plc now inlines the alias and names the arguments of positional calls to the job's own
FUNCTIONs. It does not emulate standard functions: that is an open question with options (TODO.md,
"PLCverif's CLI does not resolve standard functions").

## PLCverif runs

All runs were made one at a time, never in parallel and never during a commit, with NuSMV timeout
60 s. They used `plcverif-clic.exe` and NuSMV from the machine paths (`MT4PLC_PLCVERIF`,
`MT4PLC_NUSMV`, set for the command; the worktree has no `.env`). The project runs used a
scratch driver, as in phase 5:
- copy the fixture;
- `app.init`, then `target_mutants` + `with_mutants`;
- record a synthetic run that marks the chosen mutants live;
- `verify_plcverif()` with its default `--mutants live`.

R1 had to be copied to a short folder (`%LOCALAPPDATA%\Temp\m5b\r1`): under the scratchpad, its
deepest file path is over Windows' 260-character limit.

| # | Job(s) | Mutants | Duration | Result |
|---|---|---|---|---|
| E1–E5 | Experiments, round 1: `N` as identifier; positional call of a user FUNCTION; the same named; `LIMIT` named; `LIMIT` positional | 5 jobs | about 34 s | `violated`; parse error (`no viable alternative at input ','`, `missing ';' at 'N'`); `violated`; "called unit ''"; parse error (`mismatched input ','`) |
| F1–F3 | Experiments, round 2, on a hand-normalised R3 mutant: alias inlined; plus calls named; plus `LIMIT` named | 3 jobs | about 20 s | DELAY positional call; "called unit ''" on `LIMIT`; "called unit ''" on `INT_TO_REAL` |
| G1–G3 | Experiments, round 3: `INT_TO_REAL` positional; named; with a local input | 3 jobs | about 15 s | "called unit ''" in all three |
| R3 before | R3 `FT_AVG`, all 23 mutants marked live, before the step7 change | 23 | about 107 s | 23 `parse_error`: 10 at FT_AVG line 21 (positional `LIMIT`), 10 at DELAY line 22 / 33 (positional `LIMIT`, `INC1`), 3 at the `ARRAY` alias |
| R3 after | R3 `FT_AVG`, all 23 marked live, at a39b3cd (step7 in place) | 23 | 114.5 s | 23 `parse_error`, now **only** on the positional standard-function call `LIMIT(0, N, 32)`: 16 at FT_AVG line 21 (`mismatched input ',' expecting ')' (21:19)`), 9 at DELAY line 22 (`(22:17)`). No alias error and no `INC1` error is left. |
| R1 t60 | R1 `G4LTL_Example4`, the campaign's 55 live mutants (`expected.toml`), `--emit-plan` | 55 of 81 | 358.9 s | **16 equivalent, 39 counterexample**, every one of the 55 equal to the campaign's outcome for that mutant (matched by POU, line, column, original, replacement); plan of 11 cases, 132 rows |

R1 is the regression check for the step7 rewrite. R1 has no alias, no reserved name and no
positional call: `step7.adapt` returns R1's FB text unchanged, with nothing renamed (checked). So
its jobs are unchanged, and its result equals phase 5's for the same 55 mutants. Phase 5's
17 cases / 168 rows covered all 65 counterexamples, including the 26 campaign-dead mutants; this
run analysed the 55 live ones only, so it has 11 cases / 132 rows.

The R3 jobs whose details name `FT_AVG.scl:22` as the construct are DELAY errors. The copied
classifier looks the line up in the first `.scl` file that is long enough, not in the file the
error names. This is the copy-first behaviour (contract `plcverif.outcomes`) and is not changed
here.

## P1–P14: re-check and outcome

| # | Re-check | Outcome |
|---|---|---|
| P1 | mutmut's case mutants of a raw string keep the escapes, so the lower- and upper-case patterns are equivalent under `re.IGNORECASE` | **Simplified**: an all-lower-case pattern with an inline `(?i)`. No lower-case mutant is generated; the upper-case one is `(?I)`, a regex error, so it is killable. The `XX` mutant stays killable. No pragma needed. |
| P2 | Holds | Simplified as proposed |
| P3 | Holds | Simplified as proposed (`rpartition(".")[2]`) |
| P4 | Holds | Simplified: `pou_name` is no longer passed on (the parameter is kept) |
| P5 | Holds | Simplified as proposed (`decode(errors="replace")`) |
| P6 | Holds | **Pragma, row 20**. The expression is exploded so that only the `""` line is covered; the `or` keeps its `and` mutant. |
| P7 | Holds | Simplified: `detail = ""` deleted |
| P8 | Holds | **Survivor on purpose** (no pragma). A pragma on the `" "` would also hide the `join(None)` mutant of the call it starts (killable). |
| P9 | Holds | **Pragma, row 22**, exploded as for P6 |
| P10 | Holds | Simplified as proposed |
| P11 | Holds | **Simplified instead of excluded**: `encoding=ENCODING`. With the module-level constant there is no spelling mutant. A pragma on the argument line would also have hidden the killed `encoding=None` and argument-dropped mutants (OUT-T3). This differs from the proposal (exclusion), so it is for the author. |
| P12 | Holds | **Survivors on purpose** (no pragma). A pragma on `"INPUT"` / `"OUTPUT"` would also hide their killable `"XXINPUTXX"` / `"XXOUTPUTXX"` mutants. |
| P13 | Holds | **Simplified instead of excluded**: lower-case patterns with an inline `(?i)`, as in P1. This differs from the proposal (exclusion). |
| P14 | Holds | Simplified: `partition(":=")[0]` (its `rpartition` mutant is killed by HAR-T2) and the pattern class `[a-z_]` under `(?im)` (upper-case mutant `(?IM)` is a regex error). No pragma needed. |

Rows and pragmas added: rows 20 and 22 in `docs/mutation-exclusions.md`, and 2 `# pragma: no
mutate` lines in `outcomes.py`. Each pragma names its row. Rows 21 and 23 are unused (dropped, see
below). Rows 14–19 and from 50 on are left to the other phase 5b packages. Row 13 is unchanged.

### Author's decision (2026-12-10): no pragma may hide a killable mutant

No `# pragma: no mutate` may hide a mutant that a test kills or could kill. Where a pragma's node
would also hide a killable sibling, the pragma and its row are dropped, and the equivalent mutant
stays a survivor, listed below with its argument.

I checked this against mutmut 3.10's source (`mutmut/mutation/file_mutation.py` and
`mutators.py` in the WSL mutation venv). A pragma skips every mutant of every node that *starts*
on its line. Argument removal and the `None` argument are mutants of the call node. The `and` /
`or` swap is a mutant of the boolean operation node, and the string mutants belong to the literal.
- **Rows 20 and 22 are kept.** Each `""` is alone on its line, after an `or` that starts on the
  line above. The only node that starts on the pragma line is the empty string. It has no case
  mutants, so the pragma hides exactly one mutant: the equivalent `"XXXX"`.
- **Row 21 (P8) is dropped.** `" ".join(dash)` is a call node that starts at the `" "`, so the
  pragma would also hide `" ".join(None)`, which is killable. Rewriting the call as
  `str.join(" ", dash)`, with the literal on a line of its own, would separate them. I did not
  restructure copied code that far for one mutant.
- **Row 23 (P12) is dropped.** The equivalent lower-case mutant and the killable `XX` mutant belong
  to the same literal, so they cannot be separated.

The pragma lines are removed, and the code is back to the phase 5 form at those places.

### Survivors left on purpose (equivalent, no pragma)

| Where | Mutant | Why no input can tell it apart |
|---|---|---|
| `plcverif/outcomes.py` `classify`, `" ".join(dash)` in the `(line:col)` search (P8) | `"XX XX".join(dash)` | `\((\d+):\d+\)` matches only `(`, digits, `:` and `)`. No separator character can be part of a match, so no match spans two items, and `re.search` finds the same first match. |
| `plcverif/harness.py` `export_comparison_sources`, `"INPUT"` (P12) | `"input"` | `_interface_variables` searches `(?is)\bVAR_<section>\b`, which is case-insensitive. |
| same, `"OUTPUT"` (P12) | `"output"` | Same. |

So 3 equivalent survivors are left in `plcverif` by design.

**For the triager:** the mutation run should confirm two things. First, the remaining case
mutants of P1, P13 and P14 are killed (they are regex errors). Second, the only P1–P14 survivors
left are the 3 listed above.

## Open questions (TODO.md, "Phase 5b")

- The positional-call rewrite (**provisional**).
- PLCverif's CLI does not resolve standard functions (`LIMIT`, `INT_TO_REAL`), so R3 stays
  `parse_error`.
- The reserved STEP 7 names (**provisional**; derived from the grammar; no fixture uses one).
- The 6 xfail marks waiting for the clean-room tester (HAR-B1, HAR-B2).
- A timing flake in `tests/unit/platforms/codesys/test_scriptengine.py::
  test_a_timeout_kills_only_the_started_process_tree`. It failed once in the commit hook while a
  PLCverif job loaded the machine, and passed on the retry. It is not this package's code.

Checked off: the Hypothesis flake, the transitive helper rule, `--mutants` values, METHOD /
PROPERTY, R3 (as far as mt4plc can go).

## Commits

| Commit | Change |
|---|---|
| da66e3e | `plcverif/harness`: rule 3 fixes (a) and (c), clauses HAR-B1 and HAR-B2, xfail marks, scope note |
| 375cd19 | `plcverif/step7.py`, applied in `sources.comparison_set`; names mapped back in `analyse` |
| fc00a4a | `verify plcverif`: live mutants only; METHOD / PROPERTY mutants skipped with a message |
| f35524f | P1–P14: simplifications and rows 20–23 |
| dbd6bf5 | Rows 21 and 23 and their pragmas dropped (author's decision); report and TODO updated |
| a39b3cd | Hypothesis deadline of the harness structure invariant |
| 39eb232 | TODO.md: phase 5 items checked off, phase 5b questions |
| (last) | this report |

## `nox -s tests`

`uv run nox -s tests` on a39b3cd plus the TODO.md edit (no code change after it) exited 0 in about
9 minutes. Tail:

```
==== 3503 passed, 4 skipped, 1 deselected, 6 xfailed in 494.97s (0:08:14) =====
branch coverage per package (gate 95 %)
ok    config      99.52 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.92 %
ok    report     100.00 %
ok    plcverif   100.00 %
gate passed
nox > Session tests was successful in 9 minutes.
```

The 6 xfails are the old rule 3 cases listed above (strict, so they fail the run if they pass).
The 4 skips are platform skips (Windows / POSIX stand-ins) that are not this package's. 9
snapshots passed; no snapshot changed.

The pre-commit unit-test hook passed for every commit. It failed once, on the first attempt at
da66e3e, in `test_scriptengine.py::test_a_timeout_kills_only_the_started_process_tree` while a
PLCverif job ran in parallel. The commit was retried with nothing changed, and from then on no
PLCverif job ran during a commit.
