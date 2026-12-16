"""Clean-room tests of the scriptengine's phase 4b clauses S-4b1 to S-4b4.

docs/contracts/codesys-scriptengine.md, "Phase 4b changes": ``run_seconds`` for the PLC run.
The expected values are the contract's. ``_run_script`` is replaced on the adapter instance (as for
S-T1 to S-T5) except for S-4b4, which uses the stand-in CODESYS of ``test_scriptengine.py``
(``.cmd`` on Windows, ``#!/bin/sh`` on POSIX).
"""

from __future__ import annotations

import ast
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from mt4plc.platforms.codesys import scriptengine
from mt4plc.platforms.codesys.scriptengine import Codesys35Adapter, ScriptBuilder
from tests.unit.platforms.codesys.test_scriptengine import _env, _stand_in

MISSING: Any = object()
DEFAULT_SECONDS = 60
ACTUAL_DEFAULT_TIMEOUT = 900  # the contract's SCRIPT_TIMEOUT_SECONDS (S-4b3 relies on it)

EMPTY_REPORT = '<testsuites tests="0" errors="0" />'


@pytest.fixture(autouse=True)
def _short_drain_join(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scriptengine._Drain, "JOIN_SECONDS", 3.0)


def _render(**overrides: Any) -> str:
    args: dict[str, Any] = {
        "proj_path": r"C:\w\p.project",
        "harnesses": ["TS_One_Shadow"],
        "gateway_name": "Gateway-Q",
        "device_address": "ADDR-7",
        "result_path": r"C:\w\res.xml",
    }
    args.update(overrides)
    return ScriptBuilder().build_run_campaign_script(**args)


def _range_literals(script: str) -> list[int]:
    """The integer literals ``n`` of every ``range(n)`` call in the script."""
    found: list[int] = []
    for node in ast.walk(ast.parse(script)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "range"
            and len(node.args) == 1
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, int)
        ):
            found.append(node.args[0].value)
    return found


# ------------------------------------------------------------------------------ S-4b2


def test_s_4b2_the_default_run_seconds_constant_is_sixty() -> None:
    assert scriptengine.DEFAULT_RUN_SECONDS == DEFAULT_SECONDS
    assert type(scriptengine.DEFAULT_RUN_SECONDS) is int


# ------------------------------------------------------------------------------ S-4b1


class TestRunSecondsInTheScript:
    def test_the_default_polls_sixty_rounds(self) -> None:
        script = _render()
        ast.parse(script)
        assert "range(60)" in script
        assert 60 in _range_literals(script)

    def test_an_explicit_sixty_is_the_default_script(self) -> None:
        assert _render(run_seconds=60) == _render()

    def test_the_default_parameter_is_the_module_constant(self) -> None:
        assert _render(run_seconds=scriptengine.DEFAULT_RUN_SECONDS) == _render()

    @pytest.mark.parametrize("seconds", [1, 7, 61, 125, 1234])
    def test_the_value_is_an_integer_literal_in_the_loop(self, seconds: int) -> None:
        script = _render(run_seconds=seconds)
        ast.parse(script)
        assert f"range({seconds})" in script
        assert seconds in _range_literals(script)

    @pytest.mark.parametrize("seconds", [1, 7, 125, 1234])
    def test_the_loop_count_is_the_only_difference_from_the_default(self, seconds: int) -> None:
        assert _render(run_seconds=seconds) == _render().replace("range(60)", f"range({seconds})")

    @pytest.mark.parametrize("seconds", [1, 7, 125])
    def test_the_old_fixed_loop_is_gone(self, seconds: int) -> None:
        assert "range(60)" not in _render(run_seconds=seconds)

    def test_one_is_accepted(self) -> None:
        assert "range(1)" in _render(run_seconds=1)

    @pytest.mark.parametrize("bad", [0, -5, 1.5, "60", None, True, False, 60.0, [60]])
    def test_a_value_that_is_not_a_positive_int_is_a_value_error_with_its_repr(
        self, bad: Any
    ) -> None:
        with pytest.raises(ValueError, match=r".") as caught:
            _render(run_seconds=bad)
        assert repr(bad) in str(caught.value)

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"proj_path": ""}, "A project path is required"),
            ({"result_path": ""}, "A result path is required"),
            ({"remote_result_path": ""}, "A remote result path is required"),
        ],
    )
    def test_the_required_path_checks_come_first(
        self, overrides: dict[str, Any], message: str
    ) -> None:
        with pytest.raises(ValueError, match=r".") as caught:
            _render(run_seconds=0, **overrides)
        assert str(caught.value) == message

    def test_the_credentials_and_other_parts_are_not_changed_by_run_seconds(self) -> None:
        for flag in (True, False):
            assert _render(run_seconds=9, with_credentials=flag) == _render(
                with_credentials=flag
            ).replace("range(60)", "range(9)")


