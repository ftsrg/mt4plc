# Phase 0, step 5: R6, the handmade reference project

Branch `phase-0-r6` (built by the `builder` agent, 2026-12-06/07). Spec: plan §5.0 (R6), §3.1, §3.3a, §6.0.
Reference sources read at the pins in `docs/reference-pins.md`; nothing under `c4-ws` was modified.

## 1. Structure

```text
tests/fixtures/reference/R6_handmade/
  mt4plc.toml                  two [[target]] entries, plan §3.1 format
  expected.toml                hand-derived expected mutants and verdicts (§4 below)
  R6_handmade.fbsdev/
    Application.iecapp         {}            (copied from c4-ws HUMAN_GEN_BIT_enhanced)
    ProjectInfo.json           {}            (copied)
    Devices/DeviceTree.json, Devices/CODESYS_Control_Win_V3_x64_v3_5_21_5.device.json   (copied)
    Application.iecapp^/
      Libraries.json, Libraries.lock.json    (copied; Standard placeholder + CoUnit 1.2.0;
                                              the lock is byte-identical in all 257 c4-ws projects)
      TaskConfiguration.json                 (copied; DefaultTask calls PLC_PRG)
      PLC_PRG.prg.st          suiteValve : TS_Valve; suitePump : TS_Pump; coUnit.RUN();
      FB_Valve.fb.st          target 1
      FB_Valve.fb.st^/Open.meth.st     METHOD Open : BOOL (VAR_INPUT Pct : INT)
      FB_Valve.fb.st^/IsOpen.prop.st   PROPERTY_GET IsOpen : BOOL (GET only, read-only property)
      Fn_Clamp.fn.st          helper of both targets
      Fn_Unused.fn.st         helper listed nowhere
      FB_Pump.fb.st           target 2, has a FB_Valve instance and calls it
      TS_Valve.fb.st (+ ^/Test_InRange, Test_OverRange, Test_Disabled, Test_OpenMethod .meth.st)
      TS_Pump.fb.st  (+ ^/Test_LowDemand, Test_MinFlow, Test_Stopped .meth.st)
```

- The project structure, file suffixes, `^` child containers, test FB shape (`EXTENDS CoUnit.FB_TestSuite`,
  `sut` in `VAR_INPUT`, one method per test, `CoUnit.TEST(...)` / `CoUnit.TEST_FINISHED()`,
  `sut.FB_Init(...)` at the start, `AssertEquals_INT` / `AssertEquals_BOOL`) follow the c4-ws projects
  R2/R3. The METHOD and PROPERTY file formats follow the CODESYS 4 IDE's own generators (found in
  `C:\Program Files\CODESYS-4\dist\c4\5896.*.js`: `METHOD <name> : <type>` + `VAR_INPUT`, and
  `PROPERTY_GET <name> : <type>` ... `END_PROPERTY`).
- Sources: LF, spaces only (no tabs), ASCII. Top-level statements are not indented. No operator
  characters in comments, declarations or initial values of mutated POUs, so the candidate set is
  unambiguous.
- Not in the fixture: any cache (`.library-cache`, `Devices/.devDesc-cache`, `.intermediate`,
  `.compileContexts`, `.bootapp`), `.opt`, `Communication.settings.json` (it holds the machine's node
  name and the PLC serial number; see open question 5). No credentials, no personal paths (checked
  with grep before each commit).

## 2. How each §5.0 requirement is met

