"""The session: ``.mt4plc/session.json``, schema ``mt4plc.session/1`` (plan §3.5).

The session is the tool's memory between commands. Its history is kept by appending: checks, runs
and analyses are only ever added. Mutants are added when generated (regeneration keeps existing ids
and their exclusions); an exclusion is recorded on the mutant itself.

Fields beyond the plan's example are marked *provisional* below and listed in the phase 1 report.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from mt4plc.model.mutant import RUN_STATUSES, Exclusion, Mutant, MutantStatus
from mt4plc.model.source import SourceRef

SCHEMA = "mt4plc.session/1"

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
class MutantResult:
    status: MutantStatus
    evaluated_by: tuple[str, ...] = ()
    killing_tests: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunRecord:
    """One run over a selection of mutants (plan §3.3a).

    Provisional fields: ``started_at``; ``targets`` (target FB -> test FB used); ``pou_hashes``
    (hash of every mutated POU and every target FB, to tell when a verdict goes stale).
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


@dataclass(frozen=True)
class AnalysisResult:
    """Provisional field: ``pou_hash`` (the analysed POU's hash, plan §3.5 last bullet)."""

    outcome: str
    runtime_s: float | None = None
    plan: str | None = None
    pou_hash: str | None = None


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
    }


def session_from_json(data: object) -> Session:
    obj = _as_object(data, "session")
    schema = obj.get("schema")
    if schema != SCHEMA:
        raise SessionFormatError(f"unsupported session schema {schema!r} (expected {SCHEMA!r})")
    return Session(
        platform=_str(obj, "platform", "session"),
        config_hash=_str(obj, "config_hash", "session"),
        checks=tuple(_check_from_json(x) for x in _list(obj, "checks", "session")),
        plans=tuple(_plan_from_json(x) for x in _list(obj, "plans", "session")),
        mutants=tuple(_mutant_from_json(x) for x in _list(obj, "mutants", "session")),
        runs=tuple(_run_from_json(x) for x in _list(obj, "runs", "session")),
        analyses=tuple(_analysis_from_json(x) for x in _list(obj, "analyses", "session")),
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
        "results": {
            mid: {
                "status": res.status.value,
                "evaluated_by": list(res.evaluated_by),
                "killing_tests": list(res.killing_tests),
            }
            for mid, res in r.results.items()
        },
    }


def _run_from_json(data: object) -> RunRecord:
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
    results = {
        mid: _result_from_json(value)
        for mid, value in _as_object(obj.get("results"), "run.results").items()
    }
    return RunRecord(
        id=_str(obj, "id", "run"),
        started_at=_str(obj, "started_at", "run"),
        selection=selection,
        targets=_str_map(obj, "targets", "run"),
        source_hash=_str(obj, "source_hash", "run"),
        pou_hashes=_str_map(obj, "pou_hashes", "run"),
        test_fb_hashes=_str_map(obj, "test_fb_hashes", "run"),
        baseline=baseline,
        timings_s=_float_map(obj, "timings_s", "run"),
        results=results,
    )


def _result_from_json(data: object) -> MutantResult:
    obj = _as_object(data, "run.result")
    raw = _str(obj, "status", "run.result")
    if raw not in RUN_STATUSES:
        raise SessionFormatError(f"run.result: {raw!r} is not a run status")
    status = MutantStatus(raw)
    return MutantResult(
        status=status,
        evaluated_by=_str_tuple(obj, "evaluated_by", "run.result"),
        killing_tests=_str_tuple(obj, "killing_tests", "run.result"),
    )


def _analysis_to_json(a: AnalysisRecord) -> JsonObject:
    return {
        "tool": a.tool,
        "nusmv_timeout_s": a.nusmv_timeout_s,
        "results": {
            mid: {
                "outcome": res.outcome,
                "runtime_s": res.runtime_s,
                "plan": res.plan,
                "pou_hash": res.pou_hash,
            }
            for mid, res in a.results.items()
        },
    }


def _analysis_from_json(data: object) -> AnalysisRecord:
    obj = _as_object(data, "analysis")
    results: dict[str, AnalysisResult] = {}
    for mid, value in _as_object(obj.get("results"), "analysis.results").items():
        r = _as_object(value, "analysis.result")
        results[mid] = AnalysisResult(
            outcome=_str(r, "outcome", "analysis.result"),
            runtime_s=_opt_float(r, "runtime_s", "analysis.result"),
            plan=_opt_str(r, "plan", "analysis.result"),
            pou_hash=_opt_str(r, "pou_hash", "analysis.result"),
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
