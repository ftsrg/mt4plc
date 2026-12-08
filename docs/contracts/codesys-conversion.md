# Contract: `mt4plc.platforms.codesys.conversion` (copied, plan §9.0)

Splits the text of one CODESYS 4 source file into the parts the CODESYS 3.5 Script Engine sets
separately: declaration, implementation, property accessors, alias base type, function return
type. Pure (no file access).

Source: the old tool, `adapters/codesys4_conversion.py` at the pinned commit. Changes: imports.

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
followed by a name (case-insensitive). No header: `Codesys4ConversionError`. If
`source.declarations` is non-empty and its first kind differs from the header kind: error.

- **`TYPE` (alias):** `declaration` = the text from the header to the matching `END_TYPE` line
  (or to the end), stripped; it must match `TYPE <name> : <base> ; END_TYPE`, else error;
  `base_type` = `<base>` stripped; `implementation` = `""`.
- **`FUNCTION`:** `return_type` = the text after `:` on the header line, stripped; no `:` is an
  error. Then as for other POUs.
- **POUs, METHODs, INTERFACEs:** the body is the text between the header line and the matching
  `END_<kind>` line (or the end). `declaration` = header line + the body up to the end of the last
  `VAR...`/`VAR_<X>`/`VAR_CONFIG` ... `END_VAR` section, stripped; `implementation` = the rest of
  the body, stripped. Without any VAR section the declaration is the header line alone.
- **Properties.** A file with `PROPERTY_GET <name> : <type>` / `PROPERTY_SET <name> : <type>`
  headers (CODESYS 4 layout, both accessors in one `.prop.st` file, each closed by
  `END_PROPERTY`; author decision 2026-12-07) gives one accessor per such header, in order:
  `name` = `GET`/`SET`, `declaration` = `PROPERTY <name> : <type of the first header>`,
  `implementation` = its body without the `END_PROPERTY` line, stripped. The object's
  `declaration` is the first accessor's declaration; `implementation` is `""`.
  A `PROPERTY <name> : <type>` header followed by `GET` / `SET` blocks gives one accessor per
  block (declaration = the block's first line, implementation = the rest). A file whose header is
  `PROPERTY_GET`/`PROPERTY_SET` without that layout gives one accessor with the header as
  declaration and the body as implementation. No accessor at all: error.

## Fixtures

- R6 (`tests/fixtures/reference/R6_handmade`): `FB_Valve.fb.st` (FB with VAR_INPUT / VAR_OUTPUT),
  `Fn_Clamp.fn.st` (FUNCTION ... : INT), `FB_Valve.fb.st^/Open.meth.st` (METHOD with VAR_INPUT
  and a body), `FB_Valve.fb.st^/IsOpen.prop.st` (`PROPERTY_GET IsOpen : BOOL` only),
  `PLC_PRG.prg.st` (PROGRAM).
- R1-R5 fixtures for single-FB projects; an `.alias` file is in the campaign projects (R-sets
  that have one) or can be written in `tmp_path`.
- The recorded `conversion.log` files of R1-R5 (`tests/fixtures/reference/RECORDED_OUTPUTS.md`
  section 2) list the objects the old tool produced from those sources.
