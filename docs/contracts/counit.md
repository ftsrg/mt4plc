# Contract: `mt4plc.platforms.codesys.counit`

Copied module (plan §9.0: "`c4_builder`'s CoUnit rendering"). It turns **already grouped** test
data into CoUnit ST text. It is pure: no files, no project, no plan objects, no exceptions of its own.
Grouping a `TestPlan` into this module's input is `renderer.py`'s job and is not covered here.

Source: the campaign's `c4_builder.py` at commit `1549d9883f1b672dcda50ec08de90fb1a4de16c1`. The
text it produced for R1–R5 is recorded in the fixtures (see "Fixtures"). **Output is LF-only** here;
the recorded files are CRLF (the campaign wrote them on Windows). Compare after replacing `\r\n` by
`\n`.

## Types

```python
type State = dict[str, list[tuple[str, str]]]   # keys "i" and "o": [(variable name, value text)]
type Test  = dict[str, State]                    # state name -> State
type Tests = dict[str, Test]                     # test (method) name -> Test; insertion order is kept
```

- A *variable name* is the part after `FB.` in a plan row (`x0` in `G4LTL_..Example4.x0`); it may
  contain dots (`st.x`).
- A *value* is the plan's value column, already normalized (`TRUE`, `-5.0`, `T#1s`, `'abc'`,
  `DWORD#16#00000001`, `[1,2,3]`, `1.0E+38`).
- `var_types: dict[str, str]` maps the **upper-case** variable name to its declared type text
  (`"BOOL"`, `"ARRAY [0..99] OF INT"`, `"STRING(80)"`); `in_out_vars: set[str]` holds the upper-case
  names of the `VAR_IN_OUT` variables. A variable that is not in `var_types` has no declared type.
- Every state dict has both keys `"i"` and `"o"` (possibly empty lists).

## Functions

### `sanitize_iec_identifier(name: str) -> str`

An identifier made of `[A-Za-z0-9_]`: every other character becomes `_`, runs of `_` collapse to one,
leading and trailing `_` are removed. If the result is empty or starts with a digit, `var_` is put
in front (`"3x"` gives `"var_3x"`, `""` gives `"var_"`).

### `sanitize_test_method_name(test_name: str) -> str`

`"m_"` followed by the first 8 hex digits of the MD5 of the UTF-8 bytes of `test_name`
(`"test0"` -> `"m_" + md5("test0")[:8]`). Deterministic; short, to keep paths short.

### `infer_type(val_str: str) -> str`

The type name of a literal, used for an expected output whose variable has no declared type. Checked
in this order, on the stripped text, case-insensitively where the rule says so:

| Value | Type |
|---|---|
| `TRUE`, `FALSE` | `BOOL` |
| starts with `T#` or `TIME#` | `TIME` |
| starts with `STRING_TO_DWORD`, `16#`, `0X` | `DWORD` |
| starts with `STRING_TO_WORD` | `WORD` |
| starts with `STRING_TO_BYTE` | `BYTE` |
| contains `.` | `REAL` |
| starts with `[` | `ARRAY` |
| starts with `'` or `"` | `STRING` |
| anything else (digits with an optional leading `-` included) | `INT` |

### `format_iec_literal(val_str: str, target_type: str | None = None) -> str`

The value as it is written in ST for a variable of `target_type` (`None` or unknown: no type). The
text is stripped first; then, in this order:

1. **Wrapping quotes** are removed (only when the target type is neither `STRING` nor `WSTRING`,
   compared case-insensitively): a value wrapped in `"..."` or `'...'` loses the quotes when the inside
   (stripped) starts with `[`, or the target type starts with `ARRAY`, or the inside is `TRUE`/`FALSE`
   (any case), contains `#`, or is an integer (digits with an optional leading `-`). Otherwise it is
   kept as it is.
2. **Hex**: every `0x<hex digits>` (any case of `x` and digits) becomes `16#<hex digits>`.
3. **Time**: if the target type is `TIME` and the value does not start with `T#` or `TIME#` (any
   case), `T#` is put in front.
4. **String**: if the target type is exactly `STRING` (not `WSTRING`): a value not wrapped in `'...'`
   or `"..."` is wrapped in `'...'`; a value wrapped in `"..."` is re-wrapped in `'...'`.

