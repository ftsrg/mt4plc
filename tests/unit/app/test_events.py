"""app/events.py: structured events (plan §3.8 item 2)."""

from __future__ import annotations

import pytest

from mt4plc.app.events import (
    LOG,
    MUTANT_RESULT,
    STAGE_FINISHED,
    STAGE_STARTED,
    Event,
    ignore,
    log,
    stage,
)


def test_event_kinds() -> None:
    assert (STAGE_STARTED, STAGE_FINISHED, MUTANT_RESULT, LOG) == (
        "stage_started",
        "stage_finished",
        "mutant_result",
        "log",
    )


def test_event_json_puts_the_kind_first() -> None:
    event = Event(MUTANT_RESULT, {"mutant": "m_1", "status": "dead"})
    assert event.to_json() == {"event": "mutant_result", "mutant": "m_1", "status": "dead"}
    assert next(iter(event.to_json())) == "event"
    assert Event(LOG).to_json() == {"event": "log"}


def test_log() -> None:
    events: list[Event] = []
    log(events.append, "hello")
    log(events.append, "careful", level="warning")
    assert events == [
        Event(LOG, {"level": "info", "message": "hello"}),
        Event(LOG, {"level": "warning", "message": "careful"}),
    ]


def test_ignore_accepts_anything() -> None:
    ignore(Event(LOG))  # no error, nothing to observe


def _clock(*values: float) -> object:
    times = iter(values)
    return lambda: next(times)


def test_stage_reports_start_and_finish_with_elapsed_seconds() -> None:
    events: list[Event] = []
    with stage(events.append, "compile", clock=_clock(10.0, 12.5)):  # type: ignore[arg-type]
        events.append(Event("inside"))
    assert events == [
        Event(STAGE_STARTED, {"stage": "compile"}),
        Event("inside"),
        Event(STAGE_FINISHED, {"stage": "compile", "ok": True, "elapsed_s": 2.5}),
    ]


def test_stage_reports_failure_and_reraises() -> None:
    events: list[Event] = []
    with (
        pytest.raises(RuntimeError, match="boom"),
        stage(events.append, "run", clock=_clock(1.0, 4.0)),  # type: ignore[arg-type]
    ):
        raise RuntimeError("boom")
    assert events[-1] == Event(STAGE_FINISHED, {"stage": "run", "ok": False, "elapsed_s": 3.0})
