# Contract: `mt4plc.platforms.codesys.harness` (copied, plan §4, §9.0)

Generates the CoUnit mutation harness directly in the source files of a **copy** of a CODESYS 4
project: for each target an interface, a wrapper of the real FB, one copy of the FB per mutant
(implementing the interface), a shadow test suite typed on the interface; and one `MUT_RUNNER`
program for all targets of a run, scheduled in the project's task.

Source: the old tool, `adapters/codesys4_mutation.py` (harness part) and `core/manager.py`
(`_schedule_native_runner`) at the pinned commit. Approved changes (plan §3.3a, TODO.md Decided
2026-12-07): several targets in one `MUT_RUNNER`; user METHODs and PROPERTYs carried and mutated;
helper copies named `<helper>_HMut_<id>`. Fixes after the clean-room review (phase 4 report):
generated files are written with LF line endings (were CRLF on Windows); an FB helper's
declaration `h : H;` is replaced whatever the spacing around the colon (the copied pattern needed
a word character right before `:`, so such helpers' mutants were never evaluated). Fixes after
the phase 4 code review: a helper is redirected in `T`'s METHOD/PROPERTY files too (M1; before,
only in `T`'s main text); FB helper declarations with an initial value or as an array element are
redirected, and an FB helper with no redirectable declaration is an error (M2; before, its mutants
were silently live).

## Interface

- `copy_native_project(layout, output_root) -> Path`: copies `layout.project_root` to
  `output_root` (must not exist: `FileExistsError`) without `.bootapp`, `.compileContexts`,
  `.intermediate` and `.library-cache`; then copies `.library-cache` separately (robocopy on
  Windows, which handles paths near 260 characters; robocopy exit code >= 8 is a
  `RuntimeError` with robocopy's output; robocopy that cannot be started (`OSError`) is a
  `RuntimeError("Unable to copy the CODESYS library cache")` with the `OSError` as cause; on other
  systems `shutil.copytree`). No `.library-cache` in the source: nothing is copied. Returns the
  new root (no `\\?\` prefix).
- `generate_native_artifacts(layout, project_root, target_name, suite_name, mutants,
  auxiliary_mutants=None) -> RunnerTarget`: writes the harness of one target into
  `<project_root>/Application.iecapp^` (the layout is of the same project). `mutants` are mt4plc
  `Mutant`s located in `target_name` (its file or one of its METHOD/PROPERTY files);
  `auxiliary_mutants` is a sequence of `(helper POU name, its mutants)`. `target_name`,
  `suite_name` and every helper name must be the object name of exactly one **top-level** source
  file of the layout (a METHOD with that name does not count); otherwise
  `Codesys4MutationError("Expected exactly one top-level native source for <name>, found <n>")`.
  With a layout from `discover_codesys4_project`, `<n>` is always 0: two top-level files with
  the same object name are already a discovery error (layout contract), so `<n> >= 2` arises only
  with a hand-built layout.
- `write_runner(project_root, targets: Sequence[RunnerTarget])`: writes `MUT_RUNNER.prg.st`.
- `schedule_runner(project_root)`: in `Application.iecapp^/TaskConfiguration.json`, the first task
  of the first group calls only `MUT_RUNNER`, every other task calls nothing (JSON rewritten
  with indent 2 and a final newline). No file: `FileNotFoundError`; no task: `ValueError`.
- `interface_name_for(target_name)`: `ITF_<name without a leading FB_>` (`FB_Valve` ->
  `ITF_Valve`, `Motor` -> `ITF_Motor`).
- `RunnerTarget` (frozen): `target_name`, `wrapper_name`, `shadow_name`, `mutant_ids` (the ids
  of `mutants` followed by those of `auxiliary_mutants`, in order).
- `Codesys4MutationError(ValueError)`.

## Generated objects for target `T` with test suite `S`

All files are UTF-8, `\n` line endings (also on Windows). `I = interface_name_for(T)`.
This includes text derived from the user's sources: the harness reads sources as UTF-8 (optional
BOM) with universal newlines, so a CRLF (or CR) source gives LF in everything written from it (the
shadow suite and its METHODs, mutant copies, copied METHOD/PROPERTY files, helper copies); no
`\r` is written. Mutant `line` numbers count the same lines either way. Files the harness does
not rewrite keep their bytes as `copy_native_project` copied them (CRLF stays CRLF).

**Terminators.** The generated FB texts (wrapper, mutant copies `T_Mut_<id>`, shadow suite) and
the interface's user METHOD signatures end with `END_FUNCTION_BLOCK` / `END_METHOD` and a newline:
the text is stripped of trailing whitespace and the terminator is appended unless it already ends
with it (case-insensitive). Helper copies (`H_HMut_<id>`) and copied METHOD/PROPERTY files are
written as they are (they keep the user's own terminators); the other generated files (`.prop`,
`.prop.st`, `Call`, `FB_Init`, the wrapper's forwarding METHOD/PROPERTY files, `MUT_RUNNER`,
`I.itf`) are written with their terminators.

- **Interface** `I.itf` (`INTERFACE I` / `END_INTERFACE`) and `I.itf^/`:
  - per VAR_INPUT / VAR_OUTPUT variable `v : type` of `T` (not VAR_IN_OUT): `v.prop` with
    `PROPERTY_GET v : type` / `END_PROPERTY` and `PROPERTY_SET v : type` / `END_PROPERTY`
    (type without an initial value);
  - `Call.meth` (`METHOD Call`, empty VAR_INPUT) and `FB_Init.meth` (`METHOD FB_Init : BOOL` with
    `bInitRetains : BOOL; bInCopyCode : BOOL;`);
  - per user METHOD file of `T` (`T.fb.st^/<m>.meth.st`, not named `Call` or `FB_Init`): `<m>.meth`
    with the METHOD header and its VAR_INPUT / VAR_OUTPUT / VAR_IN_OUT sections (local `VAR`,
    `VAR_TEMP`, `VAR_STAT`, `VAR_INST` sections and the body removed), ending `END_METHOD`;
  - per user PROPERTY file (`<p>.prop.st`): `<p>.prop` with one `PROPERTY_GET|SET p : type` /
    `END_PROPERTY` per accessor the file has.
- **Wrapper** `T_Wrapper.fb.st`: `FUNCTION_BLOCK T_Wrapper IMPLEMENTS I` with empty VAR_INPUT /
  VAR_OUTPUT and `VAR fbReal : T; END_VAR`; in `T_Wrapper.fb.st^/`: per interface variable `v`,
  `v.prop.st` whose GET reads `fbReal.v` and whose SET writes `fbReal.v`; for a VAR_OUTPUT `v`
  the SET accessor is present (the interface declares one) but its body is an empty line
  (`PROPERTY_SET v : type`, empty line, `END_PROPERTY`);
  `Call.meth.st` calling `fbReal();`; `FB_Init.meth.st`; per user METHOD `m` a `m.meth.st` with
  the interface signature and the body `m := fbReal.m(<in> := <in>, <out> => <out>, ...);` (or
  `fbReal.m(...);` without a return type); per user PROPERTY `p` a `p.prop.st` forwarding each
  accessor to `fbReal.p`.
- **Mutant copies** `Mutants/T_Mut_<id>.fb.st` for each mutant: `FUNCTION_BLOCK T_Mut_<id>
  IMPLEMENTS I` with `T`'s declaration sections in which every interface variable `v` is renamed
  `_mut_v` (a leading `_` of `v` dropped first); in `T_Mut_<id>.fb.st^/`: `v.prop.st` (GET/SET of
  `_mut_v`), `Call.meth.st` holding `T`'s body with those renames (named arguments `v :=` inside a
  call keep their name; member accesses `x.v` are not renamed), `FB_Init.meth.st`, and every user
  METHOD/PROPERTY file of `T` with the same renames in its body lines (not in its headers or VAR
  sections; names the METHOD declares itself shadow the FB's and are not renamed).
  A mutant located in `T`'s own file is applied to `T`'s text; a mutant located in a METHOD or
  PROPERTY file (`mutant.ref.child` set; the file is matched by its name,
  case-insensitively) is applied to that file in this copy only. No such file:
  `Codesys4MutationError`.
- **Helper mutants** (`auxiliary_mutants`): per `(H, mutants)` and mutant `m`: a renamed copy
  `Mutants/H_HMut_<id>.fn.st` (FUNCTION; the function's result variable renamed too) or
  `.fb.st` (FB, with its METHOD/PROPERTY files copied into `H_HMut_<id>.fb.st^/`, the mutated one
  mutated), and a copy `Mutants/T_Mut_<id>` of `T` (as above, unmutated) in which `H` is replaced
  by `H_HMut_<id>`, in `T`'s own text **and in each of `T`'s METHOD/PROPERTY files copied into
  `T_Mut_<id>.fb.st^/`** (fix M1):
  - FUNCTION `H`: its calls `H(` (any spacing before `(`; not member calls `x.H(`);
  - FUNCTION_BLOCK `H`: its instance declarations `name : H;`, `name : H := <init>;` and
    `name : ARRAY [..] OF H;` / `name : ARRAY [..] OF H := <init>;` (fix M2; any spacing around
    `:` / `OF` and before `;` / `:=`, case-insensitive, e.g. `h : H;`, `h:H;`, `buff :	delay;`;
    also in a METHOD's local VAR section). `POINTER TO H` and `REFERENCE TO H` are not changed
    (they hold no instance of their own).

  If a FUNCTION_BLOCK helper `H` has **no** declaration replaced in `T` and its METHOD/PROPERTY
  files together (for example only a pointer or reference to it, or no use at all), its mutants
  could never be evaluated by that copy: `Codesys4MutationError("The function block helper H is
  not declared in T or its METHODs/PROPERTYs in a form the harness can redirect (...), so its
  mutants cannot be evaluated")` (fix M2; the codesys runner turns it into a `ToolFailure`). A
  FUNCTION helper that `T` never calls gives no error (the copy is unchanged). A FUNCTION/FB
  declaration that cannot be renamed is a `Codesys4MutationError`.
  Helper mutants reach only `T`'s own calls/declarations (TODO.md Decided 2026-12-07: an FB
  instance nested in another helper still uses the original).
- **Shadow suite** `S_Shadow.fb.st`: `S`'s text with its header replaced by `FUNCTION_BLOCK
  S_Shadow EXTENDS coUnit.FB_TestSuite` and `: T;` replaced by `: I;`; its METHOD files are copied
  into `S_Shadow.fb.st^/` with `sut()` replaced by `sut.Call()`.

## Applying a mutant (`line`, `col`, `original`, `replacement`)

`line` is 1-based, `col` the 1-based character column. If the text at that place is not
`original` (case-insensitive), the unique occurrence of `original` on the line is used, or else
the one within one column of `col`; otherwise `Codesys4MutationError("Mutation token mismatch
...")`. A line outside the file is a `Codesys4MutationError`. A space is added before/after the
replacement when it starts/ends with a letter or digit and touches a letter, digit or `_` (so
`AND` -> `OR` stays a separate word).

## `MUT_RUNNER.prg.st`

For targets numbered `k = 1, 2, ...` in the given order: variables `fbReal_T<k> : <wrapper>`,
`fbTestSuiteReal_T<k> : <shadow>`, `bBaselinePassed_T<k> : BOOL`, and per mutant id `<id>` of
that target `fbMutant_<id>_T<k> : <target>_Mut_<id>`, `fbTestSuiteMutant_<id>_T<k> : <shadow>`,
`bMutant_<id>_T<k>Killed : BOOL`; plus `iState`, `bStart`, `stResults : CoUnit.ST_TestSuiteResults`,
`i : UINT`. State 0 binds every suite to its FB (`fbTestSuiteReal_T<k>(sut := fbReal_T<k>)`,
`fbTestSuiteMutant_<id>_T<k>(sut := fbMutant_<id>_T<k>)`); 10 waits for
`CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished`; 11 copies the results; 12 sets the flags
from `NumberOfFailedTests` by suite name. `CoUnit.RUN();` is called every cycle. A mutant
evaluated by two targets appears once per target.

State 12 matches a suite by the end of its name: `RIGHT(<suite name>, <n>) = '<instance name>'`
with `<n>` the number of characters of the instance name (clause H-U1). CoUnit names a suite
`<device>.Application.MUT_RUNNER.<instance>`, so the instance name is the end of the name. (The
copied code used `FIND(<suite name>, '<instance name>') > 0`, which also matched `..._T10` for
`..._T1`; checkpoint 3 fixed that.) The flags are diagnostics only: mt4plc takes every verdict
from the xUnit report, matching suite names exactly (`outcomes.evaluate`).

## Observed

- c4-cli compiles the generated harness of R6 for both targets with a METHOD mutant and a
  PROPERTY mutant (`tests/fixtures/codesys_outputs/c4cli_r6_harness_ok.log`).
- CODESYS 4 accepts interface objects as `*.itf` with `*.meth` / `*.prop` children (phase 4
  probe).

## Fixtures

- R6 (`tests/fixtures/reference/R6_handmade`): two targets (`FB_Valve` with METHOD `Open` and
  PROPERTY `IsOpen`; `FB_Pump` using an `FB_Valve` instance), shared helper `Fn_Clamp`, suites
  `TS_Valve` / `TS_Pump` with METHOD tests. Mutants are built by hand (`Mutant(id, SourceRef(pou,
  file, child), line, col, operator, original, replacement)`, `file` relative to the application
  folder) or with `mt4plc.mutation.generate`.
- R1-R5 for single-FB targets. Everything is file generation: no CODESYS is needed.

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.
They make behaviour the clauses above leave implicit explicit, so that the clean-room tests can
pin it. `windows_text_defaults` is the fixture in `tests/conftest.py` (cp1252, CRLF defaults).

- **H-T1 (text encoding).** Every file the harness writes (interface and its children, wrapper,
  mutant copies and their children, helper copies, shadow suite and its METHODs, `MUT_RUNNER`,
  the rewritten `TaskConfiguration.json`) is UTF-8 with `\n` line endings **also under
  `windows_text_defaults`**: with a non-ASCII comment (for example `(* Prüfung *)`) in `T`, in a
  METHOD of `T`, in `S`, in a METHOD of `S` and in a helper, the generated files hold that text
  as UTF-8 bytes and no `\r`. Sources (`T`, `S`, their METHOD/PROPERTY files, helpers) are read as
  UTF-8 with an optional BOM; a BOM is not copied into any generated file.
  `TaskConfiguration.json` is read as UTF-8 (a task named `Tâche` survives a rewrite under
  `windows_text_defaults`; JSON is written with `json.dumps(..., indent=2)`, i.e. ASCII escapes).
- **H-T2 (`MUT_RUNNER` text).** For `write_runner(root, [RunnerTarget("FB_Valve",
  "FB_Valve_Wrapper", "TS_Valve_Shadow", ("m_00000001",))])` the file
  `Application.iecapp^/MUT_RUNNER.prg.st` is exactly (each line ends with `\n`, the last one too;
  indentation is spaces as shown):

  ```
  PROGRAM MUT_RUNNER
  VAR
      iState : INT := 0;
      bStart : BOOL := TRUE;
      fbReal_T1 : FB_Valve_Wrapper;
      fbTestSuiteReal_T1 : TS_Valve_Shadow;
      bBaselinePassed_T1 : BOOL;
      fbMutant_m_00000001_T1 : FB_Valve_Mut_m_00000001;
      fbTestSuiteMutant_m_00000001_T1 : TS_Valve_Shadow;
      bMutant_m_00000001_T1Killed : BOOL;
      stResults : CoUnit.ST_TestSuiteResults;
      i : UINT;
  END_VAR

  CASE iState OF
  0:
      IF bStart THEN
          bStart := FALSE;
              bMutant_m_00000001_T1Killed := FALSE;
              fbTestSuiteReal_T1(sut := fbReal_T1);
              fbTestSuiteMutant_m_00000001_T1(sut := fbMutant_m_00000001_T1);
          iState := 10;
      END_IF;
  10:
      IF CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished THEN
          iState := 11;
      END_IF;
  11:
      stResults := CoUnit.GVL_coUnit.coUnitRunner.TestResults.TestSuiteResults;
      iState := 12;
  12:
      FOR i := 1 TO CoUnit.GVL_coUnit.NumberOfInitializedTestSuites DO
          IF RIGHT(stResults.TestSuiteResults[i].Name, 18) = 'fbTestSuiteReal_T1' THEN
              bBaselinePassed_T1 := (stResults.TestSuiteResults[i].NumberOfFailedTests = 0);
          END_IF;
          IF RIGHT(stResults.TestSuiteResults[i].Name, 31) = 'fbTestSuiteMutant_m_00000001_T1' THEN
              bMutant_m_00000001_T1Killed := (stResults.TestSuiteResults[i].NumberOfFailedTests > 0);
          END_IF;
      END_FOR;
  END_CASE;
  CoUnit.RUN();
  END_PROGRAM
  ```

  With several targets and mutants: the declarations are per target (its three lines, then its
  mutants' three lines each); in state 0 all `...Killed := FALSE;` lines of all targets come
  first, then all suite bindings (per target: the real suite, then its mutants); in state 12 the
  checks are per target (the real suite, then its mutants).
- **H-T3 (exact texts of fixed generated files).** Every `FB_Init.meth.st` (wrapper and mutant
  copies) is exactly the six lines below (each ending with `\n`, four-space indents):

  ```
  METHOD FB_Init : BOOL
  VAR_INPUT
      bInitRetains : BOOL;
      bInCopyCode : BOOL;
  END_VAR
  END_METHOD
  ```

  The wrapper's `Call.meth.st` is exactly the Python string
  `"METHOD Call\nVAR_INPUT\nEND_VAR\n\nfbReal();\nEND_METHOD\n"`. A mutant copy's `Call.meth.st`
  is `"METHOD Call\nVAR_INPUT\nEND_VAR\n\n" + <body> + "\nEND_METHOD\n"`; when `T` has no
  implementation (its file ends right after its last `END_VAR` line), `<body>` is empty, i.e. the
  file is exactly `"METHOD Call\nVAR_INPUT\nEND_VAR\n\n\nEND_METHOD\n"`.
- **H-T4 (wrapper METHOD and PROPERTY files).** A wrapper METHOD file is the METHOD's signature
  (its text up to the end of the last `END_VAR` line, local `VAR`/`VAR_TEMP`/`VAR_STAT`/`VAR_INST`
  sections removed, **trailing whitespace removed**), then `\n\n    `, the forwarding statement,
  and `\nEND_METHOD\n`: exactly one empty line between the signature's last line and the
  statement, also when the user's METHOD has a body and blank lines after its last `END_VAR`. A
  wrapper PROPERTY file for a property `p : T` with both accessors is exactly the Python string
  `"PROPERTY_GET p : T\n    p := fbReal.p;\nEND_PROPERTY\n\nPROPERTY_SET p : T\n    fbReal.p :=
  p;\nEND_PROPERTY\n"` (one space in `fbReal.p := p`; accessors in the order of the user's file,
  joined by one `\n`).
- **H-T5 (generated children are recognised in any case).** A user METHOD of `T` named `Call` or
  `FB_Init` in any letter case (`fb_init.meth.st`, `CALL.meth.st`) gets no interface `.meth` and
  is not copied (the generated one is used); user METHODs/PROPERTYs that come after it in the
  layout's order (e.g. `Open.meth.st` after `FB_Init.meth.st`) still get their interface
  `.meth`/`.prop` and are still carried.
- **H-T6 (VAR_IN_OUT in mutant copies).** A `VAR_IN_OUT` variable of `T` keeps its name in the
  mutant copy's declaration (it is not an interface variable and is not renamed), and
  `VAR_INPUT`/`VAR_OUTPUT` variables declared **after** a `VAR_IN_OUT` section are still renamed
  `_mut_<v>`.
- **H-T7 (mutant copy header).** The copy's header becomes `<keyword> T_Mut_<id> IMPLEMENTS I`
  also when `T`'s header is written in another case or is preceded by other lines (a
  `{attribute ...}` pragma or a comment line); the keyword keeps the user's spelling
  (`function_block fb_valve` gives `function_block FB_Valve_Mut_<id> IMPLEMENTS ITF_Valve`). Only
  that first header line is changed: a later line of the declaration that starts with
  `FUNCTION_BLOCK T` (e.g. inside a block comment) is kept.
- **H-T8 (interface variable types).** The property type is the declared type without the initial
  value, cut at the **first** `:=`: `a : ARRAY [1..3] OF INT := [1, 2, 3];` gives `ARRAY [1..3]
  OF INT`, `p : ST_Point := (x := 1, y := 2);` gives `ST_Point`.
- **H-T9 (renaming).** References are renamed case-insensitively (`NSPEED` in a body, for the
  variable `nSpeed`, becomes `_mut_nSpeed`). `_mut_<v>` drops only leading underscores of `v`:
  `XPos` gives `_mut_XPos`, `__a` gives `_mut_a`.
- **H-T10 (METHOD/PROPERTY bodies of mutant copies).** In a copied METHOD/PROPERTY file, every
  line from a `VAR...` line to its `END_VAR` line, and the `METHOD`, `PROPERTY_GET`,
  `PROPERTY_SET`, `END_METHOD`, `END_PROPERTY` lines, are copied unchanged even when they mention
  an FB variable, e.g. on the **second and later** lines of a multi-line `VAR` section
  (`VAR` / `a : INT;` / `b : INT; (* was nSpeed *)` / `END_VAR`): the comment keeps `nSpeed`;
  likewise a header line `METHOD Open : BOOL (* uses nSpeed *)`. The first body line after
  `END_VAR` is renamed again.
- **H-T11 (helper redirection).** FUNCTION helper calls are redirected case-insensitively
  (`fn_clamp(` and `FN_CLAMP (` for `Fn_Clamp`); in the FUNCTION copy the result assignments are
  renamed case-insensitively too (`FN_CLAMP := x;` in `Fn_Clamp` becomes `Fn_Clamp_HMut_<id> :=
  x;`). An FB helper declared once in `T` and once in one of `T`'s METHOD files is redirected in
  both, with no error. In an FB helper copy only the header line is renamed (a later line
  starting with `FUNCTION_BLOCK H`, e.g. in a block comment, is kept).
- **H-T12 (shadow suite header).** The suite's header is replaced case-insensitively
  (`function_block ts_valve` becomes `FUNCTION_BLOCK TS_Valve_Shadow EXTENDS
  coUnit.FB_TestSuite`), and only the first occurrence: a later line of the suite that matches
  `FUNCTION_BLOCK <name>` (e.g. in a comment) is kept.
- **H-T13 (applying a mutant: positions).** Given the 1-based `line`/`col`:
  - a `line` equal to the number of lines + 1 is a `Codesys4MutationError("Mutation line is
    outside source file: <pou> (line <n>)")` (exact text; `<pou>` is `mutant.pou`);
  - the text at `col` wins over a nearby equal token: in `x := aaa;` the mutant (`col` 7,
    `aa` -> `--`) gives `x := a--;`;
  - the search finds a token that ends the line: `y := a + b` (then `\n`) with a wrong `col`
    (1) and `original` `b` gives `y := a + c` for replacement `c`;
  - a token at the very end of a file without a final newline is replaced: last line `y := a`
    (no `\n`), mutant `a` -> `b` gives `y := b`;
  - no space is added next to a space or a symbol: `x := a;` with `a` -> `b` gives exactly
    `x := b;`;
  - `_` counts as a word character on both sides: `a_b := 1;` with (`col` 1, `a` -> `c`)
    gives `c _b := 1;` and with (`col` 3, `b` -> `c`) gives `a_ c := 1;`; `_x := 1;` with
    (`col` 2, `x` -> `y`) gives `_ y := 1;`;
  - a replacement at column 1 gets no leading space, also on the last line of a file without a
    final newline (`a := b` with (`col` 1, `a` -> `c`) gives `c := b`).
- **H-T14 (exact error texts).** `copy_native_project` to an existing folder:
  `FileExistsError("Native project output already exists: <resolved output root>")` (with the
  `\\?\` prefix on Windows). A mutant in a METHOD/PROPERTY file that `T` does not have:
  `Codesys4MutationError("Mutant <id>: no METHOD or PROPERTY file <mutant.ref.file>")`. A helper
  whose file does not declare `FUNCTION`/`FUNCTION_BLOCK <helper name>` (e.g. a hand-built layout):
  `Codesys4MutationError("Could not rename native declaration for <helper>")`.
  `schedule_runner`: `FileNotFoundError("Native task configuration not found: <path>")` and
  `ValueError("Native task configuration contains no tasks")` (exact texts). A task group
  without a `tasks` key is skipped (no error; the next group's first task gets `MUT_RUNNER`).
- **H-T15 (library cache, Windows only).** On Windows the cache is copied with exactly
  `subprocess.run(["robocopy", <source cache>, <destination cache>, "/E", "/COPY:DAT", "/R:0",
  "/W:0", "/NFL", "/NDL", "/NJH", "/NJS"], check=False, capture_output=True, text=True)`
  (paths without the `\\?\` prefix); exit code 7 is success, 8 is a `RuntimeError("Unable to copy
  the CODESYS library cache with robocopy:\n" + (stderr or stdout))` (stderr when non-empty, else
  stdout); an `OSError` is `RuntimeError("Unable to copy the CODESYS library cache")` with the
  `OSError` as `__cause__`. Testable with a fake `subprocess.run` on Windows only (the mutation
  run in WSL cannot see such a test; see the phase 4 report).

## Checkpoint 3 clean-up

Decided by the author on 2026-12-10 (TODO.md). **The change beyond §9.0** is H-U1 only; the rest
states behaviour as found (no code change) or records simplifications that change no output.

- **H-U1 (state 12 matches by the end of the suite name; change beyond §9.0).** For every
  suite instance `<instance>` of the runner (`fbTestSuiteReal_T<k>`,
  `fbTestSuiteMutant_<id>_T<k>`), state 12 contains exactly the condition line
  `        IF RIGHT(stResults.TestSuiteResults[i].Name, <n>) = '<instance>' THEN`, where `<n>` is
  `len(<instance>)` written in decimal (`fbTestSuiteReal_T1` gives 18, `fbTestSuiteReal_T10`
  gives 19, `fbTestSuiteMutant_m_00000001_T1` gives 31), followed by the same assignment and
  `END_IF;` lines as before. There is no `FIND(` in state 12. With 10 or more targets the
  conditions of `_T1`, `_T10` and `_T11` are three different conditions (lengths 18, 19, 19;
  different strings), none of which matches the suite of another. The rest of `MUT_RUNNER` is
  unchanged. That the compiled `RIGHT` condition behaves so on the PLC is checked by the phase 4b
  R6 run, not by a unit test.
- **H-U2 (`<body>` of a mutant copy's `Call`, H-T3; decided 2026-12-10: the contract is made to
  say what the code does, no code change).** `<body>` is computed on `T`'s source text in two
  steps, both with one multi-line, case-insensitive pattern `^\s*<WORD>\s*$`:
  1. The text is cut at its **last** line consisting only of `END_VAR`; the part after the match
     is kept (the part before it, the header line included, is dropped). A source with **no**
     `END_VAR` line is not cut: its whole text, **the header line `FUNCTION_BLOCK T` included**,
     goes on to step 2.
  2. Every line consisting only of `END_FUNCTION_BLOCK` (any case, spaces around it ignored) is
     deleted together with the whitespace around it: the match starts at the beginning of the
     first of the whitespace-only lines directly above the line (or at the line's own start) and
     ends **before the last line break** of the whitespace that follows the word, so the blank
     lines above it go, and exactly one line break stays where it was; at the very end of the
     text all trailing whitespace goes. (The same rule applies to the `END_VAR` match of step 1:
     the part kept starts at that last kept line break.)

  Examples (`<body>` for the source on the left; `\n` is a line break):
  - `FUNCTION_BLOCK T\nVAR_INPUT\n  a:INT;\nEND_VAR\n\n  x := 1;\n\n  y := 2;\nEND_FUNCTION_BLOCK\n` gives
    `"\n  x := 1;\n\n  y := 2;\n"`, so the file is `"METHOD Call\nVAR_INPUT\nEND_VAR\n\n" +
    "\n  x := 1;\n\n  y := 2;\n" + "\nEND_METHOD\n"`.
  - the same with `  x := 1;\n  end_Function_Block  \n\n  y := 2;\n` in the middle gives
    `"\n  x := 1;\n\n  y := 2;\n"` (the line, its trailing spaces and its own break go; the
    blank line after it stays as the one kept break). It is **not** `"\n  x := 1;\n\n\n  y := 2;\n"`.
  - `...END_VAR\n  x := 1;\n\n\n  END_FUNCTION_BLOCK\n  y := 1;\n` gives
    `"\n  x := 1;\n\n  y := 1;\n"` (the two blank lines above the word go too).
  - `FUNCTION_BLOCK T\n  x := 1;\nEND_FUNCTION_BLOCK\n` (no `END_VAR`) gives
    `"FUNCTION_BLOCK T\n  x := 1;\n"`: the header line is part of the body.
- **H-U3 (`schedule_runner`, the path in the `FileNotFoundError`, H-T14).** `<path>` is
  `str(to_extended_path(<project_root>) / "Application.iecapp^" / "TaskConfiguration.json")`:
  absolute, with the `\\?\` prefix on Windows, with the platform's separators.
- **H-U4 (a header repeated in a comment, H-T7, H-T11, H-T12).** `discover_codesys4_project`
  rejects a source with more than one declaration header, a header inside a comment included.
  The cases of H-T7, H-T11 and H-T12 that need a second header-like line are therefore
  reachable only with a source that changed after discovery (the test rewrites the file after
  calling the layout function) or with a hand-built `Codesys4ProjectLayout`; tests build them
  that way. The behaviour stated in those clauses (only the first header line is changed) is
  unchanged.
- **H-U5 (variable renaming also touches comment lines, H-T7, H-T9).** In a METHOD/PROPERTY file
  of a mutant copy every line outside `VAR...END_VAR` sections and outside the `METHOD`,
  `PROPERTY_GET`, `PROPERTY_SET`, `END_METHOD`, `END_PROPERTY` lines is renamed, comment lines
  before the header included: with the FB variable `a`, the line `// a comment` becomes
  `// _mut_a comment`. This stays as found (the renaming is textual).
- **H-U6 (testing the Windows branches).** The branch on `os.name == "nt"` (the `robocopy` copy
  of the library cache, H-T15) can be tested on any OS by replacing the module's `os` with an
  object whose `name` is `"nt"` (for example `monkeypatch.setattr(harness, "os",
  types.SimpleNamespace(name="nt"))`); this does not touch pathlib. The module uses `os` for
  nothing else than `os.name` in `_copy_library_cache` (`copy_native_project` uses `shutil`,
  `pathlib` and the layout's path functions, not `os.path`), so a namespace with only `name` is
  enough. A test that runs the real
  `robocopy` is Windows only. The mutation run (WSL) excludes the robocopy block, see
  `docs/mutation-exclusions.md`.
- **H-U7 (simplification, no behaviour change).** In the renaming of METHOD/PROPERTY bodies the
  flag "inside a VAR section" is set to true at a `VAR...` line; the copied code set it to
  `not stripped.startswith("END_VAR")`, which was always true there (the line has just matched
  `VAR\w*`, so it cannot start with `END_VAR`). H-T10 still holds.
- The text encoding names are the constants of `mt4plc.textfile` (same values, H-T1 still
  holds).

## Mutation triage clauses (checkpoint 3)

Written by the triager from the clean-up mutation run of 2026-12-11
(`docs/phase-reports/cleanup-checkpoint3.md`, "Mutation gate (triager)"); each was checked against
the copied code, the examples by running it. No code change: they state behaviour that the
clauses above leave implicit, or inputs that the existing tests do not use.

- **H-U8 (text encoding: the files that H-T1's tests do not reach).** Under
  `windows_text_defaults`, each file below is UTF-8 with `\n` line endings: a non-ASCII character
  of the input is in the file as its UTF-8 bytes, and the file holds no `\r`.
  1. The interface's `<I>.itf^/<v>.prop` of an interface variable whose type text holds a
     non-ASCII character. `  a : INT (* Prüfung *);` in `T`'s `VAR_INPUT` gives `ITF_T.itf^/a.prop`
     = `PROPERTY_GET a : INT (* Prüfung *)\nEND_PROPERTY\n\nPROPERTY_SET a : INT (* Prüfung *)\nEND_PROPERTY\n`.
     The same type text is in the wrapper's and every mutant copy's `<v>.prop.st`
     (`FB_T_Wrapper.fb.st^/a.prop.st` = `PROPERTY_GET a : INT (* Prüfung *)\n  a := fbReal.a;\nEND_PROPERTY\n\nPROPERTY_SET a : INT (* Prüfung *)\n  fbReal.a := a;\nEND_PROPERTY\n`).
  2. The interface's `<I>.itf^/<m>.meth` of a user METHOD whose **declaration part** holds a
     non-ASCII character: `METHOD Open : BOOL\nVAR_INPUT\n  x : INT; // Prüfung\nEND_VAR\n  Open := TRUE;\nEND_METHOD\n`
     gives `ITF_T.itf^/Open.meth` = `METHOD Open : BOOL\nVAR_INPUT\n  x : INT; // Prüfung\nEND_VAR\nEND_METHOD\n`.
     A non-ASCII character only in the METHOD's body does not reach this file.
  3. The interface's `<I>.itf^/<p>.prop` of a user PROPERTY of `T`: `PROPERTY_GET P : INT (* ä *)\n  P := 1;\nEND_PROPERTY\n\nPROPERTY_SET P : INT (* ä *)\nEND_PROPERTY\n`
     gives `ITF_T.itf^/P.prop` = `PROPERTY_GET P : INT (* ä *)\nEND_PROPERTY\n\nPROPERTY_SET P : INT (* ä *)\nEND_PROPERTY\n`
     (no `\r` also when the text is ASCII only).
  4. The interface file `<I>.itf` = `INTERFACE <I>\nEND_INTERFACE\n`, when the target's name holds
     a non-ASCII letter (`FB_Prüf` gives `ITF_Prüf.itf`). Discovery accepts only ASCII names, so
     this needs a hand-built `Codesys4ProjectLayout`, as in H-U4.
  5. The METHOD and PROPERTY files of a helper copy (`Mutants/<H>_HMut_<id>.fb.st^/<file>`, or
     `.fn.st^`) when the helper's METHOD holds a non-ASCII character, for a mutant in the helper's
     main text and for one in that METHOD (no `\r` also when the text is ASCII only).
  6. `MUT_RUNNER.prg.st`, when a name in a `RunnerTarget` given to `write_runner` holds a
     non-ASCII letter (wrapper name `FB_Prüf_Wrapper` gives the line `    fbReal_T1 : FB_Prüf_Wrapper;`).

  Not in the list, because no input changes their bytes under any locale: the interface's
  `Call.meth` and `FB_Init.meth` and the copies' `FB_Init.meth.st` are fixed ASCII texts, and the
  rewritten `TaskConfiguration.json` is `json.dumps(..., indent=2)` output (a non-ASCII character
  is written as `\uXXXX`, H-T1).
- **H-U9 (generated children of the interface, H-T5, exact names).** A user METHOD of `T` named
  `Call` or `FB_Init`, in any case, never replaces the interface's generated file. With
  `Call.meth.st` = `METHOD Call\nVAR_INPUT\n  y : INT;\nEND_VAR\nEND_METHOD\n`, `ITF_T.itf^/Call.meth`
  is the generated `METHOD Call\nVAR_INPUT\nEND_VAR\nEND_METHOD\n`. With `fb_init.meth.st` or
  `call.meth.st`, `ITF_T.itf^` holds no file named `fb_init.meth` or `call.meth`. Compare the
  names in the folder's listing exactly, and the contents of `Call.meth` and `FB_Init.meth`: on
  Windows a differently cased name would overwrite the generated file, on Linux it would add a
  second file.
- **H-U10 (the token search looks only where the whole token fits).** When the token is not at
  the mutant's column, it is looked for (upper-cased) only at the start positions where a slice of
  the token's length fits into the line. `ß` upper-cases to `SS`, but a slice that starts at a
  final `ß` is one character long. Example: `T` = `FUNCTION_BLOCK FB_T\nVAR\n  s : INT;\nEND_VAR\n  s := 1; // aß`
  (no line break after the last line) and a mutant of `T` at line 5, column 20, with
  `original="SS"`. Generating the harness raises `Codesys4MutationError("Mutation token mismatch
  in FB_T at 5:20: expected 'SS', found ''")`.
