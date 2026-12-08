# Contract: `mt4plc.plcverif.harness`

Copied (plan §9.0) from the old tool, `new-src/src/plcmutation/adapters/verif_exporter.py` at the
old-repo pin in `docs/reference-pins.md`. This module writes the PLCverif comparison job for one
mutant: the original FB, the mutant FB, and a harness FB `aggr`. The harness runs both FBs on the
same inputs and sets `outputs_match`. It also rewrites a few CODESYS constructs that PLCverif's
STEP 7 parser rejects.

## Public interface

```python
class VerifExporter:
    def export_comparison_sources(self, original_source: str, mutant_source: str,
                                  original_name: str, mutant_name: str,
                                  output_dir: str | Path) -> list[Path]: ...
    @staticmethod
    def normalize_plcverif_source(source: str) -> str: ...
```

## `export_comparison_sources`

**Interface variables.** The inputs and outputs are read from `original_source`, not from the
mutant source:

- It reads the first `VAR_INPUT ... END_VAR` block and the first `VAR_OUTPUT ... END_VAR` block.
  The keywords are matched case-insensitively.
- Inside a block, every line of the form `<name> : <type>;` declares one variable `(name, type)`.
  An initial value after `:=` is dropped from the type, and the type is stripped.
- Only one name per line is read: a line like `a, b : INT;` is not matched.
- `VAR_IN_OUT` blocks are not inputs. (The regex needs `VAR_INPUT` exactly.)

If there are no inputs and no outputs, it raises
`ValueError("PLCverif comparison requires I/O declarations for <original_name>")` before writing
anything.

**Files written.** All files are UTF-8 with LF line endings. `output_dir` is created if needed. The
return value lists the files in this order:

1. `<output_dir>/<original_name>.scl`: `original_source` with trailing whitespace stripped, plus
   `"\n"`.
2. `<output_dir>/<mutant_name>.scl`: `mutant_source` with trailing whitespace stripped, plus `"\n"`.
3. `<output_dir>/test.scl`: the harness, written exactly like this:

```
FUNCTION_BLOCK aggr
VAR_INPUT
  <in> : <type>;                 (one line per input, in declaration order)
END_VAR
VAR_OUTPUT
  outputs_match : BOOL;
END_VAR
VAR
  original : <original_name>;
  mutant : <mutant_name>;
  <out>_o, <out>_m : <type>;     (one line per output)
END_VAR
BEGIN
  original(<in> := <in>, ...);
  <out>_o := original.<out>;     (one line per output)
  mutant(<in> := <in>, ...);
  <out>_m := mutant.<out>;
  outputs_match := (<out>_o = <out>_m) AND ...;
END_FUNCTION_BLOCK
```

The file ends with a newline after `END_FUNCTION_BLOCK`. The template's lines are always all
present; a list with no items gives one **empty line** in its place (the line is kept, not
removed). The edge cases:

- No outputs: `outputs_match := TRUE;`. Three empty lines appear: in the `VAR` block between
  `  mutant : <mutant_name>;` and `END_VAR`, after `  original(...);`, and after `  mutant(...);`.
- No inputs: the `VAR_INPUT` block is `VAR_INPUT`, one empty line, `END_VAR`, and the calls are
  `  original();` and `  mutant();`.

