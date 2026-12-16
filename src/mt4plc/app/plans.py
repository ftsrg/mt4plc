"""``plan import | merge | render`` (plan §3.4, §3.6). Plans are optional (plan §1 goal 2a)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.app.workspace import open_workspace
from mt4plc.errors import UsageError
from mt4plc.model import PlanRecord
from mt4plc.plans import PlanFormatError, TestPlan, merge, parse_origin, read_csv, write_csv
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from mt4plc.app.workspace import Services, Workspace
    from mt4plc.config import Target
    from mt4plc.model import Session

MIN_ID_PREFIX = 8
MIN_MERGE = 2


def _relative(ws: Workspace, path: Path) -> str:
    """``path`` relative to the config folder when it is inside it, else absolute.

    The recorded path is read again later relative to the config folder (``plan render <id>``),
    so a path outside it must not depend on the folder the command was started in.
    """
    resolved = path.resolve()
    try:
        return resolved.relative_to(ws.config.root.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def plan_import(config_path: Path, services: Services, *, path: Path, origin: str) -> PlanRecord:
    """Record a plan file and its origin in the session."""
    try:
        parsed_origin = parse_origin(origin)
    except PlanFormatError as error:
        raise UsageError(f"--origin: {error}") from None
    ws = open_workspace(config_path, services)
    ws.load_session()  # a valid session is needed before anything is read
    plan = ws.read_plan(path, parsed_origin)
    recorded_path = _relative(ws, path)

    def add(current: Session) -> Session:
        known = current.plan(plan.id)
        record = PlanRecord(
            id=plan.id,
            path=recorded_path,
            target=plan.target,
            origin=plan.origin,
            rendered=None if known is None else known.rendered,
        )
        return current.with_plan(record)

    record = ws.update_session(add).plan(plan.id)
    assert record is not None
    return record


def plan_merge(paths: Sequence[Path], output: Path) -> TestPlan:
    """Write the merge of the plan files (two or more) to ``output``; needs no config or session.

    The merged plan's origin names the ids of the plans merged (``merge:<id>,<id>``): give it to
    ``plan import --origin`` when the merged file is imported.
    """
    if len(paths) < MIN_MERGE:
        raise UsageError("plan merge needs at least two plan files")
    plans = []
    for path in paths:
        try:
            plans.append(TestPlan(read_csv(path.read_text(encoding=ENCODING))))
        except OSError as error:
            raise UsageError(f"cannot read {path}: {error.strerror or error}") from None
        except PlanFormatError as error:
            raise UsageError(f"{path}: {error}") from None
    try:
        merged = merge(*plans)
    except PlanFormatError as error:
        raise UsageError(str(error)) from None
    try:
        output.write_text(write_csv(merged.rows), encoding=ENCODING, newline="\n")
    except OSError as error:
        raise UsageError(f"cannot write {output}: {error.strerror or error}") from None
    return merged


def find_plan(ws: Workspace, session: Session, plan: str) -> tuple[TestPlan, str, Target]:
    """The plan named by ``plan`` (a file path, or the id or an id prefix of an imported plan),
    the path to record for it, and its configured target (``plan render``, ``run --plan``).
    """
    candidate = ws.config.root / plan
    if candidate.is_file():
        test_plan = ws.read_plan(candidate)
        path = _relative(ws, candidate)
    else:
        prefix = plan.removeprefix("sha256:")
        matches = [p for p in session.plans if p.id.removeprefix("sha256:").startswith(prefix)]
        if len(prefix) < MIN_ID_PREFIX or len(matches) != 1:
            raise UsageError(f"{plan} is neither a plan file nor the id of exactly one known plan")
        (known,) = matches
        # The session already knows this plan, so ``ws.render`` keeps the recorded origin.
        test_plan = ws.read_plan(ws.config.root / known.path)
        if test_plan.id != known.id:
            raise UsageError(
                f"{known.path} no longer holds plan {known.id} (it now holds {test_plan.id}); "
                "import it again or render the file by its path"
            )
        path = known.path
    target = ws.config.target(test_plan.target)
    if target is None:
        raise UsageError(f"the plan is for {test_plan.target}, which is not a configured target")
    return test_plan, path, target


def plan_render(config_path: Path, services: Services, *, plan: str) -> PlanRecord:
    """Render a plan (a file path, or the id or an id prefix of an imported plan)."""
    ws = open_workspace(config_path, services)
    test_plan, path, target = find_plan(ws, ws.load_session(), plan)
    session = ws.update_session(lambda current: ws.render(test_plan, target, current, path=path)[1])
    record = session.plan(test_plan.id)
    assert record is not None
    return record