| Requirement | Where |
|---|---|
| `FB_Valve` body with ROR, LCR, AOR candidates | `FB_Valve.fb.st` l.15 `NOT` (LCR), l.18 `-` (AOR), l.19 `AND` (LCR) and `>` (ROR), l.20 `+` (AOR on TIME) |
| METHOD `Open(Pct : INT) : BOOL` with candidates | `Open.meth.st` l.6 `>=`, `AND`, `<=` (6 mutants) |
| PROPERTY `IsOpen : BOOL`, Get accessor with a comparison | `IsOpen.prop.st` l.2 `IsOpen := Position > 0;` (2 mutants) |
| `Fn_Clamp` helper with candidates, in `mutate_helpers` of both targets | `Fn_Clamp.fn.st` l.8 `<`, `OR`, `<`; l.10 `>` (8 mutants); `mt4plc.toml` |
| `Fn_Unused` with candidates, listed nowhere, no mutants | `Fn_Unused.fn.st` has 5 candidate tokens (9 mutants if it were listed); expected 0 |
| `TS_Valve`: `EXTENDS FB_TestSuite`, exactly one `FB_Valve` instance, kills some, leaves some alive | 4 tests; survivors B6 (body, `>`→`>=`) and M6 (method, `<=`→`<`), both boundary-at-100 cases no test uses |
| Deliberate TIME-operand AOR that must not compile | `Settle := Ramp + T#50MS;` → `*` is `compile_error` (B9), verified with c4-cli (§3) |
| Second target `FB_Pump` calling `FB_Valve`, test FB `TS_Pump` | `FB_Pump.fb.st` l.15 `Valve(Cmd := Speed, ...)`; `TS_Pump` with one `FB_Pump` instance |
| `FB_Pump` lists `Fn_Clamp` too; a `Fn_Clamp` mutant killed only by `TS_Pump` | C3 (`OR`→`AND`, l.8 c.13): removes the low clamp, visible only for X < Lo; TS_Valve never passes X < 0, `TS_Pump.Test_LowDemand` passes 5 < 10 |
| Two-target run, then `--target FB_Valve`, then `--mutant <id>` | `expected.toml` `[[scenario]]`: C3 becomes live in the FB_Valve-only recheck, dead again with `--mutant` |
| Validation rules §3.1 | each `fb`/`test` exists once; `test` FBs extend `CoUnit.FB_TestSuite` and declare exactly one instance of their `fb`; `mutate_helpers` holds neither `fb` nor a test FB; each `fb` is the target of one entry; no `VAR_IN_OUT` |

## 3. c4-cli verification

Command form as in the old `codesys4_cli.Codesys4Cli.compile`: `c4-cli.exe bootapp compile <...\Application.iecapp^> <outdir>`,
always on a copy under the session scratchpad, never in the repo, always through
`python tools/codesys_lock.py run --wait 1800 --label '...' -- <cmd>`.

**Fixtures carry no caches, so a fresh copy does not build as is.** The first build failed in the
pre-build checks:
`Cannot build device tree connector format due to missing device descriptions. DeviceId(4096, 0000 0004, 3.5.21.50) cannot be found in device description context`,
`Failed adding device description ... Result: FailedDevDescNotFoundInRepo`,
`The library '...' referenced in the lock file was not found at its expected location '...\.library-cache\...'. Restore the missing libraries before rebuilding.` (32 libraries),
`Unsupported runtime version 1.0.0.0 in context ... TaskConfiguration.json`, `Pre-build checks failed. Aborting compilation.`
What made it build (build copy only):
1. `c4-cli library restore <...\Application.iecapp^>`: fetched all 32 libraries (CoUnit included) from
   the installed extensions into the copy's `.library-cache` (exit 0).
2. `Devices/.devDesc-cache` copied from c4-ws `HUMAN_GEN_BIT_enhanced` (no c4-cli command for it was found).
The old tool avoided this by copying `.library-cache` from the source project (`codesys4_mutation._copy_library_cache`).
See open question 2.

**Clean build (committed LF sources):** `Build complete -- 0 errors, 0 warnings : Ready for download`,
exit 0. The CRLF variant built before the LF change gave the same result. c4-cli wrote only
`.compileContexts/` and `.intermediate/` into the source tree of the copy; `Libraries.lock.json` and the
sources were unchanged.

**TIME-operand mutant** (`FB_Valve.fb.st` line 20, `Settle := Ramp * T#50MS;`, one byte changed): exit 1,
```
Cannot convert type 'UDINT' to type 'TIME'
<copy>\R6_handmade.fbsdev\Application.iecapp^\FB_Valve.fb.st (20, 0, length: 6)
Cannot convert type 'TIME' to type 'UDINT'
<copy>\R6_handmade.fbsdev\Application.iecapp^\FB_Valve.fb.st (20, 10, length: 4)
Cannot convert type 'TIME' to type 'UDINT'
<copy>\R6_handmade.fbsdev\Application.iecapp^\FB_Valve.fb.st (20, 17, length: 6)
Build complete -- 3 errors, 0 warnings : No download possible
Compilation failed: 00:00:04.87
```
(paths wrapped at 80 columns in the real output, as in the old logs). The location format is
`(line 1-based, column 0-based, length)`: `Settle` is at column 1, `Ramp` at 11, `T#50MS` at 18.
The diagnostics name the variables, not the operator. `/` gives the same three errors. `MOD` also
gives them, with the third at `(20, 19, length: 6)`, because `MOD` is longer.
These two are only generated with `skip_division_mod = false`.

