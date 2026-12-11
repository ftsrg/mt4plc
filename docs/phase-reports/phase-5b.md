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

## Mutation gate (triager)

`MT4PLC_MUTATE_JOBS=2 uv run nox -s mutate -- plcverif app`, logs in `build/mutate-run<N>.log`
(not committed). The WSL clone `~/mt4plc-mutate/phase-5b-plcverif` was new (no stats from another
branch). Before runs 2 and 3, `mutants/mutmut-stats.json` was moved aside and kept as
`mutmut-stats.run1.json` / `.run2.json`, so that mutmut mapped the changed functions to every test
afresh (the phase 5 tooling note: incremental stats can miss unchanged tests). No gate setting,
threshold, pragma, exclusion row or snapshot was changed.

| Run | Commit | Duration | `plcverif` | `app` |
|---|---|---|---|---|
| 1 | 33f2826 | 24 min (3 suspicious rerun) | **98.02 %**: killed 1665, survived 34, timeout 18 | **100.00 %**: killed 1953 |
| 2 | 82eb23a | 20 min (5 suspicious rerun) | **99.76 %**: killed 1658, survived 4, timeout 19 | **100.00 %**: killed 1953 |
| 3 | eb34b1b | 20 min (3 suspicious rerun) | **99.82 %**: killed 1659, survived 3, timeout 19 | **100.00 %**: killed 1953 |

The gate (85 % per package) passed in every run. After run 3 the only survivors are the 3 equivalent ones in copied code below; none is left in new code.

### Copied code: the 3 survivors left on purpose, confirmed

Run 1 left exactly the 3 survivors the builder expected in the copied modules, and no other:
`outcomes.classify` `"XX XX".join(dash)` (P8), and `harness.export_comparison_sources` `"input"`
and `"output"` (P12). Their arguments are in "Survivors left on purpose" above. The remaining
case mutants of P1, P13 and P14 (`(?I)`, `(?IM)`) are killed, as are all other mutants of
`harness`, `results`, `outcomes` and `cli`. Rows 20 and 22 still hide only their `"XXXX"`.

### New code: run 1's 31 survivors

All 31 are in `plcverif/step7.py` (24) and `plcverif/sources.py` (7). None is left.

| Where | Mutants | What was done |
|---|---|---|
| `step7._replace_names`, `_split_aliases`: `end = 0` | `end = None` (2) | Equivalent (`text[None:i]` is `text[0:i]`). **Simplified**: the texts are spliced from the last match back, with no running `end`. |
| `step7._split_aliases`: `rstrip(";")`; `continue` on a STRUCT or enumeration | `rstrip("XX;XX")`, `break` (2) | **Test** `test_adapt_inlines_an_alias_after_a_struct_of_the_same_text`: a STRUCT, then the alias `B : BOX` in the same text (`BOX` would lose its `X`; a `break` would keep `B`). |
| `step7._reserved_renames`: `number = 1`, `number += 1` | `2`, `+= 2` (2) | **Test** `test_adapt_numbers_a_taken_name_from_2` (only `S7_OK` taken: `S72_OK`). |
| `step7._reserved_renames`: `taken.add(new.upper())` | `add(None)`, `.lower()` (2) | Redundant. Two new names can never meet: each is made from a different upper-case name that starts with a letter, so `S7_<a>`, `S7<n>_<b>` and `S7<m>_<c>` differ where the `_` or the number does. **Simplified**: no `taken` set; the loop checks the job's names. The argument is a comment in the code. |
| `step7.function_inputs`: `continue` on an empty declaration | `break` (1) | **Test**: new `test_function_inputs` case `a : INT;;` / `b : INT;`. |
| `step7._arguments`: `depth += 1` | `depth = 1` (1) | **Test**: `INC1(g(h(a, b)), N)` is rewritten (a `,` two brackets deep). |
| `step7._arguments`: `if len(spans) == 1 and not ...: return []` | `or`, `!= 1`, `== 2`, `not` dropped (4) | Redundant: the `[]` for `F()` was only used through `len(spans) < 2`, which a one-span list meets too. **Simplified**: branch removed (`F()` has one empty span, as the docstring now says). |
| `step7._is_named`: the 6 depth updates | `= 1`, `-= 1`, `+= 2` on `(`; `= 1`, `+= 1`, `-= 2` on `)` | **Tests**: `INC1(g(h(x), p := 1), N)` is rewritten (a nested call's named parameter does not name the argument), and `INC1((i) := 1, N)` is left (a `:=` after a bracketed part is still outside brackets, as the docstring says). |
| `step7.named_calls`: `continue` when the callee is not the job's | `break` (1) | **Test**: `LIMIT(0, 1, 2) + INC1(i, N)` still names `INC1`'s arguments. |
| `step7.named_calls` (3), `sources.comparison_set` (6): `zip(..., strict=True)` | `strict=None`, `strict=False`, argument dropped (9) | Equivalent: the lengths are equal by construction (as many spans as inputs; `adapt` returns one text per text given). **Simplified** as in phase 2 (`parse`): index loops, no `zip`. |
| `sources.comparison_set`: `continue` on an alias-only declaration | `break` (1) | **Test** `test_declarations_after_an_alias_only_one_are_still_written`. |

Run 2 left one new-code survivor: `step7.named_calls`' other `continue` (after a call of the job's
function that is not rewritten) → `break`. **Test**: `INC1(i) + INC1(a, b)` names the second call's
arguments. I applied the mutant by hand: the new case fails on it.

