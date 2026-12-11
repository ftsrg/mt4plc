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
- **This reader does not follow rule 3's HAR-B2** (checked against the code, phase 5b triage). A
  declaration ends at the first `;` after its `:`, inside a string literal or not. The type is
  the text before the first `:=` (HAR-T2), so a `;` inside an initial value does not change the
  type: `VAR_INPUT` / `  s : STRING := 'a;b';` / `  n : INT;` / `END_VAR` declares
  `("s", "STRING")` and `("n", "INT")`. The rest of the line after that first `;` (`b';`) is not
  read, as for any other line (the next declaration must start a line).
- The block ends at the first whole word `END_VAR`, inside a string literal or a comment too:
  `VAR_INPUT` / `  s : STRING := 'END_VAR';` / `  n : INT;` / `END_VAR` declares **no** input (the
  block text is `  s : STRING := '`, which has no `;`). **quirk (kept, copy-first)**; see TODO.md.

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
   - `<type>` ends before the `:=`, and `<value>` ends at the **first `;` outside a string
     literal and outside a comment** (phase 5b: HAR-B2, HAR-B3); neither may be empty or
     whitespace only (phase 5b: HAR-B1);
   - everything from that `;` to the end of the line (`<rest>`, e.g. a comment) is kept;
   - whitespace before `:=` is dropped with the value; the type keeps its own spacing.

   Assignments such as `x := 1;` are not changed (no `: <type>`), nor are lines without a `;`. A
   trailing `\r` (CRLF text) is part of `<rest>` and is kept.

   *Replaced in phase 5b:* the old tool cut a value at its first `;` even inside a string
   (`s : STRING := 'a;b';` became `s : STRING;b';`), and accepted a whitespace-only type or value
   (`x :  := 5;` became `x :  ;`). The exact rules now are clauses HAR-B1 to HAR-B3 below.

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
     (the type would start with the line break).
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

## Phase 5b changes

Author's decision of 2026-12-10 (checkpoint 3-5): rule 3's quirks (a) and (c) are fixed (HAR-B1,
HAR-B2; HAR-B3 followed from the code review of 2026-12-11); quirk (b)
(the whitespace around `:=` may span line breaks, and the declaration is then joined into one line)
is kept. These are changes beyond §9.0. Rules 1 and 2, `export_comparison_sources` and every other
part of rule 3 above are unchanged.

- **HAR-B1, a whitespace-only type or value is refused.** The type and the value each start with
  a character that is not whitespace (space, tab, CR, LF) and not `;`. A line whose type or value
  is empty or made only of whitespace is left unchanged:
  - unchanged: `x :  := 5;`, `x : := 5;`, `x : INT := ;`, `x : INT :=  ;`, and (as before)
    `x : INT :=;`, `x ::= 5;`, `x : INT :=\n;`, `x :\n:= 5;`;
  - still rewritten: `x : INT := 5;` becomes `x : INT;`; `x :INT:=5;` becomes `x :INT;`;
    `x : INT :=\n5;` becomes `x : INT;` (quirk (b), kept).
  - The type holds no `;` anywhere, not only at its start (nor a quote or a line break, see
    HAR-B2 and rule 3 above). A line whose text between the `:` and the `:=` has a `;` is left
    unchanged: `x : A;B := 5;` and `x : INT; y := 5;` stay as they are. (The value may hold `;`
    only inside string literals, HAR-B2, and comments, HAR-B3.)
- **HAR-B2, a `;` inside a string literal does not end the value.** The value is a sequence of
  string literals and other characters, and ends at the first `;` that is not inside a string
  literal. A string literal is `'...'` or `"..."` on one line; inside it, `$` followed by any
  character (other than a line break) is one escaped character, so `$'` does not close a `'...'`
  string and `$"` does not close a `"..."` string.
  - `s : STRING := 'a;b';` becomes `s : STRING;`.
  - `s : STRING := 'a;b'; // c;d` becomes `s : STRING; // c;d` (the rest starts at the `;` after
    the string).
  - `w : WSTRING := "a;b";` becomes `w : WSTRING;`.
  - `s : STRING := 'it$'s;x';` becomes `s : STRING;`.
  - A string that is not closed on its line makes the line unchanged:
    `s : STRING := 'abc;` and `s : STRING := 'a := b;` stay as they are. This holds wherever the
    unclosed quote starts in the value, also after other characters or after a closed string:
    `x : INT := 5 'a;`, `x : INT := 5 "a;`, `x : INT := 5 'a' 'b;` and `x : INT := 'a'b';`
    stay as they are. A closed string may follow other characters: `x : INT := 5 'a';` becomes
    `x : INT;`, and `x : INT := 5 'a'; // c` becomes `x : INT; // c`.
  - The type holds no quote character (`'` or `"`): a declaration whose text before `:=` has one
    is left unchanged.
  - Comments in the value are covered by HAR-B3. (Before HAR-B3, `x : INT := 5 (* ; *);` became
    `x : INT; *);`; that is replaced.)
- **HAR-B3, a `;` inside a comment does not end the value, and a quote inside a comment opens no
  string** (code review of phase 5b, 2026-12-11; a change beyond §9.0). The value is a sequence of
  string literals (HAR-B2), comments and other characters. A comment is `(* ... *)` closed on the
  same line, or `//` up to the end of the line. Inside a comment, `;`, `'` and `"` are plain
  characters. A `(` not followed by `*`, and a `/` not followed by `/`, are other characters.
  - `x : INT := 5 (* don't *);` becomes `x : INT;` (before HAR-B3 the quote made the line
    unchanged, and before phase 5b it became `x : INT;` too).
  - `x : INT := 5 (* a;b *);` becomes `x : INT;`.
  - `x : INT := 5 (* ; *);` becomes `x : INT;`.
  - `x : INT := (* c *) 5;` becomes `x : INT;` (a value may start with a comment).
  - `x : INT := 5 (* "q" *) + 1;` becomes `x : INT;`.
  - `x : INT := 5 / 2;` and `x : INT := (1 + 2) * 3;` become `x : INT;` (no comment).
  - A `(*` comment that is not closed on its line makes the line unchanged:
    `x : INT := 5 (* a;b` stays as it is.
  - A `//` comment runs to the end of the line, so a `;` after it is inside it: `x : INT := 5 // c;`
    stays as it is (no `;` ends the value).
  - A comment after the `;` is part of `<rest>` and is kept, as before: `x : INT := 5; // a;b`
    becomes `x : INT; // a;b`.
  - No R1–R6 source has a comment inside an initial value.

## Scope of the comparison (caller, phase 5b note)

This module compares the two FBs it is given; which sources go with them is the caller's
(`mt4plc.plcverif.sources`). For a mutant in a helper POU (`mutate_helpers`), the caller renames
every POU on a call path from the target FB to the helper, so the helper is judged on the target
**transitively**, through any number of calls. The CoUnit harness of the codesys platform reaches
only the helpers that the target calls directly. So PLCverif can report a counterexample for a
helper two calls deep that no CoUnit test of the target observes through a direct call. The
author keeps the transitive rule (2026-12-10): it is the FB's real behaviour.
