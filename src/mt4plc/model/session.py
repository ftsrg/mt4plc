"""The session: ``.mt4plc/session.json``, schema ``mt4plc.session/2`` (plan §3.5).

The session is the tool's memory between commands. Its history is kept by appending: checks, runs
and analyses are only ever added. Mutants are added when generated (regeneration keeps existing ids
and their exclusions); an exclusion is recorded on the mutant itself.

Fields beyond the plan's example are marked *provisional* below and listed in the phase 1 report.

**Schema 2** (phase 6, provisional; author's decision of 2026-12-10: verdicts scoped per target):

* every run result also holds one :class:`TargetResult` per evaluating target (``by_target``):
  the verdict of that target's tests alone;
* a run records the plan each target's tests were rendered from (``plans``) and the ``run --plan``
  override, if any (``override``);
* an analysis result names the target it was analysed against (``target``) and holds one hash
  over the sources of its job (``sources_hash``), replacing schema 1's ``pou_hash``;
* ``plan_checks``: the checks of the plans used as ``run --plan`` overrides.

A schema 1 session is migrated when it is read (:func:`session_from_json`) and written as schema 2
at the next save. Run results are split by target with :func:`split_by_target`, from the test FBs
that qualify their killing tests. A schema 1 analysis result has no target and no sources hash: it
is read with ``target = None`` (it applies to every target) and is always stale, because the hash
of its sources was never recorded.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from mt4plc.model.mutant import RUN_STATUSES, Exclusion, Mutant, MutantStatus
from mt4plc.model.source import SourceRef

SCHEMA = "mt4plc.session/2"
SCHEMA_1 = "mt4plc.session/1"  # read and migrated (see the module docstring)

type JsonObject = dict[str, object]


class SessionFormatError(ValueError):
    """The session file does not follow the schema."""


@dataclass(frozen=True)
class CheckRecord:
    """The result of ``check`` on one source state (plan §3.3).

    ``baseline_ok`` is ``None`` when the baseline run was skipped (``--no-baseline``).
    Provisional fields: ``versions``, ``messages``, ``started_at``, and ``config_hash`` /
    ``plan_ids`` (the config and the plans the check covered, so that adding a target or changing a
    plan asks for a new check).
    """

    source_hash: str
    ok: bool
    baseline_ok: bool | None
    inventory: tuple[str, ...] = ()
    timings_s: Mapping[str, float] = field(default_factory=dict)
    versions: Mapping[str, str] = field(default_factory=dict)
    messages: tuple[str, ...] = ()
    started_at: str = ""
    config_hash: str = ""
    plan_ids: tuple[str, ...] = ()

    def valid_for(self, source_hash: str) -> bool:
        """Whether this check allows mutation work on sources with ``source_hash``."""
        return self.ok and self.baseline_ok is not False and self.source_hash == source_hash


@dataclass(frozen=True)
class RenderedRecord:
    renderer: str
    manifest: str


@dataclass(frozen=True)
class PlanRecord:
    """A test plan known to the session. Provisional field: ``target``."""

    id: str
    path: str
    target: str
    origin: Mapping[str, str]
    rendered: RenderedRecord | None = None


@dataclass(frozen=True)
class TargetResult:
    """The verdict of one target's tests on one mutant in one run (schema 2).

    ``target`` is the target FB; ``None`` only for a schema 1 result whose evaluating test FB had
    no recorded target (it then counts for every target). ``test_fb`` is the test FB that
    evaluated the mutant (``None``: not recorded). ``killing_tests`` are the kills of that test
    FB's tests, qualified by it.
    """

    target: str | None
    status: MutantStatus
    test_fb: str | None = None
    killing_tests: tuple[str, ...] = ()

    def is_for(self, target: str) -> bool:
        """Whether this result counts for ``target`` (case-insensitive; ``None`` counts for all)."""
        return self.target is None or self.target.upper() == target.upper()


@dataclass(frozen=True)
class MutantResult:
    """One mutant's result in a run: over all evaluating test FBs, and per target (``by_target``).

    A runner returns it without ``by_target``; ``run`` adds it with :func:`split_by_target`.
    """

    status: MutantStatus
    evaluated_by: tuple[str, ...] = ()
    killing_tests: tuple[str, ...] = ()
    by_target: tuple[TargetResult, ...] = ()

    def for_target(self, target: str) -> TargetResult | None:
        """The result of ``target``'s tests, if they evaluated the mutant (see TargetResult)."""
        return next((r for r in self.by_target if r.is_for(target)), None)


