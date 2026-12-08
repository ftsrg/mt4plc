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
- **POUs, METHODs, INTERFACEs:** the body is the text between the header line and the matching
  `END_<kind>` line (or the end). `declaration` = header line + the body up to the end of the last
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
  `implementation` is that text with the content of **every** `END_PROPERTY` line removed (the
  line break stays, so an empty line remains), stripped; so text between one accessor's
  `END_PROPERTY` and the next accessor header belongs to the first accessor's implementation
  (`P := 1;` / `END_PROPERTY` / `// c` gives `"P := 1;\n\n// c"`). `name` = `GET`/`SET`, `declaration` = `PROPERTY <name> : <T>` where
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
  line, stripped, `implementation` = the rest, stripped.
- **Properties, other `PROPERTY_GET`/`PROPERTY_SET` headers** ("without that layout": the header
  has no `:` after the name, e.g. `PROPERTY_GET P`): one accessor named after the header kind,
  `declaration` = the header line, `implementation` = the text from the header line to the first
  `END_PROPERTY` line (or the end), stripped.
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
