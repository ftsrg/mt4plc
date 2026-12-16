"""
CODESYS 3.5 Script Engine jobs: the three templates, their filling code and the headless runner.

Copied (plan §9.0, copy-first) from the old tool at the commit pinned in
``docs/reference-pins.md``:

* ``adapters/script_builder.py``: ``ScriptBuilder`` with the three builders used by the CODESYS 4
  flow (``build_materialize_project_script``, ``build_validate_build_script``,
  ``build_run_campaign_script``) and the template helpers; the builders of the dead XML /
  legacy ``.project`` flow are not copied;
* ``adapters/codesys_adapter.py``: ``Codesys35Adapter._run_script``, ``validate_project_build``,
  ``run_campaign_in_project`` and ``CodesysCampaignResultMissing``; the XML import/export and the
  per-object update methods (legacy ``.project`` flow) are not copied.

Changes beyond imports and names (listed in the phase 4 report):

* credentials (plan §3.1): the job reads the PLC user and password from the environment of the
  CODESYS child process (``MT4PLC_CODESYS_USER`` / ``MT4PLC_CODESYS_PASSWORD``), never from the
  script text or a credentials file; ``_run_script`` takes ``env`` for the child process and
  redacts the secrets from every message it raises;
* approved change (TODO.md, 2026-12-07): when the job does not finish in time, or the IDE host
  lingers after the job, only the process tree mt4plc started is killed (``taskkill /T /PID``;
  the command runs through ``cmd /c`` because of ``shell=True``, so ``Popen.kill`` alone would
  leave CODESYS.exe running);
* ``print`` goes to ``on_log``; the gateway and device have no defaults (``[codesys]`` config);
* ``build_validate_build_script`` takes ``inventory_path`` (the check record's inventory);
* ``run_campaign_in_project`` returns the outcomes without the baseline check
  (``check_baseline=False``): the runner checks the baseline per target (plan §3.3a);
* fix (phase 4 clean-room finding): the placeholders of a template are substituted in one pass,
  so a value containing a placeholder name (for example ``__OBJECTS__`` in a POU comment) is
  not substituted again (the old code replaced them one after another, which broke the script);
* the temporary job script is written with LF line endings (phase 4 clean-room review);
* fix (phase 4 clean-room finding): ``_run_script`` reads the process's stdout and stderr while
  it waits for the marker (``_Drain``). The old code read them only at the end, so a process
  that wrote more than a pipe holds blocked and the run waited for the whole timeout;
* fix (phase 4 clean-room finding): ``build_run_campaign_script`` refuses an empty project path
  like the other required paths.
* fix (phase 4 mutation-triage finding, contract S-T6): ``_Drain`` reads what each pipe holds
  (``read1``) instead of waiting for 8192 characters, and ``collect`` does not close a pipe whose
  reader is still blocked. Before, a grandchild that kept a pipe open made ``collect`` wait until
  it exited, and the output read so far was lost.
* phase 4b (author decision 2026-12-10, ``run --timeout``): ``build_run_campaign_script`` and
  ``run_campaign_in_project`` take ``run_seconds`` (default ``DEFAULT_RUN_SECONDS``, 60: the old
  fixed loop), which the run template's test loop uses (``__RUN_SECONDS__``); ``_run_script``
  takes ``timeout_seconds``, and ``run_campaign_in_project`` gives a run longer than the default
  that much more than ``SCRIPT_TIMEOUT_SECONDS`` (and calls ``_run_script`` as before otherwise).
  Contract clauses S-4b1 to S-4b4.
* fix (checkpoint 6 triage finding, author 2026-12-12, contract S-U10): each ``_Drain`` reader
  closes its stream when it ends (``finally``), and ``collect`` no longer closes streams. Before,
  a stream whose reader outlived ``collect`` (a grandchild held the pipe) was left unclosed, and
  its ``ResourceWarning`` fired later in unrelated code (under ``filterwarnings = error``: in an
  unrelated test).
"""

import codecs
import functools
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO, cast

from mt4plc.config.env import redact
from mt4plc.platforms.codesys.layout import to_normal_path
from mt4plc.platforms.codesys.results import CoUnitResultParser, MutantStatus
from mt4plc.textfile import ENCODING