def qualified_by(test: str, test_fb: str) -> bool:
    """Whether the killing test ``test`` (``<test FB>.<test>``) belongs to ``test_fb``."""
    return test.upper().startswith(test_fb.upper() + ".")


def split_by_target(result: MutantResult, targets: Mapping[str, str]) -> MutantResult:
    """``result`` with one :class:`TargetResult` per evaluating test FB, in their order.

    ``targets`` maps each target FB of the run to its test FB. A kill counts for the target whose
    test FB qualifies it (plan §3.3a: ``killing_tests`` are qualified by their test FB): that
    target's verdict is ``dead``, the other evaluating targets' ``live``. A ``compile_error`` is
    the verdict of every evaluating target. A test FB with no target in ``targets`` gives a result
    with ``target = None``, and so does a result without evaluating test FBs (schema 1 only).
    """
    target_of = {test_fb.upper(): fb for fb, test_fb in targets.items()}
    parts: list[TargetResult] = []
    for test_fb in result.evaluated_by:
        kills = tuple(t for t in result.killing_tests if qualified_by(t, test_fb))
        if result.status is MutantStatus.COMPILE_ERROR:
            status = MutantStatus.COMPILE_ERROR
        else:
            status = MutantStatus.DEAD if kills else MutantStatus.LIVE
        parts.append(TargetResult(target_of.get(test_fb.upper()), status, test_fb, kills))
    if not parts:
        parts.append(TargetResult(None, result.status, None, result.killing_tests))
    return dataclasses.replace(result, by_target=tuple(parts))


@dataclass(frozen=True)
class RunRecord:
    """One run over a selection of mutants (plan §3.3a).

    Provisional fields: ``started_at``; ``targets`` (target FB -> test FB used); ``pou_hashes``
    (hash of every mutated POU and every target FB, to tell when a verdict goes stale). Schema 2:
    ``plans`` (target FB -> id of the plan its tests were rendered from in this run) and
    ``override`` (the plan id given to ``run --plan``, or ``None``).
    """

    id: str
    source_hash: str
    selection: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    targets: Mapping[str, str] = field(default_factory=dict)
    pou_hashes: Mapping[str, str] = field(default_factory=dict)
    test_fb_hashes: Mapping[str, str] = field(default_factory=dict)
    baseline: Mapping[str, bool] = field(default_factory=dict)
    timings_s: Mapping[str, float] = field(default_factory=dict)
    results: Mapping[str, MutantResult] = field(default_factory=dict)
    started_at: str = ""
    plans: Mapping[str, str] = field(default_factory=dict)
    override: str | None = None

    def tests_of(self, target: str) -> str | None:
        """What evaluated ``target`` in this run: its plan id, else its test FB (``None``: absent).

        ``target`` is matched case-insensitively with the recorded target FBs.
        """
        for recorded in (self.plans, self.targets):
            for fb, value in recorded.items():
                if fb.upper() == target.upper():
                    return value
        return None

    def overridden(self, target: str) -> bool:
        """Whether ``target`` was evaluated by the ``run --plan`` override in this run."""
        return self.override is not None and self.tests_of(target) == self.override


@dataclass(frozen=True)
class AnalysisResult:
    """One mutant's analysis against one target.

    Schema 2 fields (provisional): ``target``, the target FB the mutant was analysed against
    (``None``: a schema 1 result, which counts for every target); ``sources_hash``, one hash over
    every source of the job (the target, the POUs on the call path, helpers and declarations; see
    :func:`mt4plc.plcverif.sources.source_set_hash`), ``None`` when no job was built.
    """

    outcome: str
    runtime_s: float | None = None
    plan: str | None = None
    target: str | None = None
    sources_hash: str | None = None

    def is_for(self, target: str) -> bool:
        """Whether this result counts for ``target`` (case-insensitive; ``None`` counts for all)."""
        return self.target is None or self.target.upper() == target.upper()


