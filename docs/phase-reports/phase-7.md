# Phase 7: docs

Branch `phase-7-docs`, created from `main` at 46542e9. Plan §5, release 1, row 7: README,
`docs/architecture.md`, `docs/adding-a-platform.md` (the release 2 checklist), ADRs. Done when a
new user can go from config to report on one example.

Docs only: no code, test, fixture or gate was changed. Nothing was copied from the old repo or the
campaign, so there are no contracts and no tests in this phase.

## Files written

| File | Content |
|---|---|
| `README.md` | what mt4plc does, install, prerequisites per platform, `.env`, the annotated config, a quick example without CODESYS, the walkthrough from config to report on R6 (copy, `init`, `check`, `mutants generate/list/exclude`, `run`, `report` in three forms, rechecks, plans, PLCverif), selection filters, commands and options, exit codes, where things are written, known limitations, development |
| `docs/architecture.md` | packages, the import-linter rules and the imports as built, the data flow, `.mt4plc/`, the session (schema 2, migration, staleness), mutants and ids, the platform protocol, the `codesys` platform with its copied modules and the CoUnit harness, the PLCverif path, reports and schema `/1`, errors and exit codes, the four web UI seams, tests and gates |
| `docs/adding-a-platform.md` | the release 2 checklist for `matiec`: open questions first, the package against `platforms/base.py`, the registry, the import rule, contract tests and the tests that must go, gates, docs, and two known gaps |
| `docs/adr/README.md`, `docs/adr/0001-...` to `0019-...` | 19 ADRs and the index (list below) |
| `TODO.md` | four new items under "Phase 7" (mismatches below) |
| `docs/phase-reports/phase-7.md` | this report |

## ADRs

| # | Decision | Source |
|---|---|---|
| 0001 | A clean rewrite; proven tool-facing code is copied as-is | plan §4, §9.0; Decided 2026-12-06 |
| 0002 | Platforms are the extension point | plan §3.2; Decided 2026-12-06, 2026-12-07 |
| 0003 | The config names the project; machine settings and secrets live in `.env` | plan §3.1; Decided 2026-12-06 |
| 0004 | Mutation candidates come from the ANTLR parse tree; the old operator sets are kept | plan §2.1, §4; Decided 2026-12-07 |
| 0005 | Mutant ids are deterministic hashes | plan §3.5, §4 |
| 0006 | The session is append-only; status is derived; schema 2 migrates schema 1 | plan §3.5; Decided 2026-12-12 |
| 0007 | Several targets per project; a run evaluates a selection; verdicts are scoped per target | plan §3.3a; Decided 2026-12-06 to 2026-12-12 |
| 0008 | Verdicts record the hashes of what they were made on, and go stale | plan §3.3a, §3.5; Decided 2026-12-10 |
| 0009 | `check` comes before any mutation work; one harness checks every target | plan §3.3; Decided 2026-12-10, 2026-12-11 |
| 0010 | CODESYS 3.5 work goes through the Script Engine; no XML | plan decisions, §2.1, §4 |
| 0011 | The CoUnit harness: interface, wrapper, shadow suite, one `MUT_RUNNER` per run | plan §3.3a, §4, §8; Decided 2026-12-06 to 2026-12-10 |
| 0012 | CODESYS 4 projects: an allow-list of objects; unsupported kinds are refused | Decided 2026-12-07 to 2026-12-12 |
| 0013 | CODESYS execution: one job per machine, a restarted virtual PLC, short work folders | plan §3.3b; Decided 2026-12-06 to 2026-12-12 |
| 0014 | Runtime faults fail the run; `--timeout` bounds the PLC run | Decided 2026-12-10 to 2026-12-12 |
| 0015 | Test plans are optional, never tests, and each platform renders them | plan §1, §3.4; Decided 2026-12-06 |
| 0016 | `run --plan` overrides a target's tests for one run, and does not change its verdicts | Decided 2026-12-11, 2026-12-12 |
| 0017 | PLCverif checks equivalence of live mutants, and writes counterexamples as plans | plan §3.4, §4; Decided 2026-12-10, 2026-12-12 |
| 0018 | Seams for a later web UI: use cases, events, a run lock, a report model with a schema | plan §3.8; Decided 2026-12-07 |
| 0019 | mt4plc itself is mutation-tested with mutmut 3 in WSL | plan §6.3, §8 decision 2; Decided 2026-12-12 |

Not made into ADRs (test or gate tweaks, or not decided): pragma rules, exclusion rows, flaky test
margins, fresh-stats details beyond ADR 0019, snapshot reviews; every open item in `TODO.md`.

## Commands verified, and how

All on copies under the worktree's git-ignored `build/` (`build/docs-walkthrough/R6_handmade`,
`build/docs-walkthrough/R1`, `build/walkthrough/R1`), never in `tests/fixtures/`.

