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
| digits, optionally with a leading `-` | `INT` |
| anything else | `INT` |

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
  unless the state name is `----`, empty or `none` (then no suffix). These variables are declared in
  the suite FB (`suite_fb_st`).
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