### CODESYS / c4-cli runs (all under the machine lock)

| # | Label | Project copy | Lock-held time | Result |
|---|---|---|---|---|
| 1 | phase0 R6 build | R6, CRLF, no caches | 16.2 s | exit 1, pre-build checks failed (missing libraries, device description) |
| 2 | phase0 R6 library restore | same copy | 11.2 s | exit 0, 32 libraries restored |
| 3 | phase0 R6 build | same copy + `.devDesc-cache` | 28.5 s | exit 0, 0 errors, 0 warnings |
| 4 | phase0 R6 TIME-AOR mutant MUL | CRLF, `+`→`*` | 25.2 s | exit 1, 3 errors (above) |
| 5 | phase0 R6 TIME-AOR mutant DIV | CRLF, `+`→`/` | 26.7 s | exit 1, 3 errors |
| 6 | phase0 R6 TIME-AOR mutant MOD | CRLF, `+`→`MOD` | 27.0 s | exit 1, 3 errors |
| 7, 8 | phase0 R6 build LF (r6lf, r6lf_MUL) | LF | 8.6 s each | not compiled: my shell loop built a bad path ("directory does not exist"); rerun as 9, 10 |
| 9 | phase0 R6 build LF | LF (as committed) | 26.2 s | exit 0, 0 errors, 0 warnings |
| 10 | phase0 R6 TIME-AOR mutant LF | LF, `+`→`*` | 25.2 s | exit 1, same 3 errors |

No CODESYS 3.5 and no PLC run. The author opens R6 in CODESYS 4 and runs the suites (TODO author action).

## 4. Expected mutants: rules used

From the old tool at the pin (plan §4: "keep the operator sets"):
- **AOR** (`mutator/operators/arithmetic.py`): each of `+ - * / MOD` → the other four.
- **ROR** (`relational.py`): `>`→`>=`,`<=`; `<`→`>=`,`<=`; `>=`→`>`,`<`; `<=`→`>`,`<`; `=`→`<>`; `<>`→`=`.
- **LCR** (`logical.py`): `AND`→`OR`,`XOR`; `OR`→`AND`,`XOR`; `XOR`→`AND`,`OR`; `NOT`→`` (removed).
- **`skip_division_mod`** (`core/manager.py` `generate_mutant_definitions`): drops every mutant whose
  *replacement* is `/` or `MOD`, whatever the operator; an original `/` or `MOD` is still mutated.
  The rule matches the R2 numbers in plan §5.0 (25 vs 29).
- **Candidates**: operator tokens of the executable code, as the ANTLR lexer would see them. The old
  tool walks every terminal of the parse tree of the body wrapped in `FUNCTION_BLOCK ... END_FUNCTION_BLOCK`.
  `:=` is one token, `T#50MS` is one `TIMELiteral` token, and comments are skipped.
- **Positions**: 1-based line and column, absolute in the file (`column = ANTLR column + 1`).
- **Mutated sources**: each target's `fb` (body, METHODs, PROPERTY accessors) and its `mutate_helpers`.
  Never test FBs or PLC_PRG. Method and property entries are `provisional` (open question 1).

Totals: 29 with `skip_division_mod = true` (AOR 4, ROR 16, LCR 9), 33 without. By POU: FB_Valve 17
(body 9, Open 6, IsOpen 2), Fn_Clamp 8, FB_Pump 4, Fn_Unused 0. Expected after one two-target run:
22 dead, 6 live (C2, C6, C7 equivalent; B6, M6, C4 not equivalent), 1 `compile_error` (B9).

