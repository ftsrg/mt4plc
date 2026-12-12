"""``init`` and ``check`` (plan §3.3): validate, then compile and run the unmutated tests.

A check is cached: it is reused while the project sources, the config and the plans it covered are
unchanged, unless a baseline run is asked for and the cached check skipped it.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.app.events import log, stage
from mt4plc.app.workspace import open_workspace
from mt4plc.errors import BaselineFailed, ToolFailure, UsageError
from mt4plc.model import CheckRecord, PlanRecord, Session
from mt4plc.platforms.base import CheckRequired, Suite

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.app.workspace import Services, Workspace


@dataclass(frozen=True)
class InitResult:
    config: str
    platform: str
    project: str
    targets: tuple[str, ...]
    session: str
    created: bool

    def to_json(self) -> dict[str, object]:
        return {
            "config": self.config,
            "platform": self.platform,
            "project": self.project,
            "targets": list(self.targets),
            "session": self.session,
            "created": self.created,
        }


def init(config_path: Path, services: Services) -> InitResult:
    """Validate the config against the project and create (or keep) the session."""
    ws = open_workspace(config_path, services)
    with stage(ws.on_event, "validate"):
        ws.validate()
    with ws.session_lock():
        created = not ws.has_session()
        fresh = Session(
            ws.platform.name,
            ws.config.config_hash,  # pragma: no mutate - save_session stores this very value
        )
        ws.save_session(fresh if created else ws.load_session())
    return InitResult(
        config=str(ws.config.path),
        platform=ws.platform.name,
        project=str(ws.config.project_path),
        targets=tuple(t.fb for t in ws.config.targets),
        session=str(ws.session_path),
        created=created,
    )


@dataclass(frozen=True)
class CheckOutcome:
    record: CheckRecord
    cached: bool

    def to_json(self) -> dict[str, object]:
        r = self.record
        return {
            "cached": self.cached,
            "ok": r.ok,
            "baseline_ok": r.baseline_ok,
            "source_hash": r.source_hash,
            "inventory": list(r.inventory),
            "timings_s": dict(r.timings_s),
            "versions": dict(r.versions),
            "messages": list(r.messages),
            "started_at": r.started_at,
        }


def covers(check: CheckRecord, source_hash: str, config_hash: str, plan_ids: Sequence[str]) -> bool:
    """Whether ``check`` was made on these sources, this config and these plans."""
    return (
        check.source_hash == source_hash
        and check.config_hash == config_hash
        and check.plan_ids == tuple(plan_ids)
    )


def find_check(ws: Workspace, session: Session) -> CheckRecord | None:
    """The latest check of the current sources, config and plans, if any."""
    key = (ws.project.source_hash(), ws.config.config_hash, ws.plan_ids())
    return next((c for c in reversed(session.checks) if covers(c, *key)), None)


def require_valid_check(ws: Workspace, session: Session) -> CheckRecord:
    """The check that allows mutation work now; raises with the command to run otherwise."""
    check = find_check(ws, session)
    if check is None:
        raise CheckRequired("no check of the current sources and config; run `mt4plc check` first")
    if not check.ok:
        raise ToolFailure(
            "the last check of the current sources failed; fix it, then `mt4plc check`"
        )
    if check.baseline_ok is False:
        raise BaselineFailed(
            "the unmutated tests failed in the last check; fix them, then `mt4plc check`"
        )
    return check


def require_timeout(timeout_s: float | None) -> None:
    """Refuse a ``--timeout`` (of ``check`` or ``run``) that is not a positive, finite number."""
    if timeout_s is not None and not 0 < timeout_s < math.inf:
        raise UsageError(f"--timeout must be a positive number of seconds, not {timeout_s}")


def _with_plans(session: Session, plans: Sequence[PlanRecord]) -> Session:
    for plan in plans:
        session = session.with_plan(plan)
    return session


def _reusable(check: CheckRecord, *, baseline: bool) -> bool:
    """A passed check is reused; one without a baseline only when no baseline is asked for.

    A failed check (or failed baseline) is never reused: running ``check`` again retries it.
    """
    if not check.ok:
        return False
    return check.baseline_ok is True or (not baseline and check.baseline_ok is None)


def check(
    config_path: Path,
    services: Services,
    *,
    baseline: bool = True,
    timeout_s: float | None = None,
) -> CheckOutcome:
    """Check the project, or reuse the last check of these sources (see :func:`_reusable`).

    ``timeout_s`` bounds the baseline run as ``run --timeout`` bounds a run (``None``: the
    platform's default, 60 s for codesys); a reused check is not run again, whatever the timeout.
    """
    require_timeout(timeout_s)
    ws = open_workspace(config_path, services)
    session = ws.load_session()
    with stage(ws.on_event, "validate"):
        ws.validate()
    cached = find_check(ws, session)
    if cached is not None and _reusable(cached, baseline=baseline):
        log(ws.on_event, "the sources are unchanged since the last check; reusing it")
        return CheckOutcome(cached, cached=True)

    with ws.run_lock("check"):
        suites = []
        with stage(ws.on_event, "check"):
            for target in ws.config.targets:
                tests, session = ws.test_ref(target, session)
                suites.append(Suite(target, tests))
            # One check of every target: one harness and one baseline run (phase 4b).
            checked = ws.platform.runner.check(
                tuple(suites), ws.project, baseline=baseline, timeout_s=timeout_s
            )
        record = dataclasses.replace(
            checked,
            source_hash=ws.project.source_hash(),
            started_at=ws.now_iso(),
            config_hash=ws.config.config_hash,
            plan_ids=ws.plan_ids(),
        )
        plans = ws.plan_records(session, (s.tests for s in suites))
        ws.update_session(lambda current: _with_plans(current, plans).with_check(record))

    details = "; ".join(record.messages)
    if not record.ok:
        raise ToolFailure(f"check failed: {details or 'no details'}")
    if record.baseline_ok is False:
        raise BaselineFailed(f"the unmutated tests failed: {details or 'no details'}")
    return CheckOutcome(record, cached=False)