| Command | How | Result |
|---|---|---|
| `mt4plc --help` and the help of every command and action (`init`, `check`, `mutants generate/list/exclude`, `plan import/merge/render`, `run`, `verify plcverif`, `report`) | run | the README tables use these options, defaults and choices |
| `init` (text, `--json`) on R6 and R1 copies | run, also the README quick example verbatim in PowerShell | exit 0, output as in the README |
| `init` with `platform = "fake"` | run | exit 2, `unknown platform 'fake'; valid platforms: codesys` |
| `init` with `platform = "matiec"` (text, `--json`) | run | exit 5, the plan's message; JSON `{"error": {"message", "exit_code": 5}}` |
| `init --config nope.toml`; `mt4plc bogus` | run | exit 2 |
| `check` on the R6 copy | one CODESYS run under the lock (below) | exit 0, `check ok: baseline passed, 26 objects` |
| `check` again | under the lock; cached, no tool started | `check ok (cached): ...`, 0.9 s |
| `mutants generate` (text, `--json`, `--json-events`) | run | 29 mutants (FB_Valve 25, FB_Pump 12); ids equal to the recorded R6 report's |
| `mutants generate` / `run --dry-run` before a check (R6 copy) | run | exit 2, `run \`mt4plc check\` first` |
| `mutants list`, `--pou Fn_Clamp --with-source`, `--status excluded` | run | as in the README |
| `mutants exclude m_212cbc36 --reason ...`; unknown id | run | exit 0; exit 2 `no mutant m_nope in the session` |
| `run --dry-run` with no filter, `--target`, `--mutant`, `--pou` + `--operator`, `--status`, `--mutants-from`, `--json` | run | 29 / 25 / 12 / 1 / 2 / 28 after the exclusion |
| `run --plan nope --dry-run`; `run --timeout 0 --dry-run` | run | exit 2 each |
| `report` (text, `--json`, `--html > report.html`, `--scores last-known --target FB_Pump`) | run on the R6 copy (all `never-run`, one excluded) | exit 0; schema `mt4plc.report/1`; one HTML page |
| `verify plcverif` with no live mutant; `--mutants dead` | run | exit 0 `nothing analysed`; exit 2 (argparse choice) |
| `plan import --origin llm:gpt-5.5:enhanced`, `plan merge a a -o merged.csv`, `plan render <file>`, `plan render <id prefix>` | run on the R1 copy | exit 0; rendered store and manifest as described |
| `uv run mt4plc` from a folder below the repository | run | works (uv finds the project) |
| `run` itself, `run --plan` on CODESYS, `verify plcverif` with live mutants, `--emit-plan` | **not run** (a CODESYS run, a second CODESYS job, PLCverif after a run) | documented from the code and the recorded runs: phase 4b acceptance run 2 (R6 `run --timeout 90`, 578.5 s, 22 dead / 6 live / 1 compile_error), phase 5b (R1 t60: 16 equivalent / 39 counterexample), the R6 reference report snapshot |

Links: every relative link in the new files resolves (a small script in the scratchpad, code
blocks skipped; 23 files, 0 broken). No anchors are used.

## CODESYS runs

| # | Label | Project | Command | Duration | Result |
|---|---|---|---|---|---|
| 1 | `phase7 docs walkthrough check R6 copy` | `build/docs-walkthrough/R6_handmade` (copy of R6) | `python tools/codesys_lock.py run --label '...' -- uv run mt4plc check --config build/docs-walkthrough/R6_handmade/mt4plc.toml` | 521 s (stage `check` 515.4 s; compile 46.4, build 190.2, harness 157.8, restart 6.0, baseline 114.8) | exit 0, `check ok: baseline passed, 26 objects`; versions CODESYS 3.5.21.50 (SP21 Patch 5), c4-cli code generator 3.5.22.30 |
| 2 | `phase7 docs walkthrough cached check R6 copy` | same | same command | 0.9 s | exit 0, `check ok (cached)`; no tool started |

One real CODESYS job (run 1); run 2 reused the check. No batch.

## Mismatches found

Docs describe the code. Each mismatch is a `TODO.md` item under "Phase 7":

1. **Several test FBs per target (release 2).** The plan's matiec config has `test = [...]` and
   renders one test FB per plan case; the core has one test FB per target (`Target.test`,
   `TestRef.test_fb`, `Manifest.test_fb`, `split_by_target`).
2. **The release 2 done criterion** ("no change outside `platforms/matiec/`, the registry and the
   docs") cannot hold for tests and gate config: the contract tests list their platforms
   explicitly, four rejection tests must go, `pyproject.toml` needs an import-linter contract and a
   marker, `.env.example` new keys.
3. **Exit codes of a missing tool setting differ**: CODESYS settings exit 2 (`ConfigError`),
   PLCverif settings exit 4 (`ToolFailure`).
4. **nox and pre-commit are not project dependencies**; they are uv tools on the author's machine.
   The README now says so.

Not mismatches, noted for the reader:

- The task brief listed `mutants generate` before `check`; the code (and plan §3.3) need a passed
  `check` first. The README follows the code.
- The `fake` platform cannot be selected from a config file (by design, plan §3.2). The README
  says so and gives a quick example that needs no CODESYS (config validation and plans) instead.
- The plan's §3.6 synopsis lacks some options the code has (`check --timeout`, `--json-events`,
  `--mutants-from`, `verify plcverif --target`); all were decided after the plan and are documented.

