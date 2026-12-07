"""Generate ``expected.toml`` for the reference fixtures R1-R5 from the measurement campaign.

Usage::

    python tests/fixtures/reference/gen_expected.py --campaign <campaign root> [--only R1_g4ltl_ex4]
    # or set MT4PLC_CAMPAIGN instead of --campaign

Read from the campaign (the commit pinned in docs/reference-pins.md), nothing else:

* ``reports/campaign.db``, opened read-only (``mode=ro`` URI): counts, statuses, exclusions,
  PLCverif outcomes;
* ``reports/mutation_saves/<pair>/iter0/latest.json``: the campaign's mutant UUIDs with their
  positions, and the run's settings. Only these values of its ``environment`` block are used:
  ``skip_division_mod_mutants`` and ``excluded_mutant_ids``. Every other value there is a machine
  path or a connection setting and is never written; a string that looks like a path would be
  written as ``<campaign-path>`` (``PATH_PLACEHOLDER``).

The script checks that both agree (same UUIDs, same positions, operators, tokens) and fails
otherwise. It also checks every mutant against the fixture's own source: the original token must
be at the position it gives (see "Columns" below).

The output format is ``mt4plc.expected/1``, documented in ``EXPECTED.md`` next to this script.

Columns. The old tool (``plcmutation`` at the pinned commit) took a POU's implementation as the
text after its declarations with ``str.strip()`` applied, so the first non-blank line of the
implementation lost its indentation and the columns it reported on that line are too small by the
indentation's length. ``col`` is the column in the fixture's source (1-based, characters, tabs
count one); ``campaign_column`` is the value as stored. Where they differ, the mutant's line is
the first non-blank implementation line and ``col - campaign_column`` is its indentation; the
script checks both facts and records ``column_note``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEMA = "mt4plc.expected/1"
PATH_PLACEHOLDER = "<campaign-path>"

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
        # the `_simple` run predates skip_division_mod (campaign db: 29 mutants, 8 AOR); its
        # source is the same GEN_BIT (the c4-ws directory of `_simple` does not exist)
        "variants": {
            "skip_division_mod_true": "HUMAN_GEN_BIT_enhanced",
            "skip_division_mod_false": "HUMAN_GEN_BIT_simple",
        },
    },
    "R3_ft_avg": {
        "pair": "human_plcbead_FT_AVG_enhanced",
        "fb": "FT_AVG",
        "test_fb": "FT_AVG_Tests",
        "helpers": ["DELAY", "INC1"],  # the campaign's extra_pous for FT_AVG
        "plcverif": True,
    },
    "R4_gen_sin": {
        "pair": "HUMAN_GEN_SIN_simple",
        "fb": "GEN_SIN",
        "test_fb": "GEN_SIN_Tests",
        "helpers": [],
        "plcverif": False,
        "exclusions_file": "manual_exclusions.jsonl",
    },
    "R5_dec_to_hex": {
        "pair": "HUMAN_DEC_TO_HEX_simple",
        "fb": "DEC_TO_HEX",
        "test_fb": "DEC_TO_HEX_Tests",
        "helpers": [],
        "plcverif": False,
        "exclusion_reason": (
            "status 'excluded' in campaign.db; manual_exclusions.jsonl has no row for this pair "
            "(its rows for HUMAN_DEC_TO_HEX_enhanced and _gpt4_simple say: mutant causes a hang)"
        ),
    },
}

OPERATORS = ("AOR", "ROR", "LCR")
POU_SUFFIXES = (".fb.st", ".fn.st", ".prg.st")
_PATHLIKE = re.compile(r"^[A-Za-z]:[\\/]|^/|\\\\")


def q(s: object) -> str:
    return json.dumps(str(s), ensure_ascii=False)


def safe(value: object) -> object:
    """``value``, with any string that looks like a machine path replaced by the placeholder."""
    if isinstance(value, str) and _PATHLIKE.search(value):
        return PATH_PLACEHOLDER
    if isinstance(value, list):
        return [safe(v) for v in value]
    return value


def toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    return q(value)


# ---------------------------------------------------------------------------- campaign data


def baseline(db: sqlite3.Connection, pair: str) -> tuple[str, float]:
    rows = db.execute(
        "SELECT mutation_id, mutation_score FROM v_latest_completed WHERE pair_id = ? AND kind = 'baseline'",
        (pair,),
    ).fetchall()
    if len(rows) != 1:
        raise SystemExit(f"{pair}: expected one latest completed baseline row, found {len(rows)}")
    return rows[0]


def db_mutants(db: sqlite3.Connection, mid: str) -> dict[str, dict]:
    rows = db.execute(
        "SELECT mutant_id, fb_name, line_number, column_offset, operator_type, original_token, "
        "replacement_token, status FROM mutant_results WHERE mutation_id = ?",
        (mid,),
    ).fetchall()
    keys = ("pou", "line", "column", "operator", "original", "replacement", "status")
    return {r[0]: dict(zip(keys, r[1:], strict=True)) for r in rows}


def latest_json(campaign: Path, pair: str) -> tuple[str, dict]:
    relative = f"reports/mutation_saves/{pair}/iter0/latest.json"
    return relative, json.loads((campaign / relative).read_text(encoding="utf-8"))


def json_mutants(data: dict) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for context in data["context"]:
        for m in context["mutants"]:
            loc = m["location"]
            if loc.get("method_name") is not None:
                raise SystemExit(f"{m['id']}: a METHOD mutant ({loc['method_name']}); not handled")
            found[m["id"]] = {
                "pou": loc["fb_name"],
                "line": loc["line_number"],
                "column": loc["column_offset"],
                "operator": m["operator_type"],
                "original": m["original_token"],
                "replacement": m["replacement_token"],
                "status": m["status"],
            }
    return found


def merged(db: sqlite3.Connection, mid: str, data: dict, pair: str) -> dict[str, dict]:
    """The DB's mutants, with ``latest_json_status`` where latest.json says otherwise."""
    from_db, from_json = db_mutants(db, mid), json_mutants(data)
    if set(from_db) != set(from_json):
        raise SystemExit(f"{pair}: campaign.db and latest.json list different mutant UUIDs")
    for uuid, m in from_db.items():
        other = from_json[uuid]
        for key in ("pou", "line", "column", "operator", "original", "replacement"):
            if m[key] != other[key]:
                raise SystemExit(f"{pair} {uuid}: {key} is {m[key]!r} in the db, {other[key]!r} in latest.json")
        if other["status"] != m["status"]:
            m["latest_json_status"] = other["status"]
    return from_db


