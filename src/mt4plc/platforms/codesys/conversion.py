"""CODESYS 4 source conversion contracts for CODESYS 3.5 materialization.

Copied (plan §9.0, copy-first) from the old tool, ``adapters/codesys4_conversion.py`` at the commit
pinned in ``docs/reference-pins.md``. Changes: imports; fix (phase 4 clean-room finding):
``VAR_IN_OUT`` (a section keyword with two ``_`` parts) ends the declaration like every other
``VAR`` section; the old pattern ``VAR(_X)?\\b`` missed it, so a trailing ``VAR_IN_OUT`` section
went into the implementation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mt4plc.platforms.codesys.layout import Codesys4ProjectError, Codesys4SourceFile

_HEADER = re.compile(
    r"(?ims)^\s*(TYPE|PROGRAM|FUNCTION_BLOCK|FUNCTION|INTERFACE|METHOD|PROPERTY"
    r"|PROPERTY_GET|PROPERTY_SET)\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)[^\r\n]*"
)
_TERMINATOR = re.compile(
    r"(?im)^\s*END_(TYPE|PROGRAM|FUNCTION_BLOCK|FUNCTION|INTERFACE|METHOD|PROPERTY)\s*;?\s*$"
)
_ACCESSOR = re.compile(
    r"(?ims)^\s*(GET|SET)\b[^\r\n]*(.*?)(?=^\s*(?:GET|SET)\b|\Z)"
)
_EXPLICIT_ACCESSOR = re.compile(
    r"(?ims)^\s*PROPERTY_(GET|SET)\s+([A-Za-z_][A-Za-z0-9_]*)\s*:"
    r"[^\r\n]*(.*?)(?=^\s*PROPERTY_(?:GET|SET)\b|\Z)"
)


class Codesys4ConversionError(Codesys4ProjectError):
    """Raised when a CODESYS 4 source cannot be mapped unambiguously."""


@dataclass(frozen=True)
class Codesys4AccessorSource:
    """One CODESYS 4 property accessor body."""

    name: str
    declaration: str
    implementation: str


@dataclass(frozen=True)
class Codesys35ObjectSource:
    """CODESYS 3.5 textual content derived from one CODESYS 4 source file."""

    source: Codesys4SourceFile
    declaration: str
    implementation: str
    accessors: tuple[Codesys4AccessorSource, ...] = ()
    base_type: str | None = None
    return_type: str | None = None

    @property
    def progress_name(self) -> str:
        if self.source.parent_object_name:
            return f"{self.source.parent_object_name}.{self.source.object_name}"
        return self.source.object_name


def convert_source_file(
    source: Codesys4SourceFile,
    contents: str,
) -> Codesys35ObjectSource:
    """Split one CODESYS 4 source file for documented Script Engine objects."""

    header = _HEADER.search(contents)
    if header is None:
        raise Codesys4ConversionError(
            f"Unable to identify a supported declaration in {source.relative_path}"
        )
    if header.group(1).upper() != source.declarations[0][0] if source.declarations else False:
        raise Codesys4ConversionError(
            f"Source metadata does not match declaration in {source.relative_path}"
        )

    kind = header.group(1).upper()
    if kind == "TYPE":
        terminator = _find_terminator(contents, kind, header.end())
        declaration = contents[
            header.start() : terminator.end() if terminator else len(contents)
        ].strip()
        base_type_match = re.search(
            r"(?is)^\s*TYPE\s+[A-Za-z_][A-Za-z0-9_]*\s*:\s*(.*?)\s*;\s*END_TYPE",  # pragma: no mutate - (?i): any case
            declaration,
        )
        if base_type_match is None:
            raise Codesys4ConversionError(
                f"Unable to identify alias base type in {source.relative_path}"
            )
        return Codesys35ObjectSource(
            source=source,
            declaration=declaration,
            implementation="",
            base_type=base_type_match.group(1).strip(),
        )
    return_type = None
    if kind == "FUNCTION":
        return_type_match = re.search(
            r"(?im)^\s*FUNCTION\s+[A-Za-z_][A-Za-z0-9_]*\s*:\s*([^\r\n]+)",  # pragma: no mutate - (?i): any case
            header.group(0),
        )
        if return_type_match is None:
            raise Codesys4ConversionError(
                f"Unable to identify function return type in {source.relative_path}"
            )
        return_type = return_type_match.group(1).strip()
    terminator = _find_terminator(
        contents,
        "PROPERTY" if kind in {"PROPERTY_GET", "PROPERTY_SET"} else kind,
        header.end(),
    )
    body_end = terminator.start() if terminator else len(contents)
    body_source = contents[header.end() : body_end]

    if kind in {"PROPERTY", "PROPERTY_GET", "PROPERTY_SET"}:
        explicit = list(_EXPLICIT_ACCESSOR.finditer(contents))
        if explicit:
            accessors = tuple(
                Codesys4AccessorSource(
                    name=match.group(1).upper(),
                    declaration=f"PROPERTY {match.group(2)} : "
                    f"{header.group(0).split(':', 1)[1].splitlines()[0].strip()}",
                    implementation=_strip_property_terminator(match.group(3)),
                )
                for match in explicit
            )
            declaration = accessors[0].declaration
            return Codesys35ObjectSource(
                source=source,
                declaration=declaration,
                implementation="",
                accessors=accessors,
            )
        if kind == "PROPERTY":
            accessors = tuple(
                _convert_accessor(match) for match in _ACCESSOR.finditer(body_source)
            )
            declaration = contents[header.start() : header.end()].strip()
        else:
            accessor_name = "GET" if kind.endswith("GET") else "SET"
            declaration = contents[header.start() : header.end()].strip()
            accessor_body = body_source.strip()
            accessors = (
                Codesys4AccessorSource(
                    name=accessor_name,
                    declaration=declaration,
                    implementation=accessor_body,
                ),
            )
        if not accessors:
            raise Codesys4ConversionError(
                f"Property has no GET or SET accessor in {source.relative_path}"
            )
        return Codesys35ObjectSource(
            source=source,
            declaration=declaration,
            implementation="",
            accessors=accessors,
        )

    declaration_end = _declaration_end(body_source)
    declaration = (contents[header.start() : header.end()] + body_source[:declaration_end]).strip()
    implementation = body_source[declaration_end:].strip()
    return Codesys35ObjectSource(
        source=source,
        declaration=declaration,
        implementation=implementation,
        return_type=return_type,
    )


def _find_terminator(contents: str, kind: str, start: int) -> re.Match[str] | None:
    for match in _TERMINATOR.finditer(contents, start):
        if match.group(1).upper() == kind:
            return match
    return None


def _declaration_end(body_source: str) -> int:
    var_blocks = list(
        re.finditer(
            r"(?ims)^\s*(?:VAR(?:_[A-Z]+)*|VAR_CONFIG)\b.*?^\s*END_VAR\b",  # pragma: no mutate - (?i): any case
            body_source,
        )
    )
    if var_blocks:
        return var_blocks[-1].end()
    return 0  # pragma: no mutate - the body starts with the header's line break, which strip() drops


def _convert_accessor(match: re.Match[str]) -> Codesys4AccessorSource:
    raw = match.group(0).strip()
    lines = raw.splitlines()
    declaration = lines[0].strip()
    implementation = "\n".join(lines[1:]).strip()
    return Codesys4AccessorSource(
        name=match.group(1).upper(),
        declaration=declaration,
        implementation=implementation,
    )


def _strip_property_terminator(body: str) -> str:
    return re.sub(
        r"(?im)^\s*END_PROPERTY\s*$",  # pragma: no mutate - (?i): any case
        "",
        body,
    ).strip()
