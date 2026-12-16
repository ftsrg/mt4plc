"""Classification of per-mutant PLCverif analysis results (WP2.3).

Pure functions only (no I/O besides ``read_mutant_dir``), so the logic is unit-testable with log
snippets taken from c4-ws.

NOTE: the ``(NNNms)>`` markers in the PLCverif CLI log are front-end step timestamps, NOT the total
runtime. Runtime is measured by the caller around the PLCverif call.

Copied (plan §9.0) from the measurement campaign, ``src/mutation/plcverif_outcomes.py`` at the pin
in ``docs/reference-pins.md``. Changes: ``enrich_summary`` (re-classifying the campaign's older
``summary.json`` files) and ``comment_for`` (the campaign database's comment text) are gone, as
campaign-only code mt4plc never calls; type hints for mypy strict; files are read with ``with``
blocks. The contract is ``docs/contracts/plcverif.outcomes.md``.

Phase 5b (no behaviour change; equivalent mutants P6 to P11 of the phase 5 triage): the dead store
``detail = ""`` is gone, rule 6 reads ``findall(...)[-1]`` (the log holds the match), files are
opened with ``mt4plc.textfile.ENCODING``, and two ``""`` literals carry a pragma on a line of their
own (``docs/mutation-exclusions.md`` rows 20 and 22). P8's ``"XX XX"`` mutant is left as a survivor
(author, 2026-12-10: no pragma may hide a killable mutant).
"""

from __future__ import annotations

import glob
import os
import re
from collections.abc import Iterable, Mapping
from typing import Any

from mt4plc.textfile import ENCODING

OUTCOMES = (
    "equivalent",
    "counterexample",
    "parse_error",
    "nusmv_timeout",
    "empty_nusmv_output",
    "number_format",
    "source_generation_error",
    "other_error",
)
# Outcomes a longer NuSMV timeout could still resolve (used by --rerun-unresolved).
RERUNNABLE = ("nusmv_timeout", "empty_nusmv_output")

type SclFiles = Mapping[str, str] | Iterable[tuple[str, str]] | None


def _scl_items(scl_files: SclFiles) -> list[tuple[str, str]]:
    if not scl_files:
        return []
    items = list(scl_files.items()) if isinstance(scl_files, Mapping) else list(scl_files)
    return sorted((n, t) for n, t in items if os.path.basename(n) != "test.scl")


def classify(
    summary_item: Mapping[str, Any], cli_log_text: str | None, scl_files: SclFiles = None
) -> tuple[str, str, str]:
    """Return ``(outcome, detail, construct)`` for one analysed mutant.

    summary_item: ``{status, rows, error, [returncode]}``; cli_log_text: PLCverif CLI log or None
    when no log was written; scl_files: ``{filename: text}`` of the generated SCL sources (to locate
    the offending line).
    """
    txt = (
        cli_log_text
        or ""  # pragma: no mutate - row 20: no rule matches "XXXX"; None checks read the argument
    )
    construct = ""
    if summary_item.get("status") == "equivalent":
        return "equivalent", "", ""
    if summary_item.get("rows"):
        return "counterexample", "", ""

    errs = [e.strip() for e in re.findall(r"^Error: (.*)$", txt, re.M)]
    if any("parsing the source" in e or "Control-flow declaration" in e for e in errs):
        spec = [
            e
            for e in errs
            if "Error executing EValidator" not in e and "Unable to generate the CFA" not in e
        ]
        # SCL parser messages follow the "...contains the following errors:" header as
        # "- <message> (line:col)" lines
        dash = [line[2:].strip() for line in txt.splitlines() if line.startswith("- ")]
        detail = " || ".join(spec + dash)[:600]
        m = re.search(r"Line: (\d+)", " ".join(spec)) or re.search(r"\((\d+):\d+\)", " ".join(dash))
        if m:
            ln = int(m.group(1))
            for name, text in _scl_items(scl_files):
                lines = text.splitlines()
                if ln <= len(lines):
                    construct = f"{os.path.basename(name)}:{ln}: {lines[ln - 1].strip()[:160]}"
                    break
        return "parse_error", detail, construct
    if re.search(r"Timeout\. \[NuSMV", txt) or re.search(
        r"PLCverif job timed out after \d+ seconds",
        txt
        + " "
        + str(
            summary_item.get("error")
            or ""  # pragma: no mutate - row 22: "XXXX" cannot end or complete a match
        ),
    ):
        # NuSMV's own timeout line, or the PLCverif job timeout (fires first when the NuSMV
        # timeout is large)
        return "nusmv_timeout", "", ""
    if "does not contain any content" in txt:
        return "empty_nusmv_output", "", ""
    if "NumberFormatException" in txt:
        return (
            "number_format",
            re.findall(r"NumberFormatException[^\n]*", txt)[-1][:200],
            "",
        )
    if cli_log_text is None:
        rc = summary_item.get("returncode")
        err = summary_item.get("error")
        if (rc not in (None, 0)) or err:
            return "source_generation_error", str(err or f"exit code {rc}")[-300:], ""
        return "other_error", "no PLCverif CLI log and no error recorded", ""
    return "other_error", (" || ".join(errs) or str(summary_item.get("error")))[-300:], ""


def read_mutant_dir(mut_dir: str) -> tuple[str | None, dict[str, str]]:
    """Read the CLI log (None if absent) and generated .scl files of one mutant directory."""
    logs = glob.glob(os.path.join(mut_dir, "*.cli.log"))
    log_text = None
    if logs:
        with open(logs[0], encoding=ENCODING, errors="replace") as stream:
            log_text = stream.read()
    scl = {}
    for f in glob.glob(os.path.join(mut_dir, "*.scl")):
        with open(f, encoding=ENCODING, errors="replace") as stream:
            scl[os.path.basename(f)] = stream.read()
    return log_text, scl


def summarize(summary: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Counts per outcome plus ``inconclusive`` (= neither equivalent nor counterexample rows)."""
    items = list(summary)
    counts = dict.fromkeys(OUTCOMES, 0)
    for it in items:
        counts[it.get("outcome") or "other_error"] = (
            counts.get(it.get("outcome") or "other_error", 0) + 1
        )
    counts["inconclusive"] = sum(
        1 for it in items if it.get("status") != "equivalent" and not it.get("rows")
    )
    return counts