@dataclass(frozen=True)
class AnalysisRecord:
    tool: str
    nusmv_timeout_s: float | None = None
    results: Mapping[str, AnalysisResult] = field(default_factory=dict)


@dataclass(frozen=True)
class Session:
    platform: str
    config_hash: str
    checks: tuple[CheckRecord, ...] = ()
    plans: tuple[PlanRecord, ...] = ()
    mutants: tuple[Mutant, ...] = ()
    runs: tuple[RunRecord, ...] = ()
    analyses: tuple[AnalysisRecord, ...] = ()
    plan_checks: tuple[CheckRecord, ...] = ()  # schema 2: the checks of `run --plan` overrides

    # ------------------------------------------------------------------ queries
    def latest_check(self) -> CheckRecord | None:
        return self.checks[-1] if self.checks else None

    def mutant(self, mutant_id: str) -> Mutant | None:
        return next((m for m in self.mutants if m.id == mutant_id), None)

    def plan(self, plan_id: str) -> PlanRecord | None:
        return next((p for p in self.plans if p.id == plan_id), None)

    # ------------------------------------------------------------------ updates (new objects)
    def with_config_hash(self, config_hash: str) -> Session:
        return dataclasses.replace(self, config_hash=config_hash)

    def with_check(self, check: CheckRecord) -> Session:
        return dataclasses.replace(self, checks=(*self.checks, check))

    def with_plan(self, plan: PlanRecord) -> Session:
        """Add ``plan``, or replace the entry with the same id (e.g. once it is rendered)."""
        if self.plan(plan.id) is None:
            return dataclasses.replace(self, plans=(*self.plans, plan))
        plans = tuple(plan if p.id == plan.id else p for p in self.plans)
        return dataclasses.replace(self, plans=plans)

    def with_mutants(self, mutants: Iterable[Mutant]) -> Session:
        """Add the mutants whose ids are new; existing ones (and their exclusions) are kept.

        An existing mutant that is generated again takes the new ``file_hash``: it was reproduced
        from the file as it is now.
        """
        hashes = {m.id: m.file_hash for m in self.mutants}
        added: list[Mutant] = []
        for mutant in mutants:
            if mutant.id not in hashes:
                added.append(mutant)
            hashes[mutant.id] = mutant.file_hash
        kept = tuple(dataclasses.replace(m, file_hash=hashes[m.id]) for m in self.mutants)
        return dataclasses.replace(self, mutants=(*kept, *added))

    def with_exclusion(self, mutant_id: str, exclusion: Exclusion) -> Session:
        if self.mutant(mutant_id) is None:
            raise KeyError(mutant_id)
        mutants = tuple(
            dataclasses.replace(m, excluded=exclusion) if m.id == mutant_id else m
            for m in self.mutants
        )
        return dataclasses.replace(self, mutants=mutants)

    def with_run(self, run: RunRecord) -> Session:
        return dataclasses.replace(self, runs=(*self.runs, run))

    def with_analysis(self, analysis: AnalysisRecord) -> Session:
        return dataclasses.replace(self, analyses=(*self.analyses, analysis))

    def with_plan_check(self, check: CheckRecord) -> Session:
        """Add the check of a ``run --plan`` override (``plan_ids`` holds the plan's id)."""
        return dataclasses.replace(self, plan_checks=(*self.plan_checks, check))


# ====================================================================== serialization


def session_to_json(session: Session) -> JsonObject:
    return {
        "schema": SCHEMA,
        "platform": session.platform,
        "config_hash": session.config_hash,
        "checks": [_check_to_json(c) for c in session.checks],
        "plans": [_plan_to_json(p) for p in session.plans],
        "mutants": [_mutant_to_json(m) for m in session.mutants],
        "runs": [_run_to_json(r) for r in session.runs],
        "analyses": [_analysis_to_json(a) for a in session.analyses],
        "plan_checks": [_check_to_json(c) for c in session.plan_checks],
    }