Each entry in `expected.toml` records the tests that kill it, per suite, and a one-line reason. I
traced every test by hand against every mutant. Main design points:
- **B6, M6**: deliberate survivors. Each differs only at the value 100, which no test uses.
- **B9**: TIME `+`→`*`, `compile_error`. **B8** (`+`→`-`) compiles and is killed by `Test_InRange`'s `Settle` check.
- **C3**: killed only by `TS_Pump.Test_LowDemand`. In the `--target FB_Valve` recheck it becomes `live`.
- **C4**: alive in both suites. It is not equivalent: an empty range (Hi < Lo) would kill it.
- **C2, C6, C7**: equivalent. The argument is in each `note`.
- **Fn_Clamp through FB_Pump's FB_Valve instance**: the old harness only redirects direct calls to a
  helper mutant (`_replace_pou_calls` on the target's own source). I checked that every Fn_Clamp
  verdict is the same whether or not the indirect call is redirected.

**Cross-check.** A throwaway tokenizer in the session scratchpad, not committed, enumerated the
operator tokens of the five mutated files. It applied the tables above and compared the result with
`expected.toml`. Result: 33 derived = 33 listed, none missing or extra, 29 with skip
(ROR 16, LCR 9, AOR 4). The checker is independent of any mt4plc or old-tool code, so this is a
consistency check of the hand work, not an expected value taken from an implementation.

## 5. Changes outside the fixture

- `.secrets.baseline`: detect-secrets flags the 32 distinct sha384 library checksums in
  `Libraries.lock.json` as "Hex High Entropy String". They are public package checksums: the same file
  sits in all 257 c4-ws projects. I recorded them as audited false positives (`is_secret: false`) with
  `detect-secrets scan --baseline` (v1.5.0) and did not edit the generated lock file. The rescan also
  added the standard `is_baseline_file` filter entry. This touches a gate's allowlist, so it is listed
  here for review (open question 4).
- Merged `master` (fast-forward to `25a598a`, which brings the repo `.gitattributes`). Set
  `core.longpaths true` as instructed. My earlier R6-local `.gitattributes` was dropped before any
  commit, and the R6 sources were converted to LF before the first commit.

## 6. Gates

`nox -s tests` / `nox -s gates` cannot run yet: the repo has no `noxfile.py` (phase 1 adds it). Output:
`nox > Failed to load Noxfile ...\noxfile.py, no such file exists.` The pre-commit hooks (detect-secrets,
`.env` password, `.env` files) passed on every commit.

## 7. Provisional choices

1. Method and property mutants are listed (M1–M6, P1–P2), with `child = "Open"`, and with
   `child = "IsOpen"` plus `accessor = "GET"`. The field names follow the session `ref`
   (`{"file", "child"}`, plan §3.5); `accessor` is new.
2. `IsOpen` is GET-only (read-only property). It compiles with c4-cli.
3. `[codesys] gateway = "Gateway-1"`, `device = "0001"`: the plan §3.1 example values, which are also
   this machine's values in c4-ws `Communication.settings.json`.
4. `Communication.settings.json` is not part of the fixture.
5. `expected.toml` schema: `schema = "mt4plc.expected.r6/1"`, with `[[mutant]]`, `[counts]`,
   `[baseline]` and `[[scenario]]`. Phase 2 may want one schema for R1–R6.
6. `--mutant <C3>` scenario: assumes all targets that own the POU evaluate it when no `--target`
   filter is given.
7. Sources are LF, as instructed by the coordinator (open question 3).

## 8. Open questions

1. **Methods and properties are neither mutated nor carried by the old CODESYS 4 harness.**
   Plan §5.0 says "The CoUnit harness supports them". The pinned code says otherwise:
   - Candidate finding (`core/manager.py` `identify_mutation_candidates`, `_native_source_for_pou`)
     reads only top-level sources (`parent_object_name is None`). METHOD and PROPERTY code is never
     mutated, and `CodeLocation.method_name` is never set.
   - The native harness (`adapters/codesys4_mutation.py` `generate_native_artifacts`) builds the ITF
     from `VAR_INPUT`/`VAR_OUTPUT` properties plus `Call` and `FB_Init` only. The wrapper and the
     mutant FB copies get no user METHODs or PROPERTYs (their `^` folders get only the generated
     accessors). The shadow suite only swaps the instance type to the ITF.
   - So with the copied harness, `TS_Valve`'s calls `sut.Open(...)` and `sut.IsOpen` would not compile
     in the generated shadow suite. And a mutant inside `Open` or `IsOpen` has no FB copy to live in.
   - Options: (a) phase 4 extends the harness: forward user METHODs and PROPERTYs through ITF, wrapper
     and mutant copies, and place mutated children in the copy's `^` folder. This is beyond §9.0's
     allowed changes and needs the author's approval. §7 already names "methods and properties on the
     wrapper" as a risk. (b) Release 1 does not mutate METHODs/PROPERTYs, and R6 drops them from the
     expected list. Neither option makes test suites that call methods work.
   - Recommendation: (a). R6 is built to test it.
2. **Fixtures cannot be built without caches.** c4-cli needs `.library-cache` (fixed by
   `c4-cli library restore`, about 11 s) and `Devices/.devDesc-cache` (no c4-cli command found; copied
   from c4-ws for this build). The never-copy list names `.library-cache` but not `.devDesc-cache`.
   This affects R1–R5 and `Project.working_copy` in phase 4.
   - Options: (a) `working_copy` runs `library restore` and gets device descriptions from the CODESYS 4
     installation or repository (mechanism unknown). (b) Fixtures carry `Devices/.devDesc-cache`
     (3 files, 240 kB in R2; vendor device descriptions, licence to check). (c) Tests copy the caches from c4-ws at run time.
   - Recommendation: (b) for the device descriptions if they are small, plus `library restore`.
     Author's decision.
3. **Line endings.** The coordinator's rule says CODESYS 4 sources use LF. In c4-ws every `.st` file
   of R1–R5 is CRLF (104 of 104, checked with `file`); `Libraries.json` is CRLF too, and is kept
   byte-exact. R6 is LF as instructed, and it builds with c4-cli.
   - Line and column positions are identical for LF and CRLF, if columns exclude the CR. Byte offsets
     and source hashes differ.
   - Question: should R6 match the real projects (CRLF)? Switching is reversible: one `sed`, and
     `expected.toml` is unchanged.
   - Phase 2 must handle both line endings in `Project.read` and `apply`.
4. **detect-secrets and `Libraries.lock.json`.** R6's hashes are in `.secrets.baseline` as audited
   false positives. R1–R5 carry the same lock file, so the fixtures branch hits the same check, and
   the two branches will both edit the baseline.
   - The baseline stores Windows paths (`tests\\fixtures\\...`). The hook then matches only on
     Windows, which matters for future CI on Linux.
   - Options: one shared baseline regenerated after merging; or a pre-commit `exclude` for
     `Libraries.lock.json` (narrower scanning, so a gate change); or a reviewed `--exclude-lines`
     for `"sha384":`.
   - Recommendation: the orchestrator regenerates one baseline after merging the phase 0 branches,
     and the author reviews it.
5. **`Communication.settings.json`** was left out because it holds the host's node name and the PLC
   serial number. Does the author's CODESYS 4 session, or mt4plc's conversion, need it? The R1–R5
   fixtures should treat it the same way.
6. **Selection semantics with `--mutant` only** (provisional choice 6): which targets are
   "selected" when only `--mutant` is given? Plan §3.3a defines evaluation by "every selected target
   that owns P".
7. **Indirect helper calls.** A helper mutant reached through another FB (FB_Pump → its FB_Valve
   instance → Fn_Clamp) is not redirected by the old harness. R6 verdicts do not depend on it. Should
   the rewrite document this as intended behaviour?
8. **Expected-file schema** shared by R1–R6 (provisional choice 5), and the field names
   `child` / `accessor` for method and property locations (provisional choice 1): phase 2 decides.
9. **Author check pending**: open R6 once in CODESYS 4, confirm it compiles and that `TS_Valve` and
   `TS_Pump` pass. The baseline in `expected.toml` is hand-derived. Two things to watch:
   - whether the explicit `sut.FB_Init(...)` call resets inputs between tests (no test depends on it);
   - whether CoUnit re-runs the test methods on every cycle (all tests are idempotent).
