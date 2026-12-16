"""PLCverif command-line execution and retained job results.

Copied (plan §9.0) from the old tool, ``src/plcmutation/adapters/plcverif_cli.py`` at the pin in
``docs/reference-pins.md``. Changes: the log file is written as UTF-8 with LF line endings
(mt4plc writes no CR, phase 1 follow-up). The contract is ``docs/contracts/plcverif.cli.md``.
Phase 5b: ``_text`` decodes with ``bytes.decode``'s default codec (UTF-8) instead of naming it
(no behaviour change; removes the equivalent mutants P5 of the phase 5 triage).
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from mt4plc.textfile import ENCODING


class PlcverifCliError(RuntimeError):
    """Raised when PLCverif cannot be started or completes unsuccessfully."""


@dataclass(frozen=True)
class PlcverifRunResult:
    """Complete result of one PLCverif job execution."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    command: tuple[str, ...]
    output_dir: Path


class PlcverifCli:
    """Run PLCverif with explicit, reproducible command-line arguments."""

    def __init__(self, binary_path: str | Path, timeout_seconds: int = 300):
        self.binary_path = Path(binary_path)
        self.timeout_seconds = timeout_seconds

    def build_command(
        self,
        *,
        job_id: str,
        source_files: Sequence[str | Path],
        output_dir: str | Path,
        backend: str = "nusmv",
        requirement: str = "pattern",
        nusmv_binary: str | Path | None = None,
        pattern_id: str = "pattern-invariant",
        pattern_params: str = "instance.outputs_match",
        entry_pou: str | None = None,
        nusmv_timeout: int = 60,
        extra_args: Sequence[str] = (),
    ) -> tuple[str, ...]:
        """Build a PLCverif command without invoking the external process."""
        if not job_id.strip():
            raise ValueError("PLCverif job ID must not be empty")
        if not source_files:
            raise ValueError("At least one PLCverif source file is required")
        if not backend.strip():
            raise ValueError("PLCverif backend must not be empty")
        if not requirement.strip():
            raise ValueError("PLCverif requirement must not be empty")
        if nusmv_timeout <= 0:
            raise ValueError("NuSMV timeout must be greater than zero")

        command: list[str] = [
            str(self.binary_path),
            f"-id={job_id}",
            "-job=verif",
            "-lf=step7",
            f"-job.backend={backend}",
            f"-job.req={requirement}",
            f"-output={Path(output_dir)}",
        ]
        source_values = ", ".join(str(Path(path)) for path in source_files)
        command.append(f"-sourcefiles={{{source_values}}}")
        if nusmv_binary is not None:
            command.append(f"-job.backend.binary_path={Path(nusmv_binary)}")
        command.append(f"-job.backend.timeout={nusmv_timeout}")
        if requirement == "pattern":
            command.extend(
                (
                    f"-job.req.pattern_id={pattern_id}",
                    f"-job.req.pattern_params.1={pattern_params}",
                )
            )
        if entry_pou is not None:
            command.append(f"-lf.entry={entry_pou}")
        command.append("-job.reporters={html}")
        command.extend(extra_args)
        return tuple(command)

    def run(
        self,
        *,
        job_id: str,
        source_files: Sequence[str | Path],
        output_dir: str | Path,
        backend: str = "nusmv",
        requirement: str = "pattern",
        nusmv_binary: str | Path | None = None,
        pattern_id: str = "pattern-invariant",
        pattern_params: str = "instance.outputs_match",
        entry_pou: str | None = None,
        nusmv_timeout: int = 60,
        extra_args: Sequence[str] = (),
        log_path: str | Path | None = None,
    ) -> PlcverifRunResult:
        """Execute a PLCverif verification job and retain its process output."""
        if not self.binary_path.is_file():
            raise PlcverifCliError(f"PLCverif CLI not found: {self.binary_path}")

        destination = Path(output_dir).expanduser().resolve()
        destination.mkdir(parents=True, exist_ok=True)
        command = self.build_command(
            job_id=job_id,
            source_files=source_files,
            output_dir=destination,
            backend=backend,
            requirement=requirement,
            nusmv_binary=nusmv_binary,
            pattern_id=pattern_id,
            pattern_params=pattern_params,
            entry_pou=entry_pou,
            nusmv_timeout=nusmv_timeout,
            extra_args=extra_args,
        )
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
        except subprocess.TimeoutExpired as error:
            if log_path is not None:
                log_file = Path(log_path)
                log_file.parent.mkdir(parents=True, exist_ok=True)
                log_file.write_text(
                    "\n".join(
                        (
                            "Command: " + subprocess.list2cmdline(command),
                            f"Timed out after {self.timeout_seconds} seconds",
                            "",
                            "STDOUT",
                            _text(error.stdout),
                            "",
                            "STDERR",
                            _text(error.stderr),
                        )
                    ),
                    encoding=ENCODING,
                    newline="\n",
                )
            raise PlcverifCliError(
                f"PLCverif job timed out after {self.timeout_seconds} seconds"
            ) from error
        except OSError as error:
            raise PlcverifCliError(f"Unable to start PLCverif CLI: {error}") from error

        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        if log_path is not None:
            log_file = Path(log_path)
            log_file.parent.mkdir(parents=True, exist_ok=True)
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
                encoding=ENCODING,
                newline="\n",
            )

        return PlcverifRunResult(
            success=completed.returncode == 0,
            exit_code=completed.returncode,
            stdout=stdout,
            stderr=stderr,
            command=command,
            output_dir=destination,
        )


def _text(value: str | bytes | None) -> str:
    """``TimeoutExpired.stdout`` / ``stderr`` as text (typed ``bytes`` even in text mode)."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode(errors="replace")  # UTF-8, the default codec
    return value