def session_from_json(data: object) -> Session:
    """Read a session; a schema 1 session is migrated to schema 2 (see the module docstring)."""
    obj = _as_object(data, "session")
    schema = obj.get("schema")
    if schema not in (SCHEMA, SCHEMA_1):
        raise SessionFormatError(
            f"unsupported session schema {schema!r} (expected {SCHEMA!r} or {SCHEMA_1!r})"
        )
    v1 = schema == SCHEMA_1
    plan_checks = [] if v1 else _list(obj, "plan_checks", "session")
    return Session(
        platform=_str(obj, "platform", "session"),
        config_hash=_str(obj, "config_hash", "session"),
        checks=tuple(_check_from_json(x) for x in _list(obj, "checks", "session")),
        plans=tuple(_plan_from_json(x) for x in _list(obj, "plans", "session")),
        mutants=tuple(_mutant_from_json(x) for x in _list(obj, "mutants", "session")),
        runs=tuple(_run_from_json(x, v1=v1) for x in _list(obj, "runs", "session")),
        analyses=tuple(_analysis_from_json(x, v1=v1) for x in _list(obj, "analyses", "session")),
        plan_checks=tuple(_check_from_json(x) for x in plan_checks),
    )


def _check_to_json(c: CheckRecord) -> JsonObject:
    return {
        "source_hash": c.source_hash,
        "ok": c.ok,
        "baseline_ok": c.baseline_ok,
        "inventory": list(c.inventory),
        "timings_s": dict(c.timings_s),
        "versions": dict(c.versions),
        "messages": list(c.messages),
        "started_at": c.started_at,
        "config_hash": c.config_hash,
        "plan_ids": list(c.plan_ids),
    }


def _check_from_json(data: object) -> CheckRecord:
    obj = _as_object(data, "check")
    return CheckRecord(
        source_hash=_str(obj, "source_hash", "check"),
        ok=_bool(obj, "ok", "check"),
        baseline_ok=_opt_bool(obj, "baseline_ok", "check"),
        inventory=_str_tuple(obj, "inventory", "check"),
        timings_s=_float_map(obj, "timings_s", "check"),
        versions=_str_map(obj, "versions", "check"),
        messages=_str_tuple(obj, "messages", "check"),
        started_at=_str(obj, "started_at", "check"),
        config_hash=_str(obj, "config_hash", "check"),
        plan_ids=_str_tuple(obj, "plan_ids", "check"),
    )


def _plan_to_json(p: PlanRecord) -> JsonObject:
    rendered = None
    if p.rendered is not None:
        rendered = {"renderer": p.rendered.renderer, "manifest": p.rendered.manifest}
    return {
        "id": p.id,
        "path": p.path,
        "target": p.target,
        "origin": dict(p.origin),
        "rendered": rendered,
    }


def _plan_from_json(data: object) -> PlanRecord:
    obj = _as_object(data, "plan")
    rendered = None
    raw = obj.get("rendered")
    if raw is not None:
        r = _as_object(raw, "plan.rendered")
        rendered = RenderedRecord(
            renderer=_str(r, "renderer", "plan.rendered"),
            manifest=_str(r, "manifest", "plan.rendered"),
        )
    return PlanRecord(
        id=_str(obj, "id", "plan"),
        path=_str(obj, "path", "plan"),
        target=_str(obj, "target", "plan"),
        origin=_str_map(obj, "origin", "plan"),
        rendered=rendered,
    )


def _mutant_to_json(m: Mutant) -> JsonObject:
    excluded = None
    if m.excluded is not None:
        excluded = {"reason": m.excluded.reason, "by": m.excluded.by}
    return {
        "id": m.id,
        "pou": m.ref.pou,
        "ref": {"file": m.ref.file, "child": m.ref.child},
        "line": m.line,
        "col": m.col,
        "operator": m.operator,
        "original": m.original,
        "replacement": m.replacement,
        "file_hash": m.file_hash,
        "excluded": excluded,
    }


