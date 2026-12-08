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

The file ends with a newline after `END_FUNCTION_BLOCK`. Two edge cases:

- If there are no outputs, `outputs_match := TRUE;` and the output-only lines are empty.
- If there are no inputs, the `VAR_INPUT` block has one empty line, and the calls are
  `original();` and `mutant();`.

The renaming of the mutant FB inside `mutant_source` is the caller's job.

## `normalize_plcverif_source`

This applies three regex rewrites, in order:

1. `BIT_OF_DWORD(<ident>, 0)` (case-insensitive, any spacing) becomes
   `((<ident> AND DWORD#1) <> DWORD#0)`. Other bit numbers are left alone.
2. `SHR(<ident>, 1)` (case-insensitive) becomes `(<ident> / DWORD#2)`. Other shift counts are left
   alone.
3. A declaration line `<ident> : <type> := <value>;<rest>` becomes `<ident> : <type>;<rest>`. The
   initial value is dropped and the rest of the line (such as a comment) is kept. Only lines where
   the identifier starts the line (after indentation) and the value contains no `;` or newline
   are changed. Assignments such as `x := 1;` are not changed, because they have no
   `: <type>`.

All other text is returned unchanged.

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
