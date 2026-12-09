"""CODESYS 4 command-line validation.

Copied (plan §9.0, copy-first) from the old tool, ``adapters/codesys4_cli.py`` at the commit pinned
in ``docs/reference-pins.md``. Changes: imports; mutant ids are mt4plc's deterministic ids
(``m_`` plus 8 hex digits, plan §3.5), found in object names ``<POU>_Mut_<id>``. Fix (phase 4
clean-room finding): the log is written with LF line endings (it was CRLF under Windows text
defaults; mt4plc writes no CR, phase 1).
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from mt4plc.platforms.codesys.layout import to_extended_path, to_normal_path

_DIAGNOSTIC = re.compile(
    r"(?im)^(?P<message>[^\r\n]*\b(?P<severity>error|fatal|warning)\b[^\r\n]*)$"
)
_MUTANT_ID = re.compile(
    r"(?i)Mut_m_[0-9a-f]{8}(?![0-9a-f])"
)
_ERROR_MESSAGE = re.compile(
    r"(?i)\b(error|fatal|expected|not defined|unknown|invalid|failed)\b"
)


class Codesys4CliError(RuntimeError):
    """Raised when the CODESYS 4 CLI cannot be started or used."""


@dataclass(frozen=True)
class Codesys4ValidationResult:
    """Complete result of one CODESYS 4 application compilation."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    diagnostics: tuple[str, ...]
    log_path: Path


def classify_mutant_build_errors(
    output: str,
) -> tuple[set[str], tuple[str, ...]]:
    """Map compiler error blocks to mutant ids where the path is explicit.

    CODESYS wraps long Windows paths over multiple lines, so each error block
    is collected until the next severity diagnostic before extracting IDs.
    """
    mapped: set[str] = set()
    unmapped: list[str] = []
    block: list[str] = []

    def finish() -> None:
        if not block:
            return
        text = "\n".join(block)
        ids = {
            match.group(0)[4:].lower()
            for match in _MUTANT_ID.finditer(
                re.sub(r"\s+", "", text)
            )
        }
        if ids:
            mapped.update(ids)
        else:
            unmapped.append(block[0].strip())

    for line in output.splitlines():
        if "error will be reported in future versions" in line.lower():
            continue
        if re.match(r"(?i)^\s*(compile complete|build complete|compilation failed)", line):
            finish()
            block = []
            continue
        if _ERROR_MESSAGE.search(line):
            finish()
            block = [line]
        elif block:
            block.append(line)
    finish()
    return mapped, tuple(unmapped)


class Codesys4Cli:
    """Run CODESYS 4 CLI validation with retained diagnostics."""

    def __init__(self, binary_path: str | Path, timeout_seconds: int = 300):
        self.binary_path = Path(binary_path)
        self.timeout_seconds = timeout_seconds

    def compile(
        self,
        application_path: str | Path,
        target_path: str | Path,
        log_path: str | Path,
        extra_args: Sequence[str] = (),
    ) -> Codesys4ValidationResult:
        """Compile an application and retain complete process output.

        A non-zero exit code and error/fatal diagnostics both fail validation.
        Warnings remain visible in the result and log but do not fail it.
        """

        application = to_extended_path(application_path)
        target = to_extended_path(target_path)
        log_file = to_extended_path(log_path)
        if not self.binary_path.is_file():
            raise Codesys4CliError(f"CODESYS 4 CLI not found: {self.binary_path}")
        if not application.is_dir():
            raise Codesys4CliError(
                f"CODESYS 4 application directory not found: {application}"
            )
        target.mkdir(parents=True, exist_ok=True)
        log_file.parent.mkdir(parents=True, exist_ok=True)

        command = [
            str(self.binary_path),
            "bootapp",
            "compile",
            str(to_normal_path(application)),
            str(to_normal_path(target)),
            *extra_args,
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Codesys4CliError(
                f"CODESYS 4 CLI compilation failed to complete: {error}"
            ) from error

        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        combined = stdout + ("\n" if stdout and stderr else "") + stderr
        diagnostics = tuple(
            match.group("message").strip() for match in _DIAGNOSTIC.finditer(combined)
        )
        has_error = any(
            match.group("severity").lower() in {"error", "fatal"}
            and "error will be reported in future versions" not in match.group("message").lower()
            for match in _DIAGNOSTIC.finditer(combined)
        )
        if re.search(r"Build complete -- 0 errors\b", combined, re.IGNORECASE):
            has_error = False
        success = completed.returncode == 0 and not has_error
        log_file.write_text(
            "\n".join(
                (
                    "Command: " + subprocess.list2cmdline(command),
                    f"Exit code: {completed.returncode}",
                    "",
                    "STDOUT",
                    stdout,
                    "",
                    "STDERR",
                    stderr,
                )
            ),
            encoding="utf-8", newline="\n",
        )
        return Codesys4ValidationResult(
            success=success,
            exit_code=completed.returncode,
            stdout=stdout,
            stderr=stderr,
            diagnostics=diagnostics,
            log_path=log_file,
        )