def _mutant_from_json(data: object) -> Mutant:
    obj = _as_object(data, "mutant")
    ref = _as_object(obj.get("ref"), "mutant.ref")
    excluded = None
    raw = obj.get("excluded")
    if raw is not None:
        e = _as_object(raw, "mutant.excluded")
        excluded = Exclusion(
            reason=_str(e, "reason", "mutant.excluded"), by=_str(e, "by", "mutant.excluded")
        )
    return Mutant(
        id=_str(obj, "id", "mutant"),
        ref=SourceRef(
            pou=_str(obj, "pou", "mutant"),
            file=_str(ref, "file", "mutant.ref"),
            child=_opt_str(ref, "child", "mutant.ref"),
        ),
        line=_int(obj, "line", "mutant"),
        col=_int(obj, "col", "mutant"),
        operator=_str(obj, "operator", "mutant"),
        original=_str(obj, "original", "mutant"),
        replacement=_str(obj, "replacement", "mutant"),
        excluded=excluded,
        file_hash=_str(obj, "file_hash", "mutant"),
    )


def _run_to_json(r: RunRecord) -> JsonObject:
    return {
        "id": r.id,
        "started_at": r.started_at,
        "selection": {k: list(v) for k, v in r.selection.items()},
        "targets": dict(r.targets),
        "source_hash": r.source_hash,
        "pou_hashes": dict(r.pou_hashes),
        "test_fb_hashes": dict(r.test_fb_hashes),
        "baseline": dict(r.baseline),
        "timings_s": dict(r.timings_s),
        "plans": dict(r.plans),
        "override": r.override,
        "results": {
            mid: {
                "status": res.status.value,
                "evaluated_by": list(res.evaluated_by),
                "killing_tests": list(res.killing_tests),
                "by_target": [
                    {
                        "target": part.target,
                        "status": part.status.value,
                        "test_fb": part.test_fb,
                        "killing_tests": list(part.killing_tests),
                    }
                    for part in res.by_target
                ],
            }
            for mid, res in r.results.items()
        },
    }


def _run_from_json(data: object, *, v1: bool) -> RunRecord:
    obj = _as_object(data, "run")
    selection = {
        key: _str_tuple_value(value, f"run.selection.{key}")
        for key, value in _as_object(obj.get("selection"), "run.selection").items()
    }
    baseline: dict[str, bool] = {}
    for key, value in _as_object(obj.get("baseline"), "run.baseline").items():
        if not isinstance(value, bool):
            raise SessionFormatError(f"run.baseline.{key}: expected a boolean")
        baseline[key] = value
    targets = _str_map(obj, "targets", "run")
    results = {
        mid: _result_from_json(value, targets if v1 else None)
        for mid, value in _as_object(obj.get("results"), "run.results").items()
    }
    return RunRecord(
        id=_str(obj, "id", "run"),
        started_at=_str(obj, "started_at", "run"),
        selection=selection,
        targets=targets,
        source_hash=_str(obj, "source_hash", "run"),
        pou_hashes=_str_map(obj, "pou_hashes", "run"),
        test_fb_hashes=_str_map(obj, "test_fb_hashes", "run"),
        baseline=baseline,
        timings_s=_float_map(obj, "timings_s", "run"),
        results=results,
        plans={} if v1 else _str_map(obj, "plans", "run"),
        override=None if v1 else _opt_str(obj, "override", "run"),
    )


def _run_status(obj: Mapping[str, object], where: str) -> MutantStatus:
    raw = _str(obj, "status", where)
    if raw not in RUN_STATUSES:
        raise SessionFormatError(f"{where}: {raw!r} is not a run status")
    return MutantStatus(raw)


def _result_from_json(data: object, v1_targets: Mapping[str, str] | None) -> MutantResult:
    """A run result; ``v1_targets``: the run's ``targets`` when it is migrated from schema 1."""
    obj = _as_object(data, "run.result")
    result = MutantResult(
        status=_run_status(obj, "run.result"),
        evaluated_by=_str_tuple(obj, "evaluated_by", "run.result"),
        killing_tests=_str_tuple(obj, "killing_tests", "run.result"),
    )
    if v1_targets is not None:
        return split_by_target(result, v1_targets)
    parts = []
    for raw in _list(obj, "by_target", "run.result"):
        part = _as_object(raw, "run.result.by_target")
        parts.append(
            TargetResult(
                target=_opt_str(part, "target", "run.result.by_target"),
                status=_run_status(part, "run.result.by_target"),
                test_fb=_opt_str(part, "test_fb", "run.result.by_target"),
                killing_tests=_str_tuple(part, "killing_tests", "run.result.by_target"),
            )
        )
    return dataclasses.replace(result, by_target=tuple(parts))