The simplifications change no behaviour (same results on every input, argued per row); all expected
values in the new tests were worked out by hand from the module docstrings.

### Contract points settled for the clean-room tester (`plcverif.harness.md`)

Checked against the code, written as found (commit a509d68):
- **The interface reader does not follow HAR-B2.** It cuts a declaration at the first `;` after
  its `:`, string or not. The type is still right, because it is the text before the first `:=`
  (HAR-T2): `s : STRING := 'a;b';` in a `VAR_INPUT` declares `("s", "STRING")`, and a later line
  is read as usual. New bullet under "Interface variables".
- **HAR-B2: an unclosed quote anywhere in the value leaves the line unchanged**, also after other
  characters or after a closed string: `x : INT := 5 'a;`, `x : INT := 5 "a;`,
  `x : INT := 5 'a' 'b;`, `x : INT := 'a'b';`. A closed string after other characters is fine:
  `x : INT := 5 'a';` becomes `x : INT;`.
- **HAR-B1: the type holds no `;` anywhere**, not only at its start: `x : A;B := 5;` and
  `x : INT; y := 5;` are unchanged.
- Found while checking: **`END_VAR` inside a string or comment ends the interface block**
  (`s : STRING := 'END_VAR';` hides that input and every later one). Copied behaviour, written into
  the contract as a kept quirk; a new `TODO.md` item asks the author (recommendation: keep for
  release 1).

**No new clause ids.** No copied-code survivor needs a test. The settled points above refine the
existing HAR-B1, HAR-B2 and the interface rules; the tester may add cases for the new examples.

### Other changes

- `TODO.md`: new item "`END_VAR` inside a string or comment ends the PLCverif interface block".
  Two items closed:
  - "mutmut and `plcverif/cli.py`": already decided by the author on 2026-12-10 (not added to
    `do_not_mutate`).
  - "Copied-code tests marked `xfail`": the tester rewrote them in 33f2826, and no `xfail` is
    left in `tests/unit/plcverif/`.
- The first attempt to commit 9a6b8ba made no commit. Its hook output was cut off; only the unit
  test summary was kept, and it had passed. So the cause is not known. The retry, with nothing
  changed, passed every hook.

### `nox -s tests` after the triage

`uv run nox -s tests` on eb34b1b (the code of the last mutation run) exited 0 in 5 minutes:
`3561 passed, 4 skipped, 1 deselected`, 9 snapshots passed (none changed), no xfail. Branch
coverage (gate 95 %): config 99.52 %, model 100.00 %, analysis 100.00 %, mutation 100.00 %, plans
100.00 %, app 99.92 %, report 100.00 %, plcverif 100.00 %. `nox -s gates` (every package's
mutation run) was not run here: this package mutates `plcverif` and `app` only.

### Triager commits