# ------------------------------------------------------------------------------ S-4b3


# At module level, not in the class: mutmut runs a test from a second instance, which a class
# method under @given fails (Hypothesis' differing_executors health check).
@given(seconds=st.integers(min_value=1, max_value=10**6))
@settings(max_examples=40, deadline=None)
def test_any_positive_integer_is_the_loop_count(seconds: int) -> None:
    """S-4b1 (part of TestRunSecondsInTheScript)."""
    script = _render(run_seconds=seconds)
    assert f"range({seconds})" in script
    assert script == _render().replace("range(60)", f"range({seconds})")


class RecordingRunScript:
    """Stands in for ``_run_script``; records the keywords it was called with."""

    def __init__(self, result_path: str | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.result_path = result_path

    def __call__(
        self,
        project_path: str,
        script_content: str,
        script_args: list[str] | None = None,
        profile_name: str | None = None,
        extra_args: list[str] | None = None,
        step_name: str = "script",
        timeout_seconds: Any = MISSING,
    ) -> Any:
        self.calls.append(
            {
                "project_path": project_path,
                "script_content": script_content,
                "script_args": script_args,
                "profile_name": profile_name,
                "extra_args": extra_args,
                "step_name": step_name,
                "timeout_seconds": timeout_seconds,
            }
        )
        if self.result_path is not None:
            Path(self.result_path).write_text(EMPTY_REPORT, encoding="utf-8")
        return subprocess.CompletedProcess([], 0, "", "")


class AcceptsNoTimeoutKeyword:
    """``_run_script`` as before phase 4b: ``timeout_seconds`` would be a TypeError."""

    def __init__(self, result_path: str) -> None:
        self.calls = 0
        self.result_path = result_path

    def __call__(
        self,
        project_path: str,
        script_content: str,
        script_args: list[str] | None = None,
        profile_name: str | None = None,
        extra_args: list[str] | None = None,
        step_name: str = "script",
    ) -> Any:
        self.calls += 1
        Path(self.result_path).write_text(EMPTY_REPORT, encoding="utf-8")
        return subprocess.CompletedProcess([], 0, "", "")


def _setup(tmp_path: Path) -> tuple[str, str]:
    project = tmp_path / "p.project"
    project.write_text("project", encoding="utf-8")
    return str(project), str(tmp_path / "result.xml")


def _campaign(adapter: Codesys35Adapter, project: str, result: str, **kwargs: Any) -> Any:
    return adapter.run_campaign_in_project(
        project, ["TS_A_Shadow"], "GW-1", "0001", result, **kwargs
    )


def _adapter_with(fake: Any) -> Codesys35Adapter:
    adapter = Codesys35Adapter("unused-CODESYS.exe")
    adapter._run_script = fake  # type: ignore[method-assign]
    return adapter


class TestCampaignPassesRunSecondsOn:
    def test_the_script_is_built_with_the_default_run_seconds(self, tmp_path: Path) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        _campaign(_adapter_with(fake), project, result)
        (call,) = fake.calls
        assert 60 in _range_literals(call["script_content"])

    @pytest.mark.parametrize("seconds", [1, 30, 59, 60, 61, 125, 400])
    def test_the_script_is_built_with_that_run_seconds(self, tmp_path: Path, seconds: int) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        _campaign(_adapter_with(fake), project, result, run_seconds=seconds)
        (call,) = fake.calls
        assert f"range({seconds})" in call["script_content"]
        if seconds != 60:
            assert "range(60)" not in call["script_content"]

    @pytest.mark.parametrize("seconds", [None, 1, 30, 59, 60])
    def test_up_to_the_default_it_calls_run_script_exactly_as_before(
        self, tmp_path: Path, seconds: int | None
    ) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        kwargs = {} if seconds is None else {"run_seconds": seconds}
        _campaign(_adapter_with(fake), project, result, **kwargs)
        (call,) = fake.calls
        assert call["timeout_seconds"] is MISSING  # not passed at all, not even as None
        assert call["extra_args"] == ["--noUI"]
        assert call["script_args"] is None
        assert call["step_name"] == "campaign"
        assert call["profile_name"] is None
        assert call["project_path"] == project

    def test_the_old_signature_of_run_script_still_works_up_to_the_default(
        self, tmp_path: Path
    ) -> None:
        project, result = _setup(tmp_path)
        fake = AcceptsNoTimeoutKeyword(result)
        _campaign(_adapter_with(fake), project, result, run_seconds=60)
        assert fake.calls == 1

    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [(61, 901), (62, 902), (65, 905), (120, 960), (125, 965), (400, 1240)],
    )
    def test_a_longer_run_gets_that_much_more_time(
        self, tmp_path: Path, seconds: int, expected: int
    ) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        adapter = _adapter_with(fake)
        assert adapter.SCRIPT_TIMEOUT_SECONDS == ACTUAL_DEFAULT_TIMEOUT
        _campaign(adapter, project, result, run_seconds=seconds)
        (call,) = fake.calls
        assert call["timeout_seconds"] == expected
        # the other arguments are those of the short run
        assert call["extra_args"] == ["--noUI"]
        assert call["script_args"] is None
        assert call["step_name"] == "campaign"
        assert call["project_path"] == project

    def test_the_timeout_is_taken_from_the_attribute_at_call_time(self, tmp_path: Path) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        adapter = _adapter_with(fake)
        adapter.SCRIPT_TIMEOUT_SECONDS = 1000
        _campaign(adapter, project, result, run_seconds=75)
        assert fake.calls[0]["timeout_seconds"] == 1015

    def test_the_class_attribute_is_seen_too(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 100)
        _campaign(_adapter_with(fake), project, result, run_seconds=90)
        assert fake.calls[0]["timeout_seconds"] == 130

    def test_a_short_run_ignores_the_attribute(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 100)
        _campaign(_adapter_with(fake), project, result, run_seconds=20)
        assert fake.calls[0]["timeout_seconds"] is MISSING

    @pytest.mark.parametrize("bad", [0, -5, 1.5, "60", None, True])
    def test_a_refused_value_is_the_value_error_before_run_script_runs(
        self, tmp_path: Path, bad: Any
    ) -> None:
        project, result = _setup(tmp_path)
        Path(result).write_text("old report", encoding="utf-8")
        fake = RecordingRunScript(result)
        with pytest.raises(ValueError, match=r".") as caught:
            _campaign(_adapter_with(fake), project, result, run_seconds=bad)
        assert repr(bad) in str(caught.value)
        assert fake.calls == []
        assert not Path(result).exists()  # deleted before, as always

    def test_the_credentials_flag_is_still_passed_on(self, tmp_path: Path) -> None:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        _campaign(_adapter_with(fake), project, result, run_seconds=90, with_credentials=False)
        assert "set_specific_credentials" not in fake.calls[0]["script_content"]
        assert "range(90)" in fake.calls[0]["script_content"]