RUNTIME_RESULT_PATH = "PlcLogic/coUnit_xunit_testresults.xml"
DEFAULT_RUN_SECONDS = 60  # phase 4b: how long the run job lets the tests run by default
USER_VARIABLE = "MT4PLC_CODESYS_USER"
PASSWORD_VARIABLE = "MT4PLC_CODESYS_PASSWORD"  # pragma: allowlist secret - a variable name


def _ignore(message: str) -> None:
    del message


class CodesysCampaignResultMissing(RuntimeError):
    """Raised when a campaign produces no fresh CoUnit result report."""


class ScriptBuilder:
    """
    Builds Python automation scripts for CODESYS IDE.

    CODESYS can be automated via Python scripts that control
    the IDE programmatically.
    """

    _TEMPLATE_DIR = Path(__file__).with_name("templates")
    COUNIT_XUNIT_BUFFER_SIZE = 2 * 1024 * 1024

    def _load_template(self, template_name: str) -> str:
        """Load a script template from the adapters/templates folder."""
        template_path = self._TEMPLATE_DIR / template_name
        return template_path.read_text(encoding=ENCODING)

    def _render_template(self, template_name: str, replacements: dict[str, str]) -> str:
        """Render a template by replacing placeholder markers with concrete values."""
        script = self._load_template(template_name)
        # One pass: a value that contains a placeholder name is not substituted again.
        markers = re.compile(
            "|".join(re.escape(key) for key in sorted(replacements, key=len, reverse=True))
        )
        return markers.sub(lambda match: replacements[match.group(0)], script)

    def build_run_campaign_script(
        self,
        proj_path: str,
        harnesses: list[object],
        gateway_name: str,
        device_address: str,
        result_path: str = "coUnit_xunit_testresults.xml",
        with_credentials: bool = True,
        remote_result_path: str = RUNTIME_RESULT_PATH,
        messages_path: str | None = None,
        run_seconds: int = DEFAULT_RUN_SECONDS,
    ) -> str:
        """
        Build script to compile, download, and run mutation tests.

        The tests run for ``run_seconds`` (a positive whole number; phase 4b, ``run --timeout``).

        Args:
            proj_path: Path to the .project file
            harnesses: Test harness function blocks

        Returns:
            Python script as string
        """
        if not proj_path:
            raise ValueError("A project path is required")
        if not result_path:
            raise ValueError("A result path is required")
        if not remote_result_path:
            raise ValueError("A remote result path is required")
        if isinstance(run_seconds, bool) or not isinstance(run_seconds, int) or run_seconds < 1:
            raise ValueError(
                f"The run time must be a positive whole number of seconds: {run_seconds!r}"
            )

        harness_names = []
        for harness in harnesses:
            name = harness if isinstance(harness, str) else getattr(harness, "name", None)
            if name is None and hasattr(harness, "get_name"):
                name = harness.get_name()
            if not name:
                raise ValueError("Each campaign harness must provide a name")
            harness_names.append(str(name))

        credentials_block = ""
        if with_credentials:
            credentials_block = (
                "online.set_specific_credentials(\n"
                "    online_device.device,\n"
                f"    os.environ[{USER_VARIABLE!r}],\n"
                f"    os.environ.get({PASSWORD_VARIABLE!r}),\n"
                ")\n"
            )

        return self._render_template(
            "run_campaign_script.py.tmpl",
            {
                "__PROJECT_PATH__": repr(proj_path),
                "__RESULT_PATH__": repr(result_path),
                "__REMOTE_RESULT_PATH__": repr(remote_result_path),
                "__HARNESSES__": repr(harness_names),
                "__GATEWAY_NAME__": repr(gateway_name),
                "__DEVICE_ADDRESS__": repr(device_address),
                "__MESSAGES_PATH__": repr(messages_path or (result_path + ".codesys.log")),
                "__PHASE_PATH__": repr(
                    (messages_path or (result_path + ".codesys.log")) + ".phase"
                ),
                "__CREDENTIALS_BLOCK__": credentials_block,
                "__RUN_SECONDS__": repr(run_seconds),
            },
        )

    def build_validate_build_script(
        self,
        proj_path: str,
        messages_path: str,
        inventory_path: str,
    ) -> str:
        """Build a standalone CODESYS 3.5 application build-validation script."""
        if not proj_path:
            raise ValueError("A project path is required")
        if not messages_path:
            raise ValueError("A messages path is required")
        if not inventory_path:
            raise ValueError("An inventory path is required")
        return self._render_template(
            "validate_build_script.py.tmpl",
            {
                "__PROJECT_PATH__": repr(proj_path),
                "__MESSAGES_PATH__": repr(messages_path),
                "__INVENTORY_PATH__": repr(inventory_path),
            },
        )

    def build_materialize_project_script(
        self,
        project_path: str,
        conversion_log_path: str,
        device_name: str | None,
        device_type: int | None,
        device_id: str | None,
        device_version: str | None,
        library_ids: Sequence[str],
        library_placeholders: Sequence[tuple[str, str]],
        task_groups: Sequence[object],
        objects: Sequence[object],
    ) -> str:
        """Build one Script Engine pass that creates and populates CODESYS objects."""
        if not project_path:
            raise ValueError("A project path is required")
        if not conversion_log_path:
            raise ValueError("A conversion log path is required")
        payload = []
        for obj in objects:
            payload.append(
                {
                    "name": obj.source.object_name,  # type: ignore[attr-defined]
                    "kind": obj.source.object_kind,  # type: ignore[attr-defined]
                    "parent": obj.source.parent_object_name,  # type: ignore[attr-defined]
                    "folder": list(obj.source.folder_path),  # type: ignore[attr-defined]
                    "declaration": obj.declaration,  # type: ignore[attr-defined]
                    "implementation": obj.implementation,  # type: ignore[attr-defined]
                    "base_type": obj.base_type,  # type: ignore[attr-defined]
                    "return_type": obj.return_type,  # type: ignore[attr-defined]
                    "accessors": [
                        {
                            "name": accessor.name,
                            "declaration": accessor.declaration,
                            "implementation": accessor.implementation,
                        }
                        for accessor in obj.accessors  # type: ignore[attr-defined]
                    ],
                }
            )
        return self._render_template(
            "materialize_project_script.py.tmpl",
            {
                "__PROJECT_PATH__": repr(project_path),
                "__CONVERSION_LOG_PATH__": repr(conversion_log_path),
                "__DEVICE_NAME__": repr(device_name),
                "__DEVICE_TYPE__": repr(device_type),
                "__DEVICE_ID__": repr(device_id),
                "__DEVICE_VERSION__": repr(device_version),
                "__LIBRARY_IDS__": repr(list(library_ids)),
                "__LIBRARY_PLACEHOLDERS__": repr(list(library_placeholders)),
                "__TASK_GROUPS__": repr(list(task_groups)),
                "__OBJECTS__": repr(payload),
                "__COUNIT_XUNIT_BUFFER_SIZE__": repr(str(self.COUNIT_XUNIT_BUFFER_SIZE)),
            },
        )


