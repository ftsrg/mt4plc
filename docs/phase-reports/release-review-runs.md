# Release review: real runs on R2 and R5

Date: 2026-12-13. Branch `release-review-runs` from `main` f2b6864. Approval: the author approved a
batch of real runs on R2 and R5 only, one at a time (2026-12-13). Every CODESYS command ran through
`python tools/codesys_lock.py run --wait 3600 --label 'release review ...' -- <cmd>`. Each fixture was
copied to a new folder `build/release-review/<name>/` (git-ignored); nothing was built inside
`tests/fixtures`. Commands were run from the copy's folder with `uv run mt4plc ...`. Why these two: plan
§5.0 wants R2, R4, R5 and R6 run end to end before the review; R4 and R6 were run in phase 4
(`phase-4.md`), R2 never, R5 only `check` plus one `run --mutant`.

## Run table

| # | Project | Command | Start (local) | Duration | Exit | Result |
|---|---|---|---|---|---|---|
| 1 | R2 | `init` | 10:53 | <1 s | 0 | config ok, target GEN_BIT |
| 2 | R2 | `check` | 10:54 | 538.3 s (lock 539.7 s) | 0 | baseline passed, 39 objects |
| 3 | R2 | `mutants generate` | after 2 | 0.2 s | 0 | 25 new mutants (GEN_BIT 25) |
| 4 | R2 | `run` | after 3 | 496 s (prepare 330.5 s) | 0 | 25 mutants: dead 24, live 1 |
| 5 | R2 | `report`, `report --json`, `report --html` | after 4 | a few s each | 0, 0, 0 | 96.0 %, dead 24, live 1; JSON schema `mt4plc.report/1`; HTML 43.9 KB |
| 6 | R5 | `init`, `check` | after 5 | 500 s | 0 | baseline passed, 28 objects |
| 7 | R5 | `mutants generate` | after 6 | <1 s | 0 | 19 new mutants |
| 8 | R5 | `mutants exclude` x8 (from `expected.toml`) | after 7 | s | 0 | 8 excluded |
| 9 | R5 | `run` | after 8 | 322 s (prepare 196.4 s, execute 124.2 s) | 0 | 11 mutants run: dead 10, live 1 |
| 10 | R5 | `report`, `--json`, `--html` | after 9 | a few s each | 0, 0, 0 | 90.9 %, dead 10, live 1, excluded 8 |
| 11 | R5, fresh copy, no exclusions | `run` | after 10 | 331.6 s (prepare 203.9 s, execute 126.7 s) | **4** | run-level failure, see below |

The R2 `check` and `run` times are similar to the README's R6 times (about 8 to 9 minutes). Phase-4's
R5 `check` was 479.8 s; now 500 s.

## Comparison with `expected.toml`

Scratch script `build/release-review/compare.py` (not committed; `build/` is git-ignored). It reads
`report --json` and `expected.toml`, keys each mutant on (POU, line, column, operator, original,
replacement) and compares the status; the R5 expected statuses are the `[[mutant]]` entries plus the
`[[excluded]]` ones.

| Project | mutants ours / expected | status differences | Counts |
|---|---|---|---|
| R2 | 25 / 25 | **0** | 24 dead, 1 live, 0 excluded; expected 24 / 1 / 0. Match. |
| R5 (with the 8 exclusions) | 19 / 19 | **0** | 10 dead, 1 live, 8 excluded; expected 10 / 1 / 8. Match. |

Differences and explanations:

- None per mutant. The one live mutant is the same in both: R2 `m_3b904de5 GEN_BIT:31:21 LCR OR -> XOR`;
  R5 `m_31cf91f1 DEC_TO_HEX:37:57 AOR - -> +`.
- R2's campaign live mutant was a NuSMV timeout in PLCverif (`[plcverif.t60.outcomes] nusmv_timeout = 1`).
  The CoUnit run also finds it live, so the CoUnit suite does not kill it either, not only
  PLCverif. No difference to explain.
- R2 generation with `skip_division_mod`: 25 with `true` (checked by `mutants generate`, row 3). The
  `false` variant (29 mutants) is covered by `tests/unit/platforms/codesys/test_reference_mutants.py::test_r2_without_skip_division_mod_is_the_other_campaign_run`,
  which compares all 29 per mutant with `[variants.skip_division_mod_false]`. I ran that file (35
  passed). `mutants generate` on a second copy with `false` is refused before a `check` ("no check of
  the current sources and config"), and a second `check` would be a further CODESYS run, so I did not
  repeat it; the test covers it without CODESYS.
- The R5 exclusions are carried by `expected.toml` `[[excluded]]` (no `manual_exclusions.jsonl` row for
  this pair, see `SOURCE.md`). Applied by `build/release-review/exclude_r5.py`, mapping each entry to
  its mutant by (POU, line, col, operator, original, replacement): ids m_1c101044, m_f8e678e9,
  m_3a6deae4, m_3fa57af1, m_1610bb03, m_a9cd90d0, m_022fd66f, m_25ccf39a. All 8 mapped; reason given
  "campaign exclusion (expected.toml): mutant causes a hang".
- Note: the three R2 reports (console, JSON, HTML) were produced and read without error. The console
  prints a `NOT` removal as `NOT -> ` (empty replacement); this is the format, not a failure.

## R5 without exclusions (row 11)

A copy of the R5 folder after `check` and `generate` (so the session carried the cached check; the
folder was a new one, with no exclusions). `mt4plc run`, all 19 mutants:

- Exit code **4**, 331.6 s (prepare 203.9 s, execute failed after 126.7 s). No hang: the PLC went into
  an exception state, as phase 4 row 13 saw for one mutant, and mt4plc noticed it.
- Message (stderr):
  `mt4plc: error: the PLC application went into the exception state (OperatingState 4129): Value cannot be null.; one of the 19 mutants in this run causes it; find it with runs of single mutants (mt4plc run --mutant ID), then exclude it with mt4plc mutants exclude ID --reason "PLC runtime fault"; see .mt4plc\work\r0001\codesys_messages.log`
- Nothing was recorded: afterwards `report` shows 19 never-run, `mutants list --status dead` is empty.
  One faulting mutant loses the verdicts of the whole run, as the plan and phase 4 say.

This matches the plan §5.0 expectation (a run-level failure with a clear message). The message
names the cause, the way to find the mutant and the way to exclude it.

## Problems found

None. No `TODO.md` item added, no code changed.

## Files

Small outputs are kept (git-ignored) in `build/release-review/R2_out/` and `build/release-review/R5_out/`
(`report.txt`, `report.json`, `run.out`, `check.out`; R5 also `noexcl_run.err`, `noexcl_run.out`). The
sessions are in `build/release-review/R2`, `R5`, `R5_noexcl`.