class _tmp:
    def __enter__(self) -> Path:
        import tempfile

        self._dir = tempfile.TemporaryDirectory()
        return Path(self._dir.name)

    def __exit__(self, *exc: object) -> None:
        self._dir.cleanup()


# ------------------------------------------------------------------------------ S-4b4

HANGS = """
    hang(60)
"""

STILL_RUNNING_AFTER_THE_LIMIT = """
    import sys
    hang(120)  # the adapter kills it at the 1 s limit; a stall of seconds cannot end it first
    sys.exit(0)
"""

ENDS_AFTER_TWO_SECONDS = """
    import sys
    hang(2)
    sys.exit(0)
"""


# At module level, not in the class: mutmut runs a test from a second instance, which a class
# method under @given fails (Hypothesis' differing_executors health check).
@given(
    seconds=st.integers(min_value=61, max_value=100_000),
    base=st.integers(min_value=1, max_value=10_000),
)
@settings(max_examples=30, deadline=None)
def test_the_extra_time_is_run_seconds_minus_the_default(seconds: int, base: int) -> None:
    """S-4b3 (part of TestCampaignPassesRunSecondsOn)."""
    with pytest.MonkeyPatch.context() as mp, _tmp() as tmp_path:
        project, result = _setup(tmp_path)
        fake = RecordingRunScript(result)
        mp.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", base)
        _campaign(_adapter_with(fake), project, result, run_seconds=seconds)
    assert fake.calls[0]["timeout_seconds"] == base + (seconds - DEFAULT_SECONDS)