class _Drain:
    """Read a process's stdout and stderr while it runs, so that a full pipe never blocks it."""

    JOIN_SECONDS = 30.0

    def __init__(self, process: "subprocess.Popen[str]") -> None:
        self.process = process
        self.out: list[str] = []
        self.err: list[str] = []
        self.readers = [
            threading.Thread(target=self._read, args=(stream, sink), daemon=True)
            for stream, sink in ((process.stdout, self.out), (process.stderr, self.err))
            if stream is not None
        ]
        for reader in self.readers:
            reader.start()

    @staticmethod
    def _read(stream: IO[str], sink: list[str]) -> None:
        # Read what the pipe holds (read1), not a full 8192 characters, so that the output
        # written so far is collected even while a grandchild keeps the pipe open. The decoder
        # keeps the text stream's encoding, its strict errors (Popen's default) and its universal
        # newlines.
        text = cast(io.TextIOWrapper, stream)
        pipe = cast(io.BufferedReader, text.buffer)
        decoder = io.IncrementalNewlineDecoder(
            codecs.getincrementaldecoder(text.encoding)(), translate=True
        )
        try:
            for data in iter(lambda: pipe.read1(8192), b""):
                sink.append(decoder.decode(data))
            sink.append(decoder.decode(b"", final=True))
        finally:
            # The reader closes its stream when it ends, also when that is long after `collect`
            # gave up on it (a grandchild held the pipe): a stream left to the garbage collector
            # raises a ResourceWarning in whatever code runs at that moment.
            stream.close()

    def collect(self) -> tuple[str, str]:
        """Wait for the process and the readers; the output read so far."""
        self.process.wait()
        # A reader still blocked in read() (a grandchild holds the pipe) is not waited for
        # longer: it closes its stream itself when the pipe ends.
        for reader in self.readers:
            reader.join(self.JOIN_SECONDS)
        return "".join(self.out), "".join(self.err)


