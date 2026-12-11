"""One PLCverif analysis of one mutant, and counterexamples as test plans (phase 5, new code).

The job (as in the campaign, plan §4): PLCverif checks the invariant ``instance.outputs_match`` of
the comparison harness ``aggr`` (:mod:`mt4plc.plcverif.harness`) with NuSMV and a NuSMV timeout.
The verdict is read from PLCverif's HTML report and classified by the copied campaign classifier
(:func:`mt4plc.plcverif.outcomes.classify`), so the outcome classes are the campaign's:

* ``satisfied``: the outputs always match, ``equivalent``;
* ``violated``: the counterexample table becomes test rows, ``counterexample``;
* anything else (an ``unknown`` or ``error`` verdict, a failed or timed-out PLCverif run, a source
  set that cannot be built) is classified from the CLI log and the error: ``parse_error``,
  ``nusmv_timeout``, ``empty_nusmv_output``, ``number_format``, ``source_generation_error`` or
  ``other_error``.

Names that :mod:`mt4plc.plcverif.step7` renamed for PLCverif are mapped back to the project's
spelling: the analysis' target and the counterexample variables (phase 5b).

Counterexample rows use ``<target fb>.<variable>`` names, so that the rows of one target form a
:class:`mt4plc.plans.TestPlan` for that FB (:func:`counterexample_plan`). Each mutant's trace is one
plan case named after the mutant id; identical traces are merged into one case by the copied
:func:`mt4plc.plcverif.results.merge_traces`.
"""

from __future__ import annotations

import dataclasses
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from mt4plc.plans import PlanRow, TestPlan
from mt4plc.plcverif.cli import PlcverifCli, PlcverifCliError, PlcverifRunResult
from mt4plc.plcverif.outcomes import classify, read_mutant_dir
from mt4plc.plcverif.results import (
    CounterexampleRow,
    PlcverifResultError,
    merge_traces,
    parse_counterexample_file,
    parse_verification_result,
)
from mt4plc.plcverif.sources import SourceSet, write_source_set
from mt4plc.textfile import ENCODING

ENTRY_POU = "aggr"
# The campaign's outer guard: a PLCverif job may run this much longer than the NuSMV timeout.
JOB_TIMEOUT_MARGIN_S = 120
TOOL = "plcverif"
# How PlcverifCli reports its job timeout; the classifier reads it as ``nusmv_timeout``.
TIMED_OUT = "PLCverif job timed out"


class PlcverifTool(Protocol):
    """Runs one PLCverif job; the real one is :class:`CliTool`."""

    def run(
        self,
        *,
        job_id: str,
        source_files: Sequence[Path],
        output_dir: Path,
        nusmv_timeout: int,
        log_path: Path,
    ) -> PlcverifRunResult: ...


@dataclass(frozen=True)
class CliTool:
    """PLCverif's command line (``plcverif-clic.exe``) with NuSMV, as the campaign ran it."""

    plcverif: Path
    nusmv: Path | None = None

    def run(
        self,
        *,
        job_id: str,
        source_files: Sequence[Path],
        output_dir: Path,
        nusmv_timeout: int,
        log_path: Path,
    ) -> PlcverifRunResult:
        cli = PlcverifCli(self.plcverif, timeout_seconds=nusmv_timeout + JOB_TIMEOUT_MARGIN_S)
        return cli.run(
            job_id=job_id,
            source_files=source_files,
            output_dir=output_dir,
            nusmv_binary=self.nusmv,
            entry_pou=ENTRY_POU,
            nusmv_timeout=nusmv_timeout,
            log_path=log_path,
        )


@dataclass(frozen=True)
class MutantAnalysis:
    """The outcome of one mutant (``detail``/``construct`` as the classifier gives them)."""

    mutant_id: str
    target: str
    outcome: str
    runtime_s: float | None = None
    detail: str = ""
    construct: str = ""
    rows: tuple[CounterexampleRow, ...] = field(default=())

    def to_json(self) -> dict[str, object]:
        return {
            "mutant": self.mutant_id,
            "target": self.target,
            "outcome": self.outcome,
            "runtime_s": self.runtime_s,
            "detail": self.detail,
            "construct": self.construct,
            "rows": len(self.rows),
        }