class TestRunScriptTimeoutSeconds:
    def _adapter(self, tmp_path: Path, body: str) -> Codesys35Adapter:
        return Codesys35Adapter(_stand_in(tmp_path, body), env=_env(tmp_path))

    def test_a_number_replaces_the_default_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 900)
        adapter = self._adapter(tmp_path, HANGS)
        started = time.monotonic()
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n", timeout_seconds=2)
        assert time.monotonic() - started < 30
        assert str(caught.value).startswith(
            "CODESYS script did not signal completion within 2 seconds."
        )

    def test_the_number_is_shown_as_given(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        adapter = self._adapter(tmp_path, HANGS)
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n", timeout_seconds=2.5)
        assert str(caught.value).startswith(
            "CODESYS script did not signal completion within 2.5 seconds."
        )

    def test_none_means_the_class_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 2)
        adapter = self._adapter(tmp_path, HANGS)
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n", timeout_seconds=None)
        assert str(caught.value).startswith(
            "CODESYS script did not signal completion within 2 seconds."
        )

    def test_without_the_keyword_it_is_the_class_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 2)
        adapter = self._adapter(tmp_path, HANGS)
        with pytest.raises(RuntimeError) as caught:
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")
        assert "within 2 seconds." in str(caught.value)

    def test_a_longer_number_gives_a_slow_job_time_to_finish(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 1)
        adapter = self._adapter(tmp_path, ENDS_AFTER_TWO_SECONDS)
        result = adapter._run_script(str(tmp_path / "p.project"), "pass\n", timeout_seconds=60)
        assert result.returncode == 0

    def test_the_same_slow_job_times_out_with_the_short_class_limit(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Codesys35Adapter, "SCRIPT_TIMEOUT_SECONDS", 1)
        adapter = self._adapter(tmp_path, STILL_RUNNING_AFTER_THE_LIMIT)
        with pytest.raises(RuntimeError, match=r"within 1 seconds\."):
            adapter._run_script(str(tmp_path / "p.project"), "pass\n")

    def test_the_timeout_keyword_is_after_the_old_parameters(self, tmp_path: Path) -> None:
        import inspect

        params = inspect.signature(Codesys35Adapter._run_script).parameters
        assert "timeout_seconds" in params
        assert params["timeout_seconds"].default is None
        assert params["timeout_seconds"].kind in (
            inspect.Parameter.KEYWORD_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
