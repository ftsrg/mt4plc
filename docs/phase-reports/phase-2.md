# Phase 2: config and core

Branch `phase-2-core` (from `main` 8bd3ae1). Plan §5 row 2, with §2.1, §3.1, §3.2, §3.3a, §4,
§5.0 and §6.0–§6.3. Phase 2 copied no code (§9.0), so the builder wrote every test itself (§6.0);
no CODESYS run was needed or made.

## What was built

1. **Parse-tree candidates** (`analysis/candidates.py`, replaces `analysis/tokens.py`). The whole file
   is lexed with the generated `st` lexer; the tokens that start inside each body span are parsed with
   `blockFunctionality`, and a candidate is an operator terminal of those parse trees. The grammar is
   unchanged. It lacks some CODESYS constructs, such as multi-argument calls like `LIMIT(0,N,32)`, so
   many real bodies parse only through ANTLR's error recovery. Recovery keeps every token it consumes
   as an error node, and a token that no statement can start with becomes a one-token tree. So every
   body token is a terminal exactly once, and the candidates are the lexer's operator tokens in the
   body.
   - This is the same walk the old tool did: every terminal whose upper-case text is in the operator
     set. A Hypothesis test checks the equivalence on random token soups. On R1–R6 the result is the
     campaign's mutant set exactly (below).
   - Conjured `<missing>` tokens are never candidates, and the walk is iterative (no recursion limit).
2. **Operator tables** (`mutation/operators.py`) equal the old tool's sets at the pinned commit.
   - New: LCR `NOT -> ""` (removal).
   - `skip_division_mod` drops every mutant whose replacement is `/` or `MOD`.
   - Checked: R2 gives 25 mutants with `skip_division_mod = true` and 29 with `false`; R6 gives 29 and 33.
3. **`Mutant.file_hash`** (author decision): the hash of the whole source text at generation.
   - It is not part of the id.
   - The session schema stays `mt4plc.session/1`, now with a required `mutants[].file_hash` and no
     backward compatibility.
   - `with_mutants` refreshes the hash of a mutant that is reproduced.
   - In `produced_ids`, a mutant whose `file_hash` matches its file's current hash counts as produced
     without regenerating it. Otherwise its source is generated again, and a mutant that is not
     reproduced is `obsolete`.