# ---------------------------------------------------------------------------- fixture sources


def pou_files(fbsdev: Path) -> dict[str, Path]:
    app = fbsdev / "Application.iecapp^"
    found: dict[str, Path] = {}
    for path in sorted(app.rglob("*.st")):
        relative = path.relative_to(app)
        if any(part.endswith("^") for part in relative.parts[:-1]):
            continue
        for suffix in POU_SUFFIXES:
            if path.name.endswith(suffix):
                found[path.name[: -len(suffix)].upper()] = path
    return found


def first_body_line(lines: list[str]) -> int:
    """1-based number of the first non-blank line after the last line starting with END_VAR."""
    last = max(i for i, line in enumerate(lines) if line.strip().upper().startswith("END_VAR"))
    return next(i + 1 for i in range(last + 1, len(lines)) if lines[i].strip())


def locate(path: Path, m: dict) -> tuple[int, str, str | None]:
    """The fixture column of the mutant's token, its spelling there and a note if it moved."""
    lines = [line.removesuffix("\r") for line in path.read_bytes().decode("utf-8").split("\n")]
    text = lines[m["line"] - 1]
    width = len(m["original"])

    def at(col: int) -> str:
        return text[col - 1 : col - 1 + width]

    if at(m["column"]).upper() == m["original"].upper():
        return m["column"], at(m["column"]), None
    indent = len(text) - len(text.lstrip(" \t"))
    col = m["column"] + indent
    if m["line"] == first_body_line(lines) and indent and at(col).upper() == m["original"].upper():
        note = (
            f"campaign column {m['column']} + indentation {indent}: the old tool stripped the "
            "first implementation line"
        )
        return col, at(col), note
    raise SystemExit(f"{path.name}:{m['line']}:{m['column']}: {m['original']!r} not found")


# ---------------------------------------------------------------------------- blocks


