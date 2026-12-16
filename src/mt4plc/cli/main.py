"""The ``mt4plc`` command line (plan §3.6). It parses arguments, calls ``app/`` and prints.

Output rules (plan §3.6, §3.8):

* results go to stdout; progress events and error messages go to stderr as text;
* ``--json``: stdout carries exactly one JSON document (the result, or ``{"error": ...}``);
* ``--json-events``: stdout carries JSON lines, one per event, then a ``result`` or ``error`` line.

Exit codes: 0 ok; 2 usage/config; 3 invalid baseline; 4 tool failure; 5 platform not supported yet.
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from mt4plc import app
from mt4plc.app.events import LOG, MUTANT_RESULT, STAGE_FINISHED, STAGE_STARTED, Event
from mt4plc.app.selection import STATUS_VALUES, Selection, read_ids
from mt4plc.app.verify import DEFAULT_NUSMV_TIMEOUT_S, MUTANT_CHOICES
from mt4plc.errors import EXIT_OK, EXIT_TOOL, EXIT_USAGE, Mt4plcError, UsageError
from mt4plc.plans import origin_text
from mt4plc.report import ScoreMode, report_to_html, report_to_json, report_to_text

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from mt4plc.platforms.base import Platform

type Handler = Callable[[argparse.Namespace, app.Services], tuple[object, str]]


# ====================================================================== output


class Output:
    def __init__(self, *, json_mode: bool, json_events: bool, stdout: TextIO, stderr: TextIO):
        self.json_mode = json_mode
        self.json_events = json_events
        self.stdout = stdout
        self.stderr = stderr

    def _line(self, data: object) -> None:
        self.stdout.write(json.dumps(data) + "\n")
        self.stdout.flush()

    def event(self, event: Event) -> None:
        if self.json_events:
            self._line(event.to_json())
        else:
            self.stderr.write(event_text(event) + "\n")

    def result(self, data: object, text: str) -> None:
        if self.json_events:
            self._line({"event": "result", "result": data})
        elif self.json_mode:
            self.stdout.write(json.dumps(data, indent=2) + "\n")
        else:
            self.stdout.write(text)

    def error(self, message: str, exit_code: int) -> None:
        self.stderr.write(f"mt4plc: error: {message}\n")
        if self.json_events:
            self._line({"event": "error", "message": message, "exit_code": exit_code})
        elif self.json_mode:
            self.stdout.write(
                json.dumps({"error": {"message": message, "exit_code": exit_code}}, indent=2) + "\n"
            )


def event_text(event: Event) -> str:
    data = event.data
    if event.kind == STAGE_STARTED:
        return f"... {data.get('stage')}"
    if event.kind == STAGE_FINISHED:
        state = "done" if data.get("ok") else "FAILED"
        elapsed = data.get("elapsed_s")
        seconds = f" ({elapsed:.1f} s)" if isinstance(elapsed, float) else ""
        return f"{state} {data.get('stage')}{seconds}"
    if event.kind == MUTANT_RESULT:
        return f"{data.get('mutant')}: {data.get('status')}"
    if event.kind == LOG:
        return f"{data.get('level')}: {data.get('message')}"
    return f"{event.kind}: {json.dumps(dict(data))}"


# ====================================================================== handlers


def _config(args: argparse.Namespace) -> Path:
    return Path(args.config)


def _selection(args: argparse.Namespace) -> Selection:
    mutants = tuple(args.mutant or ())
    if args.mutants_from:
        try:
            mutants += read_ids(Path(args.mutants_from).read_text(encoding="utf-8"))
        except OSError as error:
            raise UsageError(
                f"cannot read {args.mutants_from}: {error.strerror or error}"
            ) from None
    return Selection(
        targets=tuple(args.target or ()),
        pous=tuple(args.pou or ()),
        mutants=mutants,
        statuses=tuple(args.status or ()),
        operators=tuple(args.operator or ()),
    )


def do_init(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    result = app.init(_config(args), services)
    verb = "created" if result.created else "kept"
    text = (
        f"config ok: {result.platform} project {result.project}\n"
        f"targets: {', '.join(result.targets)}\n"
        f"session {verb}: {result.session}\n"
    )
    return result.to_json(), text


def do_check(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    outcome = app.check(
        _config(args), services, baseline=not args.no_baseline, timeout_s=args.timeout
    )
    record = outcome.record
    baseline = {True: "passed", False: "failed", None: "skipped"}[record.baseline_ok]
    cached = " (cached)" if outcome.cached else ""
    text = f"check ok{cached}: baseline {baseline}, {len(record.inventory)} objects\n"
    return outcome.to_json(), text


def do_generate(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    result = app.generate_mutants(_config(args), services, targets=tuple(args.target or ()))
    per_target = ", ".join(f"{fb} {n}" for fb, n in result.per_target.items())
    text = f"{result.added} new mutants, {result.total} in total ({per_target})\n"
    return result.to_json(), text


def do_list(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    rows = app.list_mutants(
        _config(args), services, selection=_selection(args), with_source=args.with_source
    )
    lines = []
    for row in rows:
        m, v = row.mutant, row.verdict
        status = v.status.value + (" (stale)" if v.stale else "")
        lines.append(
            f"{m.id} {m.pou}:{m.line}:{m.col} {m.operator} {m.original} -> {m.replacement} {status}"
        )
        if row.source is not None:
            lines.append(f"    - {row.source.strip()}")
            lines.append(f"    + {(row.mutated or '').strip()}")
    lines.append(f"{len(rows)} mutants")
    return [row.to_json() for row in rows], "\n".join(lines) + "\n"


def do_exclude(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    mutant = app.exclude(_config(args), services, mutant_id=args.id, reason=args.reason)
    data = {"id": mutant.id, "excluded": {"reason": args.reason.strip(), "by": "user"}}
    return data, f"excluded {mutant.id}\n"


def do_plan_import(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    record = app.plan_import(_config(args), services, path=Path(args.file), origin=args.origin)
    data = {
        "id": record.id,
        "path": record.path,
        "target": record.target,
        "origin": dict(record.origin),
    }
    return data, f"imported plan {record.id} for {record.target}\n"


def do_plan_merge(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    merged = app.plan_merge([Path(f) for f in args.files], Path(args.output))
    origin = origin_text(merged.origin)
    data = {
        "id": merged.id,
        "rows": len(merged.rows),
        "cases": len(merged.cases),
        "output": args.output,
        "origin": dict(merged.origin),
    }
    text = (
        f"wrote {args.output}: {len(merged.cases)} cases, {len(merged.rows)} rows, "
        f"plan {merged.id}\n"
        f"import it with --origin {origin}\n"
    )
    return data, text


def do_plan_render(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    record = app.plan_render(_config(args), services, plan=args.plan)
    manifest = record.rendered.manifest if record.rendered is not None else None
    data = {"id": record.id, "target": record.target, "manifest": manifest}
    return data, f"rendered plan {record.id}: {manifest}\n"


def do_run(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    outcome = app.run(
        _config(args),
        services,
        selection=_selection(args),
        dry_run=args.dry_run,
        timeout_s=args.timeout,
        plan=args.plan,
    )
    targets = ", ".join(f"{fb} ({tests})" for fb, tests in outcome.targets.items())
    if outcome.dry_run:
        text = f"would run {len(outcome.mutants)} mutants with {targets or 'no targets'}\n"
        text += "".join(f"  {mid}\n" for mid in outcome.mutants)
    elif outcome.run_id is None:
        text = "no mutant matches the selection\n"
    else:
        counts = ", ".join(f"{k} {v}" for k, v in sorted(outcome.counts.items()))
        text = f"run {outcome.run_id}: {len(outcome.mutants)} mutants ({counts}) with {targets}\n"
    return outcome.to_json(), text


def do_verify(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    outcome = app.verify_plcverif(
        _config(args),
        services,
        mutants=args.mutants,
        nusmv_timeout_s=args.nusmv_timeout,
        emit_plan=args.emit_plan,
        targets=tuple(args.target or ()),
    )
    if outcome.analysis_id is None:
        text = f"no mutant matches --mutants {args.mutants}; nothing analysed\n"
        return outcome.to_json(), text
    counts = ", ".join(
        f"{n} {name}" for name, n in outcome.counts.items() if name != "inconclusive"
    )
    text = (
        f"plcverif analysis {outcome.analysis_id} (NuSMV timeout {outcome.nusmv_timeout_s} s): "
        f"{len(outcome.results)} mutants: {counts}\n"
    )
    for plan in outcome.plans:
        where = plan.path if plan.path is not None else "not written (use --emit-plan)"
        text += f"plan {plan.id} for {plan.target}: {plan.cases} cases, {where}\n"
    text += f"details: {outcome.workdir}\n"
    return outcome.to_json(), text


def do_report(args: argparse.Namespace, services: app.Services) -> tuple[object, str]:
    result = app.report(
        _config(args), services, selection=_selection(args), mode=ScoreMode(args.scores)
    )
    text = report_to_html(result) if args.html else report_to_text(result)
    return report_to_json(result), text


# ====================================================================== parser


def _filters(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("selection (filters combine with AND)")
    group.add_argument("--target", action="append", metavar="FB", help="repeatable")
    group.add_argument("--pou", action="append", metavar="NAME", help="repeatable")
    group.add_argument("--mutant", action="append", metavar="ID", help="repeatable")
    group.add_argument("--mutants-from", metavar="FILE", help="mutant ids, one per line")
    group.add_argument("--status", action="append", choices=STATUS_VALUES, help="repeatable")
    group.add_argument("--operator", action="append", metavar="OP", help="repeatable")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--config", default="mt4plc.toml", help="config file (default: %(default)s)"
    )
    common.add_argument("--json", action="store_true", help="print only JSON on stdout")
    common.add_argument(
        "--json-events", action="store_true", help="stream progress events as JSON lines on stdout"
    )

    parser = argparse.ArgumentParser(
        prog="mt4plc", description="Mutation testing for PLC programs."
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = commands.add_parser(
        "init", parents=[common], help="validate the config, create the session"
    )
    p.set_defaults(handler=do_init)

    p = commands.add_parser("check", parents=[common], help="compile and run the unmutated tests")
    p.add_argument("--no-baseline", action="store_true", help="skip the baseline test run")
    p.add_argument(
        "--timeout",
        type=float,
        metavar="SECONDS",
        help="how long the PLC runs the unmutated tests (default: 60)",
    )
    p.set_defaults(handler=do_check)

    mutants = commands.add_parser("mutants", help="generate, list or exclude mutants")
    sub = mutants.add_subparsers(dest="action", required=True, metavar="ACTION")
    p = sub.add_parser("generate", parents=[common], help="generate the mutants of the targets")
    p.add_argument("--target", action="append", metavar="FB", help="repeatable")
    p.set_defaults(handler=do_generate)
    p = sub.add_parser("list", parents=[common], help="list mutants")
    _filters(p)
    p.add_argument("--with-source", action="store_true", help="show the original and mutated line")
    p.set_defaults(handler=do_list)
    p = sub.add_parser("exclude", parents=[common], help="exclude a mutant from runs and scores")
    p.add_argument("id")
    p.add_argument("--reason", required=True)
    p.set_defaults(handler=do_exclude)

    plan = commands.add_parser("plan", help="import, merge or render test plans (optional)")
    sub = plan.add_subparsers(dest="action", required=True, metavar="ACTION")
    p = sub.add_parser("import", parents=[common], help="record a plan and its origin")
    p.add_argument("file")
    p.add_argument(
        "--origin", default="human", help="llm:<model>[:<prompt>] | plcverif[:<job>] | human"
    )
    p.set_defaults(handler=do_plan_import)
    p = sub.add_parser("merge", parents=[common], help="merge plans, dropping duplicate test cases")
    p.add_argument("files", nargs="+", metavar="FILE", help="two or more plan files")
    p.add_argument("-o", "--output", required=True)
    p.set_defaults(handler=do_plan_merge)
    p = sub.add_parser("render", parents=[common], help="render a plan into the platform's tests")
    p.add_argument("plan", help="plan file, or the id (prefix) of an imported plan")
    p.set_defaults(handler=do_plan_render)

    p = commands.add_parser("run", parents=[common], help="evaluate a selection of mutants")
    _filters(p)
    p.add_argument("--dry-run", action="store_true", help="print the selection only")
    p.add_argument(
        "--plan",
        metavar="PLAN",
        help="evaluate the plan's target with this plan's tests (file, or id prefix of an "
        "imported plan), for this run only",
    )
    p.add_argument(
        "--timeout",
        type=float,
        metavar="SECONDS",
        help="how long the PLC runs the tests (default: 60)",
    )
    p.set_defaults(handler=do_run)

    verify = commands.add_parser("verify", help="equivalence checking")
    sub = verify.add_subparsers(dest="action", required=True, metavar="TOOL")
    p = sub.add_parser("plcverif", parents=[common], help="PLCverif equivalence check")
    p.add_argument(
        "--mutants",
        default="live",
        choices=MUTANT_CHOICES,
        help="the mutants to analyse: live ones, and stale equivalents to refresh (default: "
        "%(default)s); mutants in a METHOD or PROPERTY are skipped",
    )
    p.add_argument(
        "--nusmv-timeout",
        type=int,
        default=DEFAULT_NUSMV_TIMEOUT_S,
        metavar="SECONDS",
        help="NuSMV timeout per mutant (default: %(default)s)",
    )
    p.add_argument(
        "--emit-plan",
        action="store_true",
        help="write the counterexamples as a test plan per target and record it",
    )
    p.add_argument(
        "--target",
        action="append",
        metavar="FB",
        help="analyse the mutants live or stale-equivalent in these targets' scope, against "
        "them (repeatable)",
    )
    p.set_defaults(handler=do_verify)

    p = commands.add_parser("report", parents=[common], help="scores and mutant verdicts")
    _filters(p)
    p.add_argument(
        "--html",
        action="store_true",
        help="print the report as one HTML page (redirect it to a file); --json wins",
    )
    p.add_argument(
        "--scores", choices=[m.value for m in ScoreMode], default=ScoreMode.CURRENT.value
    )
    p.set_defaults(handler=do_report)
    return parser


# ====================================================================== entry points


def main(
    argv: Sequence[str] | None = None,
    *,
    platforms: Mapping[str, Platform] | None = None,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    """Run one command; returns the exit code. ``platforms`` replaces the registry (tests)."""
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exit_:
        return exit_.code if isinstance(exit_.code, int) else EXIT_USAGE
    out = Output(json_mode=args.json, json_events=args.json_events, stdout=stdout, stderr=stderr)
    services = app.Services(on_event=out.event)
    if platforms is not None:
        services = replace(services, platforms=platforms)
    handler: Handler = args.handler
    try:
        data, text = handler(args, services)
    except Mt4plcError as error:
        out.error(str(error), error.exit_code)
        return error.exit_code
    except NotImplementedError as error:
        out.error(f"not implemented yet: {error}", EXIT_TOOL)
        return EXIT_TOOL
    except Exception as error:
        # Anything else is a bug or an unforeseen tool failure: still an exit code, and still one
        # JSON document under --json (plan §3.6). The traceback goes to stderr for the bug report.
        out.error(f"unexpected error: {type(error).__name__}: {error}", EXIT_TOOL)
        traceback.print_exception(error, file=stderr)
        return EXIT_TOOL
    out.result(data, text)
    return EXIT_OK


def entry() -> None:
    sys.exit(main())
