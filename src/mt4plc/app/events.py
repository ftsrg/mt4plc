"""Structured progress events (plan §3.8): use cases report progress through ``on_event``.

The CLI renders events as text, ``--json-events`` streams them as JSON lines, and a later web UI
could forward them. Kinds used in release 1: ``stage_started``, ``stage_finished``,
``mutant_result`` and ``log``.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field

STAGE_STARTED = "stage_started"
STAGE_FINISHED = "stage_finished"
MUTANT_RESULT = "mutant_result"
LOG = "log"


@dataclass(frozen=True)
class Event:
    kind: str
    data: Mapping[str, object] = field(default_factory=dict)

    def to_json(self) -> dict[str, object]:
        return {"event": self.kind, **self.data}


type EventSink = Callable[[Event], None]


def ignore(event: Event) -> None:
    """An ``on_event`` that drops every event."""


def log(on_event: EventSink, message: str, level: str = "info") -> None:
    on_event(Event(LOG, {"level": level, "message": message}))


@contextmanager
def stage(
    on_event: EventSink, name: str, clock: Callable[[], float] = time.perf_counter
) -> Iterator[None]:
    """Emit ``stage_started``, then ``stage_finished`` with ``ok`` and the elapsed seconds."""
    on_event(Event(STAGE_STARTED, {"stage": name}))
    start = clock()
    ok = False
    try:
        yield
        ok = True
    finally:
        on_event(Event(STAGE_FINISHED, {"stage": name, "ok": ok, "elapsed_s": clock() - start}))