Numbers, `TRUE`/`FALSE`, `DWORD#16#..` and arrays are otherwise unchanged.

### `generate_test_method_st(unique_test_name, states, var_types, in_out_vars) -> str`

The text of one CODESYS 4 test method (`<name>.meth.st`). `unique_test_name` is used as the method
name, as the CoUnit test name, and in the failure messages. The text is exactly:

```
METHOD <name>
VAR_INPUT
END_VAR

CoUnit.TEST('<name>');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
<one block per state, in order>

CoUnit.TEST_FINISHED();

END_METHOD
```

(with a trailing newline). **States** are ordered by the integer made of the digits in the state
name (`state2` before `state10`; names without digits count as 0; ties keep the input order).

A **single state** is a test with exactly one state whose name is `----`, `state0` or `0`. For it the
per-state header is left out and failure messages are `'<name> failed for <var>'`. Otherwise each state
block starts with a blank line and `// --- Cycle <index> (<state name>) ---` (index counts from 0 in
the sorted order) and messages are `'<name> [<state name>] failed for <var>'`.

**A state block** is:

```
// Arrange: Inputs
<one line per input>

// Act
sut(<in-out arguments>);

// Assert: Outputs
<one line per expected output>
```

- An input `(var, value)` becomes `sut.<var> := <literal>;`, where the literal is
  `format_iec_literal(value, var_types.get(VAR.upper()))`. Two exceptions: an **in-out** variable
  (`var.upper()` in `in_out_vars`) is not assigned but passed as an argument `<var> := <v>`; and a
  literal that starts with `[` (an array) is assigned from a suite variable: `sut.<var> := <v>;`.
  `<v>` is `sanitize_iec_identifier(f"{var}_{name}{suffix}")` where `suffix` is `_<state name>`
  unless the state name is `none` (then no suffix). For the state names `----` and empty the suffix
  is `_----` and `_`, which `sanitize_iec_identifier` removes again (non-identifier characters
  become `_`, runs collapse, a trailing `_` is stripped), so the identifier is the same as without
  a suffix. These variables are declared in the suite FB (`suite_fb_st`).
- Every in-out variable that this state does **not** set is still passed, as `<NAME> := <v>` (the
  name as it is in `in_out_vars`, upper case; `<v>` built from that name too), in
  the sorted order of the upper-case names, after those set in this state.
- The arguments are joined by `, `; none gives `sut();`.
- An expected output `(var, value)` becomes one assertion. Its type is the declared type of the
  variable (`var_types`), else `infer_type(value)`; then the text before the first `(` is taken,
  stripped and upper-cased, and a type starting with `ARRAY` becomes `ARRAY`. The literal is
  `format_iec_literal(value, <that type>)`. For `REAL` and `LREAL`:
  `AssertEquals_<type>(<literal>, sut.<var>, 0.0001, '<message>');`; for every other type:
  `AssertEquals_<type>(<literal>, sut.<var>, '<message>');`.

### `suite_fb_st(suite_name, sut_type, tests, var_types, in_out_vars) -> str`

The suite FB text (`<suite_name>.fb.st`):

```
FUNCTION_BLOCK <suite_name> EXTENDS CoUnit.FB_TestSuite
VAR_INPUT
<TAB>sut: <sut_type>;
END_VAR
VAR_OUTPUT
END_VAR
VAR
<TAB><declarations, joined by LF+TAB, only if there are any>
END_VAR

<one line "<test name>();" per test, in the order of `tests`>

END_FUNCTION_BLOCK
```

(with a trailing newline). The declarations, without duplicates and in order of first appearance, are
for each test and each state, in the order of the dicts:

- for an input of an in-out variable: `<v> : <declared type, or INT if none> := <literal>;`;
- for an input whose literal starts with `[`: `<v> : <declared type, or ARRAY [0..99] OF INT> := <literal>;`;
- for each in-out variable that the state does not set, in the sorted order of the upper-case
  names: `<v> : <declared type, or INT>;`.

`<v>` is as in the method (`sanitize_iec_identifier(f"{var}_{test}{suffix}")`). A suite without such
variables has an empty `VAR ... END_VAR` section as shown in the fixtures.

## Edge cases (answers to the clean-room tester, phase 3 triage)

