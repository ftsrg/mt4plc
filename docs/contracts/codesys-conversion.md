# Contract: `mt4plc.platforms.codesys.conversion` (copied, plan §9.0)

Splits the text of one CODESYS 4 source file into the parts the CODESYS 3.5 Script Engine sets
separately: declaration, implementation, property accessors, alias base type, function return
type. Pure (no file access).

Source: the old tool, `adapters/codesys4_conversion.py` at the pinned commit. Changes: imports;
one fix after the clean-room review (`VAR_IN_OUT` ends the declaration, below).

## Interface

- `convert_source_file(source: Codesys4SourceFile, contents: str) -> Codesys35ObjectSource`
- `Codesys35ObjectSource` (frozen): `source`, `declaration`, `implementation`,
  `accessors: tuple[Codesys4AccessorSource, ...] = ()`, `base_type: str | None = None`,
  `return_type: str | None = None`; property `progress_name`: `"<parent>.<name>"` for a child
  object (its `source.parent_object_name` is set), else `"<name>"`.
- `Codesys4AccessorSource` (frozen): `name` (`"GET"` or `"SET"`), `declaration`, `implementation`.
- `Codesys4ConversionError` (a `Codesys4ProjectError`, so a `ValueError`).

`source` is a `layout.Codesys4SourceFile`; only `relative_path` (for messages), `declarations` and
`parent_object_name`/`object_name` (for `progress_name`) are used.

## Behaviour

The header is the first line starting (after spaces) with one of `TYPE`, `PROGRAM`,
`FUNCTION_BLOCK`, `FUNCTION`, `INTERFACE`, `METHOD`, `PROPERTY`, `PROPERTY_GET`, `PROPERTY_SET`
followed by whitespace and a name (case-insensitive). The whitespace may include line breaks: a
keyword and its name on separate lines (`FUNCTION_BLOCK` / `F`) form a header, which ends at the
end of the name's line. No header: `Codesys4ConversionError`. If `source.declarations` is
non-empty and its first kind differs from the header kind: error.

- **`TYPE` (alias):** `declaration` = the text from the header to the matching `END_TYPE` line
  (or to the end), stripped; it must match `TYPE <name> : <base> ; END_TYPE`, else error;
  `base_type` = `<base>` stripped; `implementation` = `""`. Quirk (kept, copy-first): `<base>`
  may be empty, so `TYPE T : ; END_TYPE` gives `base_type == ""` (no error here; the 3.5 job
  then fails on it).
- **`FUNCTION`:** `return_type` = the text after `:` on the header line, stripped; no `:` is an
  error. Then as for other POUs.
- **POUs, METHODs, INTERFACEs:** the body is the text between the header line and the first
  `END_<kind>` line of the header's own kind after it (or the end). `END_<other kind>` lines
  before it (e.g. an `END_METHOD` line inside a FUNCTION_BLOCK file) do not end the body and stay
  in it; text after the matching terminator is dropped. Example: `FUNCTION_BLOCK F` / `VAR` /
  `END_VAR` / `x := 1;` / `END_METHOD` / `y := 2;` / `END_FUNCTION_BLOCK` / `z;` gives
  implementation `"x := 1;\nEND_METHOD\ny := 2;"`. `declaration` = header line + the body up to the end of the last
  `VAR` section (a line starting with `VAR` or `VAR_<X>[_<Y>...]`, e.g. `VAR_INPUT`,
  `VAR_IN_OUT`, `VAR_TEMP`, `VAR_CONFIG`, up to its `END_VAR` line), stripped; `implementation`
  = the rest of the body, stripped. Without any VAR section the declaration is the header line
  alone. (Fixed after the clean-room review: `VAR_IN_OUT` was not recognised, so a trailing
  `VAR_IN_OUT` section went into the implementation.)
- **Properties, CODESYS 4 layout.** When the file contains at least one line
  `PROPERTY_GET <name> :` or `PROPERTY_SET <name> :` (start of line, case-insensitive; author
  decision 2026-12-07: both accessors in one `.prop.st` file, each closed by `END_PROPERTY`),
  each such line starts one accessor, in order. An accessor's text runs from the end of its header
  line to the next `PROPERTY_GET`/`PROPERTY_SET` line, or to the end of the file. Its
  `implementation` is that text with every `END_PROPERTY` line removed, stripped. Quirk (kept,
  copy-first; corrected after the second clean-room review): each `END_PROPERTY` line (with its
  own leading and trailing spaces) **together with the whitespace-only lines directly before and
  after it** becomes one empty line, i.e. the text before and the text after it are joined by
  exactly `\n\n`; the indentation of the next non-blank line is kept. So text between one
  accessor's `END_PROPERTY` and the next accessor header belongs to the first accessor's
  implementation: `P := 1;` / `END_PROPERTY` / `// c` gives `"P := 1;\n\n// c"`, and so do
  `P := 1;` / `END_PROPERTY` / `` / `// c` and `P := 1;` / `` / `END_PROPERTY` / `` / `` / `// c`;
  `P := 1;` / `  END_PROPERTY  ` / `    // c` gives `"P := 1;\n\n    // c"`. `name` = `GET`/`SET`,
  `declaration` = `PROPERTY <name> : <T>` where
  `<T>` is the text after the first `:` of the file's header line, stripped (the first accessor's
  type, for every accessor). The object's `declaration` is the first accessor's declaration;
  `implementation` is `""`. Quirk (kept, copy-first): if the file's header line has no `:` (e.g.
  `PROPERTY_GET P` followed later by `PROPERTY_SET P : INT`), this raises `IndexError`, not
  `Codesys4ConversionError`.
