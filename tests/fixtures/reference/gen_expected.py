"""Generate ``expected.toml`` for the reference fixtures R1-R5 from the campaign database.

Usage::

    python tests/fixtures/reference/gen_expected.py --db <path to campaign.db> [--only R1_g4ltl_ex4]
    # or set MT4PLC_CAMPAIGN_DB instead of --db

The database is opened read-only (``mode=ro`` URI). Nothing is read from the author's machine
except that file, and no absolute path is written into the output.

PROVISIONAL ``expected.toml`` FORMAT (phase 0; plan 5.0 does not fix it, see the phase 0 report):

    format = "mt4plc-expected/0-provisional"

    [source]                       # where the numbers came from
    campaign_pair = "<c4-ws pair id>"
    mutation_id   = "<mutation_campaigns.mutation_id of the baseline row>"
    view          = "v_latest_completed (kind = 'baseline')"

    [project]
    fixture, fb_under_test, test_fb
    mutate_helpers = [..]          # POUs the campaign mutated besides the FB under test

    [mutants]                      # the campaign's iteration-0 (baseline) result
    total, dead, live, excluded
    score_percent_db        = ..   # mutation_campaigns.mutation_score as stored
    score_percent_computed  = ..   # dead / (dead + live) * 100, excluded left out
    total_without_helpers   = ..   # only mutants whose fb_name is the FB under test
    [mutants.by_operator.<OP>]     # total / dead / live / excluded per operator
    [mutants.by_pou.<POU>]         # total per POU (fb_name)
    [[mutants.excluded_list]]      # R4/R5: the excluded mutants, by position (ids are random uuids
                                   # in the campaign and are NOT stable, so they are not stored)
    line, column, operator, from, to

    [plcverif.<pass_label>]        # R1-R3, from the latest analysis of that pass
    analysis_id, nusmv_timeout_s
    [plcverif.<pass_label>.outcomes]   # outcome = count
    [plcverif.derived_after_plan]      # only where counterexamples exist (R1): all counterexample
                                       # mutants are assumed killed by the rendered plan
    killed, equivalent, score_percent  # score = killed / (total - equivalent - excluded) * 100

    [variants.<name>]              # R2 only: the same source under another setting
    skip_division_mod = true|false, campaign_pair, mutation_id, total, dead, live, excluded
    [variants.<name>.by_operator.<OP>] total

All counts come straight from the database tables; "derived" blocks are labelled as such.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

FIXTURES = {
    "R1_g4ltl_ex4": {
        "pair": "G4LTL_Example_IndustrialAutomation_Example4_simple",
        "fb": "G4LTL_Example_IndustrialAutomation_Example4",
        "test_fb": "G4LTL_Example_IndustrialAutomation_Example4_Tests",
        "helpers": [],
        "plcverif": True,
    },
    "R2_gen_bit": {
        "pair": "HUMAN_GEN_BIT_enhanced",
        "fb": "GEN_BIT",
        "test_fb": "GEN_BIT_Tests",
        "helpers": [],
        "plcverif": True,
        # the `_simple` run predates skip_division_mod (campaign db: 29 mutants, 8 AOR)
        "variants": {
            "skip_division_mod_true": ("HUMAN_GEN_BIT_enhanced", True),
            "skip_division_mod_false": ("HUMAN_GEN_BIT_simple", False),
        },
    },
    "R3_ft_avg": {
        "pair": "human_plcbead_FT_AVG_enhanced",
        "fb": "FT_AVG",
        "test_fb": "FT_AVG_Tests",
        "helpers": ["DELAY", "INC1"],  # from the campaign's extra_pous for FT_AVG
        "plcverif": True,
    },
    "R4_gen_sin": {
        "pair": "HUMAN_GEN_SIN_simple",
        "fb": "GEN_SIN",
        "test_fb": "GEN_SIN_Tests",
        "helpers": [],
        "plcverif": False,
    },
    "R5_dec_to_hex": {
        "pair": "HUMAN_DEC_TO_HEX_simple",
        "fb": "DEC_TO_HEX",
        "test_fb": "DEC_TO_HEX_Tests",
        "helpers": [],
        "plcverif": False,
    },
}

OPERATORS = ("AOR", "ROR", "LCR")


def q(s: object) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def baseline(db: sqlite3.Connection, pair: str) -> tuple[str, float]:
    rows = db.execute(
        "SELECT mutation_id, mutation_score FROM v_latest_completed WHERE pair_id = ? AND kind = 'baseline'",
        (pair,),
    ).fetchall()
    if len(rows) != 1:
        raise SystemExit(f"{pair}: expected one latest completed baseline row, found {len(rows)}")
    return rows[0]


def status_counts(db: sqlite3.Connection, mid: str, where: str = "", args: tuple = ()) -> dict[str, int]:
    out = {"dead": 0, "live": 0, "excluded": 0}
    for st, n in db.execute(
        f"SELECT status, COUNT(*) FROM mutant_results WHERE mutation_id = ? {where} GROUP BY status", (mid, *args)
    ):
        out[st] = n
    return out


def pct(num: int, den: int) -> float:
    return round(100.0 * num / den, 2) if den else 0.0


def mutants_block(db: sqlite3.Connection, mid: str, score_db: float, fb: str, prefix: str = "mutants") -> list[str]:
    c = status_counts(db, mid)
    total = sum(c.values())
    L = [f"[{prefix}]"]
    L += [f"total = {total}", f"dead = {c['dead']}", f"live = {c['live']}", f"excluded = {c['excluded']}"]
    L += [f"score_percent_db = {score_db}", f"score_percent_computed = {pct(c['dead'], c['dead'] + c['live'])}"]
    own = db.execute("SELECT COUNT(*) FROM mutant_results WHERE mutation_id = ? AND fb_name = ?", (mid, fb)).fetchone()[0]
    L.append(f"total_without_helpers = {own}")
    for op in OPERATORS:
        oc = status_counts(db, mid, "AND operator_type = ?", (op,))
        if sum(oc.values()):
            L += ["", f"[{prefix}.by_operator.{op}]", f"total = {sum(oc.values())}"]
            L += [f"dead = {oc['dead']}", f"live = {oc['live']}", f"excluded = {oc['excluded']}"]
    pous = db.execute(
        "SELECT fb_name, COUNT(*) FROM mutant_results WHERE mutation_id = ? GROUP BY fb_name ORDER BY fb_name", (mid,)
    ).fetchall()
    for name, n in pous:
        L += ["", f"[{prefix}.by_pou.{name}]", f"total = {n}"]
    return L


def excluded_block(db: sqlite3.Connection, mid: str, prefix: str = "mutants") -> list[str]:
    L: list[str] = []
    rows = db.execute(
        "SELECT line_number, column_offset, operator_type, original_token, replacement_token FROM mutant_results "
        "WHERE mutation_id = ? AND status = 'excluded' ORDER BY line_number, column_offset, replacement_token",
        (mid,),
    ).fetchall()
    for line, col, op, a, b in rows:
        L += ["", f"[[{prefix}.excluded_list]]", f"line = {line}", f"column = {col}", f"operator = {q(op)}"]
        L += [f"from = {q(a)}", f"to = {q(b)}"]
    return L


def plcverif_block(db: sqlite3.Connection, pair: str, m_total: int, m_excl: int) -> list[str]:
    L: list[str] = []
    labels = [r[0] for r in db.execute("SELECT DISTINCT pass_label FROM plcverif_results WHERE pair_id = ?", (pair,))]
    for label in sorted(labels):
        aid, tmo = db.execute(
            "SELECT analysis_id, MAX(nusmv_timeout_s) FROM plcverif_results WHERE pair_id = ? AND pass_label = ? "
            "GROUP BY analysis_id ORDER BY MAX(created_at) DESC LIMIT 1",
            (pair, label),
        ).fetchone()
        outs = dict(
            db.execute(
                "SELECT outcome, COUNT(*) FROM plcverif_results WHERE analysis_id = ? AND pass_label = ? "
                "GROUP BY outcome ORDER BY outcome",
                (aid, label),
            ).fetchall()
        )
        L += ["", f"[plcverif.{label}]", f"analysis_id = {q(aid)}", f"nusmv_timeout_s = {tmo}"]
        L += ["", f"[plcverif.{label}.outcomes]"] + [f"{k} = {v}" for k, v in outs.items()]
        L.append(f"# total analysed = {sum(outs.values())}")
    return L


def derived_block(db: sqlite3.Connection, pair: str, mid: str, label: str = "t60") -> list[str]:
    c = status_counts(db, mid)
    total = sum(c.values())
    aid = db.execute(
        "SELECT analysis_id FROM plcverif_results WHERE pair_id = ? AND pass_label = ? ORDER BY created_at DESC LIMIT 1",
        (pair, label),
    ).fetchone()
    if not aid:
        return []
    outs = dict(
        db.execute(
            "SELECT outcome, COUNT(*) FROM plcverif_results WHERE analysis_id = ? AND pass_label = ? GROUP BY outcome",
            (aid[0], label),
        ).fetchall()
    )
    cex, eq = outs.get("counterexample", 0), outs.get("equivalent", 0)
    if not cex:
        return []
    killed = c["dead"] + cex
    return [
        "",
        "# DERIVED (not stored in the db): every counterexample mutant is killed once the plan is rendered",
        "[plcverif.derived_after_plan]",
        f"killed = {killed}",
        f"equivalent = {eq}",
        f"score_percent = {pct(killed, total - eq - c['excluded'])}",
    ]


def render(db: sqlite3.Connection, fixture: str, cfg: dict) -> str:
    pair = cfg["pair"]
    mid, score = baseline(db, pair)
    L = ['format = "mt4plc-expected/0-provisional"', "# generated by gen_expected.py; do not edit by hand", ""]
    L += ["[source]", f"campaign_pair = {q(pair)}", f"mutation_id = {q(mid)}"]
    L += ["view = \"v_latest_completed (kind = 'baseline')\"", ""]
    L += ["[project]", f"fixture = {q(fixture)}", f"fb_under_test = {q(cfg['fb'])}", f"test_fb = {q(cfg['test_fb'])}"]
    L += ["mutate_helpers = [" + ", ".join(q(h) for h in cfg["helpers"]) + "]", ""]
    L += mutants_block(db, mid, score, cfg["fb"])
    L += excluded_block(db, mid)
    if cfg["plcverif"]:
        c = status_counts(db, mid)
        L += plcverif_block(db, pair, sum(c.values()), c["excluded"])
        L += derived_block(db, pair, mid)
    for name, (vpair, flag) in cfg.get("variants", {}).items():
        vmid, vscore = baseline(db, vpair)
        L += ["", f"[variants.{name}]", f"skip_division_mod = {str(flag).lower()}", f"campaign_pair = {q(vpair)}"]
        L += [f"mutation_id = {q(vmid)}"]
        vc = status_counts(db, vmid)
        L += [f"total = {sum(vc.values())}", f"dead = {vc['dead']}", f"live = {vc['live']}", f"excluded = {vc['excluded']}"]
        for op in OPERATORS:
            n = db.execute(
                "SELECT COUNT(*) FROM mutant_results WHERE mutation_id = ? AND operator_type = ?", (vmid, op)
            ).fetchone()[0]
            if n:
                L += ["", f"[variants.{name}.by_operator.{op}]", f"total = {n}"]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.environ.get("MT4PLC_CAMPAIGN_DB"), help="path to campaign.db")
    ap.add_argument("--only", help="fixture directory name, e.g. R1_g4ltl_ex4")
    args = ap.parse_args(argv)
    if not args.db:
        ap.error("give --db or set MT4PLC_CAMPAIGN_DB")
    uri = Path(args.db).resolve().as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    for fixture, cfg in FIXTURES.items():
        if args.only and args.only != fixture:
            continue
        text = render(db, fixture, cfg)
        out = HERE / fixture / "expected.toml"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("wrote", out.relative_to(HERE.parent.parent.parent), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
