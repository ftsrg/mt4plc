"""PLCverif exporter for formal verification: SCL normalization and the comparison harness.

Copied (plan §9.0) from the old tool, ``src/plcmutation/adapters/verif_exporter.py`` at the pin in
``docs/reference-pins.md``. Changes: ``export_scl_batch`` and ``export_comparison`` are gone (they
worked on the old XML ``FunctionBlock`` model, a dead branch per §9.0); files are written as UTF-8
with LF line endings (mt4plc writes no CR). Phase 5b (author, 2026-12-10; changes beyond §9.0):
rule 3 of the normalization refuses a whitespace-only type or value, and no longer cuts a value at
a ``;`` inside a string literal (HAR-B1, HAR-B2) or a comment (HAR-B3, code review). Phase 5b
simplifications (no behaviour change; equivalent mutants P12 to P14 of the phase 5 triage):
rules 1 and 2 and the interface pattern are written in lower case with an inline ``(?i)``, and the
type is cut with ``partition(":=")``. P12's lower-case
``"input"`` / ``"output"`` mutants are left as survivors (author, 2026-12-10: no pragma may hide a
killable mutant, and the ``XX`` mutants on the same literals are killable). The contract is
``docs/contracts/plcverif.harness.md``.
"""

from __future__ import annotations

import re
from pathlib import Path

from mt4plc.textfile import ENCODING


class VerifExporter:
    """
    Exports mutants in PLCverif format (.scl files).

    PLCverif is a formal verification tool for PLC code.
    This exporter generates Structured Control Language (.scl) files.
    """

    def export_comparison_sources(
        self,
        original_source: str,
        mutant_source: str,
        original_name: str,
        mutant_name: str,
        output_dir: str | Path,
    ) -> list[Path]:
        """Export a native CODESYS source pair and a comparison harness."""
        inputs = self._interface_variables(original_source, "INPUT")
        outputs = self._interface_variables(original_source, "OUTPUT")
        if not inputs and not outputs:
            raise ValueError(f"PLCverif comparison requires I/O declarations for {original_name}")

        destination = Path(output_dir)
        destination.mkdir(parents=True, exist_ok=True)
        original_path = destination / f"{original_name}.scl"
        mutant_path = destination / f"{mutant_name}.scl"
        harness_path = destination / "test.scl"
        _write(original_path, original_source.rstrip() + "\n")
        _write(mutant_path, mutant_source.rstrip() + "\n")

        input_declarations = "\n".join(f"  {name} : {data_type};" for name, data_type in inputs)
        local_declarations = "\n".join(
            f"  {name}_o, {name}_m : {data_type};" for name, data_type in outputs
        )
        calls = ", ".join(f"{name} := {name}" for name, _ in inputs)
        original_assignments = "\n".join(f"  {name}_o := original.{name};" for name, _ in outputs)
        mutant_assignments = "\n".join(f"  {name}_m := mutant.{name};" for name, _ in outputs)
        match = " AND ".join(f"({name}_o = {name}_m)" for name, _ in outputs) or "TRUE"
        _write(
            harness_path,
            "\n".join(
                (
                    "FUNCTION_BLOCK aggr",
                    "VAR_INPUT",
                    input_declarations,
                    "END_VAR",
                    "VAR_OUTPUT",
                    "  outputs_match : BOOL;",
                    "END_VAR",
                    "VAR",
                    f"  original : {original_name};",
                    f"  mutant : {mutant_name};",
                    local_declarations,
                    "END_VAR",
                    "BEGIN",
                    f"  original({calls});",
                    original_assignments,
                    f"  mutant({calls});",
                    mutant_assignments,
                    f"  outputs_match := {match};",
                    "END_FUNCTION_BLOCK",
                    "",
                )
            ),
        )
        return [original_path, mutant_path, harness_path]

    @staticmethod
    def normalize_plcverif_source(source: str) -> str:
        """Rewrite CODESYS calls unsupported by PLCverif's ST parser."""
        # Rules 1 and 2 (phase 5b): lower case with an inline (?i), as re.IGNORECASE before
        source = re.sub(
            r"(?i)\bbit_of_dword\(\s*([a-z_]\w*)\s*,\s*0\s*\)",
            r"((\1 AND DWORD#1) <> DWORD#0)",
            source,
        )
        source = re.sub(r"(?i)\bshr\(\s*([a-z_]\w*)\s*,\s*1\s*\)", r"(\1 / DWORD#2)", source)
        # Rule 3 (phase 5b, a change beyond §9.0; contract HAR-B1, HAR-B2, HAR-B3): the type and
        # the value each start with a character that is not whitespace; the type holds no quote;
        # the value ends at the first ";" outside a string literal ('...' or "...", $ escapes, one
        # line) and outside a comment ((* ... *) on one line, or // to the end of the line).
        string = r"'(?:\$[^\r\n]|[^'$\r\n])*'|\"(?:\$[^\r\n]|[^\"$\r\n])*\""
        comment = r"\(\*(?:[^*\r\n]|\*(?!\)))*\*\)|//[^\r\n]*+"  # "//": to the line end
        skipped = rf"{string}|{comment}|\((?!\*)|/(?!/)"  # a "(" or "/" that opens no comment
        return re.sub(
            r"(?m)^(\s*[A-Za-z_]\w*\s*:\s*[^\s;'\"][^;'\"\r\n]*?)\s*:=\s*"
            rf"(?:[^\s;'\"(/]|{skipped})(?:[^;'\"(/\r\n]|{skipped})*(;.*)$",
            r"\1\2",
            source,
        )

    @staticmethod
    def _interface_variables(source: str, section: str) -> list[tuple[str, str]]:
        match = re.search(
            rf"(?is)\bVAR_{section}\b(.*?)\bEND_VAR\b",
            source,
        )
        if match is None:
            return []
        return [
            (name, data_type.partition(":=")[0].strip())
            for name, data_type in re.findall(
                r"(?im)^\s*([a-z_]\w*)\s*:\s*([^;]+);",
                match.group(1),
            )
        ]


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding=ENCODING, newline="\n")