def counts_of(mutants: list[dict], prefix: str, fb: str, score_db: float | None) -> list[str]:
    def tally(items: list[dict]) -> dict[str, int]:
        out = {"dead": 0, "live": 0, "excluded": 0}
        for m in items:
            out[m["status"]] = out.get(m["status"], 0) + 1
        return out

    c = tally(mutants)
    L = [f"[{prefix}]", f"total = {len(mutants)}"]
    L += [f"{k} = {v}" for k, v in c.items()]
    if score_db is not None:
        den = c["dead"] + c["live"]
        L += [f"score_percent_db = {score_db}"]
        L += [f"score_percent_computed = {round(100.0 * c['dead'] / den, 2) if den else 0.0}"]
        L += [f"total_without_helpers = {sum(1 for m in mutants if m['pou'] == fb)}"]
    for op in OPERATORS:
        items = [m for m in mutants if m["operator"] == op]
        if items:
            L += ["", f"[{prefix}.by_operator.{op}]", f"total = {len(items)}"]
            L += [f"{k} = {v}" for k, v in tally(items).items()]
    for pou in sorted({m["pou"] for m in mutants}):
        L += ["", f"[{prefix}.by_pou.{pou}]", f"total = {sum(1 for m in mutants if m['pou'] == pou)}"]
    return L


def plcverif_block(db: sqlite3.Connection, pair: str) -> list[str]:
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


def derived_block(db: sqlite3.Connection, pair: str, mutants: list[dict], label: str = "t60") -> list[str]:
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
    dead = sum(1 for m in mutants if m["status"] == "dead")
    excluded = sum(1 for m in mutants if m["status"] == "excluded")
    killed = dead + cex
    den = len(mutants) - eq - excluded
    return [
        "",
        "# DERIVED (not stored in the db): every counterexample mutant is killed once the plan is rendered",
        "[plcverif.derived_after_plan]",
        f"killed = {killed}",
        f"equivalent = {eq}",
        f"score_percent = {round(100.0 * killed / den, 2) if den else 0.0}",
    ]


def exclusion_reasons(fixture: str, cfg: dict) -> dict[str, str]:
    name = cfg.get("exclusions_file")
    if name is None:
        return {}
    reasons = {}
    for line in (HERE / fixture / name).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            reasons[row["mutant_id"]] = f"{name}: {row['reason']}"
    return reasons


def mutant_entry(uuid: str, m: dict, files: dict[str, Path], app: Path) -> tuple[tuple, list[str]]:
    path = files[m["pou"].upper()]
    col, spelling, note = locate(path, m)
    L = ["", "[[mutant]]", f"campaign_uuid = {q(uuid)}", f"pou = {q(m['pou'])}"]
    L += [f"file = {q(path.relative_to(app).as_posix())}", f"line = {m['line']}", f"col = {col}"]
    L += [f"operator = {q(m['operator'])}", f"original = {q(spelling)}", f"replacement = {q(m['replacement'])}"]
    L += [f"status = {q(m['status'])}", f"campaign_line = {m['line']}", f"campaign_column = {m['column']}"]
    if spelling != m["original"]:
        L.append(f"campaign_original = {q(m['original'])}")
    if "latest_json_status" in m:
        L.append(f"latest_json_status = {q(m['latest_json_status'])}")
    if note:
        L.append(f"column_note = {q(note)}")
    key = (path.relative_to(app).as_posix(), m["line"], col, OPERATORS.index(m["operator"]), m["replacement"], uuid)
    return key, L


def key(m: dict) -> tuple:
    """What makes two campaign mutants the same mutant: POU, position, operator and tokens."""
    return (m["pou"], m["line"], m["column"], m["operator"], m["original"], m["replacement"])