## Can a fresh agent follow the walkthrough without reading the code?

Yes for the commands, with these limits: `check` and `run` need the CODESYS prerequisites and a
filled `.env` (which an agent may not read; it can check the key names in `.env.example`), and the
`[codesys] gateway` / `device` values of the machine. `run` takes about 10 minutes on R6, and every
CODESYS command an agent starts must be wrapped in `tools/codesys_lock.py` (AGENTS.md). Without
CODESYS, the quick example (init, plans, empty report) runs as written.

## New-user walkthrough

A fresh agent followed `README.md` at 795091a as a new user, without reading the code, in this
worktree's `build/walkthrough/` (its notes: `build/walkthrough/findings.md`, git-ignored). It
reached a report.

| Step | Command | Exit | Duration |
|---|---|---|---|
| R1 quick example | `init`, `plan import ... --origin llm:gpt-5.5:enhanced`, `plan render ...`, `report` | 0 each | about 1 s each |
| R6 copy | `init` | 0 | about 1 s |
| R6 | `check` (under `tools/codesys_lock.py`) | 0 | 485.6 s (stage `check` 484.5 s); `check ok: baseline passed, 26 objects` |
| R6 | `mutants generate`, `mutants list --pou Fn_Clamp --with-source`, `mutants exclude m_212cbc36 ...` | 0 each | about 1 s each |
| R6 | `run` (under the lock) | 0 | 470.7 s (prepare 316.6 s, execute 152.9 s) |
| R6 | `report`, `report --json > report.json`, `report --html > report.html` | 0 each | about 1 s each |

Result line of `run`: `run r0001: 28 mutants (compile_error 1, dead 22, live 5) with FB_Valve
(TS_Valve), FB_Pump (TS_Pump)`. Report: `project: 29 mutants, 81.5 % | dead 22 | live 5 |
compile_error 1 | ... | excluded 1`; FB_Valve 73.9 %, FB_Pump 66.7 %. Equal to the recorded R6
run with `m_212cbc36` (live there) excluded.

Fixes made in `README.md` from its findings:

1. Quick example: the "target folder must not exist" note (otherwise `Copy-Item` nests the copy and
   `init` says `session kept`); the excerpt marks what is left out (full `sha256:` plan ids, the
   per-target report line, the empty `mutants:` section).
2. Steps 3-5: the numbers now include step 3's exclusion (28 mutants run; 81.5 %, live 5,
   excluded 1; FB_Valve 73.9 %), with the no-exclusion numbers (78.6 %, live 6, FB_Valve 70.8 %)
   given once as a note.
3. Step 4: the real output order of `run` (progress, then one `m_xxx: <status>` line per mutant,
   then the summary), each line marked stdout or stderr.
4. Step 3: the `8 mutants` footer of `mutants list`.
5. Prerequisites: where to find `gateway` and `device` (Communication Settings in the CODESYS 3.5
   IDE; the only gateway is used whatever its name); `check --no-baseline` as an optional smoke
   test (the option exists: `mt4plc check --help`).
6. Walkthrough preface: mt4plc takes the machine lock itself; contributors in this repository wrap
   CODESYS commands in `tools/codesys_lock.py` because the guard hook blocks unwrapped ones.
7. Timings: about 8 minutes each for `check` and `run` (8 to 9 for `check`).
8. A tip that Windows PowerShell 5.1 shows redirected stderr progress lines as
   `NativeCommandError` records, which is harmless.

Links checked again after the fixes: 24 files, 0 broken (one same-file anchor, `#development`).

## nox

`uv run nox -s tests` at the end (on a0023a8, the last docs commit before this report), exit 0, 8 min:

```
nox > python tools/check_pragmas.py        (passed)
Contracts: 3 kept, 0 broken.
TOTAL                                           6373     30   1846     16    99%
Required test coverage of 90% reached. Total coverage: 99.42%
20 snapshots passed.
========== 4192 passed, 4 skipped, 2 deselected in 478.88s (0:07:58) ==========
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

`nox -s mutate` and `nox -s gates` were not run: no code changed, so the mutation results of `main`
stand.

## Commits

| Commit | What |
|---|---|
| 687c399 | `docs/adr`: 19 ADRs and the index |
| 57e8528 | `docs/architecture.md` |
| 4f1ecfd | `docs/adding-a-platform.md` |
| 754eedc | `README.md` |
| bf62a6e | `TODO.md`: four phase 7 findings |
| d72a9a7 | `docs/adding-a-platform.md`: the release 1 registry test |
| a0023a8 | `README.md`: a neutral exclusion example; the sources are never written |