These state what the copied code does; they do not change it. An item marked
**quirk (kept, copy-first)** looks like a campaign accident rather than a design choice; it is kept
because the module is copied, and it is listed for the author's checkpoint 3 review.

E1. **Case of the target type.** Every comparison of `target_type` in `format_iec_literal` is on its
   upper-cased text: `STRING`/`WSTRING` (rule 1), `ARRAY` prefix (rule 1), `TIME` (rule 3) and
   `STRING` (rule 4). `format_iec_literal('"5"', "string")` is `'5'` (no unwrapping, since the type
   is a string type; then rule 4 re-wraps `"5"` in single quotes).

E2. **Case in `infer_type`.** The rules for `TRUE`/`FALSE`, `T#`/`TIME#`, `STRING_TO_DWORD`/`16#`/`0X`,
   `STRING_TO_WORD` and `STRING_TO_BYTE` compare the upper-cased text, so they are case-insensitive
   (`true` is `BOOL`, `t#1s` and `time#1s` are `TIME`, `0x1F` is `DWORD`, `string_to_dword(x)` is
   `DWORD`, `string_to_word(x)` is `WORD`, `string_to_byte(x)` is `BYTE`). The other rules (`.`, `[`,
   quotes, digits) have no letters.

E3. **`infer_type("DWORD#16#00000001")` is `INT`**: it starts with neither `16#` nor `0X`, has no `.`,
   no `[`, no quote, and is not all digits, so the last rule applies. Typed literals (`DWORD#..`,
   `WORD#..`, `INT#..`) are not recognized. `infer_type` is used only for outputs without a declared
   type, and every recorded fixture declares its outputs. **quirk (kept, copy-first)**.

E4. **A declared type with a length or range on the input path.** For an input, `format_iec_literal`
   gets the declared type text as it is (`"STRING(80)"`, `"ARRAY [0..99] OF INT"`); only the output
   path cuts the type at `(` (see `generate_test_method_st`). So for `STRING(80)`: the type is not
   `STRING`/`WSTRING`, rule 1 applies and rule 4 does not. `'abc'` stays `'abc'`, `"abc"` stays
   `"abc"` (double quotes are not turned into single ones), `abc` stays `abc` (not wrapped), and
   `'5'` becomes `5` (an integer inside quotes is unwrapped). The same value for an output of the
   same variable is formatted with `STRING`. **quirk (kept, copy-first)**: an input `STRING(n)`
   with a numeric or double-quoted value gives an assignment that is not a string literal.

E5. **Hex inside strings.** Rule 2 runs on the whole text whatever the target type and quotes, and
   the pattern has no word boundary: `format_iec_literal("'0x10'", "STRING")` is `'16#10'`, with
   no type it is also `'16#10'`, and `100x1F` becomes `1016#1F`. **quirk (kept, copy-first)**: the
   content of a string value is changed.

E6. **Order: quotes first, then hex.** Rule 1 decides on the text before rule 2 rewrites hex, and
   `0x1F` contains no `#` and is not an integer. So `format_iec_literal('"0x1F"', "DWORD")` is
   `"16#1F"` (quotes kept), and `"'0x1F'"` gives `'16#1F'`. **quirk (kept, copy-first)**.

E7. **Exact text of the empty cases.**
   - `generate_test_method_st("X", {}, ...)` (no states):
     `METHOD X\nVAR_INPUT\nEND_VAR\n\nCoUnit.TEST('X');\n\nsut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);\n\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n`.
   - The state block, written as code: `"// Arrange: Inputs\n"`, then each input line ending in `\n`,
     then `"\n// Act\nsut(<args>);\n\n// Assert: Outputs\n"`, then each assertion ending in `\n`. With
     no inputs and no outputs it is `// Arrange: Inputs\n\n// Act\nsut();\n\n// Assert: Outputs\n`.
     For a multi-state test the block is preceded by `\n// --- Cycle <i> (<state>) ---\n`; a single
     state has no such line, so `// Arrange: Inputs` follows the `FB_Init` line directly. After the
     last block comes `\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n`.
   - `generate_test_method_st("X", {"state1": {"i": [], "o": []}}, {}, set())`:
     `...FB_Init(...);\n\n// --- Cycle 0 (state1) ---\n// Arrange: Inputs\n\n// Act\nsut();\n\n// Assert: Outputs\n\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n`.
   - `suite_fb_st("S", "T", {}, {}, set())`:
     `FUNCTION_BLOCK S EXTENDS CoUnit.FB_TestSuite\nVAR_INPUT\n\tsut: T;\nEND_VAR\nVAR_OUTPUT\nEND_VAR\nVAR\nEND_VAR\n\n\nEND_FUNCTION_BLOCK\n`
     (`VAR` directly followed by `END_VAR`; two empty lines before `END_FUNCTION_BLOCK`).