- **Properties, `PROPERTY <name> : <type>` header** (no `PROPERTY_GET/SET <name> :` line): the
  body runs from the header line to the first `END_PROPERTY` line (or the end). In it, a line
  that starts (after spaces, case-insensitive) with the word `GET` or `SET` starts a block, which
  runs to the next such line or the end of the body; text before the first `GET`/`SET` line is
  ignored. Each block gives one accessor: `name` = `GET`/`SET`, `declaration` = the block's first
  line, stripped, `implementation` = the rest, stripped. The object's `declaration` is the header
  line, stripped (`"PROPERTY P : INT"`), and its `implementation` is `""`.
- **Properties, other `PROPERTY_GET`/`PROPERTY_SET` headers** ("without that layout": the header
  has no `:` after the name, e.g. `PROPERTY_GET P`): one accessor named after the header kind,
  `declaration` = the header line, stripped; `implementation` = the text **after** the header line
  (the header line is not part of it) up to the first `END_PROPERTY` line (or the end),
  stripped. The object's `declaration` is the header line too, its `implementation` `""`.
  Example: `PROPERTY_GET P` / ` P := 1;` / `END_PROPERTY` gives one accessor
  `("GET", "PROPERTY_GET P", "P := 1;")`.
- No accessor at all: `Codesys4ConversionError`.

## Fixtures

- R6 (`tests/fixtures/reference/R6_handmade`): `FB_Valve.fb.st` (FB with VAR_INPUT / VAR_OUTPUT),
  `Fn_Clamp.fn.st` (FUNCTION ... : INT), `FB_Valve.fb.st^/Open.meth.st` (METHOD with VAR_INPUT
  and a body), `FB_Valve.fb.st^/IsOpen.prop.st` (`PROPERTY_GET IsOpen : BOOL` only),
  `PLC_PRG.prg.st` (PROGRAM).
- R1-R5 fixtures for single-FB projects; an `.alias` file is in the campaign projects (R-sets
  that have one) or can be written in `tmp_path`.
- The recorded `conversion.log` files of R1-R5 (`tests/fixtures/reference/RECORDED_OUTPUTS.md`
  section 2) list the objects the old tool produced from those sources.

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.

- **V-T1 (exact error texts).** `Codesys4ConversionError` messages, `<rel>` being
  `source.relative_path`: `Unable to identify a supported declaration in <rel>`; `Source metadata
  does not match declaration in <rel>` (e.g. `declarations` says `FUNCTION` and the header is
  `FUNCTION_BLOCK`); `Unable to identify alias base type in <rel>`; `Unable to identify function
  return type in <rel>`; `Property has no GET or SET accessor in <rel>`.
- **V-T2 (the source is kept).** Every result, of every kind (TYPE, FUNCTION, other POUs, both
  property layouts, a lone `PROPERTY_GET`), has `result.source is source`.
- **V-T3 (property type: after the first colon).** In the CODESYS 4 property layout, the type is
  everything after the **first** `:` of the header line: `PROPERTY_GET P : INT // unit: mm`
  gives the accessor declaration `PROPERTY P : INT // unit: mm`.
- **V-T4 (terminators before the header).** Only terminator lines **after** the header count: a
  block comment before the header that holds a line `END_FUNCTION_BLOCK` (`(*` /
  `END_FUNCTION_BLOCK` / `*)` / `FUNCTION_BLOCK F` / `VAR` / `END_VAR` / `x := 1;` /
  `END_FUNCTION_BLOCK`) does not cut the body: implementation `x := 1;`.

## Checkpoint 3 clean-up

Decided by the author on 2026-12-10 (TODO.md). **No behaviour change and no new clauses.** The code carries
`# pragma: no mutate` on equivalent mutants (case-insensitive regex patterns, one unreachable
`return 0`), each with a row in `docs/mutation-exclusions.md`. Clause V-U1: nothing in the
interface, the inputs, the outputs or the error cases above changes; the existing tests pass
unchanged.
