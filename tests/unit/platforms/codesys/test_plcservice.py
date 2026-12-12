"""Clean-room tests of ``mt4plc.platforms.codesys.plcservice``
(contract: docs/contracts/codesys-plcservice.md).

Nothing real is touched: ``subprocess.run`` is replaced by a fake service control manager
(``sc.exe``) and a fake systray binary, and ``time`` by a clock that only advances when the
code sleeps. The service is a small state machine driven by that clock, so the tests do not
depend on how many times the code asks for the status.
"""

from __future__ import annotations

import dataclasses
import inspect
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.errors import ToolFailure
from mt4plc.platforms.codesys import plcservice
from mt4plc.platforms.codesys.plcservice import PlcService

if TYPE_CHECKING:
    from collections.abc import Callable

NAME = "CODESYS Control Win V3"

STATE_CODES = {
    "STOPPED": 1,
    "START_PENDING": 2,
    "STOP_PENDING": 3,
    "RUNNING": 4,
    "PAUSED": 7,
}


def query_output(state: str) -> str:
    return (
        f"\nSERVICE_NAME: {NAME}\n"
        "        TYPE               : 10  WIN32_OWN_PROCESS  \n"
        f"        STATE              : {STATE_CODES.get(state, 5)}  {state} \n"
        "                                (STOPPABLE, NOT_PAUSABLE, ACCEPTS_SHUTDOWN)\n"
        "        WIN32_EXIT_CODE    : 0  (0x0)\n"
        "        SERVICE_EXIT_CODE  : 0  (0x0)\n"
        "        CHECKPOINT         : 0x0\n"
        "        WAIT_HINT          : 0x0\n"
    )


ACCESS_DENIED = "[SC] OpenService FAILED 5:\n\nAccess is denied.\n"