| Commit | Change |
|---|---|
| a509d68 | `plcverif.harness` contract: the tester's three points; `END_VAR` quirk; TODO items |
| 1dcc1e6 | `step7` / `sources`: redundant logic removed (no behaviour change) |
| 9a6b8ba | Tests that kill run 1's survivors in `step7` and `sources` |
| 82eb23a | TODO: the xfail item is done |
| eb34b1b | Test that kills run 2's last new-code survivor |
| (last) | this section |

## Code review (round 3, 2026-12-11)

Four findings, fixed by the builder after the triager's gate run (base 622064d). `nox -s mutate`
was not rerun here; the triager reruns it.

| # | Finding | Fix | Test | Commit |
|---|---|---|---|---|
| 1 | `step7._resolve`: an alias of a plain alias was not resolved. `TYPE B : A; TYPE A : INT` left `x : A;`, with both declarations dropped, because `_TYPE_USE` matches a name only after `:`, `OF` or `TO`, and a bare alias body has none of them. | An alias body that is exactly a name is looked up whole (`_resolve_type`). Names after `OF` / `TO` inside a body are still replaced, round after round, so a chain of any length resolves. | `test_adapt_resolves_an_alias_whose_type_is_another_alias`, `test_adapt_resolves_a_chain_of_three_aliases_in_any_order` (C → B → A → `ARRAY [0..1] OF INT`, declared out of order, also used after `POINTER TO`) | 1957cc7 |
| 2 | `step7` alias inlining rewrote non-type positions, matching names case-insensitively: the first statement after a CASE or jump label (`1: Buf := 2;`) and a FOR bound (`FOR i := 0 TO buf DO`). | Aliases are inlined only in declaration parts: `VAR ... END_VAR` blocks of the known kinds (`VAR`, `VAR_INPUT`, `VAR_OUTPUT`, `VAR_IN_OUT`, `VAR_GLOBAL`, `VAR_TEMP`, `VAR_STAT`, `VAR_INST`, `VAR_EXTERNAL`, `VAR_CONFIG`, `VAR_ACCESS`), `TYPE ... END_TYPE` blocks, and the header line of a FUNCTION, METHOD or PROPERTY (the return type). Inside these parts the type positions are as before: after `:` (not `:=`), `OF` (`ARRAY ... OF`) or `TO` (`POINTER TO`, `REFERENCE TO`). Bodies are never rewritten. A name such as `var_count` does not open a VAR block. | `test_adapt_never_inlines_an_alias_in_a_body` (CASE labels in two spellings, a jump label, a FOR bound, and the alias used in a declaration as `Buf`), `test_adapt_inlines_an_alias_in_every_declaration_part` (FUNCTION / METHOD / PROPERTY return types, `VAR_INPUT`, `VAR_TEMP`, a struct member, `VAR_GLOBAL`, `REFERENCE TO`, `ARRAY OF`), `test_adapt_does_not_take_a_variable_named_like_var_for_a_var_block` | 1957cc7 |
| 3 | `SourceSet.project_name` mapped renamed names back case-sensitively; ST names are case-insensitive everywhere else. | Keyed on `name.upper()`; returns the project's spelling; a name that was not renamed is returned as given. The recorded R1 reports keep the declared spelling (`G4LTL_Example_IndustrialAutomation_Example4`, `x0`, `cstate49`), and step7 writes one spelling per renamed name, so a different case is not expected from PLCverif; the lookup is now safe either way. | `test_renamed_names_are_mapped_back_whatever_their_case` (`test_analyse.py`: the job's target `S7_x` for the table's `S7_X`, the report's `x0` / `y1` for the table's `X0` / `Y1`, on the recorded R1 counterexample), and case variants in `test_reserved_names_are_renamed_and_mapped_back` (`test_sources.py`) | 2b2edac |
| 4 | Copied `harness.py` rule 3 (HAR-B2): a quote inside a comment before the `;` made the line unchanged. `x : INT := 5 (* don't *);` became `x : INT;` before phase 5b, but HAR-B2 left it unchanged, so the initial value reached PLCverif. | Comments are skipped in the value the way string literals are: `(* ... *)` closed on its line, and `//` to the end of the line (possessive, so a `;` after `//` is never taken). A `(` not followed by `*` and a `/` not followed by `/` are ordinary characters. A `;` inside a comment does not end the value. An unclosed `(*` leaves the line unchanged. **Change beyond §9.0 of copied code**: clause **HAR-B3** in `docs/contracts/plcverif.harness.md`, which replaces the as-found example `x : INT := 5 (* ; *);` → `x : INT; *);` under HAR-B2. | No test written here (copied code: the clean-room tester writes HAR-B3's tests). The clean-room test that pinned the old behaviour, `test_harness.py::test_har_b2_a_comment_is_not_a_string`, is marked `xfail(strict=True)` with reason HAR-B3. | 1427e5b |

The new step7 tests were run against 622064d's `step7.py`. Four failed there, as they should:
the two alias-chain tests, the body test and the `var_count` test.
`test_adapt_inlines_an_alias_in_every_declaration_part` passes on both versions: it guards
against restricting too much. By the old code, the new case-insensitivity test fails there too
(an exact-case lookup leaves the target `S7_x`).

R1 and R3 are not affected: R1 has no alias, and R3's alias is used in a `VAR` block
(`test_r3_helper_mutant_gets_the_alias_inlined_and_named_calls` still passes unchanged).

Copied-code test changes in this round: 1 xfail (`test_har_b2_a_comment_is_not_a_string`), for
the clean-room tester to rewrite from HAR-B3.

### `nox -s tests` after the code review

`uv run nox -s tests` on 2b2edac exited 0 in about 5 minutes:

```
==== 3566 passed, 4 skipped, 1 deselected, 1 xfailed in 292.95s (0:04:52) =====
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
nox > Session tests was successful in 5 minutes.
```

The 1 xfail is `test_har_b2_a_comment_is_not_a_string` (HAR-B3). 9 snapshots passed; none changed.

### Code review commits

| Commit | Change |
|---|---|
| 1427e5b | `harness` rule 3 skips comments in the value (HAR-B3); contract; 1 xfail |
| 1957cc7 | `step7`: aliases inlined in declaration parts only; alias of an alias resolved |
| 2b2edac | `sources.project_name` case-insensitive |
| (last) | this section |

## Mutation gate (triager), round 2: after the code review

One incremental run of `MT4PLC_MUTATE_JOBS=2 uv run nox -s mutate -- plcverif app`. The stats of
run 3 were kept (log `build/mutate-run4.log`, not committed). It was run in turn with package B's
mutation run: it started once no mutmut or pytest process was left in WSL, and it was bracketed by
`/tmp/mt4plc-5b-rerun-started` and `/tmp/mt4plc-5b-rerun-done` for package A.

| Run | Commit | Duration | `plcverif` | `app` |
|---|---|---|---|---|
| 4 | 17fc86c | 17 min (5 suspicious rerun) | **99.71 %**: killed 1689, survived 5, timeout 18 | **100.00 %**: killed 1953 |

The gate passed. Survivors:
- **The same 3 equivalent survivors in copied code** (P8 `"XX XX".join(dash)`, P12 `"input"` /
  `"output"`). The HAR-B3 change to rule 3 (1427e5b) left **no survivor**: every mutant of the new
  comment and `skipped` parts of the pattern is killed by the clean-room HAR-B3 tests (17fc86c). No
  clause is needed.
- `sources.project_name` (2b2edac): no survivor.
- **Two in new code, `step7._replace_names`**, the `within` check added by 1957cc7:
  `begin < start < end` and `begin <= start <= end`.
  - Neither is equivalent on every input of the function. A name that starts exactly at a span's
    begin or end tells them apart.
  - Through `adapt`, they could only show for an alias named like a keyword (`VAR`, `TYPE`,
    `FUNCTION`, ...), or not at all, since a span ends at a word boundary.
  - So they are killed directly: **test**
    `test_replace_names_within_spans_counts_the_start_and_not_the_end` pins the documented
    half-open spans.
  - I applied each mutant to the source by hand, and the test fails on both (577cb8e).

No second mutation run was made for this test, so as not to hold up package A's run. The hand
check above stands in for it, and the next `nox -s mutate` of `plcverif` will confirm it. No
pragma, exclusion row, threshold or snapshot was changed. No new clause ids for the clean-room
tester.

| Commit | Change |
|---|---|
| 577cb8e | Test that kills run 4's two `step7._replace_names` survivors |
| (last) | this section |