E8. **Order of the declarations of one state in `suite_fb_st`**: first the inputs in input order (an
   in-out input and an array input each give their declaration where they occur, interleaved), then
   the in-out variables this state does not set, in sorted order of the upper-case names. Example:
   inputs `b=[1]`, `A=5`, `c=[2]` with in-out `{"A","Z","M"}`, `var_types={"A":"INT","Z":"BOOL"}`,
   test `T1`, state `state1` give `b_T1_state1 : ARRAY [0..99] OF INT := [1];`,
   `A_T1_state1 : INT := 5;`, `c_T1_state1 : ARRAY [0..99] OF INT := [2];`, `M_T1_state1 : INT;`,
   `Z_T1_state1 : BOOL;`. Duplicates are removed only when the whole line is identical; the same
   variable set twice in one state with different values gives two declarations of the same name.

E9. **In-out and array at once: in-out wins**, in both functions (it is checked first). The method
   passes `<var> := <v>` in the `sut(...)` call and assigns nothing; the suite declares
   `<v> : <declared type, or INT> := <literal>;` (the default is `INT`, not
   `ARRAY [0..99] OF INT`, when there is no declared type). **quirk (kept, copy-first)** for the
   `INT` default with an array literal (`a_T1_s1 : INT := [1,2];`).

E10. **"Starts with `[`" looks at the formatted literal**, that is after stripping, rule 1 and rule 2:
   `' [1,2]'` (quoted, no type) is unwrapped to `[1,2]` and is an array input; `'[1,2]'` for a
   `STRING` target is not unwrapped and is assigned as the string `'[1,2]'`.

E11. **A lone quote.** One `'` or `"` counts as "wrapped" (it starts and ends with the quote). With
   no type or a non-string type, the inside is empty and matches no unwrapping condition, so `'`
   stays `'` (except for an `ARRAY...` target, where it becomes the empty text). For `STRING`, `'`
   stays `'` and `"` becomes `''`. `infer_type("'")` is `STRING`. **quirk (kept, copy-first)**:
   a lone `'` is written as an unterminated ST string.

E12. **No unwrapping for a string target, even when the inside would qualify.** For target `STRING`
   (any case) or `WSTRING`, rule 1 is skipped entirely: `format_iec_literal("' 5 '", "STRING")` is
   `' 5 '` (the inside, stripped, is the integer `5`, but it is not unwrapped and the spaces stay), and
   `format_iec_literal("' 5 '", "string")` is the same. For comparison, with no type `"' 5 '"` gives
   `5`.

E13. **"Wrapped" needs the same quote at both ends** (rule 1 and rule 4). With no type, `"12` stays
   `"12`, `'12` stays `'12`, and `12"` stays `12"` (none is wrapped, so the inner `1`/`2` is never
   looked at).

E14. **"An integer" in rule 1 is the inside with all its leading `-` removed being non-empty digits**
   (`str.lstrip("-")`, then `isdigit`). `'--5'` gives `--5`; `'X12'` stays `'X12'` (no type);
   `'-'` stays `'-'`.

E15. **Rule 4 wraps a value that is not wrapped in matching quotes, without escaping.** For target
   `STRING`: `'abc` gives `''abc'`, `abc'` gives `'abc''`, `"abc` gives `'"abc'`, `abc"` gives
   `'abc"'`. **quirk (kept, copy-first)**: a quote inside the value is not escaped (`$'` in ST), so
   the result is not a valid string literal.

E16. **State order with names without digits.** Such a name sorts as 0 (not as "after the others"):
   states `{"init", "state0"}` (in this input order) are written `init` (cycle 0), then `state0`
   (cycle 1), the input order of the tie; states `{"state1", "init"}` are written `init`, then
   `state1`.