Line endings: the original and mutant texts are written as given apart from the trailing
whitespace (`rstrip`) and the final `"\n"`. CR characters inside them are **not** removed, so a
CRLF text keeps `\r\n` on every line but the last. (mt4plc's caller normalizes to LF first.)

The renaming of the mutant FB inside `mutant_source` is the caller's job.

## `normalize_plcverif_source`

This applies three regex rewrites, in order:

1. `BIT_OF_DWORD(<ident>, 0)` (case-insensitive) becomes `((<ident> AND DWORD#1) <> DWORD#0)`.
   Whitespace (spaces, tabs, newlines) is allowed after `(`, around `,` and before `)`, but not
   between `BIT_OF_DWORD` and `(`. `<ident>` is a plain identifier (`[A-Za-z_]\w*`): a dotted name
   (`a.b`), an array element or an expression is not rewritten. Other bit numbers are left alone.
   The spelling of `<ident>` is kept.
2. `SHR(<ident>, 1)` (case-insensitive) becomes `(<ident> / DWORD#2)`, with the same rules for
   whitespace and `<ident>`. Other shift counts are left alone.
3. A declaration line `<ident> : <type> := <value>;<rest>` becomes `<ident> : <type>;<rest>`. The
   rule works per line (`^`/`$` at line boundaries):
   - the line starts (after optional indentation) with a plain identifier, then `:`, then the
     type, then `:=`;
   - `<type>` and `<value>` are taken up to the **first `;`** on the line; neither may be empty;
   - everything from that first `;` to the end of the line (`<rest>`, e.g. a comment) is kept;
   - whitespace before `:=` is dropped with the value; the type keeps its own spacing.

   So a value that itself contains `;` is cut at that `;`: `s : STRING := 'a;b';` becomes
   `s : STRING;b';`. **quirk (kept, copy-first)**: this breaks the ST text; it is a latent bug of
   the old tool, and none of R1–R3's PLCverif sources trigger it. Assignments such as `x := 1;` are
   not changed (no `: <type>`), nor are lines without a `;`. A trailing `\r` (CRLF text) is part of
   `<rest>` and is kept.

   **"Not empty" means at least one character, and whitespace counts.** Only a type or value with
   no character at all is refused; a type or value made only of spaces is accepted and dropped like
   any other. **quirk (kept, copy-first)**: such a line is not a valid declaration, and the rewrite
   does not repair it.
   - `x :  := 5;` becomes `x :  ;` (the type is the space before `:=`; the colon and both spaces
     are kept).
   - `x : := 5;` becomes `x : ;`.
   - `x : INT := ;` and `x : INT :=  ;` become `x : INT;` (the value is a space).
   - Unchanged, because a part is truly empty: `x : INT :=;` (no value), `x ::= 5;` (no type).

   **The whitespace around `:=` may span line breaks.** The type and the value themselves never
   contain a line break (CR or LF), but the whitespace after `:=`, and the whitespace before `:=`,
   may. The declaration then spans several lines and is joined into one: the line breaks inside the
   match are removed with the value. **quirk (kept, copy-first)**: the rule is meant to work per
   line.
   - `x : INT :=\n5;` becomes `x : INT;`.
   - `x : INT :=\n\n5; // c` becomes `x : INT; // c`.
   - `x : INT\n:= 5;` becomes `x : INT;`.
   - `a : INT := 1;\r\nb : INT :=\r\n2;\r\n` becomes `a : INT;\r\nb : INT;\r\n` (the `\r\n` inside
     the second declaration goes, the one after each `;` stays).
   - Unchanged: `x : INT :=\n;` (after the line break the value would be empty), and `x :\n:= 5;`
     (the type would be the line break).
   - The whitespace before and after the `:` may also span a line break, but that line break is
     kept (it is not part of the dropped text): `x\n: INT := 5;` becomes `x\n: INT;`.

All other text is returned unchanged; line endings are not changed.

## Fixtures

Each campaign job folder has the three files this module writes, as the old tool wrote them:

- `tests/fixtures/reference/R1_g4ltl_ex4/plcverif/<uuid>/`:
  - `G4LTL_Example_IndustrialAutomation_Example4.scl`
  - `G4LTL_Example_IndustrialAutomation_Example4_Mut_<uuid with underscores>.scl`
  - `test.scl`

  The FB has 4 BOOL inputs (`x0`..`x3`) and 2 BOOL outputs (`y0`, `y1`). Its `test.scl` is an
  expected harness: the original and mutant texts give the inputs, and the expected output is the
  recorded `test.scl`, with the mutant name as the second argument.
- `R2_gen_bit/plcverif/fb465ed5-.../`: `GEN_BIT.scl`, `GEN_BIT_Mut_fb465ed5_....scl`, `test.scl`.
- `R3_ft_avg/plcverif/{5d4dbbcd,6dd46ef2,a0d9bf3f}-.../`: `FT_AVG.scl`, the mutant, and
  `test.scl`. The campaign also put the helper sources in `dependencies/`, which this module does
  not write.

The recorded `.scl` files may have CRLF line endings, as the old tool wrote them on Windows.
Compare them by line, not by byte.

## Clauses from the mutation triage (phase 5)

Each clause sharpens a rule above. Checked against the code.

- **HAR-T1, rule 3 is case-sensitive only where it does not matter.** Rule 3 has no
  case-insensitive flag, but its identifier class takes both cases: a declaration whose name
  starts with an upper-case letter is rewritten too (`Speed : INT := 5;` becomes `Speed : INT;`).
- **HAR-T2, the interface type ends at the first `:=`.** For a declaration with an initial
  value, the type is the stripped text before the **first** `:=`, even when the value contains
  another `:=`: `VAR_INPUT` / `  s : STRING := 'a:=b';` / `END_VAR` declares `("s", "STRING")`,
  so the harness line is `  s : STRING;`.