4. **CODESYS 4 project reader** (`platforms/codesys/project.py`, plus `source.py`, a structural scanner
   for one object per file).
   - POUs are the `*.fb.st`, `*.fn.st` and `*.prg.st` files outside a `^` folder, named after their
     file.
   - Children are the `*.meth.st` and `*.prop.st` files in `<pou file>^/`.
   - `SourceRef.file` is relative to `Application.iecapp^/`.
   - Texts are kept byte-exact (CRLF). Positions are 1-based line and character column; the CR is not
     counted and a tab counts as one character.
   - Body spans run from the end of the last `END_VAR` (or the line after the header) to `END_<kind>`.
     A property has one span per accessor.
   - The scanner fails closed on unknown layouts.
   - The source hash covers the whole project except caches.
   - The working copy leaves out build output and uses `\\?\` paths.
5. **Config rule 3, CODESYS part** (`validate_target`): `test` extends `FB_TestSuite` (any namespace)
   and declares exactly one variable whose type is `fb`, in any VAR section.
   - It runs through a new `Platform.validate_target` hook, after the neutral rules.
   - R1–R6 all pass it.
6. **Campaign UUID map.**
   - `gen_expected.py` now reads `reports/mutation_saves/<pair>/iter0/latest.json` next to
     `campaign.db` and checks that the two agree:
     - same UUIDs on all six runs;
     - same POU, line, column, operator and tokens;
     - R1 differs only in status for 16 mutants (`equivalent` in the JSON, `live` in the DB).
   - It writes every campaign mutant as a `[[mutant]]` entry with its `campaign_uuid`, and the
     exclusions as `[[excluded]]` with UUID and reason.
   - From `latest.json`'s `environment` it reads only `skip_division_mod_mutants` and
     `excluded_mutant_ids`. Any string that looks like a path would become `<campaign-path>`; none is
     written.
   - The "position-based exclusions" notes in `SOURCE.md` are replaced.
7. **One `expected.toml` schema**, `mt4plc.expected/1`, documented in
   `tests/fixtures/reference/EXPECTED.md`.
   - R1–R5 are regenerated; R6 was converted by a one-off script that asserted every old value is
     still there.
   - A scratch script compared every value of the phase 0 files with the new ones: all kept.
   - R6's header comment wrongly said LF; it now says CRLF.
   - `mt4plc.toml` was added for R1–R5, with the campaign run's target and settings.
8. **Mutant comparison against the campaign** (`tests/unit/platforms/codesys/test_reference_mutants.py`,
   under `tests/unit` so that mutmut uses it). Below.

### Count comparison (mt4plc against the campaign and the R6 hand list)

All expected values are from `expected.toml`. mt4plc's numbers are what the test asserts equal.

| | Total (mt4plc = expected) | By operator | By POU | Excluded (by UUID) | Columns fixed | `skip_division_mod = false` |
|---|---|---|---|---|---|---|
| R1 | 81 | ROR 25 / LCR 56 | G4LTL_..._Example4 81 | 0 | 0 | |
| R2 | 25 | AOR 4 / ROR 12 / LCR 9 | GEN_BIT 25 | 0 | 0 | 29 (AOR 8) |
| R3 | 23 | AOR 13 / ROR 4 / LCR 6 | FT_AVG 10, DELAY 7, INC1 6 | 0 | 6 | |
| R4 | 29 | AOR 21 / ROR 6 / LCR 2 | GEN_SIN 29 | 4 | 2 | |
| R5 | 19 | AOR 12 / ROR 3 / LCR 4 | DEC_TO_HEX 19 | 8 | 0 | |
| R6 | 29 | AOR 4 / ROR 16 / LCR 9 | FB_Valve 17 (body 9, METHOD 6, PROPERTY 2), Fn_Clamp 8, FB_Pump 4 | 0 | 0 | 33 (AOR 8) |

Per mutant:
- On R1–R5, the set of (POU, file, line, column, operator, original, replacement) equals the
  campaign's.
- Every campaign UUID is exactly one mt4plc mutant (one to one).
- Every exclusion maps to its mutant through the UUID.
- R2's `skip_division_mod = false` run (`HUMAN_GEN_BIT_simple`) is the same 25 mutants plus 4 with `/`
  or `MOD` replacements.

**Differences, all explained:**
- **Columns (R3, R4): an old-tool bug, not a mutant difference.**
  - The old tool built a POU's implementation as `body[declaration_end:].strip()`. The first non-blank
    implementation line therefore lost its indentation, and every column it stored on that line is too
    small by the indentation's length.
  - Affected: R3 DELAY line 22 (1 tab: stored 23, true 24), R3 INC1 line 8 (1 tab: 6→7, 11→12) and R4
    GEN_SIN line 19 (2 spaces: 40→42). That is 8 mutants, 4 positions.
  - The generator stores the true `col` next to the stored `campaign_column`, with a `column_note`. It
    accepts the shift only on the first implementation line, and only when the indentation explains
    it exactly.
  - This bug also explains R3's "Mutation token mismatch in DELAY at 22:23" `source_generation_error`
    (`RECORDED_OUTPUTS.md`).
  - mt4plc reports the true column. A test asserts that stored and true columns differ exactly where a
    `column_note` is.
- **R6: 37 generated, 29 distinct.** Fn_Clamp is a helper of both targets, so its 8 mutants are
  generated once per target. They have equal ids and the session merges them (§3.3a). The test counts
  distinct ids.
- **Spelling of the original token.** The old tool stored tokens upper-cased; mt4plc keeps the
  source's spelling. In R1–R6 all operator keywords are upper case, so nothing differs. The schema
  has `campaign_original` for the case where it would.

**Bug in both tools, not in the fixtures** (TODO "Grammar: the OTHER rule hides operators").
- The grammar skips from `{`, or from an identifier that starts with `NAME`, `TITLE`, `VERSION`,
  `FAMILY`, `AUTHOR`, `NON_RETAIN` or `UNLINKED`, to the end of the line. Operators after a pragma or
  such a name on the same line are never candidates.
- No mutated POU of R1–R6 hits this; T_PLC_MS's multi-line pragma is in an unmutated helper.
- Not fixed: phase 2 was told not to change the grammar.

## Interfaces changed

All of these are provisional and listed in TODO.md "Interfaces added in phase 2" for the author's
review.
- `Project.children(ref) -> tuple[SourceRef, ...]`: a POU's separate sources (METHODs, PROPERTYs), in
  file order.
  - Mutated with the POU: `app/mutants.py` `target_mutants`, `pou_sources`.
  - Workspace `pou_hash` hashes the POU's own hash together with its children's, so a change in a
    METHOD makes the POU's verdicts stale.
  - The fake platform reads `METHOD` blocks as children.
- `Platform.validate_target: Callable[[Project, Target], None]`, default `no_extra_rules`.
- `PouInterface.locals`: the variables of the VAR, VAR_TEMP, VAR_STAT, ... sections.
- `Mutant.file_hash` and session JSON `mutants[].file_hash` (required).
- `mutation.operators.OPERATOR_TEXTS`, `analysis.Candidate` and `analysis.find_candidates`. Removed:
  `analysis.tokens`.
- `expected.toml` schema `mt4plc.expected/1`, replacing `mt4plc-expected/0-provisional` and
  `mt4plc.expected.r6/1`. `gen_expected.py` now takes `--campaign <root>` (or `MT4PLC_CAMPAIGN`)
  instead of `--db`.

## Gates

### `uv run nox -s tests` (final run, exit 0)

```
nox > python tools/check_pragmas.py
nox > lint-imports
Nothing outside platforms/codesys/ imports from it KEPT
app/ does not import cli/ KEPT
model/ is the pure bottom layer KEPT
Contracts: 3 kept, 0 broken.
nox > pytest --cov=mt4plc --cov-branch ... --cov-fail-under=90
Name                          Stmts   Miss Branch BrPart  Cover   Missing
src\mt4plc\__main__.py            2      2      0      0     0%   3-5
src\mt4plc\app\reporting.py      27      0     10      1    97%   37->35
src\mt4plc\cli\main.py          222      1     32      1    99%   337->339, 359
src\mt4plc\sysinfo.py            61     14     18      5    76%   18, 51, 55-61, 83-86, 106
TOTAL                          2570     17    626      7    99%
41 files skipped due to complete coverage.
Required test coverage of 90% reached. Total coverage: 99.25%
4 snapshots passed.
XFAIL tests/contract/test_platform_contract.py::test_every_plan_case_maps_to_a_rendered_test[codesys] - phase 3: the CoUnit renderer
XFAIL tests/contract/test_platform_contract.py::test_prepare_requires_a_check[codesys] - phase 4: the codesys runner
================= 741 passed, 1 skipped, 2 xfailed in 41.82s ==================
nox > python tools/gates.py coverage ... --min 95 config model analysis mutation plans app report plcverif
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.90 %
ok    report     100.00 %
ok    plcverif   no code
gate passed
nox > Session tests was successful in 51 seconds.
```

`platforms/codesys/` (`project.py`, `source.py`) is fully covered. `ruff check`, `ruff format --check`
and `mypy` (strict) are clean. The mutation gate (`nox -s mutate`) is left to the triager.

- **Gate changes:** none. No threshold, pragma, snapshot or exclusion was changed.
- **The only new pragmas** are two `# pragma: no cover`, each with its reason on the line: the Windows
  and non-Windows branches of `project._long`.
- **Contract tests:** the strict xfail on the whole `codesys` parameter is replaced by per-test marks
  that name the phase (3: renderer, 4: runner).
  - `test_name_resolution` and `test_position_round_trip` now pass on R6, and the round trip covers
    the METHOD and PROPERTY sources.
  - The round trip's original-token check is now exact, not upper-cased.
- **`tests/unit/cli/test_cli.py`:** the "codesys stages not implemented, exit 4" test used to fail at
  `open_project`. It now runs `init` on a copy of R6 (exit 0) and `check` (exit 4, the phase 4
  runner). A new test covers a missing `.fbsdev` folder (exit 2).

### CODESYS runs

None (single or batch). Phase 2 needed no build.

## Tests written (§6.0)

All expected values come from the plan, the fixtures' `expected.toml` (campaign data, or R6's hand
list) or hand counting.
- `tests/unit/analysis/test_candidates.py`: positions counted by hand. Two of my first hand counts
  were wrong and were recounted. Also a Hypothesis property: candidates = the lexer's operator tokens.
