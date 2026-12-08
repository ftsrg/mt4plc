"""The state a use case works on: config, platform, project, session and the ``.mt4plc`` folder.

Layout of ``.mt4plc/`` (next to the config file; git-ignored):

* ``session.json``: the session (plan §3.5);
* ``session.lock``: held while a command reads, changes and writes the session (never removed);
* ``run.lock``: the run lock (plan §3.8);
* ``rendered/<plan hex>/manifest.json`` and ``rendered/<plan hex>/files/...``: rendered plans;
* ``work/<run id>/``: working copies of runs (the user's sources are never written).
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from mt4plc.app.events import EventSink, ignore
from mt4plc.app.runlock import LockHolder, RunLock
from mt4plc.config import load_config, validate_objects
from mt4plc.errors import ConfigError, ToolFailure, UsageError
from mt4plc.model import PlanRecord, RenderedRecord, Session, SessionFormatError
from mt4plc.model.session import session_from_json, session_to_json
from mt4plc.model.source import sha256_text
from mt4plc.plans import Manifest, ManifestFormatError, PlanFormatError, TestPlan, read_csv
from mt4plc.platforms.base import PLATFORMS, RenderedTests, ResolveError, TestRef
from mt4plc.sysinfo import host_name, pid_alive, unlock_file, wait_lock_file
from mt4plc.textfile import ENCODING, long_path

if TYPE_CHECKING:
    from mt4plc.config import Config, Target
    from mt4plc.platforms.base import Platform, Project

STATE_DIR = ".mt4plc"
SESSION_FILE = "session.json"
LOCK_FILE = "run.lock"
SESSION_LOCK_FILE = "session.lock"
# The session lock is held for one read-change-write (milliseconds), so a long wait means a hung
# or very slow command.
SESSION_LOCK_WAIT_S = 30.0
_OPEN_FLAGS = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
RENDERED_DIR = "rendered"
WORK_DIR = "work"
MANIFEST_FILE = "manifest.json"


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Services:
    """Collaborators a use case needs from outside; tests replace them."""

    platforms: Mapping[str, Platform] = field(default_factory=lambda: PLATFORMS)
    on_event: EventSink = ignore
    now: Callable[[], datetime] = _utc_now
    pid: int = field(default_factory=os.getpid)
    host: str = field(default_factory=host_name)
    is_alive: Callable[[int], bool] = pid_alive


class Workspace:
    def __init__(self, config: Config, services: Services) -> None:
        self.config = config
        self.services = services
        self.platform = config.platform
        self.state_dir = config.root / STATE_DIR
        self.session_path = self.state_dir / SESSION_FILE

    @property
    def on_event(self) -> EventSink:
        return self.services.on_event

    @cached_property
    def project(self) -> Project:
        try:
            return self.platform.open_project(self.config.project_path, self.config.settings)
        except OSError as error:
            raise ConfigError(
                f"cannot open the project {self.config.project_path}: {error.strerror or error}"
            ) from None

    def validate(self) -> None:
        """The config rules that need the project (rules 2, 3, 6)."""
        validate_objects(self.config, self.project)

    def now_iso(self) -> str:
        return self.services.now().isoformat(timespec="seconds")

    # ------------------------------------------------------------------ session
    def has_session(self) -> bool:
        return self.session_path.is_file()

    def _require_session(self) -> None:
        if not self.has_session():
            raise UsageError(f"no session in {self.state_dir}; run `mt4plc init` first")

    def load_session(self) -> Session:
        self._require_session()
        try:
            text = self.session_path.read_text(encoding=ENCODING)
            session = session_from_json(json.loads(text))
        except (ValueError, SessionFormatError) as error:
            raise UsageError(f"{self.session_path} is not a valid session: {error}") from None
        if session.platform != self.platform.name:
            raise UsageError(
                f"the session is for platform {session.platform!r}, the config for "
                f"{self.platform.name!r}; remove {self.state_dir} to start over"
            )
        return session

    @contextmanager
    def session_lock(self) -> Iterator[None]:
        """Hold ``.mt4plc/session.lock`` (an OS-level lock) for one read-change-write.

        Every command that saves the session does so under this lock, through
        :meth:`update_session` (``init`` uses the lock directly), so no save is lost to another
        command's stale copy. It is separate from the run lock: ``mutants exclude`` or
        ``plan import`` can save while a run is executing.
        """
        self.state_dir.mkdir(exist_ok=True)  # the config folder exists: it holds the config file
        path = self.state_dir / SESSION_LOCK_FILE
        fd = os.open(path, _OPEN_FLAGS)
        try:
            if not wait_lock_file(fd, SESSION_LOCK_WAIT_S):
                raise ToolFailure(
                    f"{path} stayed locked for {SESSION_LOCK_WAIT_S:g} s: another mt4plc command "
                    "is saving the session and does not finish"
                )
            try:
                yield
            finally:
                unlock_file(fd)
        finally:
            os.close(fd)

    def update_session(self, change: Callable[[Session], Session]) -> Session:
        """Apply ``change`` to the session as it is on disk now, and save the result.

        The read, the change and the write happen under :meth:`session_lock`, so what other
        commands saved meanwhile is kept. ``change`` may raise to save nothing.
        """
        self._require_session()  # before the lock, which would create .mt4plc
        with self.session_lock():
            session = change(self.load_session())
            self.save_session(session)
        return session

    def save_session(self, session: Session) -> None:
        """Write the session file. Callers hold :meth:`session_lock` (see update_session)."""
        session = session.with_config_hash(self.config.config_hash)
        self.state_dir.mkdir(exist_ok=True)  # the config folder exists: it holds the config file
        tmp = self.session_path.with_suffix(".json.tmp")  # pragma: no mutate - temp name unseen
        text = json.dumps(session_to_json(session), indent=2) + "\n"
        tmp.write_text(
            text,
            encoding=ENCODING,  # pragma: no mutate - json.dumps escapes non-ASCII: text is ASCII
            newline="\n",
        )
        os.replace(tmp, self.session_path)

    # ------------------------------------------------------------------ lock
    def run_lock(self, command: str) -> RunLock:
        holder = LockHolder(
            pid=self.services.pid,
            command=command,
            started_at=self.now_iso(),
            host=self.services.host,
        )
        return RunLock(self.state_dir / LOCK_FILE, holder, is_alive=self.services.is_alive)

    # ------------------------------------------------------------------ hashes
    def pou_hash(self, name: str) -> str | None:
        """Current hash of a POU in the project, or of a rendered test FB; ``None`` if gone.

        A POU with children (METHODs, PROPERTYs) hashes its own hash and theirs, in order, so that
        a change in a child also makes the POU's verdicts stale.
        """
        try:
            ref = self.project.resolve(name)
            hashes = [self.project.read(p).pou_hash() for p in (ref, *self.project.children(ref))]
        except ResolveError:
            hashes = []
        if len(hashes) == 1:
            return hashes[0]
        if hashes:
            return sha256_text(" ".join(hashes))
        for rendered in self.all_rendered():
            if rendered.manifest.test_fb.upper() == name.upper():
                return rendered_hash(rendered)
        return None

    def current_test_fbs(self) -> dict[str, str | None]:
        """The test FB that evaluates each configured target now (plan §3.3a, verdict staleness).

        A target with ``test`` has that FB; a target with ``plan`` has the test FB rendered from the
        plan its file holds now. ``None`` when it cannot be known without new work: the test FB
        does not resolve, the plan is unreadable, or it is not rendered yet (``check`` renders it).
        """
        return {target.fb: self._current_test_fb(target) for target in self.config.targets}

    def _current_test_fb(self, target: Target) -> str | None:
        if target.plan is None:
            assert target.test is not None  # config validation: exactly one of test / plan
            try:
                return self.project.resolve(target.test).pou
            except ResolveError:
                return None
        try:
            rendered = self.load_rendered(self.read_plan(self.config.root / target.plan).id)
        except UsageError:
            return None
        return None if rendered is None else rendered.manifest.test_fb

    def current_hashes(self, names: Iterable[str]) -> dict[str, str]:
        hashes: dict[str, str] = {}
        for name in dict.fromkeys(names):
            value = self.pou_hash(name)
            if value is not None:
                hashes[name] = value
        return hashes

    # ------------------------------------------------------------------ plans and rendered tests
    def read_plan(self, path: Path, origin: Mapping[str, str] | None = None) -> TestPlan:
        try:
            text = path.read_text(encoding=ENCODING)
        except OSError as error:
            raise UsageError(f"cannot read the plan {path}: {error.strerror or error}") from None
        try:
            if origin is None:
                return TestPlan(read_csv(text))
            return TestPlan(read_csv(text), origin=origin)
        except PlanFormatError as error:
            raise UsageError(f"{path}: {error}") from None

    def rendered_dir(self, plan_id: str) -> Path:
        return self.state_dir / RENDERED_DIR / plan_id.removeprefix("sha256:")

    def load_rendered(self, plan_id: str) -> RenderedTests | None:
        shown = self.rendered_dir(plan_id) / MANIFEST_FILE
        directory = long_path(self.rendered_dir(plan_id))  # the store's paths pass 260 characters
        manifest_path = directory / MANIFEST_FILE
        if not manifest_path.is_file():
            return None
        try:
            manifest = Manifest.from_json(json.loads(manifest_path.read_text(encoding=ENCODING)))
            # Bytes, not text mode: save_rendered writes the files untranslated, so a CRLF in a
            # rendered file must come back as CRLF (its hash is part of the run's staleness check).
            files = {
                name: (directory / "files" / name).read_bytes().decode(ENCODING)
                for name in manifest.files
            }
        except (OSError, ValueError, ManifestFormatError) as error:
            raise UsageError(f"{shown} is not a valid rendered plan: {error}") from None
        return RenderedTests(files=files, manifest=manifest)

    def all_rendered(self) -> list[RenderedTests]:
        root = long_path(self.state_dir / RENDERED_DIR)
        if not root.is_dir():
            return []
        # A folder whose name starts with "." is a store being written (save_rendered).
        names = sorted(p.name for p in root.iterdir() if p.is_dir() and p.name[0] != ".")
        found = (self.load_rendered(name) for name in names)
        return [r for r in found if r is not None]

    @staticmethod
    def stored_form(rendered: RenderedTests) -> RenderedTests:
        """``rendered`` as the store keeps it: the manifest lists its files in path order."""
        manifest = Manifest(
            plan_id=rendered.manifest.plan_id,
            renderer=rendered.manifest.renderer,
            test_fb=rendered.manifest.test_fb,
            cases=rendered.manifest.cases,
            semantics=rendered.manifest.semantics,
            files=tuple(sorted(rendered.files)),
        )
        return RenderedTests(files=rendered.files, manifest=manifest)

    def save_rendered(self, rendered: RenderedTests) -> str:
        """Write a rendered plan; returns the manifest path relative to the config folder.

        The plan is written to a hidden folder next to its final one and moved into place, so a
        failure (a full disk, a path the system refuses) leaves the previous store, or none, and
        never a half-written one.
        """
        stored = self.stored_form(rendered)
        final = long_path(self.rendered_dir(rendered.manifest.plan_id))
        staging = final.with_name(f".{final.name}.new")
        shutil.rmtree(staging, ignore_errors=True)
        try:
            for name, text in stored.files.items():
                path = staging / "files" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding=ENCODING, newline="")
            (staging / MANIFEST_FILE).write_text(
                json.dumps(stored.manifest.to_json(), indent=2) + "\n",
                encoding=ENCODING,  # pragma: no mutate - json.dumps escapes non-ASCII: ASCII text
                newline="\n",
            )
            shutil.rmtree(final, ignore_errors=True)
            os.replace(staging, final)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        manifest_path = self.rendered_dir(rendered.manifest.plan_id) / MANIFEST_FILE
        return manifest_path.relative_to(self.config.root).as_posix()

    def render(
        self, plan: TestPlan, target: Target, session: Session, *, path: str
    ) -> tuple[RenderedTests, Session]:
        """Render ``plan`` for ``target`` and record it in the session.

        ``path`` is the file the plan was read from, as recorded in the session. The origin
        recorded at import is kept; a plan never imported gets ``plan.origin``.
        """
        if plan.target.upper() != target.fb.upper():
            raise ConfigError(f"the plan is for {plan.target}, but the target is {target.fb}")
        # Rendering depends on the project (the FB's interface gives the variable types), not only
        # on the plan, so it is done every time and the store is rewritten when it differs.
        stored = self.load_rendered(plan.id)
        rendered = self.stored_form(self.platform.renderer.render(plan, target, self.project))
        if stored == rendered:
            manifest_path = (
                (self.rendered_dir(plan.id) / MANIFEST_FILE)
                .relative_to(self.config.root)
                .as_posix()
            )
        else:
            manifest_path = self.save_rendered(rendered)
        known = session.plan(plan.id)
        record = PlanRecord(
            id=plan.id,
            path=path,
            target=plan.target,
            origin=known.origin if known is not None else plan.origin,
            rendered=RenderedRecord(renderer=rendered.manifest.renderer, manifest=manifest_path),
        )
        return rendered, session.with_plan(record)

    @staticmethod
    def plan_records(session: Session, refs: Iterable[TestRef]) -> tuple[PlanRecord, ...]:
        """The session's records of the plans that ``refs`` were rendered from."""
        records = []
        for ref in refs:
            if ref.rendered is not None:
                record = session.plan(ref.rendered.manifest.plan_id)
                assert record is not None  # test_ref recorded it
                records.append(record)
        return tuple(records)

    def test_ref(self, target: Target, session: Session) -> tuple[TestRef, Session]:
        """The tests of ``target``: its own test FB, or the tests rendered from its plan."""
        if target.plan is None:
            assert target.test is not None  # config validation: exactly one of test / plan
            return TestRef(test_fb=self.project.resolve(target.test).pou), session
        plan = self.read_plan(self.config.root / target.plan)
        rendered, session = self.render(plan, target, session, path=target.plan)
        return TestRef(test_fb=rendered.manifest.test_fb, rendered=rendered), session

    def plan_ids(self) -> tuple[str, ...]:
        """Ids of the plans named in the config (part of the check's cache key)."""
        return tuple(
            self.read_plan(self.config.root / t.plan).id for t in self.config.targets if t.plan
        )


def rendered_hash(rendered: RenderedTests) -> str:
    """Hash of rendered tests: their files, in path order."""
    parts = []
    for name in sorted(rendered.files):
        parts.append(f"{name}\0{rendered.files[name]}\0")
    return sha256_text("".join(parts))


def open_workspace(config_path: Path, services: Services) -> Workspace:
    return Workspace(load_config(config_path, services.platforms), services)
