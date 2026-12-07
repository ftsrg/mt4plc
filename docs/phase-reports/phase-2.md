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

## Triage

First `nox -s gates` run on 0320317 (which includes main's rerun of suspicious mutants): tests, coverage
and ANTLR sync passed. Mutation: config, model, analysis, mutation, plans, app and report at 100 %
(killed 375 / 1221 / 55 (+2 timeout) / 135 / 209 / 1503 / 185). `platforms` passed the 85 % gate at
93.09 % (killed 891, timeout 11, **survived 67**); all 67 survivors were in `platforms/codesys`
(`project.py` 25, `source.py` 42). None were in the other packages. The gate had passed, but every
survivor was triaged anyway. Result: **67 survivors, 0 pragmas, 0 new exclusions**: each was killed by
a new test or its code was simplified, as the two lists below say (the code is all new in phase 2,
none is copied).
Each expected value is hand-derived from the layout in `source.py`'s docstring or the plan.

### Killed by a new test (`tests/unit/platforms/codesys/test_source.py`, `test_project.py`)

| Mutants | Test |
|---|---|
| `_find` message (`None`, `child and pou`) | `UnknownName` for a missing child and a missing POU, exact messages `Close (FB_Valve.fb.st^/Close.meth.st)` and `Nope (Nope.fb.st)` |
| `open_project` `FileNotFoundError(errno, text, filename)` (4) | `errno == ENOENT`, `strerror`, `filename == str(path)` |
| `sorted(in_app, key=str)` (2) | `x.fn.st` and `x/x.fn.st`: as text `.` sorts before `/`, as a list of parts the folder sorts first; the ambiguity message pins `x.fn.st, x/x.fn.st` |
| `relative.parts[:-1]` -> `[:+1]` | a POU with a METHOD inside a folder (`INCLUDE/FB_Inc.fb.st^/M.meth.st`) keeps its child |
| `rsplit(".", 1)` -> `split` | rule 3 with `Lib.CoUnit.FB_TestSuite` (two dots) is accepted |
| `_long`, `os.name`, prefix, `startswith`, `+` (7) and `_long(..., None)` | `_extended(absolute, windows)` is a pure function, tested with and without the prefix, with a prefixed input (not twice), and `_long` with the module constant `WINDOWS` patched to both values |
| scanner: `//` comment (`"//"`, `find` start, EOF, `end` compare) (6) | `x \n a // b c \n d`, `a // b c` and `a //` at the end of the text |
| scanner: pragma `find` start, `rfind`, `end + 2` (3) | `(* } *){a}b {c} d {e}` gives `b`, `d` |
| scanner: `$` escape `i += 3` | `'$$' x`: the escaped `$` is followed by the closing quote |
| `_declaration`: `tokens[1]` in the two error lines (2) | declarations whose first and second token are on different lines (`VAR x` / `y : INT;` -> "line 2: ... without a name"; `x` / `: := 1;` -> "line 2: ... without a type") |
| `depth = 1` (nested brackets in a type) | `x : ARRAY[0..((2))] OF INT := 3;` has the type `ARRAY[0..((2))] OF INT` |
| `_header`: `end = 2`, `i = 1` (modifier loop) | `FUNCTION_BLOCK` / `VAR_INPUT ...` and `FUNCTION_BLOCK` / `FB_X` give "FUNCTION_BLOCK without a name"; `METHOD PUBLIC FINAL M` has two modifiers |
| `_block`: `tokens[1]`, `i <= len(tokens)` | `FUNCTION F : INT` / `VAR` / `END_FUNCTION` gives "VAR is not closed by END_VAR" (the mutant raises `IndexError`) |
| `"VAR_IN_OUT"` key (2) | a function block with VAR_IN_OUT, VAR_INPUT, VAR_OUTPUT and VAR_TEMP: each in its own group |
| (second run) `(*)` | `(*)` is an unclosed comment |

Timing: mutants that make the scanner loop (a line or pragma `find` that goes backwards, `i = 1` in
the modifier loop) end as `timeout`, which the gate counts as detected (provisional, tools/gates.py).
After the triage `platforms` has 19 of them (14 in `scan`), `analysis` 2 (`parse_statements`, as
before the triage).

### Removed by simplifying the code (equivalent mutants whose logic was redundant)

All in `platforms/codesys/source.py` and `project.py`. Each was a real equivalent mutant, so each
simplification keeps the behaviour, except where noted.

- `_skip_comment`: the char-by-char loop (`while i <= len(text)` mutant: one extra iteration that
  does nothing) is a regex search for `(*` / `*)` that counts a depth. The depth counts down from the
  opening mark (`while depth > 0`): a depth that starts at 0 and counts up has a mirror image
  (`+1` / `-1` swapped) that reaches 0 at the same marks, an equivalent mutant, so the loop condition
  `depth > 0` is asymmetric on purpose.
- `scan`: `end <= 0` and `end < 1` for the line comment (a `find` that starts on `//` returns >= i + 2) and
  `end < 0`/`<= 0` for the pragma: both now compare `== -1`.
- `_declarations`, `_declaration`: `"([" `/`")]"` as strings (`"XX([XX"` still contains both) and the
  `token.kind == "symbol"` condition (no word or string token has the text `(`/`[`, so it was dead):
  the sets `OPENING` / `CLOSING`, tested by `token.text in OPENING`.
- `_declaration`: the check `colon == len(tokens) - 1` is redundant (the empty type is caught by
  `end == 0` below). **Behaviour change:** for a declaration such as `x y :` the error is now
  "without a name" (it was "without a type"); both are `FormatError`s on the same line.
- `_declaration`: `next(..., len(names))` -> `next(..., None)` with `names[:None]`.
- `_header`: a return type (`: T`) now ends the header at once. **Behaviour change:** after a return type
  it no longer looks for `EXTENDS` / `IMPLEMENTS` (a METHOD, FUNCTION or PROPERTY accessor has neither).
  This removed the mutants of the `("EXTENDS", "IMPLEMENTS")` tuple and of `rest = None` (4 + 1). The
  check `rest[0].upper != "IMPLEMENTS"` after an `EXTENDS` could never fire (`rest` was `[]` or
  started with `IMPLEMENTS`), so `rest = parts[stop:]` is gone, and `stop` is a `None` slice end.
- `_header` returns the line of its keyword (`_Header` named tuple): `_block`'s
  `Position(tokens[0].start.line + 1, 1)` was equal to the keyword's line by the header rules
  (`tokens[1]` is on the same line in every valid header), an equivalent mutant.
- `parse`: `zip(starts, [*starts[1:], len(content)], strict=...)`: the lengths are equal, so
  `strict=True/False/None` were equivalent; `itertools.pairwise([*starts, len(content)])`.
- `project.open_project`: children are collected as `(file, name, kind)` tuples. The placeholder
  `SourceRef("", ...)` (mutants `None`, `"XXXX"`) was overwritten when the POU is attached, so it is
  gone. `containers.get(key, [])` (mutants `None`, dropped default) is `containers.get(key)` in a
  walrus `if`: both default to a falsy value.
- `project.validate_target`: `(test.extends or "").rsplit(".", 1)[-1]` (mutants `or "XXXX"`, `maxsplit`
  2 and -1) is `extends.rpartition(".")[2]` with an explicit `extends is None` branch (the last part
  is the same for every `maxsplit` >= 1).
- `project._structure`: `.decode("utf-8")` uses `ENCODING` (the `"UTF-8"` spelling is not generated
  for a name; `decode(None)` raises). No pragma, as for the `app/` readers (see
  docs/mutation-exclusions.md, "Not a pragma").
- `project._long`: the `# pragma: no cover` lines are gone. `_extended(absolute, windows)` is pure and
  tested on both platforms, `WINDOWS = os.name == "nt"` is a module constant (mutmut mutates only
  function bodies). A mutant of `os.name == "nt"` could not be told apart in WSL, where `os.name` is
  `posix`; as a constant it is not mutated.

### Not fixed or changed

- Nothing in `docs/mutation-exclusions.md` was added or changed. No threshold, snapshot or fixture was
  touched. No `no cover` / `no mutate` pragma was added; two `no cover` pragmas were removed (`_long`).
- Remaining design questions (not mutants): `WINDOWS` is read at import time, so a test must patch the
  module attribute, as the test does.

## Final gates

`uv run nox -s gates` on d495419, exit 0 (12 minutes).

```
766 passed, 1 skipped, 2 xfailed in 43.32s       (the 2 xfails are the phase 3 / 4 contract marks)
Required test coverage of 90% reached. Total coverage: 99.25%

branch coverage per package (gate 95 %)
ok    config     100.00 %
ok    model      100.00 %
ok    analysis   100.00 %
ok    mutation   100.00 %
ok    plans      100.00 %
ok    app         99.90 %
ok    report     100.00 %
ok    plcverif   no code
gate passed
ANTLR sync check OK (8 files, ANTLR 4.13.2)

mutation score per package (gate 85 %)           (rerun of 6 suspicious mutants once, as designed)
ok    config     100.00 % (killed 375)
ok    model      100.00 % (killed 1221)
ok    analysis   100.00 % (killed 55, timeout 2)
ok    mutation   100.00 % (killed 135)
ok    plans      100.00 % (killed 209)
ok    app        100.00 % (killed 1503)
ok    report     100.00 % (killed 185)
ok    plcverif   no mutants
ok    platforms  100.00 % (killed 894, timeout 19)
gate passed
```

- Survivors: 0. Mutation exclusions: 12 rows, unchanged. New pragmas: none.
- `platforms/codesys/` branch coverage is 100 % (it is within the `platforms` entry of the overall
  gate; `platforms` is not one of the 95 % per-package packages, plan §6.2).
- Test count: 741 -> 766 passed (25 new tests and cases in `test_source.py` and `test_project.py`).
- Commits of the triage: 5ebc5c4 (tests and simplifications for 67 survivors), d495419 (6 left over
  after the first rerun of `platforms`: the comment depth, the `//` compare, the EXTENDS slice, the
  `_long` constant).
- Review point for the checkpoint: the two behaviour changes in the reader (error message of
  `x y :`; a return type no longer scans for `EXTENDS`/`IMPLEMENTS`), and `ENCODING` in a platform
  module (`platforms/codesys` now imports `mt4plc.textfile`; import-linter still passes).