- `tests/unit/mutation/test_engine.py` (`NOT`, `file_hash`) and `tests/unit/model/test_session.py`
  (`file_hash` JSON, `with_mutants`).
- `tests/unit/app/test_children.py`: children in `generate`, the POU hash, staleness on a METHOD edit,
  and the `file_hash` shortcut.
- `tests/unit/config/test_validate.py`: `validate_target` order and errors.
- `tests/unit/platforms/codesys/test_source.py`: scanner positions and 28 fail-closed cases.
- `tests/unit/platforms/codesys/test_project.py`: R6 and modified copies; rule 3.
- `tests/unit/platforms/codesys/test_reference_mutants.py`: the comparison above.

**Bug found by the tests:** the scanner accepted a declaration name list with a trailing comma
(`x, : INT`). Fixed with a shared `_separated` check, which EXTENDS's dotted name also uses.

## Provisional choices

Each is a TODO.md item.
- Unary `+`/`-` are AOR candidates, as in the old tool.
- The CODESYS 4 property layout: one file holds the GET and SET accessors; a plain `PROPERTY` header
  is refused.
- Only METHOD and PROPERTY children are read; ACTIONs are not.
- The source hash is a deny-list: folders starting with `.` and cache files are left out.
- The working copy keeps `.library-cache`.
- POU names come from file names, checked against the header.
- Rule 3's instance check matches the type exactly: no qualified names, no arrays.
- `mt4plc.toml` for R1–R5 uses the plan example's `[codesys]` values, as R6 does.
- `file_hash = ""` (unknown) means the mutant is always regenerated. No session can produce it now,
  but `Mutant` keeps the default.