class World:
    """A fake machine: a clock, a service, ``sc.exe`` and the systray binary."""

    def __init__(self, state: str = "RUNNING") -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []
        self.calls: list[list[str]] = []
        self.state = state
        self.pending: list[tuple[float, str]] = []
        self.stop_delay = 0.0
        self.start_delay = 0.0
        self.sc_denied = False  # sc stop / start answer FAILED 5, exit 5
        self.sc_denied_exit0 = False  # ... but exit 0
        self.sc_fails_plain = False  # sc stop / start exit 1 without FAILED 5
        self.systray_stop_works = True
        self.systray_start_works = True
        self.systray_start_exit = (
            1  # observed: the systray's start: exits 1 although the service starts
        )
        self.query_output_override: str | None = None
        self.query_error: BaseException | None = None
        self.run_error: BaseException | None = None  # sc.exe stop / start cannot be started
        self.systray_run_error: BaseException | None = None  # the systray cannot be started

    # clock
    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now

    # service
    def current(self) -> str:
        due = [p for p in self.pending if p[0] <= self.now]
        for p in due:
            self.pending.remove(p)
            self.state = p[1]
        return self.state

    def begin_stop(self) -> None:
        if self.current() in ("RUNNING", "PAUSED"):
            if self.stop_delay > 0:
                self.state = "STOP_PENDING"
                self.pending.append((self.now + self.stop_delay, "STOPPED"))
            else:
                self.state = "STOPPED"

    def begin_start(self) -> bool:
        if self.current() != "STOPPED":
            return False
        if self.start_delay > 0:
            self.state = "START_PENDING"
            self.pending.append((self.now + self.start_delay, "RUNNING"))
        else:
            self.state = "RUNNING"
        return True

    # subprocess.run
    def run(self, args: Any, *positional: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        assert isinstance(args, (list, tuple)), "commands are run as argument lists"
        argv = [str(a) for a in args]
        self.calls.append(argv)
        tool = Path(argv[0]).name.lower()
        if tool == "sc.exe":
            code, out = self._sc(argv[1:])
        else:
            code, out = self._systray(argv[1:])
        if kwargs.get("check") and code != 0:
            raise subprocess.CalledProcessError(code, argv, out, "")
        text_mode = bool(
            kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding")
        )
        stdout: Any = out if text_mode else out.encode("utf-8")
        stderr: Any = "" if text_mode else b""
        return subprocess.CompletedProcess(argv, code, stdout, stderr)

    def _sc(self, rest: list[str]) -> tuple[int, str]:
        verb = rest[0]
        assert rest[1:] == [NAME], f"the service name is one argument: {rest}"
        if verb == "query":
            if self.query_error is not None:
                raise self.query_error
            if self.query_output_override is not None:
                return 0, self.query_output_override
            return 0, query_output(self.current())
        if self.run_error is not None:
            raise self.run_error
        if self.sc_denied:
            return 5, ACCESS_DENIED
        if self.sc_denied_exit0:
            return 0, ACCESS_DENIED
        if self.sc_fails_plain:
            return 1, "something else went wrong\n"
        if verb == "stop":
            self.begin_stop()
            return 0, query_output("STOP_PENDING")
        if verb == "start":
            if self.begin_start():
                return 0, query_output("START_PENDING")
            return (
                1056,
                "[SC] StartService FAILED 1056:\n\nAn instance of the service is already running.\n",  # noqa: E501
            )
        raise AssertionError(f"unexpected sc verb {verb}")

    def _systray(self, rest: list[str]) -> tuple[int, str]:
        if self.systray_run_error is not None:
            raise self.systray_run_error
        if rest == ["stop"]:
            if self.systray_stop_works:
                self.begin_stop()
            return 0, ""
        if rest == ["start:"]:
            if self.systray_start_works:
                self.begin_start()
            return self.systray_start_exit, ""
        raise AssertionError(f"unexpected systray arguments {rest}")

    # views
    def sc_verbs(self) -> list[str]:
        return [c[1] for c in self.calls if Path(c[0]).name.lower() == "sc.exe" and c[1] != "query"]

    def systray_calls(self) -> list[list[str]]:
        return [c[1:] for c in self.calls if Path(c[0]).name.lower() != "sc.exe"]


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    w = World()
    monkeypatch.setattr(subprocess, "run", w.run)
    monkeypatch.setattr(time, "sleep", w.sleep)
    monkeypatch.setattr(time, "monotonic", w.clock)
    monkeypatch.setattr(time, "time", w.clock)
    monkeypatch.setattr(time, "perf_counter", w.clock)
    return w


@pytest.fixture
def systray(tmp_path: Path) -> Path:
    path = tmp_path / "CODESYSControlSysTray.exe"
    path.write_bytes(b"stand-in")
    return path


def service(systray_bin: Path | None = None, logs: list[str] | None = None) -> PlcService:
    if logs is None:
        return PlcService(NAME, systray_bin)
    return PlcService(NAME, systray_bin, on_log=logs.append)


# ---------------------------------------------------------------------------- construction


class TestConstruction:
    def test_dataclass_fields(self) -> None:
        names = [f.name for f in dataclasses.fields(PlcService)]
        assert names[:3] == ["plc_service_name", "plc_systray_bin", "on_log"]

    def test_values_are_kept(self, tmp_path: Path) -> None:
        sink: list[str] = []
        svc = PlcService("svc", tmp_path / "x.exe", on_log=sink.append)
        assert svc.plc_service_name == "svc"
        assert svc.plc_systray_bin == tmp_path / "x.exe"
        svc.on_log("hello")
        assert sink == ["hello"]

    def test_the_default_log_sink_ignores_messages(self) -> None:
        svc = PlcService("svc", None)
        svc.on_log("anything")  # must not raise

    def test_no_systray(self) -> None:
        assert PlcService("svc", None).plc_systray_bin is None


# ---------------------------------------------------------------------------- status


class TestStatus:
    @pytest.mark.parametrize(
        "state", ["RUNNING", "STOPPED", "STOP_PENDING", "START_PENDING", "PAUSED"]
    )
    def test_every_documented_state(self, world: World, state: str) -> None:
        world.state = state
        assert service().get_codesys_service_status() == state

    def test_the_command_is_sc_query_with_the_service_name(self, world: World) -> None:
        service().get_codesys_service_status()
        assert len(world.calls) == 1
        assert Path(world.calls[0][0]).name.lower() == "sc.exe"
        assert world.calls[0][1:] == ["query", NAME]

    @pytest.mark.parametrize(
        "output",
        [
            "",
            "\n\n",
            "[SC] EnumQueryServicesStatus:OpenService FAILED 1060:\n\nThe specified service does not exist as an installed service.\n",  # noqa: E501
            query_output("CONTINUE_PENDING"),
            "WIN32_EXIT_CODE : 0\nRUNNING without a state line\n",
        ],
    )
    def test_unknown_without_a_known_state_on_a_state_line(self, world: World, output: str) -> None:
        world.query_output_override = output
        assert service().get_codesys_service_status() == "UNKNOWN"

    def test_only_the_first_state_line_counts(self, world: World) -> None:
        world.query_output_override = (
            "        STATE              : 4  RUNNING\n        STATE : 1  STOPPED\n"
        )
        assert service().get_codesys_service_status() == "RUNNING"

    def test_a_state_name_on_another_line_does_not_count(self, world: World) -> None:
        world.query_output_override = (
            "SERVICE_NAME: RUNNING\n        STATE              : 1  STOPPED\n"
        )
        assert service().get_codesys_service_status() == "STOPPED"

    def test_stop_pending_is_not_mistaken_for_stopped(self, world: World) -> None:
        world.state = "STOP_PENDING"
        assert service().get_codesys_service_status() == "STOP_PENDING"

    @pytest.mark.parametrize(
        "exc", [FileNotFoundError("no sc"), PermissionError("denied"), OSError("broken")]
    )
    def test_a_command_that_cannot_run_is_unknown_and_logged(
        self, world: World, exc: OSError
    ) -> None:
        world.query_error = exc
        logs: list[str] = []
        assert service(logs=logs).get_codesys_service_status() == "UNKNOWN"
        assert logs, "the exception is logged through on_log"
        assert all(isinstance(m, str) for m in logs)


# ---- restart: the happy paths


class TestRestart:
    def test_running_service_is_stopped_then_started(self, world: World) -> None:
        world.stop_delay = 1.2
        world.start_delay = 1.7
        assert service().restart_codesys_control_service() is True
        assert world.sc_verbs() == ["stop", "start"]
        assert world.state == "RUNNING"
        assert world.systray_calls() == []

    def test_a_stopped_service_is_only_started(self, world: World) -> None:
        world.state = "STOPPED"
        assert service().restart_codesys_control_service() is True
        assert world.sc_verbs() == ["start"]

    @pytest.mark.parametrize("state", ["PAUSED", "STOP_PENDING"])
    def test_a_service_in_another_state_gets_a_stop_first(self, world: World, state: str) -> None:
        world.state = state
        if state == "STOP_PENDING":
            world.pending.append((world.now + 0.5, "STOPPED"))
        assert service().restart_codesys_control_service() is True
        assert world.sc_verbs() == ["stop", "start"]

    def test_a_start_pending_service_gets_a_stop_first_and_must_still_reach_stopped(
        self, world: World
    ) -> None:
        """P-4b1: the stop is sent first; a service that comes up instead is a ToolFailure."""
        world.state = "START_PENDING"
        world.pending.append((world.now + 0.5, "RUNNING"))
        with pytest.raises(ToolFailure):
            service().restart_codesys_control_service()
        assert world.sc_verbs() == ["stop"]

    def test_the_commands_are_sc_exe_with_the_service_name(self, world: World) -> None:
        service().restart_codesys_control_service()
        for call in world.calls:
            assert Path(call[0]).name.lower() == "sc.exe"
            assert call[2:] == [NAME]

    def test_the_status_is_polled_every_half_second(self, world: World) -> None:
        world.stop_delay = 2.2
        world.start_delay = 3.1
        assert service().restart_codesys_control_service(timeout=20.0, settle_delay=0.0) is True
        polling = [s for s in world.sleeps if s != 0.0]
        assert polling, "slow transitions need polling"
        assert all(s == 0.5 for s in polling)
        # 2.2 s of stopping and 3.1 s of starting, in half-second steps
        assert 2.2 <= sum(polling) <= 2.2 + 3.1 + 1.5

    def test_success_sleeps_the_settle_delay_last(self, world: World) -> None:
        world.start_delay = 1.0
        assert service().restart_codesys_control_service(settle_delay=7.77) is True
        assert world.sleeps[-1] == 7.77
        assert world.sleeps.count(7.77) == 1

    def test_the_default_settle_delay_is_three_seconds(self, world: World) -> None:
        assert service().restart_codesys_control_service() is True
        assert world.sleeps[-1] == 3.0

    def test_no_stop_polling_when_already_stopped(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 0.0
        service().restart_codesys_control_service(settle_delay=9.0)
        assert world.sleeps == [9.0]

    def test_progress_is_logged(self, world: World) -> None:
        logs: list[str] = []
        service(logs=logs).restart_codesys_control_service()
        assert logs
        assert all(isinstance(m, str) and m for m in logs)

    def test_the_default_log_sink_is_usable(self, world: World) -> None:
        assert service().restart_codesys_control_service() is True

    def test_a_service_that_restarts_through_the_systray_only(
        self, world: World, systray: Path
    ) -> None:
        """Observed: sc.exe denied (FAILED 5); the systray start: exits 1 yet the service starts."""
        world.sc_denied = True
        world.stop_delay = 1.0
        world.start_delay = 1.0
        assert service(systray).restart_codesys_control_service() is True
        assert world.systray_calls() == [["stop"], ["start:"]]


# ---- restart: sc.exe failing


class TestSystrayFallback:
    def test_sc_denied_uses_the_systray_for_stop_and_start(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        assert service(systray).restart_codesys_control_service() is True
        assert world.sc_verbs() == ["stop", "start"]
        assert world.systray_calls() == [["stop"], ["start:"]]
        for call in world.calls:
            if Path(call[0]).name.lower() != "sc.exe":
                assert Path(call[0]) == systray

    def test_failed_5_in_the_output_is_enough_even_with_exit_0(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied_exit0 = True
        assert service(systray).restart_codesys_control_service() is True
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_a_non_zero_exit_is_enough(self, world: World, systray: Path) -> None:
        world.sc_fails_plain = True
        assert service(systray).restart_codesys_control_service() is True
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_a_clean_sc_never_touches_the_systray(self, world: World, systray: Path) -> None:
        assert service(systray).restart_codesys_control_service() is True
        assert world.systray_calls() == []

    def test_start_fallback_only_after_the_stop_ran(self, world: World, systray: Path) -> None:
        """sc stop works, sc start is denied."""
        world.state = "STOPPED"
        world.sc_denied = True
        assert service(systray).restart_codesys_control_service() is True
        assert world.systray_calls() == [["start:"]]

    def test_the_systray_start_argument_has_the_colon(self, world: World, systray: Path) -> None:
        world.state = "STOPPED"
        world.sc_denied = True
        service(systray).restart_codesys_control_service()
        assert world.systray_calls()[-1] == ["start:"]

    def test_systray_exit_code_does_not_decide_the_result(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        world.systray_start_exit = 1
        assert service(systray).restart_codesys_control_service() is True
        world.state = "RUNNING"
        world.systray_start_exit = 0
        world.systray_start_works = False
        assert service(systray).restart_codesys_control_service(timeout=2.0) is False

    def test_missing_systray_file_is_not_run(self, world: World, tmp_path: Path) -> None:
        world.sc_denied = True
        world.state = "STOPPED"
        ghost = tmp_path / "not-there.exe"
        assert service(ghost).restart_codesys_control_service(timeout=2.0) is False
        assert world.systray_calls() == []

    def test_no_systray_configured(self, world: World) -> None:
        world.sc_denied = True
        world.state = "STOPPED"
        assert service(None).restart_codesys_control_service(timeout=2.0) is False
        assert world.systray_calls() == []
        assert world.sc_verbs() == ["start"]


# ---------------------------------------------------------------------------- restart: failing


class TestFailedRestart:
    def test_a_stop_that_never_completes_is_a_tool_failure_after_the_stop_wait(
        self, world: World
    ) -> None:
        """P-4b1/P-4b5: the stop phase is bounded by STOP_TIMEOUT_SECONDS, not ``timeout``."""
        world.stop_delay = 10_000.0
        start = world.now
        logs: list[str] = []
        with pytest.raises(ToolFailure):
            service(logs=logs).restart_codesys_control_service(timeout=2.0, settle_delay=7.77)
        elapsed = world.now - start
        assert 120.0 <= elapsed <= 121.5  # one stop wait of 120 s; ``timeout=2.0`` is ignored
        assert 7.77 not in world.sleeps
        assert world.sc_verbs() == ["stop"]
        assert logs

    def test_a_start_that_never_completes_gives_false(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 10_000.0
        start = world.now
        assert service().restart_codesys_control_service(timeout=3.0, settle_delay=7.77) is False
        elapsed = world.now - start
        assert 3.0 <= elapsed <= 4.5
        assert 7.77 not in world.sleeps

    def test_the_timeout_is_taken_from_the_argument(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 10_000.0
        start = world.now
        service().restart_codesys_control_service(timeout=8.0)
        assert 8.0 <= world.now - start <= 9.5

    def test_a_denied_sc_without_systray_cannot_start_a_stopped_service(self, world: World) -> None:
        world.sc_denied = True
        world.state = "STOPPED"
        assert service(None).restart_codesys_control_service(timeout=1.0) is False

    def test_a_denied_stop_without_the_tray_leaves_it_running_and_is_a_tool_failure(
        self, world: World
    ) -> None:
        """P-4b1/P-4b2: the service never went through STOPPED, so there is no restart."""
        world.sc_denied = True
        with pytest.raises(ToolFailure) as caught:
            service(None).restart_codesys_control_service(timeout=1.0)
        assert str(caught.value) == (
            f"the virtual PLC service '{NAME}' did not stop within 120 s (status RUNNING), "
            "so it cannot be restarted; sc.exe could not stop it, and a user without "
            "administrator rights needs MT4PLC_PLC_SYSTRAY (the path of "
            "CODESYSControlSysTray.exe) to restart it"
        )
        assert world.state == "RUNNING"
        assert world.sc_verbs() == ["stop"]

    def test_the_final_status_alone_decides_once_the_stop_phase_passed(
        self, world: World, systray: Path
    ) -> None:
        """Stop denied for sc, done by the tray; all start commands fail, the service runs."""
        world.sc_denied = True
        world.systray_start_works = False
        world.stop_delay = 1.0
        world.pending.append((world.now + 4.0, "RUNNING"))  # it comes up by itself
        assert service(systray).restart_codesys_control_service(timeout=5.0) is True

    def test_the_final_status_decides_not_the_exit_codes(self, world: World) -> None:
        """sc start fails with 1056 (already running) but the service is RUNNING: success."""
        world.state = "STOPPED"
        world.pending.append((world.now, "RUNNING"))  # it came up by itself
        assert service().restart_codesys_control_service() is True


# ---------------------------------------------------------------------------- invariants


@settings(deadline=None, max_examples=40)
@given(
    stop_delay=st.floats(min_value=0, max_value=3.5),
    start_delay=st.floats(min_value=0, max_value=3.5),
)
def test_a_transition_within_the_timeout_is_a_success(
    stop_delay: float, start_delay: float
) -> None:
    w = World()
    w.stop_delay, w.start_delay = stop_delay, start_delay
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subprocess, "run", w.run)
        mp.setattr(time, "sleep", w.sleep)
        mp.setattr(time, "monotonic", w.clock)
        mp.setattr(time, "time", w.clock)
        mp.setattr(time, "perf_counter", w.clock)
        assert (
            PlcService(NAME, None).restart_codesys_control_service(timeout=5.0, settle_delay=1.0)
            is True
        )
    assert w.state == "RUNNING"


@settings(deadline=None, max_examples=40)
@given(start_delay=st.floats(min_value=6.0, max_value=50.0))
def test_a_start_that_takes_longer_than_the_timeout_is_a_failure(start_delay: float) -> None:
    w = World("STOPPED")
    w.start_delay = start_delay
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subprocess, "run", w.run)
        mp.setattr(time, "sleep", w.sleep)
        mp.setattr(time, "monotonic", w.clock)
        mp.setattr(time, "time", w.clock)
        mp.setattr(time, "perf_counter", w.clock)
        assert (
            PlcService(NAME, None).restart_codesys_control_service(timeout=5.0, settle_delay=1.0)
            is False
        )


def test_module_exposes_the_class() -> None:
    assert plcservice.PlcService is PlcService


# ---------------------------------------------------------------------------- documented rules
# (contract after the clean-room review: commands that cannot run, final status decides)


class TestCommandsThatCannotRun:
    @pytest.mark.parametrize(
        "exc", [FileNotFoundError("sc.exe"), PermissionError("denied"), OSError("bad")]
    )
    def test_sc_that_cannot_be_started_does_not_raise_and_is_logged(
        self, world: World, exc: OSError
    ) -> None:
        world.run_error = exc
        world.state = "STOPPED"
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service(timeout=1.0) is False
        assert logs

    def test_a_service_that_is_still_running_when_sc_cannot_run_is_a_tool_failure(
        self, world: World
    ) -> None:
        """P-4b1 replaces the old quirk (``True`` although nothing was restarted)."""
        world.run_error = FileNotFoundError("sc.exe")
        with pytest.raises(ToolFailure, match=r"did not stop within 120 s \(status RUNNING\)"):
            service().restart_codesys_control_service(timeout=1.0)
        assert world.state == "RUNNING"

    def test_the_systray_is_tried_when_sc_cannot_be_started(
        self, world: World, systray: Path
    ) -> None:
        world.run_error = FileNotFoundError("sc.exe")
        world.stop_delay = 1.0
        world.start_delay = 1.0
        assert service(systray).restart_codesys_control_service() is True
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_a_systray_that_cannot_be_started_is_logged_and_ignored(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        world.state = "STOPPED"
        world.systray_run_error = PermissionError("not executable")
        logs: list[str] = []
        assert service(systray, logs).restart_codesys_control_service(timeout=1.0) is False
        assert logs

    def test_neither_tool_can_be_started_and_the_service_stays_stopped(
        self, world: World, systray: Path
    ) -> None:
        world.run_error = OSError("sc")
        world.systray_run_error = OSError("systray")
        world.state = "STOPPED"
        assert service(systray).restart_codesys_control_service(timeout=1.0) is False

    def test_a_systray_that_cannot_be_started_does_not_stop_the_start_phase(
        self, world: World, systray: Path
    ) -> None:
        world.state = "STOPPED"
        world.sc_denied = True
        world.systray_run_error = OSError("x")
        service(systray).restart_codesys_control_service(timeout=1.0)
        assert world.sc_verbs() == ["start"]


class TestFinalStatus:
    def test_a_failing_status_query_is_a_tool_failure_not_the_raw_error(self, world: World) -> None:
        """P-4b1: ``UNKNOWN`` every time never shows STOPPED, so the stop phase fails."""
        world.query_error = OSError("sc query failed")
        logs: list[str] = []
        with pytest.raises(ToolFailure, match=r"did not stop within 120 s \(status UNKNOWN\)"):
            service(logs=logs).restart_codesys_control_service(timeout=1.0, settle_delay=7.77)
        assert 7.77 not in world.sleeps
        assert logs

    def test_only_the_stop_command_runs_when_the_status_is_unknown(self, world: World) -> None:
        world.query_error = OSError("sc query failed")
        with pytest.raises(ToolFailure):
            service().restart_codesys_control_service(timeout=1.0)
        assert world.sc_verbs() == ["stop"]

    def test_failure_returns_without_the_settle_sleep(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 10_000.0
        assert service().restart_codesys_control_service(timeout=1.0, settle_delay=7.77) is False
        assert 7.77 not in world.sleeps
        assert world.sleeps[-1] == 0.5

    def test_success_sleeps_the_settle_delay_once_after_the_polling(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 1.0
        assert service().restart_codesys_control_service(settle_delay=7.77) is True
        assert world.sleeps[-1] == 7.77
        assert all(s == 0.5 for s in world.sleeps[:-1])

    def test_each_polling_phase_has_its_own_timeout(self, world: World) -> None:
        """A stop that takes 2 s and a start that never comes: about 2 s + ``timeout``."""
        world.stop_delay = 2.0
        world.start_delay = 10_000.0
        start = world.now
        assert service().restart_codesys_control_service(timeout=3.0) is False
        assert 5.0 <= world.now - start <= 6.5

    def test_a_slow_stop_does_not_eat_the_start_timeout(self, world: World) -> None:
        world.stop_delay = 4.5
        world.start_delay = 4.5
        assert service().restart_codesys_control_service(timeout=5.0) is True


# ---- phase 4b (P-4b1 to P-4b3)
# docs/contracts/codesys-plcservice.md, "Phase 4b changes": the service must go through STOPPED.

HINT = (
    "; sc.exe could not stop it, and a user without administrator rights needs "
    "MT4PLC_PLC_SYSTRAY (the path of CODESYSControlSysTray.exe) to restart it"
)


def not_stopped(status: str, *, hint: bool = False, seconds: int = 120) -> str:
    """The P-4b5 text (it replaced the P-4b2 text, which had no ``within <n> s``)."""
    text = (
        f"the virtual PLC service '{NAME}' did not stop within {seconds} s (status {status}), "
        "so it cannot be restarted"
    )
    return text + HINT if hint else text


def restart_fails(svc: PlcService, **kwargs: Any) -> ToolFailure:
    with pytest.raises(ToolFailure) as caught:
        svc.restart_codesys_control_service(**kwargs)
    return caught.value


class TestTheServiceMustGoThroughStopped:
    """P-4b1."""

    def test_a_service_that_never_stops_is_a_tool_failure_with_exit_code_4(
        self, world: World
    ) -> None:
        world.stop_delay = 10_000.0
        error = restart_fails(service(), timeout=2.0)
        assert error.exit_code == 4
        assert world.state == "STOP_PENDING"

    @pytest.mark.parametrize("state", ["RUNNING", "START_PENDING", "STOP_PENDING", "PAUSED"])
    def test_no_start_command_runs_after_a_stop_that_did_not_reach_stopped(
        self, world: World, systray: Path, state: str
    ) -> None:
        world.state = state
        world.sc_fails_plain = True  # the stop does nothing, whatever the state
        world.systray_stop_works = False
        restart_fails(service(systray), timeout=2.0)
        assert world.sc_verbs() == ["stop"]
        assert world.systray_calls() == [["stop"]]

    def test_the_stop_phase_is_bounded_by_the_stop_wait_not_the_timeout(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """P-4b5: driven through the constant; a large ``timeout`` does not lengthen the stop."""
        monkeypatch.setattr(plcservice, "STOP_TIMEOUT_SECONDS", 3)
        world.stop_delay = 10_000.0
        start = world.now
        error = restart_fails(service(), timeout=50.0, settle_delay=7.77)
        assert str(error) == not_stopped("STOP_PENDING", seconds=3)
        assert 3.0 <= world.now - start <= 4.5
        assert 7.77 not in world.sleeps

    def test_start_pending_that_stays_is_a_failure_of_the_stop_phase(self, world: World) -> None:
        world.state = "START_PENDING"  # nothing ever moves it
        error = restart_fails(service(), timeout=2.0)
        assert str(error) == not_stopped("START_PENDING")
        assert world.sc_verbs() == ["stop"]

    def test_a_service_that_comes_up_by_itself_instead_of_stopping_is_a_failure(
        self, world: World
    ) -> None:
        world.state = "START_PENDING"
        world.pending.append((world.now + 0.5, "RUNNING"))
        error = restart_fails(service(), timeout=2.0)
        assert str(error) == not_stopped("RUNNING")
        assert world.sc_verbs() == ["stop"]

    def test_a_failing_status_query_every_time_is_a_tool_failure(self, world: World) -> None:
        world.query_error = OSError("sc query failed")
        logs: list[str] = []
        error = restart_fails(service(logs=logs), timeout=1.0, settle_delay=7.77)
        assert str(error) == not_stopped("UNKNOWN")
        assert world.sc_verbs() == ["stop"]
        assert 7.77 not in world.sleeps
        assert logs

    def test_the_status_after_stop_attempt_line_is_logged_before_the_raise(
        self, world: World
    ) -> None:
        world.stop_delay = 10_000.0
        logs: list[str] = []
        restart_fails(service(logs=logs), timeout=1.0)
        lines = [m for m in logs if "Status after stop attempt" in m]
        assert len(lines) == 1
        assert "STOP_PENDING" in lines[0]

    def test_the_status_after_stop_attempt_line_is_logged_on_success_too(
        self, world: World
    ) -> None:
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert any("Status after stop attempt" in m for m in logs)
        assert any("STOPPED" in m for m in logs if "Status after stop attempt" in m)

    def test_an_already_stopped_service_has_no_stop_phase(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 1.0
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert world.sc_verbs() == ["start"]
        assert not any("Status after stop attempt" in m for m in logs)

    def test_an_already_stopped_service_that_does_not_start_is_still_false_not_an_error(
        self, world: World
    ) -> None:
        world.state = "STOPPED"
        world.start_delay = 10_000.0
        assert service().restart_codesys_control_service(timeout=1.0, settle_delay=7.77) is False

    def test_a_stop_that_is_seen_in_a_poll_goes_on_to_the_start(self, world: World) -> None:
        world.stop_delay = 2.0
        world.start_delay = 1.0
        assert service().restart_codesys_control_service(timeout=3.0) is True
        assert world.sc_verbs() == ["stop", "start"]

    def test_stop_pending_that_ends_in_stopped_is_waited_for(self, world: World) -> None:
        world.state = "STOP_PENDING"
        world.pending.append((world.now + 1.5, "STOPPED"))
        assert service().restart_codesys_control_service(timeout=5.0) is True
        assert world.sc_verbs()[-1] == "start"
        assert world.state == "RUNNING"

    def test_the_systray_stop_that_works_passes_the_stop_phase(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        world.stop_delay = 1.0
        assert service(systray).restart_codesys_control_service(timeout=3.0) is True
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_each_polling_phase_is_bounded_by_its_own_timeout(self, world: World) -> None:
        """A slow stop does not eat the start's time; a start that never comes ends it."""
        world.stop_delay = 2.0
        world.start_delay = 10_000.0
        start = world.now
        assert service().restart_codesys_control_service(timeout=3.0, settle_delay=7.77) is False
        assert 5.0 <= world.now - start <= 6.5  # 2 s of stopping, then 3 s of waiting to start
        assert 7.77 not in world.sleeps

    def test_the_stop_that_takes_almost_the_timeout_still_passes(self, world: World) -> None:
        world.stop_delay = 4.0
        assert service().restart_codesys_control_service(timeout=5.0) is True


# At module level, not in the class: mutmut runs a test from a second instance, which a class
# method under @given fails (Hypothesis' differing_executors health check).
@settings(deadline=None, max_examples=30)
@given(stop_delay=st.floats(min_value=5.5, max_value=60.0))
def test_a_stop_slower_than_the_stop_wait_is_always_a_tool_failure(stop_delay: float) -> None:
    """P-4b1/P-4b5 (part of TestTheServiceMustGoThroughStopped); the stop wait is set to 5 s."""
    w = World()
    w.stop_delay = stop_delay
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subprocess, "run", w.run)
        mp.setattr(time, "sleep", w.sleep)
        mp.setattr(time, "monotonic", w.clock)
        mp.setattr(time, "time", w.clock)
        mp.setattr(time, "perf_counter", w.clock)
        mp.setattr(plcservice, "STOP_TIMEOUT_SECONDS", 5)
        with pytest.raises(ToolFailure) as caught:
            PlcService(NAME, None).restart_codesys_control_service(timeout=50.0)
    assert str(caught.value) == not_stopped("STOP_PENDING", seconds=5)
    assert w.sc_verbs() == ["stop"]


class TestTheToolFailureMessage:
    """P-4b2."""

    def test_sc_succeeded_but_the_service_did_not_stop_in_time_has_no_hint(
        self, world: World
    ) -> None:
        world.stop_delay = 10_000.0
        error = restart_fails(service(None), timeout=1.0)
        assert str(error) == not_stopped("STOP_PENDING")

    def test_the_hint_also_has_no_place_when_sc_worked_and_a_systray_exists(
        self, world: World, systray: Path
    ) -> None:
        world.stop_delay = 10_000.0
        error = restart_fails(service(systray), timeout=1.0)
        assert str(error) == not_stopped("STOP_PENDING")
        assert world.systray_calls() == []

    @pytest.mark.parametrize(
        "how",
        ["denied", "denied_exit0", "plain_failure", "cannot_run"],
    )
    def test_sc_failed_and_no_systray_is_set_gives_the_hint(self, world: World, how: str) -> None:
        if how == "denied":
            world.sc_denied = True
        elif how == "denied_exit0":
            world.sc_denied_exit0 = True
        elif how == "plain_failure":
            world.sc_fails_plain = True
        else:
            world.run_error = FileNotFoundError("sc.exe")
        error = restart_fails(service(None), timeout=1.0)
        assert str(error) == not_stopped("RUNNING", hint=True)
        assert world.systray_calls() == []

    def test_sc_failed_and_the_systray_file_does_not_exist_gives_the_hint(
        self, world: World, tmp_path: Path
    ) -> None:
        world.sc_denied = True
        error = restart_fails(service(tmp_path / "not-there.exe"), timeout=1.0)
        assert str(error) == not_stopped("RUNNING", hint=True)
        assert world.systray_calls() == []

    def test_sc_failed_and_the_systray_was_run_but_did_not_stop_it_has_no_hint(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        world.systray_stop_works = False
        error = restart_fails(service(systray), timeout=1.0)
        assert str(error) == not_stopped("RUNNING")
        assert world.systray_calls() == [["stop"]]

    def test_sc_failed_and_the_systray_exists_but_cannot_be_started_has_no_hint(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        world.systray_run_error = PermissionError("not executable")
        logs: list[str] = []
        error = restart_fails(service(systray, logs), timeout=1.0)
        assert str(error) == not_stopped("RUNNING")
        assert logs

    @pytest.mark.parametrize("state", ["RUNNING", "PAUSED", "START_PENDING", "STOP_PENDING"])
    def test_the_status_in_the_text_is_the_one_from_the_query_after_the_polling(
        self, world: World, state: str
    ) -> None:
        world.state = state
        world.sc_fails_plain = True  # nothing can change the state
        error = restart_fails(service(None), timeout=1.0)
        assert str(error) == not_stopped(state, hint=True)

    def test_the_status_in_the_text_is_unknown_when_the_query_fails(self, world: World) -> None:
        world.query_error = OSError("sc query failed")
        world.sc_fails_plain = True
        error = restart_fails(service(None), timeout=1.0)
        assert str(error) == not_stopped("UNKNOWN", hint=True)

    def test_the_text_uses_the_service_name_in_single_quotes(self, world: World) -> None:
        world.stop_delay = 10_000.0
        error = restart_fails(service(), timeout=1.0)
        assert f"'{NAME}'" in str(error)
        assert str(error).startswith("the virtual PLC service '")

    def test_the_text_is_one_line(self, world: World) -> None:
        world.sc_denied = True
        error = restart_fails(service(None), timeout=1.0)
        assert "\n" not in str(error)
        assert str(error).endswith("to restart it")


class TestTheSystrayIsUsableExactlyWhenSetAndExisting:
    """P-4b3."""

    def test_a_missing_file_is_not_used_for_the_stop_fallback(
        self, world: World, tmp_path: Path
    ) -> None:
        world.sc_denied = True
        restart_fails(service(tmp_path / "gone.exe"), timeout=1.0)
        assert world.systray_calls() == []

    def test_a_missing_file_is_not_used_for_the_start_fallback(
        self, world: World, tmp_path: Path
    ) -> None:
        world.state = "STOPPED"
        world.sc_denied = True
        assert service(tmp_path / "gone.exe").restart_codesys_control_service(timeout=1.0) is False
        assert world.systray_calls() == []

    def test_an_existing_path_counts_even_if_it_is_not_a_regular_file(
        self, world: World, tmp_path: Path
    ) -> None:
        """The contract's test is ``exists()``; a directory exists."""
        folder = tmp_path / "CODESYSControlSysTray.exe"
        folder.mkdir()
        world.sc_denied = True
        world.stop_delay = 1.0
        assert service(folder).restart_codesys_control_service(timeout=3.0) is True
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_the_same_test_decides_the_hint(self, world: World, tmp_path: Path) -> None:
        folder = tmp_path / "tray"
        folder.mkdir()
        world.sc_denied = True
        world.systray_stop_works = False
        error = restart_fails(service(folder), timeout=1.0)
        assert str(error) == not_stopped("RUNNING")  # usable: no hint
        assert world.systray_calls() == [["stop"]]

    def test_a_passed_stop_phase_is_decided_by_the_final_status_only(self, world: World) -> None:
        """Stop works; the start command fails (1056) but the service is RUNNING: ``True``."""
        world.state = "STOPPED"
        world.pending.append((world.now, "RUNNING"))
        assert service().restart_codesys_control_service() is True

    def test_a_failed_start_still_returns_false(self, world: World, systray: Path) -> None:
        world.stop_delay = 1.0
        world.sc_denied = True
        world.systray_start_works = False
        assert service(systray).restart_codesys_control_service(timeout=2.0) is False
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_the_start_fallback_is_used_after_a_stop_that_sc_did_alone(
        self, world: World, systray: Path
    ) -> None:
        world.stop_delay = 1.0
        # sc stop works; make the start fail for sc only
        original = world._sc

        def sc(rest: list[str]) -> tuple[int, str]:
            if rest[0] == "start":
                return 5, ACCESS_DENIED
            return original(rest)

        world._sc = sc  # type: ignore[method-assign]
        assert service(systray).restart_codesys_control_service(timeout=3.0) is True
        assert world.systray_calls() == [["start:"]]


# ---- phase 4b code review fix (P-4b4)
# docs/contracts/codesys-plcservice.md, "Code review fix (phase 4b, round 3)": a STOPPED from the
# one status query after the polling counts as stopped. The boundary (P-V3, P-4b5): with the
# stop wait set to 5 s the polls cover the first 4.5 s, the extra query comes at 5.0 s.


class TestTheStatusAfterThePollingCounts:
    """P-4b4, with the stop wait set to 5 s through the constant (P-4b5)."""

    @pytest.fixture(autouse=True)
    def short_stop_wait(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(plcservice, "STOP_TIMEOUT_SECONDS", 5)

    def test_stopped_only_in_the_query_after_the_last_poll_goes_on_to_the_start(
        self, world: World
    ) -> None:
        world.stop_delay = 5.0  # exactly the stop wait: no poll sees it, the extra query does
        world.start_delay = 1.0
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service(timeout=1.0) is True
        assert world.sc_verbs() == ["stop", "start"]
        assert world.state == "RUNNING"
        lines = [m for m in logs if "Status after stop attempt" in m]
        assert len(lines) == 1
        assert "STOPPED" in lines[0]

    def test_the_result_after_such_a_stop_is_still_decided_by_the_final_status(
        self, world: World
    ) -> None:
        world.stop_delay = 5.0
        world.start_delay = 10_000.0
        result = service().restart_codesys_control_service(timeout=5.0)
        assert result is False
        assert world.sc_verbs() == ["stop", "start"]

    def test_the_systray_fallback_also_goes_on_when_only_the_extra_query_saw_stopped(
        self, world: World, systray: Path
    ) -> None:
        world.sc_denied = True
        world.stop_delay = 5.0
        assert service(systray).restart_codesys_control_service(timeout=5.0) is True
        assert world.systray_calls() == [["stop"], ["start:"]]

    def test_a_stop_one_poll_step_later_than_the_extra_query_is_still_a_failure(
        self, world: World
    ) -> None:
        world.stop_delay = 5.5  # after the extra query too
        error = restart_fails(service(), timeout=50.0)
        assert str(error) == not_stopped("STOP_PENDING", seconds=5)
        assert world.sc_verbs() == ["stop"]

    def test_control_never_stopped_keeps_the_documented_message_and_no_start(
        self, world: World
    ) -> None:
        world.stop_delay = 10_000.0
        logs: list[str] = []
        error = restart_fails(service(logs=logs), timeout=50.0)
        assert error.exit_code == 4
        assert str(error) == not_stopped("STOP_PENDING", seconds=5)
        assert "(status STOPPED)" not in str(error)
        assert world.sc_verbs() == ["stop"]
        assert any("Status after stop attempt" in m for m in logs)

    def test_control_a_service_that_stays_running_names_running_not_stopped(
        self, world: World
    ) -> None:
        world.sc_fails_plain = True  # the stop does nothing
        error = restart_fails(service(), timeout=50.0)
        assert str(error) == not_stopped(
            "RUNNING", hint=True, seconds=5
        )  # P-4b2: sc failed, no systray
        assert world.sc_verbs() == ["stop"]


@settings(deadline=None, max_examples=30)
@given(stop_delay=st.floats(min_value=4.6, max_value=5.0))
def test_a_stop_between_the_last_poll_and_the_extra_query_always_passes(
    stop_delay: float,
) -> None:
    """P-4b4 (part of TestTheStatusAfterThePollingCounts); stop wait 5 s, last poll at 4.5 s."""
    w = World()
    w.stop_delay = stop_delay
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subprocess, "run", w.run)
        mp.setattr(time, "sleep", w.sleep)
        mp.setattr(time, "monotonic", w.clock)
        mp.setattr(time, "time", w.clock)
        mp.setattr(time, "perf_counter", w.clock)
        mp.setattr(plcservice, "STOP_TIMEOUT_SECONDS", 5)
        result = PlcService(NAME, None).restart_codesys_control_service(timeout=1.0)
    assert result is True
    assert w.sc_verbs() == ["stop", "start"]


# ---- phase 4b round 3b (P-4b5)
# docs/contracts/codesys-plcservice.md, "Stop wait": the stop phase has its own wait,
# STOP_TIMEOUT_SECONDS = 120; ``timeout`` bounds only the wait for RUNNING.


class TestTheStopPhaseHasItsOwnWait:
    """P-4b5."""

    def test_the_constant_is_120_seconds_as_an_int(self) -> None:
        assert plcservice.STOP_TIMEOUT_SECONDS == 120
        assert type(plcservice.STOP_TIMEOUT_SECONDS) is int

    @pytest.mark.parametrize("timeout", [1.0, 20.0, 500.0])
    def test_a_service_that_never_stops_fails_after_exactly_120_s_whatever_timeout_is(
        self, world: World, timeout: float
    ) -> None:
        world.stop_delay = 100_000.0
        start = world.now
        error = restart_fails(service(), timeout=timeout, settle_delay=7.77)
        assert world.now - start == 120.0
        assert world.sleeps == [0.5] * 240
        assert 7.77 not in world.sleeps
        assert world.sc_verbs() == ["stop"]
        assert error.exit_code == 4

    @pytest.mark.parametrize("timeout", [0.5, 1.0, 5.0])
    def test_a_small_timeout_does_not_cut_the_stop_short(
        self, world: World, timeout: float
    ) -> None:
        world.stop_delay = 60.0
        world.start_delay = 0.0
        assert service().restart_codesys_control_service(timeout=timeout) is True
        assert world.sc_verbs() == ["stop", "start"]

    def test_the_default_arguments_wait_for_a_stop_of_60_s_and_then_start_at_once(
        self, world: World
    ) -> None:
        """The case seen on the machine (phase 4b round 3 re-check)."""
        world.stop_delay = 60.0
        assert service().restart_codesys_control_service() is True
        assert world.sc_verbs() == ["stop", "start"]
        assert world.state == "RUNNING"

    def test_timeout_still_bounds_the_start_phase(self, world: World) -> None:
        world.stop_delay = 60.0
        world.start_delay = 100_000.0
        start = world.now
        assert service().restart_codesys_control_service(timeout=3.0, settle_delay=7.77) is False
        # the stop phase ends when STOPPED is seen (60 s); then 2 * timeout sleeps of 0.5 s
        assert world.now - start == pytest.approx(60.0 + 3.0, abs=0.5)
        assert world.sleeps[-6:] == [0.5] * 6
        assert 7.77 not in world.sleeps

    def test_a_start_that_takes_longer_than_timeout_is_false_after_a_long_stop(
        self, world: World
    ) -> None:
        world.stop_delay = 90.0  # longer than any ``timeout``
        world.start_delay = 5.0
        assert service().restart_codesys_control_service(timeout=4.0) is False
        assert world.sc_verbs() == ["stop", "start"]

    def test_the_constant_is_read_when_the_call_runs(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(plcservice, "STOP_TIMEOUT_SECONDS", 10)
        world.stop_delay = 100_000.0
        start = world.now
        error = restart_fails(service(), timeout=500.0)
        assert world.now - start == 10.0
        assert str(error) == not_stopped("STOP_PENDING", seconds=10)

    @pytest.mark.parametrize("stop_delay", [60.0, 119.5, 120.0])
    def test_a_stop_up_to_and_including_exactly_120_s_passes(
        self, world: World, stop_delay: float
    ) -> None:
        """120.0 s is seen only by the extra status query (P-4b4)."""
        world.stop_delay = stop_delay
        world.start_delay = 1.0
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service(timeout=5.0) is True
        assert world.sc_verbs() == ["stop", "start"]
        line = next(m for m in logs if "Status after stop attempt" in m)
        assert "STOPPED" in line

    def test_a_stop_at_120_5_s_raises_with_stop_pending(self, world: World) -> None:
        world.stop_delay = 120.5
        error = restart_fails(service(), timeout=5.0)
        assert str(error) == (
            f"the virtual PLC service '{NAME}' did not stop within 120 s (status STOP_PENDING), "
            "so it cannot be restarted"
        )
        assert world.sc_verbs() == ["stop"]

    def test_the_message_names_the_seconds_and_keeps_the_suffix_under_its_conditions(
        self, world: World
    ) -> None:
        world.sc_denied = True
        error = restart_fails(service(None), timeout=5.0)
        assert str(error) == (
            f"the virtual PLC service '{NAME}' did not stop within 120 s (status RUNNING), "
            "so it cannot be restarted" + HINT
        )

    def test_the_progress_line_is_still_logged_before_the_raise(self, world: World) -> None:
        world.stop_delay = 100_000.0
        logs: list[str] = []
        restart_fails(service(logs=logs), timeout=5.0)
        lines = [m for m in logs if "Status after stop attempt" in m]
        assert len(lines) == 1
        assert "STOP_PENDING" in lines[0]

    def test_an_already_stopped_service_has_no_stop_phase_and_timeout_bounds_the_start(
        self, world: World
    ) -> None:
        world.state = "STOPPED"
        world.start_delay = 100_000.0
        start = world.now
        assert service().restart_codesys_control_service(timeout=5.0) is False
        assert world.now - start == 5.0
        assert world.sleeps == [0.5] * 10


@settings(deadline=None, max_examples=30)
@given(timeout=st.floats(min_value=0.5, max_value=300.0))
def test_the_stop_wait_never_depends_on_timeout(timeout: float) -> None:
    """P-4b5: a stop of 100 s passes for every ``timeout``."""
    w = World()
    w.stop_delay = 100.0
    w.start_delay = 0.0
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(subprocess, "run", w.run)
        mp.setattr(time, "sleep", w.sleep)
        mp.setattr(time, "monotonic", w.clock)
        mp.setattr(time, "time", w.clock)
        mp.setattr(time, "perf_counter", w.clock)
        result = PlcService(NAME, None).restart_codesys_control_service(timeout=timeout)
    assert result is True
    assert w.sc_verbs() == ["stop", "start"]


# ---- phase 4b mutation triage clauses (P-V1)
# docs/contracts/codesys-plcservice.md, "Mutation triage clauses (phase 4b)": how the commands are
# run. The fake below behaves like the real ``subprocess.run`` where the clause depends on it:
# no output unless it is captured, text only when asked for, and the ``errors`` handler decides
# what an undecodable byte does.

COMMAND_KINDS = ["query", "sc-stop", "sc-start", "systray-stop", "systray-start"]


def is_not_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


class StrictWorld(World):
    """A ``World`` whose ``subprocess.run`` hands out output like the real one."""

    def __init__(self, state: str = "RUNNING") -> None:
        super().__init__(state)
        self.kwargs_seen: list[dict[str, Any]] = []  # aligned with ``calls``
        self.garbled: set[str] = set()  # command kinds whose output holds undecodable bytes
        self.junk = b"\xff"

    @staticmethod
    def kind_of(argv: list[str]) -> str:
        if Path(argv[0]).name.lower() == "sc.exe":
            return "query" if argv[1] == "query" else f"sc-{argv[1]}"
        return "systray-stop" if argv[1:] == ["stop"] else "systray-start"

    def run(self, args: Any, *positional: Any, **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        assert isinstance(args, (list, tuple)), "commands are run as argument lists"
        assert not positional
        argv = [str(a) for a in args]
        self.calls.append(argv)
        self.kwargs_seen.append(dict(kwargs))
        if Path(argv[0]).name.lower() == "sc.exe":
            code, out = self._sc(argv[1:])
        else:
            code, out = self._systray(argv[1:])
        raw = out.encode("utf-8")
        if self.kind_of(argv) in self.garbled:
            marker = b"SERVICE_NAME: "
            raw = raw.replace(marker, marker + self.junk, 1) if marker in raw else self.junk + raw
        if kwargs.get("check") and code != 0:
            raise subprocess.CalledProcessError(code, argv)
        capture = bool(kwargs.get("capture_output"))
        out_piped = capture or kwargs.get("stdout") == subprocess.PIPE
        err_piped = capture or kwargs.get("stderr") == subprocess.PIPE
        text_mode = bool(
            kwargs.get("encoding")
            or kwargs.get("errors")
            or kwargs.get("text")
            or kwargs.get("universal_newlines")
        )

        def deliver(data: bytes, piped: bool) -> Any:
            if not piped:
                return None
            if not text_mode:
                return data
            return data.decode(kwargs.get("encoding") or "utf-8", kwargs.get("errors") or "strict")

        return subprocess.CompletedProcess(
            argv, code, deliver(raw, out_piped), deliver(b"", err_piped)
        )


def install(world_: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", world_.run)
    monkeypatch.setattr(time, "sleep", world_.sleep)
    monkeypatch.setattr(time, "monotonic", world_.clock)
    monkeypatch.setattr(time, "time", world_.clock)
    monkeypatch.setattr(time, "perf_counter", world_.clock)


@pytest.fixture
def strict(monkeypatch: pytest.MonkeyPatch) -> StrictWorld:
    w = StrictWorld()
    install(w, monkeypatch)
    return w


def all_five_commands(w: StrictWorld, systray_bin: Path) -> None:
    """Run a restart in which every kind of command runs: sc denied, so the systray is used."""
    w.sc_denied = True
    w.stop_delay = 1.0
    w.start_delay = 1.0
    assert service(systray_bin).restart_codesys_control_service() is True
    assert {StrictWorld.kind_of(c) for c in w.calls} == set(COMMAND_KINDS)


class TestHowTheCommandsAreRun:
    """P-V1: captured, as text, undecodable bytes replaced."""

    @pytest.mark.parametrize("kind", COMMAND_KINDS)
    def test_every_command_captures_its_output_as_text_with_replace(
        self, strict: StrictWorld, systray: Path, kind: str
    ) -> None:
        all_five_commands(strict, systray)
        seen = [
            kw
            for c, kw in zip(strict.calls, strict.kwargs_seen, strict=True)
            if strict.kind_of(c) == kind
        ]
        assert seen
        for kw in seen:
            assert kw.get("capture_output") is True
            assert kw.get("text") is True
            assert kw.get("errors") == "replace"
            assert not kw.get("check")

    @pytest.mark.parametrize("state", ["RUNNING", "STOPPED", "STOP_PENDING", "START_PENDING"])
    def test_the_status_is_read_from_captured_text(self, strict: StrictWorld, state: str) -> None:
        strict.state = state
        assert service().get_codesys_service_status() == state

    @pytest.mark.parametrize("state", ["RUNNING", "STOPPED", "STOP_PENDING", "PAUSED"])
    def test_a_status_output_with_an_undecodable_byte_still_gives_the_state(
        self, strict: StrictWorld, state: str
    ) -> None:
        strict.state = state
        strict.garbled = {"query"}
        assert service().get_codesys_service_status() == state

    def test_a_plain_restart_with_exit_0_commands_does_not_raise(self, strict: StrictWorld) -> None:
        """Output that is not captured would be ``None`` and raise ``TypeError`` on exit 0."""
        strict.stop_delay = 1.0
        strict.start_delay = 1.0
        assert service().restart_codesys_control_service() is True
        assert strict.sc_verbs() == ["stop", "start"]

    @pytest.mark.parametrize("kind", ["sc-stop", "sc-start"])
    def test_an_sc_command_with_an_undecodable_byte_in_its_output_goes_on(
        self, strict: StrictWorld, kind: str
    ) -> None:
        strict.garbled = {kind}
        strict.stop_delay = 1.0
        strict.start_delay = 1.0
        assert service().restart_codesys_control_service() is True
        assert strict.sc_verbs() == ["stop", "start"]
        assert strict.systray_calls() == []

    def test_every_status_query_of_a_restart_may_hold_an_undecodable_byte(
        self, strict: StrictWorld
    ) -> None:
        strict.garbled = {"query"}
        strict.stop_delay = 2.0
        strict.start_delay = 2.0
        assert service().restart_codesys_control_service() is True
        assert strict.sc_verbs() == ["stop", "start"]

    @pytest.mark.parametrize("kind", ["systray-stop", "systray-start"])
    def test_a_systray_command_with_an_undecodable_byte_in_its_output_goes_on(
        self, strict: StrictWorld, systray: Path, kind: str
    ) -> None:
        strict.sc_denied = True
        strict.garbled = {kind}
        strict.stop_delay = 1.0
        strict.start_delay = 1.0
        assert service(systray).restart_codesys_control_service() is True
        assert strict.systray_calls() == [["stop"], ["start:"]]

    def test_a_denied_sc_with_an_undecodable_byte_still_means_failed_5(
        self, strict: StrictWorld, systray: Path
    ) -> None:
        """Exit 0 with ``FAILED 5`` in the output: the byte must not hide the text."""
        strict.sc_denied_exit0 = True
        strict.garbled = {"sc-stop", "sc-start"}
        strict.stop_delay = 1.0
        strict.start_delay = 1.0
        assert service(systray).restart_codesys_control_service() is True
        assert strict.systray_calls() == [["stop"], ["start:"]]


@settings(deadline=None, max_examples=40)
@given(
    junk=st.lists(st.integers(min_value=0x80, max_value=0xFF), min_size=1, max_size=6)
    .map(bytes)
    .filter(is_not_utf8),
    state=st.sampled_from(["RUNNING", "STOPPED", "STOP_PENDING", "START_PENDING", "PAUSED"]),
)
def test_any_undecodable_bytes_in_the_service_name_line_leave_the_state_readable(
    junk: bytes, state: str
) -> None:
    """P-V1 invariant: the state on the ``STATE`` line is found whatever bytes precede it."""
    w = StrictWorld(state)
    w.garbled = {"query"}
    w.junk = junk
    with pytest.MonkeyPatch.context() as mp:
        install(w, mp)
        assert PlcService(NAME, None).get_codesys_service_status() == state


# ---- phase 4b mutation triage clauses (P-V2)
# docs/contracts/codesys-plcservice.md: the exact progress lines and the warnings.

RESTARTING = f"[Virtual PLC] Restarting service '{NAME}' before execution..."
STOPPING = "   [Virtual PLC] Stopping service..."
STARTING = "   [Virtual PLC] Starting service..."


def initial(status: str) -> str:
    return f"   [Virtual PLC] Initial service status: {status}"


def after_stop(status: str) -> str:
    return f"   [Virtual PLC] Status after stop attempt: {status}"


def after_start(status: str) -> str:
    return f"   [Virtual PLC] Status after start attempt: {status}"


def settling(delay: str) -> str:
    return f"   [Virtual PLC] Service '{NAME}' is running. Settling for {delay}s..."


def not_running(status: str) -> str:
    return f"   [!] [Virtual PLC] Warning: Service '{NAME}' status is {status} (expected RUNNING)."


def could_not_run(program: str, error: str) -> str:
    return f"   [Virtual PLC] Warning: could not run {program}: {error}"


class TestTheProgressLines:
    """P-V2."""

    def test_a_running_service_logs_the_whole_sequence_in_order(self, world: World) -> None:
        world.stop_delay = 1.2
        world.start_delay = 1.7
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert logs == [
            RESTARTING,
            initial("RUNNING"),
            STOPPING,
            after_stop("STOPPED"),
            STARTING,
            after_start("RUNNING"),
            settling("3.0"),
        ]

    def test_a_paused_service_is_stopped_first_and_named_in_the_initial_line(
        self, world: World
    ) -> None:
        world.state = "PAUSED"
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert logs[:3] == [RESTARTING, initial("PAUSED"), STOPPING]

    def test_a_stopped_service_has_no_stop_lines(self, world: World) -> None:
        world.state = "STOPPED"
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert logs == [
            RESTARTING,
            initial("STOPPED"),
            STARTING,
            after_start("RUNNING"),
            settling("3.0"),
        ]

    @pytest.mark.parametrize(("delay", "text"), [(7.5, "7.5"), (0.0, "0.0"), (12.25, "12.25")])
    def test_the_settle_delay_is_printed_as_python_prints_it(
        self, world: World, delay: float, text: str
    ) -> None:
        world.state = "STOPPED"
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service(settle_delay=delay) is True
        assert logs[-1] == settling(text)

    @pytest.mark.parametrize("pending", ["START_PENDING", "STOPPED"])
    def test_a_start_that_does_not_reach_running_logs_the_warning(
        self, world: World, pending: str
    ) -> None:
        world.state = "STOPPED"
        if pending == "START_PENDING":
            world.start_delay = 10_000.0
        else:
            world.systray_start_works = False
            world.sc_fails_plain = True  # the start does nothing: still STOPPED
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service(timeout=2.0) is False
        assert logs == [
            RESTARTING,
            initial("STOPPED"),
            STARTING,
            after_start(pending),
            not_running(pending),
        ]

    def test_a_stop_that_fails_logs_the_lines_up_to_the_status_after_the_stop(
        self, world: World
    ) -> None:
        world.stop_delay = 100_000.0
        logs: list[str] = []
        restart_fails(service(logs=logs))
        assert logs == [RESTARTING, initial("RUNNING"), STOPPING, after_stop("STOP_PENDING")]


class TestTheWarningsForCommandsThatCannotRun:
    """P-V2: ``could not run <program>: <error>`` where the command runs."""

    def test_sc_in_the_stop_phase_and_the_systray_fallback_name_their_program(
        self, world: World, systray: Path
    ) -> None:
        world.run_error = OSError("sc broke")
        world.systray_run_error = OSError("tray broke")
        logs: list[str] = []
        restart_fails(service(systray, logs))
        assert logs == [
            RESTARTING,
            initial("RUNNING"),
            STOPPING,
            could_not_run("sc.exe", "sc broke"),
            could_not_run(str(systray), "tray broke"),
            after_stop("RUNNING"),
        ]

    def test_sc_in_the_start_phase_and_the_systray_fallback_name_their_program(
        self, world: World, systray: Path
    ) -> None:
        world.state = "STOPPED"
        world.run_error = OSError("sc broke")
        world.systray_run_error = OSError("tray broke")
        logs: list[str] = []
        assert service(systray, logs).restart_codesys_control_service(timeout=1.0) is False
        assert logs == [
            RESTARTING,
            initial("STOPPED"),
            STARTING,
            could_not_run("sc.exe", "sc broke"),
            could_not_run(str(systray), "tray broke"),
            after_start("STOPPED"),
            not_running("STOPPED"),
        ]

    def test_the_program_is_never_the_verb(self, world: World, systray: Path) -> None:
        world.run_error = OSError("sc broke")
        world.systray_run_error = OSError("tray broke")
        logs: list[str] = []
        restart_fails(service(systray, logs))
        warnings = [m for m in logs if "could not run" in m]
        assert len(warnings) == 2
        assert all(" stop:" not in m and " start:" not in m for m in warnings)
        assert not any("could not run stop" in m or "could not run start" in m for m in logs)

    def test_the_error_is_str_of_the_exception(self, world: World) -> None:
        world.state = "STOPPED"
        world.run_error = FileNotFoundError(2, "No such file or directory")
        logs: list[str] = []
        service(logs=logs).restart_codesys_control_service(timeout=1.0)
        expected = could_not_run("sc.exe", str(FileNotFoundError(2, "No such file or directory")))
        assert expected in logs

    def test_a_status_query_that_raises_is_logged_and_gives_unknown(self, world: World) -> None:
        world.query_error = OSError("query broke")
        logs: list[str] = []
        assert service(logs=logs).get_codesys_service_status() == "UNKNOWN"
        assert logs == ["   [Virtual PLC] Warning querying service state: query broke"]

    def test_the_query_warning_comes_before_the_initial_status_line(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(plcservice, "STOP_TIMEOUT_SECONDS", 1)
        world.query_error = OSError("query broke")
        logs: list[str] = []
        restart_fails(service(logs=logs))
        query_warning = "   [Virtual PLC] Warning querying service state: query broke"
        assert logs[:4] == [RESTARTING, query_warning, initial("UNKNOWN"), STOPPING]
        assert logs[-2:] == [query_warning, after_stop("UNKNOWN")]
        assert set(logs[4:-1]) == {query_warning}


# ---- phase 4b mutation triage clauses, round 2 (P-V5, P-V6)


class ScriptedWorld(World):
    """A ``World`` whose status answers follow the queries, not the clock.

    ``answers`` is consumed one entry per ``sc query``; once it is empty every query gets
    ``then``. An entry ``None`` is a query that cannot run (``OSError``).
    """

    def __init__(self, answers: list[str | None], then: str = "RUNNING") -> None:
        super().__init__("RUNNING")
        self.answers = list(answers)
        self.then = then
        self.queries = 0

    def _sc(self, rest: list[str]) -> tuple[int, str]:
        if rest[0] == "query":
            self.queries += 1
            answer = self.answers.pop(0) if self.answers else self.then
            if answer is None:
                raise OSError("status query failed")
            return 0, query_output(answer)
        if self.sc_denied:
            return 5, ACCESS_DENIED
        return 0, query_output("STOP_PENDING" if rest[0] == "stop" else "START_PENDING")


type Scripted = Callable[..., ScriptedWorld]


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> Scripted:
    def make(answers: list[str | None], then: str = "RUNNING") -> ScriptedWorld:
        w = ScriptedWorld(answers, then)
        install(w, monkeypatch)
        return w

    return make


class TestAPollThatSawStoppedCounts:
    """P-V5: once a poll saw STOPPED the stop phase has passed, whatever the extra query says."""

    def test_the_example_of_the_contract(self, scripted: Scripted) -> None:
        w = scripted(["RUNNING", "STOPPED", "RUNNING"], then="RUNNING")
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert w.sc_verbs() == ["stop", "start"]
        assert after_stop("RUNNING") in logs
        assert logs.index(after_stop("RUNNING")) < logs.index(STARTING)

    @pytest.mark.parametrize("extra", ["RUNNING", "START_PENDING", None])
    def test_the_extra_query_may_say_anything_but_stopped(
        self,
        scripted: Scripted,
        extra: str | None,
    ) -> None:
        w = scripted(["RUNNING", "STOPPED", extra], then="RUNNING")
        logs: list[str] = []
        assert service(logs=logs).restart_codesys_control_service() is True
        assert w.sc_verbs() == ["stop", "start"]
        shown = "UNKNOWN" if extra is None else extra
        assert after_stop(shown) in logs

    @pytest.mark.parametrize("extra", ["RUNNING", "START_PENDING", "PAUSED"])
    def test_the_result_still_comes_from_the_final_status(
        self,
        scripted: Scripted,
        extra: str,
    ) -> None:
        w = scripted(["RUNNING", "STOPPED", extra], then="START_PENDING")
        assert service().restart_codesys_control_service(timeout=2.0) is False
        assert w.sc_verbs() == ["stop", "start"]

    def test_a_later_poll_that_saw_stopped_counts_too(self, scripted: Scripted) -> None:
        w = scripted(
            ["RUNNING", "STOP_PENDING", "STOP_PENDING", "STOPPED", "RUNNING"], then="RUNNING"
        )
        assert service().restart_codesys_control_service() is True
        assert w.sc_verbs() == ["stop", "start"]

    def test_the_systray_fallback_passes_the_same_way(
        self,
        scripted: Scripted,
        systray: Path,
    ) -> None:
        w = scripted(["RUNNING", "STOPPED", "RUNNING"], then="RUNNING")
        w.sc_denied = True
        assert service(systray).restart_codesys_control_service() is True
        assert w.systray_calls() == [["stop"], ["start:"]]


# ---- P-V6: the default timeout bounds the start phase


class TestTheDefaultTimeoutOfTheStartPhase:
    """P-V6: 20.0 s, 40 sleeps of 0.5 s, the final query at 20.0 s."""

    def test_the_defaults_are_20_and_3_seconds(self) -> None:
        params = inspect.signature(PlcService.restart_codesys_control_service).parameters
        assert params["timeout"].default == 20.0
        assert params["settle_delay"].default == 3.0

    def test_a_start_that_never_comes_waits_exactly_40_half_seconds(self, world: World) -> None:
        world.state = "STOPPED"
        world.start_delay = 100_000.0
        start = world.now
        assert service().restart_codesys_control_service() is False
        assert world.sleeps == [0.5] * 40
        assert world.now - start == 20.0
        assert 3.0 not in world.sleeps

    @pytest.mark.parametrize(
        ("start_delay", "expected"), [(19.75, True), (20.0, True), (20.25, False), (20.5, False)]
    )
    def test_the_final_query_comes_at_20_s(
        self, world: World, start_delay: float, expected: bool
    ) -> None:
        world.state = "STOPPED"
        world.start_delay = start_delay
        assert service().restart_codesys_control_service() is expected
        assert world.sleeps[:40] == [0.5] * 40
        assert (world.sleeps[40:] == [3.0]) is expected
        assert len(world.sleeps) == (41 if expected else 40)

    def test_the_default_timeout_is_not_longer_after_a_stop_phase(self, world: World) -> None:
        """The stop phase is bounded by ``STOP_TIMEOUT_SECONDS`` (P-4b5); only the start counts."""
        world.stop_delay = 1.0
        world.start_delay = 100_000.0
        assert service().restart_codesys_control_service() is False
        # 2 polling sleeps of the stop phase (STOPPED is seen after 1.0 s), then 40 for the start
        assert world.sleeps[-40:] == [0.5] * 40
        assert 3.0 not in world.sleeps