def _analysis_to_json(a: AnalysisRecord) -> JsonObject:
    return {
        "tool": a.tool,
        "nusmv_timeout_s": a.nusmv_timeout_s,
        "results": {
            mid: {
                "outcome": res.outcome,
                "runtime_s": res.runtime_s,
                "plan": res.plan,
                "target": res.target,
                "sources_hash": res.sources_hash,
            }
            for mid, res in a.results.items()
        },
    }


def _analysis_from_json(data: object, *, v1: bool) -> AnalysisRecord:
    """An analysis; schema 1's ``pou_hash`` is type-checked and dropped (see the module doc)."""
    obj = _as_object(data, "analysis")
    results: dict[str, AnalysisResult] = {}
    for mid, value in _as_object(obj.get("results"), "analysis.results").items():
        r = _as_object(value, "analysis.result")
        if v1:
            _opt_str(r, "pou_hash", "analysis.result")
        results[mid] = AnalysisResult(
            outcome=_str(r, "outcome", "analysis.result"),
            runtime_s=_opt_float(r, "runtime_s", "analysis.result"),
            plan=_opt_str(r, "plan", "analysis.result"),
            target=None if v1 else _opt_str(r, "target", "analysis.result"),
            sources_hash=None if v1 else _opt_str(r, "sources_hash", "analysis.result"),
        )
    return AnalysisRecord(
        tool=_str(obj, "tool", "analysis"),
        nusmv_timeout_s=_opt_float(obj, "nusmv_timeout_s", "analysis"),
        results=results,
    )


# ====================================================================== typed JSON access


def _as_object(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise SessionFormatError(f"{where}: expected an object")
    return {str(k): v for k, v in value.items()}


def _list(obj: Mapping[str, object], key: str, where: str) -> list[object]:
    value = obj.get(key)
    if not isinstance(value, list):
        raise SessionFormatError(f"{where}.{key}: expected a list")
    return list(value)


def _str(obj: Mapping[str, object], key: str, where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str):
        raise SessionFormatError(f"{where}.{key}: expected a string")
    return value


def _opt_str(obj: Mapping[str, object], key: str, where: str) -> str | None:
    if obj.get(key) is None:
        return None
    return _str(obj, key, where)


def _bool(obj: Mapping[str, object], key: str, where: str) -> bool:
    value = obj.get(key)
    if not isinstance(value, bool):
        raise SessionFormatError(f"{where}.{key}: expected a boolean")
    return value


def _opt_bool(obj: Mapping[str, object], key: str, where: str) -> bool | None:
    if obj.get(key) is None:
        return None
    return _bool(obj, key, where)


def _int(obj: Mapping[str, object], key: str, where: str) -> int:
    value = obj.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise SessionFormatError(f"{where}.{key}: expected an integer")
    return value


def _float_value(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise SessionFormatError(f"{where}: expected a number")
    return float(value)


def _opt_float(obj: Mapping[str, object], key: str, where: str) -> float | None:
    value = obj.get(key)
    if value is None:
        return None
    return _float_value(value, f"{where}.{key}")


def _str_tuple_value(value: object, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        raise SessionFormatError(f"{where}: expected a list of strings")
    return tuple(value)


def _str_tuple(obj: Mapping[str, object], key: str, where: str) -> tuple[str, ...]:
    return _str_tuple_value(obj.get(key), f"{where}.{key}")


def _str_map(obj: Mapping[str, object], key: str, where: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for k, v in _as_object(obj.get(key), f"{where}.{key}").items():
        if not isinstance(v, str):
            raise SessionFormatError(f"{where}.{key}.{k}: expected a string")
        result[k] = v
    return result


def _float_map(obj: Mapping[str, object], key: str, where: str) -> dict[str, float]:
    return {
        k: _float_value(v, f"{where}.{key}.{k}")
        for k, v in _as_object(obj.get(key), f"{where}.{key}").items()
    }