def render(db: sqlite3.Connection, campaign: Path, fixture: str, cfg: dict) -> str:
    pair = cfg["pair"]
    mid, score = baseline(db, pair)
    relative_json, data = latest_json(campaign, pair)
    env = data["environment"]
    mutants = merged(db, mid, data, pair)
    fbsdev = HERE / fixture / f"{pair}.fbsdev"
    if not fbsdev.is_dir():
        raise SystemExit(f"{fbsdev} is missing")
    app = fbsdev / "Application.iecapp^"
    files = pou_files(fbsdev)
    operators = sorted({op for c in data["context"] for op in c["active_operators"]}, key=OPERATORS.index)

    L = [f"schema = {q(SCHEMA)}", "# generated by gen_expected.py from the campaign; do not edit by hand", ""]
    L += ["[source]", 'kind = "campaign"', f"campaign_pair = {q(pair)}", f"mutation_id = {q(mid)}"]
    L += ["view = \"v_latest_completed (kind = 'baseline')\"", f"latest_json = {q(relative_json)}"]
    L += [f"latest_json_created_at = {q(data['meta']['created_at'])}", ""]
    L += ["[project]", f"fixture = {q(fixture)}", f"path = {q(fbsdev.name)}"]
    L += [f"operators = {toml_value(operators)}"]
    L += [f"skip_division_mod = {toml_value(safe(env['skip_division_mod_mutants']))}", ""]
    L += ["[[project.target]]", f"fb = {q(cfg['fb'])}", f"test = {q(cfg['test_fb'])}"]
    L += [f"mutate_helpers = {toml_value(cfg['helpers'])}", ""]
    for context in data["context"]:
        L += ["[[campaign_context]]", f"pou = {q(context['pou_name'])}", f"test_suite = {q(context['test_suite'])}"]
        L += [f"extra_pous = {toml_value(safe(context['extra_pous']))}"]
        L += [f"candidates = {len(context['candidates'])}", f"mutants = {len(context['mutants'])}", ""]

    L += counts_of(list(mutants.values()), "counts", cfg["fb"], score)

    excluded = sorted(u for u, m in mutants.items() if m["status"] == "excluded")
    listed = list(safe(env.get("excluded_mutant_ids", [])))
    if sorted(listed) != excluded:
        raise SystemExit(f"{pair}: latest.json excluded_mutant_ids differ from the db's excluded mutants")
    reasons = exclusion_reasons(fixture, cfg)
    entries = [mutant_entry(u, m, files, app) for u, m in mutants.items()]
    by_uuid = {e[0][-1]: e for e in entries}
    for uuid in sorted(excluded, key=lambda u: by_uuid[u][0]):
        m = mutants[uuid]
        col = by_uuid[uuid][0][2]
        reason = reasons.get(uuid, cfg.get("exclusion_reason", "status 'excluded' in campaign.db"))
        L += ["", "[[excluded]]", f"campaign_uuid = {q(uuid)}", f"pou = {q(m['pou'])}", f"line = {m['line']}"]
        L += [f"col = {col}", f"operator = {q(m['operator'])}", f"original = {q(m['original'])}"]
        L += [f"replacement = {q(m['replacement'])}", f"campaign_column = {m['column']}", f"reason = {q(reason)}"]

    if cfg["plcverif"]:
        L += plcverif_block(db, pair)
        L += derived_block(db, pair, list(mutants.values()))

    for name, vpair in cfg.get("variants", {}).items():
        vmid, vscore = baseline(db, vpair)
        vrel, vdata = latest_json(campaign, vpair)
        vmutants = merged(db, vmid, vdata, vpair)
        for m in vmutants.values():
            locate(files[m["pou"].upper()], m)  # the variant's positions hold in this fixture too
        flag = toml_value(safe(vdata["environment"]["skip_division_mod_mutants"]))
        L += ["", f"[variants.{name}]", f"skip_division_mod = {flag}", f"campaign_pair = {q(vpair)}"]
        L += [f"mutation_id = {q(vmid)}", f"latest_json = {q(vrel)}"]
        block = counts_of(list(vmutants.values()), f"variants.{name}.counts", cfg["fb"], vscore)
        L += [""] + block
        if vpair == pair:
            continue  # the same run as the main block: its mutants are listed there
        own = {key(m): u for u, m in mutants.items()}
        listed = []
        for vuuid, m in vmutants.items():
            path = files[m["pou"].upper()]
            col, spelling, _ = locate(path, m)
            L2 = ["", f"[[variants.{name}.mutant]]", f"campaign_uuid = {q(vuuid)}"]
            L2 += [f"same_as = {q(own.get(key(m), ''))}", f"pou = {q(m['pou'])}"]
            L2 += [f"file = {q(path.relative_to(app).as_posix())}", f"line = {m['line']}"]
            L2 += [f"col = {col}", f"operator = {q(m['operator'])}", f"original = {q(spelling)}"]
            L2 += [f"replacement = {q(m['replacement'])}", f"status = {q(m['status'])}"]
            listed.append(((m["line"], col, OPERATORS.index(m["operator"]), m["replacement"]), L2))
        for _, block in sorted(listed):
            L += block

    for _, block in sorted(entries, key=lambda e: e[0]):
        L += block
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--campaign", default=os.environ.get("MT4PLC_CAMPAIGN"), help="the campaign's root folder")
    ap.add_argument("--only", help="fixture directory name, e.g. R1_g4ltl_ex4")
    args = ap.parse_args(argv)
    if not args.campaign:
        ap.error("give --campaign or set MT4PLC_CAMPAIGN")
    campaign = Path(args.campaign)
    uri = (campaign / "reports" / "campaign.db").resolve().as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    for fixture, cfg in FIXTURES.items():
        if args.only and args.only != fixture:
            continue
        text = render(db, campaign, fixture, cfg)
        out = HERE / fixture / "expected.toml"
        with open(out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        print("wrote", out.relative_to(HERE.parent.parent.parent), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
