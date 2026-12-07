# `expected.toml`: schema `mt4plc.expected/1`

Every reference fixture R1-R6 has one `expected.toml` in this schema. R1-R5 are generated from the
measurement campaign by `gen_expected.py` (never edit them by hand; rerun the script). R6 is
written by hand (phase 0, `docs/phase-reports/phase-0-r6.md`). No value in any of them comes from
running mt4plc.

Positions everywhere are mt4plc's: `line` and `col` are 1-based, absolute in the file named by
`file`, `col` counts characters (a tab is one), and the CR of a CRLF line ending is never a
column. `file` is relative to the project's application folder (`<path>/Application.iecapp^/`),
with `/`.

## Top level

| Key | Type | Meaning |
|---|---|---|
| `schema` | string | `"mt4plc.expected/1"` |

## `[source]`: where the values come from

| Key | Fixtures | Meaning |
|---|---|---|
| `kind` | all | `"campaign"` (R1-R5) or `"hand"` (R6) |
| `campaign_pair` | campaign | the campaign's `pair_id` (also the c4-ws directory name) |
| `mutation_id` | campaign | the baseline row of `v_latest_completed` in `reports/campaign.db` |
| `view` | campaign | the view and filter that row came from |
| `latest_json` | campaign | the run's `latest.json`, relative to the campaign root |
| `latest_json_created_at` | campaign | its `meta.created_at` |

## `[project]`: the configuration the values are for

| Key | Meaning |
|---|---|
| `fixture` | the fixture folder |
| `path` | the `.fbsdev` folder, relative to the fixture (as in `mt4plc.toml`) |
| `operators` | the operators of the run |
| `skip_division_mod` | the run's setting (campaign: `environment.skip_division_mod_mutants`) |
| `[[project.target]]` | `fb`, `test`, `mutate_helpers` per target, as in `mt4plc.toml` |

## `[[campaign_context]]` (campaign only)

One per context of `latest.json`: `pou`, `test_suite`, `extra_pous`, and the counts of
`candidates` and `mutants`. (The context's `source_hash` is left out: detect-secrets takes the hex
digest for a secret, and nothing here needs it.)

## `[counts]`: the run's totals

| Key | Meaning |
|---|---|
| `total` | number of mutants |
| `dead`, `live`, `excluded` | mutants per status (campaign: `mutant_results.status`) |
| `compile_error` | hand only: the expected `compile_error` mutants |
| `score_percent_db` | campaign: `mutation_score` as stored |
| `score_percent_computed` | campaign: `dead / (dead + live) * 100` |
| `total_without_helpers` | campaign: mutants of the target's `fb` only |
| `[counts.by_operator.<OP>]` | `total` (campaign also `dead`, `live`, `excluded`) per operator |
| `[counts.by_pou.<POU>]` | `total` per POU; a child's mutants (METHOD, PROPERTY) count for its POU |

## `[[excluded]]` (campaign only)

The excluded mutants: `campaign_uuid`, `pou`, `line`, `col`, `operator`, `original`,
`replacement`, `campaign_column` (as stored), and `reason` (R4: the row of
`manual_exclusions.jsonl`; R5: from `campaign.db`, see the entry).

## `[[mutant]]`: every mutant of the run

| Key | Fixtures | Meaning |
|---|---|---|
| `campaign_uuid` | campaign | the campaign's id of the mutant (random, not reproducible) |
| `label` | hand | a local name for cross-reference; not the mutant id |
| `pou` | all | the POU the mutant belongs to (a child's POU for a METHOD/PROPERTY) |
| `file`, `child`, `accessor` | all (`child`, `accessor` only where they apply) | where it is: `child` names the METHOD or PROPERTY, `accessor` is `"GET"`/`"SET"` |
| `line`, `col` | all | the position of the original token in the fixture's source |
| `operator`, `original`, `replacement` | all | `original` as spelled in the source; `replacement = ""` removes the token (`NOT`) |
| `status` | all | campaign: `mutant_results.status`; hand: the expected verdict of one run |
| `campaign_line`, `campaign_column` | campaign | the position as stored by the old tool |
| `column_note` | campaign | present where `col != campaign_column` (see below) |
| `campaign_original` | campaign | present where the stored token's spelling differs from the source |
| `latest_json_status` | campaign | present where `latest.json` gives another status than the database (R1: `equivalent`, set after the PLCverif analysis) |
| `evaluated_by`, `killed_by`, `equivalent`, `note` | hand | the expected verdict's reasons |

Which tokens are mutants: every operator token of a body (`analysis/candidates.py`). A unary `+`
or `-` is an AOR mutant like a binary one, as in the old tool (author decision 2026-12-07, for
campaign parity). mt4plc's grammar differs from the old tool's in pragmas (`{...}` only), strings
(IEC `$` escapes) and the `=>` token (phase 2 report, "Review fixes and author decisions"); no
mutant of R1-R6 is affected, so the campaign sets above hold unchanged.

The old tool reported columns on a POU's first non-blank implementation line too small by that
line's indentation (it stripped the implementation text). `col` is the true column, checked against
the source by the script; `column_note` says by how much the stored column differs (R3: DELAY line
22 and INC1 line 8; R4: GEN_SIN line 19).

## `[variants.<name>]`: the same source under another setting

| Key | Meaning |
|---|---|
| `skip_division_mod` | the variant's setting |
| `campaign_pair`, `mutation_id`, `latest_json` | campaign: the other run |
| `[variants.<name>.counts]` | as `[counts]` |
| `[[variants.<name>.mutant]]` | campaign: every mutant of the other run, with its own `campaign_uuid` and `same_as` (the `campaign_uuid` of the same mutant in `[[mutant]]`, or `""` when it exists only in the variant). Hand: only the mutants that exist only in the variant. |

## Other tables

* `[plcverif.<pass>]`, `[plcverif.<pass>.outcomes]`, `[plcverif.derived_after_plan]` (R1-R3): the
  campaign's PLCverif analysis; the derived block is labelled as such.
* `[baseline]`, `[[scenario]]` (R6): the expected baseline tests and selection scenarios.