def _kill_tree(process: "subprocess.Popen[str]") -> None:
    """Kill ``process`` and the processes it started (the CODESYS.exe under ``cmd /c``)."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    if process.poll() is None:
        process.kill()


class Codesys35Adapter:
    """
    Adapter for CODESYS 3.5 IDE automation.

    Handles:
    - Build validation of a materialized project
    - Campaign execution (compile, download, run, collect results)
    """

    SCRIPT_TIMEOUT_SECONDS = 900
    _SUCCESSFUL_BUILD = re.compile(r"(?i)\b(?:Build|Compile) complete -- 0 errors\b")
    _BUILD_ERROR = re.compile(r"(?im)^\s*Build: (?:Error|Fatal):")

    def __init__(
        self,
        binary_path: str,
        env: Mapping[str, str] | None = None,
        secrets: Sequence[str] = (),
        on_log: Callable[[str], None] = _ignore,
    ):
        self.binary_path = binary_path
        self.script_builder = ScriptBuilder()
        self.result_parser = CoUnitResultParser()
        self.env = dict(env) if env is not None else None
        self.secrets = tuple(secrets)
        self.on_log = on_log

    def _run_script(
        self,
        project_path: str,
        script_content: str,
        script_args: list[str] | None = None,
        profile_name: str | None = None,
        extra_args: list[str] | None = None,
        step_name: str = "script",
        timeout_seconds: float | None = None,
    ) -> "subprocess.CompletedProcess[str]":
        """Execute one generated CODESYS Python script for a project.

        ``timeout_seconds`` bounds the script (``SCRIPT_TIMEOUT_SECONDS`` when ``None``).
        """
        limit = self.SCRIPT_TIMEOUT_SECONDS if timeout_seconds is None else timeout_seconds
        safe_step_name = (
            "".join(
                character if character.isalnum() or character in ("_", "-") else "_"
                for character in step_name
            ).strip("_")
            or "script"
        )
        fd, script_file = tempfile.mkstemp(
            prefix=f"mt4plc_codesys_{safe_step_name}__",
            suffix=".py",
        )
        os.close(fd)
        marker_fd, marker_file = tempfile.mkstemp(prefix="mt4plc_codesys_done_", suffix=".marker")
        os.close(marker_fd)
        os.remove(marker_file)
        error_fd, error_file = tempfile.mkstemp(prefix="mt4plc_codesys_error_", suffix=".log")
        os.close(error_fd)
        os.remove(error_file)

        try:
            error_hook = (
                f"__plcmutation_error_path = {error_file!r}\n"
                "def _plcmutation_report_error(error):\n"
                "    with open(__plcmutation_error_path, 'w') as error_log:\n"
                "        error_log.write(traceback.format_exc())\n"
            )
            script_content = "import traceback\n" + error_hook + script_content
            script_content = script_content.replace(
                "except Exception:\n    exit_code = 1",
                "except Exception as error:\n"
                "    _plcmutation_report_error(error)\n"
                "    exit_code = 1",
            )
            completion_marker = (
                f"with open({marker_file!r}, 'w') as marker:\n    marker.write(str(code))\n"
            )
            completion_marker_zero = (
                f"with open({marker_file!r}, 'w') as marker:\n    marker.write('0')\n"
            )
            completion_marker_one = (
                f"with open({marker_file!r}, 'w') as marker:\n    marker.write('1')\n"
            )
            script_content = script_content.replace(
                "    system.exit(code)",
                "    "
                + completion_marker.replace("\n", "\n    ").rstrip()
                + "\n    system.exit(code)",
            )
            script_content = script_content.replace(
                "system.exit(0)",
                completion_marker_zero + "system.exit(0)",
            )
            script_content = script_content.replace(
                "    system.exit(1)",
                "    "
                + completion_marker_one.replace("\n", "\n    ").rstrip()
                + "\n    system.exit(1)",
            )
            first_lines = script_content.splitlines()[:2]
            if not any("coding" in line and "utf-8" in line for line in first_lines):
                script_content = "# -*- coding: utf-8 -*-\n" + script_content
            with open(script_file, "w", encoding=ENCODING, newline="\n") as handle:
                handle.write(script_content)

            effective_extra_args = list(extra_args or [])
            if "--noUI" not in effective_extra_args:
                effective_extra_args.append("--noUI")

            if profile_name is None:
                profiles_dir = Path(self.binary_path).resolve().parent.parent / "Profiles"
                profiles = list(profiles_dir.glob("*.profile.xml"))
                if len(profiles) == 1:
                    profile_name = profiles[0].stem.removesuffix(".profile")
                else:
                    raise RuntimeError(
                        "Headless CODESYS execution requires an explicit profile "
                        "when it cannot identify a unique installed profile"
                    )

            cmd = [
                self.binary_path,
            ]

            if profile_name:
                cmd.extend(["--profile", profile_name])

            cmd.extend(
                [
                    f"--project={to_normal_path(project_path)}",
                    f"--runscript={to_normal_path(script_file)}",
                ]
            )

            if script_args:
                cmd.extend(["--scriptargs", json.dumps(script_args)])

            if effective_extra_args:
                cmd.extend(effective_extra_args)

            try:
                self.on_log("Executing: " + subprocess.list2cmdline(cmd))
                headless = "--noUI" in effective_extra_args
                command: str | list[str] = subprocess.list2cmdline(cmd) if headless else cmd
                if headless and profile_name:
                    assert isinstance(command, str)
                    command = command.replace(
                        subprocess.list2cmdline(["--profile", profile_name]),
                        f'--profile="{profile_name}"',
                    )
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    shell=headless,
                    env=self.env,
                )
                drain = _Drain(process)
                deadline = time.monotonic() + limit
                while not os.path.isfile(marker_file):
                    return_code = process.poll()
                    if return_code is not None:
                        stdout, stderr = drain.collect()
                        if return_code != 0:
                            if os.path.isfile(error_file):
                                stderr += "\nCODESYS script traceback:\n" + Path(
                                    error_file
                                ).read_text(encoding=ENCODING, errors="replace")
                            raise subprocess.CalledProcessError(
                                return_code,
                                command,
                                output=stdout,
                                stderr=stderr,
                            )
                        return subprocess.CompletedProcess(command, return_code, stdout, stderr)
                    if time.monotonic() >= deadline:
                        _kill_tree(process)
                        stdout, stderr = drain.collect()
                        if os.path.isfile(error_file):
                            stderr += "\nCODESYS script traceback:\n" + Path(error_file).read_text(
                                encoding=ENCODING, errors="replace"
                            )
                        raise RuntimeError(
                            "CODESYS script did not signal completion within "
                            f"{limit} seconds.\n"
                            + redact(f"CODESYS output:\n{stdout}\n{stderr}", self.secrets)
                        )
                    time.sleep(0.25)

                # system.exit() ends the script engine but may leave the IDE
                # host alive. Terminate only the process started for this run.
                if process.poll() is None:
                    _kill_tree(process)
                stdout, stderr = drain.collect()
                marker_code = Path(marker_file).read_text(encoding=ENCODING).strip()
                return_code = int(marker_code or "0")
                if return_code != 0:
                    script_error = ""
                    if os.path.isfile(error_file):
                        script_error = (
                            Path(error_file).read_text(encoding=ENCODING, errors="replace").strip()
                        )
                    if script_error:
                        stderr = f"{stderr}\nCODESYS script traceback:\n{script_error}"
                    raise subprocess.CalledProcessError(
                        return_code, command, output=stdout, stderr=stderr
                    )
                return subprocess.CompletedProcess(command, return_code, stdout, stderr)
            except subprocess.CalledProcessError as error:
                details = "\n".join(part for part in (error.stdout, error.stderr) if part)
                message = f"CODESYS script failed with exit code {error.returncode}."
                if details:
                    message += f"\nCODESYS output:\n{details}"
                raise RuntimeError(redact(message, self.secrets)) from None
        finally:
            try:
                os.remove(script_file)
            except OSError:
                pass
            try:
                os.remove(marker_file)
            except OSError:
                pass
            try:
                os.remove(error_file)
            except OSError:
                pass

    def validate_project_build(
        self,
        project_path: str,
        messages_path: str,
        inventory_path: str,
    ) -> None:
        """Build a CODESYS 3.5 project and persist the complete message log."""
        project_path = str(to_normal_path(project_path))
        messages_path = str(to_normal_path(messages_path))
        inventory_path = str(to_normal_path(inventory_path))
        script = self.script_builder.build_validate_build_script(
            proj_path=project_path,
            messages_path=messages_path,
            inventory_path=inventory_path,
        )
        try:
            self._run_script(
                project_path=project_path,
                script_content=script,
                step_name="validate_build",
            )
        except RuntimeError as error:
            details = str(error)
            if (
                "build produced no completion messages" not in details
                or not self._SUCCESSFUL_BUILD.search(details)
                or self._BUILD_ERROR.search(details)
            ):
                raise
            with open(messages_path, "a", encoding=ENCODING) as message_file:
                message_file.write(
                    "\nCODESYS PROCESS OUTPUT\n" + details + "\n"
                    "\nBUILD RESULT\n"
                    "PASSED\n"
                    "Compiler output confirmed 0 errors; "
                    "the headless Script Engine did not expose build messages.\n"
                )
        if not os.path.isfile(messages_path):
            raise FileNotFoundError(
                f"CODESYS build validation did not produce message log: {messages_path}"
            )

    def run_campaign_in_project(
        self,
        project_path: str,
        harnesses: list[object],
        gateway_name: str,
        device_address: str,
        result_path: str,
        with_credentials: bool = True,
        remote_result_path: str = RUNTIME_RESULT_PATH,
        profile_name: str | None = None,
        extra_args: list[str] | None = None,
        messages_path: str | None = None,
        run_seconds: int = DEFAULT_RUN_SECONDS,
    ) -> dict[tuple[str, int], MutantStatus]:
        """
        Execute mutation testing campaign in CODESYS.

        This:
        1. Compiles the project
        2. Downloads to SoftPLC
        3. Runs the tests
        4. Collects results
        5. Parses test outcomes

        Args:
            project_path: Path to .project file
            harnesses: Test harness FBs

        Returns:
            Dictionary mapping (mutant id, target) to MutantStatus
        """
        project_path = str(to_normal_path(project_path))
        result_path = str(to_normal_path(result_path))
        if messages_path is not None:
            messages_path = str(to_normal_path(messages_path))
        if not os.path.isfile(project_path):
            raise FileNotFoundError(f"CODESYS project not found: {project_path}")
        if not harnesses:
            raise ValueError("No campaign harnesses supplied")

        result_file = Path(result_path)
        try:
            result_file.unlink()
        except FileNotFoundError:
            pass

        forward_slash_result = Path(result_path).resolve().as_posix()
        script = self.script_builder.build_run_campaign_script(
            proj_path=project_path,
            harnesses=harnesses,
            result_path=forward_slash_result,
            with_credentials=with_credentials,
            remote_result_path=remote_result_path,
            gateway_name=gateway_name,
            device_address=device_address,
            messages_path=messages_path,
            run_seconds=run_seconds,
        )
        # phase 4b: a run longer than the default gets that much more time; the call is
        # unchanged otherwise
        longer = run_seconds - DEFAULT_RUN_SECONDS
        run_script = self._run_script
        if longer > 0:
            run_script = functools.partial(
                self._run_script, timeout_seconds=self.SCRIPT_TIMEOUT_SECONDS + longer
            )
        run_script(
            project_path=project_path,
            script_content=script,
            profile_name=profile_name,
            extra_args=list(extra_args or []) + ["--noUI"],
            step_name="campaign",
        )
        if not result_file.is_file() or result_file.stat().st_size == 0:
            raise CodesysCampaignResultMissing(
                "CODESYS campaign produced no fresh CoUnit result report. "
                "The PLC report was deleted before execution; inspect the "
                "campaign log and runtime messages."
            )
        return self.result_parser.parse_xunit_statuses(result_path, check_baseline=False)