## Checkpoint 3 clean-up

Three simplifications of the copy (approved by the author on 2026-12-10, phase 3 report P2, P5,
P6). **No behaviour changes, so there are no new clauses**; the tests of the earlier clauses
(`infer_type`, `format_iec_literal`, the generated method and suite texts, every recorded fixture)
must pass unchanged.

- `infer_type`: the check for "digits with an optional leading `-`" returned `INT`, as the last
  line does; it is removed. The table above has one row for both.
- `format_iec_literal`, rule 4: the `elif` is reached only for a value wrapped in `'...'` or
  `"..."`; it tests `startswith('"')` only (a `'...'` value neither starts nor ends with `"`).
- `generate_test_method_st` and `suite_fb_st`: the suffix is left out only for the state `none`;
  `----` and `""` give the same identifiers (see the bullet on `<v>`).

The equivalent mutants P1, P3 and P4 (the spelling `"UTF-8"`, the default of `target_type or ""`,
the letter cases of the hex pattern under `IGNORECASE`) have no pragma and no row: a pragma on those
lines would also hide mutants that tests kill (decided 2026-12-10). They stay in the mutation run as
survivors left on purpose.

## Error cases

None are raised on purpose. Inputs outside the described forms get the nearest rule above (an
unknown type name is used as it is in `AssertEquals_<type>`; an empty `tests` gives a suite FB with
no calls). The module does not check that the text is valid ST or that the variables exist.

## Fixtures that exercise it

Recorded output of the same code, in the project folders of R1–R5
(`tests/fixtures/reference/R*/<project>.fbsdev/Application.iecapp^/`):

| Fixture | Plan (input) | Recorded output |
|---|---|---|
| R1 | `R1_g4ltl_ex4/G4LTL_Example_IndustrialAutomation_Example4_simple_passed.csv` (single state `----`, BOOL) | `G4LTL_Example_IndustrialAutomation_Example4_Tests.fb.st` and `...Tests.fb.st^/Test0..Test7.meth.st` |
| R2 | `R2_gen_bit/HUMAN_GEN_BIT_enhanced_passed.csv` (states `state0`.., `DWORD#16#..`, INT) | `GEN_BIT_Tests.fb.st` and its methods |
| R3 | `R3_ft_avg/human_plcbead_FT_AVG_enhanced_passed.csv` (REAL, many states) | `FT_AVG_Tests.fb.st` and its methods |
| R4 | `R4_gen_sin/HUMAN_GEN_SIN_simple_passed.csv` (`T#..` TIME inputs, REAL outputs) | `GEN_SIN_Tests.fb.st` and its methods |
| R5 | `R5_dec_to_hex/HUMAN_DEC_TO_HEX_simple_passed.csv` (STRING outputs `'..'`) | `DEC_TO_HEX_Tests.fb.st` and its methods |

To use a fixture as ground truth: build `Tests` from the plan (test `testN` is called `TestN`, as
in the recorded method names; the state names are those of the CSV; variable names are the part
after the first `.`), take `var_types` and `in_out_vars` from the FB's declaration in the same project
(`<FB>.fb.st`: `VAR_INPUT`, `VAR_OUTPUT`, `VAR_IN_OUT`, `VAR` sections), and compare each method and
the suite FB with the recorded file (LF/CRLF aside). The recorded suite is called `<FB>_Tests` and
has the same `sut` declaration. No recorded fixture has an in-out variable or an array input: those
branches are tested with values worked out by hand from the rules above.

## Mutation triage clauses (checkpoint 3)

Written by the triager from the clean-up mutation run of 2026-12-11
(`docs/phase-reports/cleanup-checkpoint3.md`, "Mutation gate (triager)"); checked against the
copied code. No code change.

- **CU-U1 (`sanitize_iec_identifier` strips only `_`).** Only underscores are removed from the
  two ends; letters stay, also `X`: `sanitize_iec_identifier("X_aX")` is `"X_aX"`, and
  `sanitize_iec_identifier("_X_")` is `"X"`. Pin it with fixed examples: the Hypothesis test of
  alphanumeric names finds such a name only by chance, so this mutant was killed in phase 4 and
  survived the clean-up run.