def report_path(job_dir: Path, job_id: str) -> Path:
    """Where PLCverif writes its HTML report for ``job_id`` (``-output`` is ``job_dir``)."""
    return job_dir / f"{job_id}.report.html"


def failed_to_build(mutant_id: str, target: str, error: str) -> MutantAnalysis:
    """The analysis of a mutant whose source set could not be built (no PLCverif run).

    Without a run there is no status, no rows, no log and no sources: the classifier gets only the
    error (its rule for a missing log), and its construct is always empty then.
    """
    outcome, detail, _ = classify({"error": error}, None)
    return MutantAnalysis(mutant_id, target, outcome, None, detail)


def analyse(
    tool: PlcverifTool,
    source_set: SourceSet,
    *,
    mutant_id: str,
    job_dir: Path,
    nusmv_timeout: int,
    clock: Callable[[], float] = time.perf_counter,
) -> MutantAnalysis:
    """Write the source set into ``job_dir``, run PLCverif on it and classify the result.

    The runtime is the wall-clock time around the PLCverif call. The job id is the mutant id, so
    the files PLCverif writes are ``<mutant id>.report.html`` and so on. A job that times out is
    a result (``nusmv_timeout``); any other :class:`PlcverifCliError` (PLCverif missing or not
    starting) is raised, since no mutant can be analysed then.
    """
    target = source_set.project_name(source_set.target)
    try:
        files = write_source_set(source_set, job_dir)
    except ValueError as error:  # the target FB has no inputs and no outputs
        return failed_to_build(mutant_id, target, str(error))
    # What the classifier reads (outcomes.classify): "status" only when equivalent, "error" when
    # the run failed. The exit code is not passed: a failed run always has its error text, which
    # the classifier reads first (it uses the exit code only for a missing log without an error).
    item: dict[str, object] = {}
    rows_found: tuple[CounterexampleRow, ...] = ()
    start = clock()
    try:
        result = tool.run(
            job_id=mutant_id,
            source_files=files,
            output_dir=job_dir,
            nusmv_timeout=nusmv_timeout,
            log_path=job_dir / f"{mutant_id}.cli.log",
        )
        if not result.success:
            item["error"] = f"PLCverif exited with code {result.exit_code}"
        else:
            report = report_path(job_dir, mutant_id)
            verdict = parse_verification_result(report.read_text(encoding=ENCODING))
            if verdict == "satisfied":
                item["status"] = "equivalent"
            elif verdict == "violated":
                rows_found = _project_rows(
                    parse_counterexample_file(report, test_name=mutant_id, sut_name=target),
                    source_set,
                    target,
                )
    except PlcverifCliError as error:
        if TIMED_OUT not in str(error):
            raise  # PLCverif is missing or cannot start: no mutant can be analysed
        item["error"] = str(error)
    except (PlcverifResultError, OSError) as error:
        item["error"] = str(error)
    runtime_s = round(clock() - start, 2)
    log_text, scl = read_mutant_dir(str(job_dir))
    item["rows"] = len(rows_found)
    outcome, detail, construct = classify(item, log_text, scl)
    return MutantAnalysis(mutant_id, target, outcome, runtime_s, detail, construct, rows_found)


def _project_rows(
    rows: Sequence[CounterexampleRow], source_set: SourceSet, target: str
) -> tuple[CounterexampleRow, ...]:
    """``rows`` (variables ``<target>.<PLCverif name>``) with the project's variable names."""
    prefix = f"{target}."
    return tuple(
        dataclasses.replace(
            row,
            variable=prefix + source_set.project_name(row.variable.removeprefix(prefix)),
        )
        for row in rows
    )


def counterexample_plan(
    analyses: Sequence[MutantAnalysis], origin: Mapping[str, str]
) -> TestPlan | None:
    """The test plan of the counterexamples in ``analyses`` (one target), or ``None``.

    The analyses must all be of one target. Traces that are identical are one plan case.
    """
    rows = [row for analysis in analyses for row in analysis.rows]
    if not rows:
        return None
    merged = merge_traces(rows)
    return TestPlan(tuple(PlanRow(*row.as_csv_row()) for row in merged), origin=dict(origin))
