"""Copy the path-bearing PLCverif outputs of R1-R3 into the fixtures, with the user prefix replaced.

Author decision 2026-12-07 (TODO.md, Decided): recorded tool outputs with personal paths are copied
with the user-specific prefix replaced by a fixed placeholder, mechanically, by a committed script.
This is that script for the PLCverif outputs (phase 5). It copies, for every mutant directory of
``<c4-ws>/<pair>/mutation_output/plcverif-analysis/``:

* ``mutant-<id8>.cli.log``      the PLCverif CLI log written by the old tool (command, stdout, stderr);
* ``mutant-<id8>.report.html``  PLCverif's HTML report (verification result, counterexample table);
* ``adapter_stdout.txt``         the campaign adapter's capture of the old tool's stdout;
* ``dependencies/*``            the extra sources given to PLCverif (R3 only), path-free already;

and the analysis' ``summary.json`` (the campaign's per-mutant outcomes) as ``plcverif/summary.json``.

Replaced, in this order: the user profile folder (``Path.home()``) in its plain, JSON-escaped
(``\\\\``) and forward-slash spellings, by ``<USERPROFILE>``. The script then refuses to write any
file that still contains the user name or the computer name (case-insensitive). Nothing personal is
hard-coded here: both are read from the machine the script runs on.

Usage (from the repo root)::

    uv run python tests/fixtures/reference/copy_plcverif_logs.py --c4-ws <c4-ws folder>

or set ``MT4PLC_C4WS`` instead of ``--c4-ws``. Existing fixture files are overwritten.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACEHOLDER = "<USERPROFILE>"
FIXTURES = {
    "R1_g4ltl_ex4": "G4LTL_Example_IndustrialAutomation_Example4_simple",
    "R2_gen_bit": "HUMAN_GEN_BIT_enhanced",
    "R3_ft_avg": "human_plcbead_FT_AVG_enhanced",
}
PER_MUTANT = ("*.cli.log", "*.report.html", "adapter_stdout.txt")


def scrub(text: str, home: str) -> str:
    variants = [home, home.replace("\\", "\\\\"), home.replace("\\", "/")]
    for variant in variants:
        text = text.replace(variant, PLACEHOLDER)
    return text


def forbidden_words() -> list[str]:
    words = [Path.home().name]
    computer = os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME")
    if computer:
        words.append(computer)
    return [w.lower() for w in words if w]


def copy_text(src: Path, dest: Path, home: str, words: list[str]) -> None:
    text = scrub(src.read_text(encoding="utf-8", errors="strict"), home)
    lowered = text.lower()
    for word in words:
        if word in lowered:
            raise SystemExit(f"{src}: still contains {word!r} after scrubbing; not copied")
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Bytes as read (line endings kept): the logs are evidence of what the tools wrote.
    dest.write_bytes(text.encode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--c4-ws", default=os.environ.get("MT4PLC_C4WS"), help="the c4-ws folder")
    args = ap.parse_args()
    if not args.c4_ws:
        ap.error("give --c4-ws or set MT4PLC_C4WS")
    c4ws = Path(args.c4_ws)
    home = str(Path.home())
    words = forbidden_words()
    copied = 0
    for fixture, pair in FIXTURES.items():
        analysis = c4ws / pair / "mutation_output" / "plcverif-analysis"
        target = HERE / fixture / "plcverif"
        copy_text(analysis / "summary.json", target / "summary.json", home, words)
        copied += 1
        for mutant_dir in sorted(p for p in analysis.iterdir() if p.is_dir()):
            if mutant_dir.name.startswith("mutant-"):
                continue  # R1's stray directory, not a mutant (phase 0 fixtures report)
            for pattern in PER_MUTANT:
                for src in sorted(mutant_dir.glob(pattern)):
                    copy_text(src, target / mutant_dir.name / src.name, home, words)
                    copied += 1
            deps = mutant_dir / "dependencies"
            if deps.is_dir():
                for src in sorted(deps.rglob("*")):
                    if src.is_file():
                        rel = src.relative_to(mutant_dir)
                        copy_text(src, target / mutant_dir.name / rel, home, words)
                        copied += 1
    print(f"copied {copied} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