## Open questions

Each is in TODO.md, "Phase 2 follow-ups".
1. Fix the grammar's `OTHER` rule (recommended), mask pragmas in the finder, or document it?
2. Unary `+`/`-`: keep them as candidates in release 1?
3. Can the author save a CODESYS 4 property with GET and SET, to confirm the layout?
4. ACTIONs and other `^` children: mutate them in release 1 (phase 4 harness)?
5. Source hash: keep the deny-list (so `Communication.settings.json` counts), or switch to an
   allow-list?
6. Review of the interfaces added (above).

## Commits

```
560ddc2 docs: point the candidate finder and the reader at their TODO items
ec125ec TODO: phase 2 items done; the follow-ups it found (grammar OTHER rule, provisional reader choices)
dd09333 codesys: read CODESYS 4 .fbsdev projects; config rule 3's CoUnit part; mutants equal the campaign's
6ab17e8 fixtures: one expected.toml schema for R1-R6 with the campaign UUID map; mt4plc.toml for R1-R5
1e10ed1 platforms, app: POU children, the platform's config rule, obsolete by file hash (provisional)
54c6732 analysis, mutation: candidates from the ANTLR parse tree; the old tool's operator sets with NOT removal
37ffdfe model: mutants record the hash of their whole source file (file_hash, not part of the id)
```
