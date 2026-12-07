# TODO: open questions

Rules (plan §9.4): an agent that meets an undecided question adds it here with context, options and
a recommendation instead of choosing silently. If work cannot continue, it takes the most reversible
option and marks it `provisional`. The author answers here; answered items move to "Decided" with a
date, and become an ADR in `docs/adr/` if they shape the architecture.

## Open

### Author actions
- [ ] **Hardcoded credential defaults in the campaign**: `measurement-campaign/src/mutation/
      plcmutation_adapter.py` lines 38–39 contain a default CODESYS user name and password. They are
      not copied into mt4plc. Consider removing them from the campaign repo and changing that
      password if it is used anywhere else.
- [ ] **Open R6 once in CODESYS 4** (`tests/fixtures/reference/R6_handmade/R6_handmade.fbsdev`): does it
      compile, and do `TS_Valve` / `TS_Pump` pass? Their verdicts in `expected.toml` were worked out by
      hand. (c4-cli builds it with 0 errors, 0 warnings.)
- [ ] **Review the detect-secrets change**: `Libraries.lock.json` files are now excluded from scanning
      (`tools/regen_secrets_baseline.sh`) instead of allowlisting ~190 sha384 library checksums in the
      baseline. It is a gate change, so it needs your OK (§9.2).

### Provisional (decided by the orchestrator; confirm or override)
- [ ] **Tool versions in the check record**: c4-cli has no single product version (`version --verbose`
      lists 27 components). Record the compiler component (3.5.22.30 today) plus a hash of the table.
- [ ] **PLC login proof**: phase 0 proved a device-level login with the `.env` credentials (S4). The
      application-level login is proven by phase 4's `check` on R1; no separate smoke test.
- [ ] **Fixture contents**: fixtures keep `Devices/.devDesc-cache` (c4-cli needs it; no command
      regenerates it) and leave out `.library-cache` (`c4-cli library restore` fills it in the working
      copy), `.bootapp`, `.intermediate` and `Communication.settings.json` (it holds the host node name and
      user name). All six build with c4-cli. R6 now has CRLF sources and the cache, like R1–R5.
- [ ] **Line endings**: CODESYS 4 writes CRLF. Fixtures are byte-exact (`-text`). Positions are 1-based
      line and character column, not counting CR; phase 2's contract tests include CRLF files.
- [ ] **`expected.toml` format**: two provisional dialects (R1–R5 from `gen_expected.py`, R6 by hand
      with `child`/`accessor` for method/property locations). Phase 2 unifies them into one schema.
- [ ] **R4/R5 exclusions are position-based** in `expected.toml`; the campaign's UUIDs cannot be
      reproduced by the rewrite's deterministic ids.
- [ ] **R1's "formal stage 100 %" (65 killed, 16 equivalent)** is derived (26 dead + 39 counterexample
      kills), not a DB row; `expected.toml` marks it DERIVED.
- [ ] **R2 `_simple` (29 mutants, `skip_division_mod = false`)** exists only as DB counts; the check runs
      on the R2 fixture with the flag off.
- [ ] **R4 compile-error logs** come from sibling pairs (`HUMAN_GEN_SIN_enhanced_pruned`, `..._gpt4_simple_
      pruned`) and R6's recorded TIME diagnostic; good enough for the error-classification tests.
- [ ] **`--mutant` without `--target`**: all targets that own the mutant's POU evaluate it (§3.3a: no
      filter selects everything).
- Phase 4 to-dos: record R5's hang and one non-hang runtime fault (single runs); check whether the
  conversion or the login needs `Communication.settings.json`; confirm whether the materializer needs
  a base 3.5 project (S4 had to use an old campaign `.project`); smoke-test notes: `projects.primary`
  was `None` despite `--project=` (`projects.open(path, None, True)` needed), `project.find("Device")`
  found nothing (recursive `get_children` + `is_device` worked), systray `start:` returns rc=1 on
  success (poll the state), c4-cli reports positions as (line 1-based, column 0-based, length).
- Phase 1 to-do: mutmut 3.10 renamed `paths_to_mutate`/`tests_dir` to `source_paths`/
  `pytest_add_cli_args_test_selection`.
- Later: about 20 s start-up per c4-cli call and 20–30 s per CODESYS 3.5 start; a persistent session
  (c4-cli lists a JsonRpcService component) is an optimisation after release 1.

### From phase 1 (review at checkpoint 1; current behaviour is provisional)
Settled by the plan (recorded so phase 2 follows them):
- [ ] **Mutation candidates come from the ANTLR parse tree** (plan §2.1 "the only parsing left is ANTLR
      parsing of ST bodies", §4 "keep the grammar"). Phase 1 found candidates from lexer tokens as a
      shortcut for the fake path; phase 2 replaces that, or shows that it gives the same candidates on
      R1–R6 and explains why.
- [ ] **Operator tables equal the old tool's sets** (§4 "keep the operator sets"); phase 2 checks them
      against R2's two-sided count (25 with `skip_division_mod = true`, 29 with `false`) and R6's hand list.
- [ ] Config rule 3's CODESYS part (`test` extends `FB_TestSuite`, exactly one `fb` instance) is phase 2.
- [ ] A failed baseline drops the verdicts of the mutants that target evaluates (§3.3a: "the run is
      invalid for the mutants that target evaluates").
- [ ] With `--json`, an argparse usage error prints nothing on stdout (§3.6 allows only JSON there).
For your review (semantics the plan leaves open; recommendation first):
- [ ] **Exit code for a missing or stale check**: 2 (usage/precondition, current) or 4.
- [ ] **Exit code for a busy run lock**: 4 (current) or 2. Recommendation: keep 4; it is transient,
      not a config error.
- [ ] **Per-mutant timeout counts as killed** (current; usual in the literature). On `codesys` a hang
      fails the whole run (§3.3a), so this only matters for `fake` and later `matiec`.
- [ ] **`plan merge` origin and rule**: whole-row dedup (current) and origin `human`. Recommendation:
      origin records the merged plans' ids instead of `human`.
- [ ] **Report schema** stays `mt4plc.report/0` until phase 6 settles it, then `/1`.
- [ ] **`PLATFORMS` is a lazy read-only mapping**, not a plain `dict` as written in §3.2 (same use; avoids
      importing `platforms/codesys` from `base.py`).
- [ ] **`obsolete` mutants** (code-review fix): a mutant that regenerating its POU's current source no
      longer produces gets the derived status `obsolete`. `run` never selects it (not even `--mutant`),
      scores show it separately and never count it, and nothing is deleted, so it comes back with its
      old verdict if the source produces it again. Alternatives: delete them, re-map them to the moved
      token, or keep them selectable.
- [ ] **`obsolete` vs `excluded`**: `obsolete` currently wins. The other way round is also defensible.
- [ ] **Commands during a run**: `mutants exclude` and `plan import` are allowed while a run holds the
      run lock; every session save is a read-change-write under a separate session lock (30 s wait,
      then exit 4).
- [ ] **mutmut `suspicious` mutants**: they vary from run to run and were all killed on rerun (phase 1
      triage). Recommendation: the gate reruns `suspicious` once and fails only if they persist.
Tooling (orchestrator's call, provisional):
- [ ] The WSL mutation clone uses uv-managed Python 3.12.14, like Windows (WSL's system 3.12.3 differs).
- [ ] `tests/fixtures/reference/gen_expected.py` stays outside ruff/mypy (phase 0 fixture tooling).
- [ ] The gate scripts in `tools/` are not mutation-tested (§6.3 scope does not list them).

### Plan errata found in phase 0 (the plan itself stays unchanged)
- §5.0 says R5's 8 exclusions are in `manual_exclusions.jsonl`; for `HUMAN_DEC_TO_HEX_simple` they are only
  in `campaign.db` (`status = excluded`). R5's `expected.toml` carries them.
- §5.0 says the CoUnit harness supports methods and properties; the old code does not (decided
  2026-12-07: the harness is extended).

### From the plan (§9.4)
- [ ] **Licence of mt4plc itself**: TBD (author). Needed before the repo is pushed to the research
      group's GitHub org. Constraint: compatible with fixtures that include GPLv3 sources.
- [ ] **Fixture licences** (TBD, author): G4LTL-ST examples (R1, GPLv3 per the folder name), OSCAT
      (R2, R4), LLM-CodeGen-TestGen self-written blocks (R5, from Koziolek et al.), PLC-BEAD (R3).
      Only matters for a public repo; then add NOTICE.md or replace with fetch scripts.
      Same for `.claude/skills/codesys-python-api/` (scraped CODESYS API reference, 5 MB): fine in
      a private repo; drop it or replace it with a fetch script before going public.
- [ ] **Org repo visibility** (private or public): decides whether the fixture licences matter.
- [ ] **CI**: GitHub Actions on Linux calling `nox -s tests` / `nox -s gates`. Open: whether CODESYS
      integration tests ever run in CI (Windows runner, licences, credentials from CI secrets).
- [ ] **Release 2 (MatIEC)**: config and validation rules for user-written test FBs (one or several,
      naming, how they are invoked); MatIEC version and build on WSL; the harness design (one build per
      mutant?); gcov in or out.
- [ ] **Optional clean-up**: replace the 3 copied Script Engine templates with one static runner
      plus a JSON job file (§4), only when it can be verified with real CODESYS runs.
- [ ] **Web UI (later release)**: a local server over `app/`, using the event stream, the run lock and
      the report schema (§3.8). Open: framework, and whether it is read-only first.
- [ ] **Shared POUs across targets** (provisional rule in §3.3a): a mutant in a POU owned by
      several targets is evaluated by all their suites and is dead if any kills it. Confirm, or
      choose "per-target verdicts" instead.
- [ ] **Large selections and hangs**: `--batch-size` to split one selection into several CODESYS
      runs; automatic bisection when a run hangs. Not in release 1.
- [ ] **Known limitations to decide on later**: VAR_IN_OUT in the FB under test (currently refused
      at init); conversion time on large projects (SEQUENCE_8 > 3600 s).

## Decided
- 2026-12-07: **methods and properties**: the copied CoUnit harness is extended to carry user METHODs and
  PROPERTYs on the interface/wrapper/mutant copies and to mutate inside them (an approved change beyond
  §9.0, phase 4). R6's method/property entries in `expected.toml` are no longer provisional.
- 2026-12-07: **helper mutants reach only direct calls** from the FB under test (an FB instance nested
  inside it still calls the original helper). Release 1 keeps this and documents it as a known
  limitation; R6 does not depend on it. Revisit after release 1.
- 2026-12-07: **recorded tool outputs with personal paths** are copied with the user-specific prefix
  replaced by a fixed placeholder, mechanically, by a committed script; documented in the fixture's
  `SOURCE.md`.
- 2026-12-07: **R3's 10 `source_generation_error`s** were an old-tool bug and are not reproduced. Phase 5
  re-derives the outcomes of those helper mutants; R3's 3 `parse_error`s remain its error-class example.
- 2026-12-07: kill only the CODESYS process mt4plc started, not `taskkill /IM CODESYS.exe` (an approved
  change to the copied virtual-PLC code, beyond §9.0).
- 2026-12-07: Windows long paths stay off; mt4plc uses `\\?\` prefixes and short work roots.
- 2026-12-07: branch renamed `master` -> `main`.
- 2026-12-07: c4-ws layout confirmed by the phase 0 fixtures agent (see each fixture's `SOURCE.md`).
- 2026-12-06: `.env` credentials filled by the author; `.claude/settings.json` applied by the author
  (allowlist, push/secret deny rules, guard hook).
- 2026-12-06: reference sources pinned to the current local commits of the old repo and the campaign
  (`docs/reference-pins.md`).
- 2026-12-06: agents commit locally, as granularly as reasonable; nothing is pushed until the author
  says so.
- 2026-12-06: agents may run CODESYS unattended, one run at a time under `tools/codesys_lock.py`;
  batches over several projects need the author's approval.
- 2026-12-06: the virtual PLC is restarted without admin rights through `CODESYSControlSysTray.exe`,
  as in the campaign code (`sc.exe` is denied for this user).
- 2026-12-06: several targets per project; each run evaluates a selected subset of mutants (target,
  POU, mutant id, status, operator) in one MUT_RUNNER; verdicts go stale when sources change.
- 2026-12-06: test plans are completely optional; the tool is fully usable with hand-written tests only.
- 2026-12-06: a test plan (Koziolek CSV) is never a test, only a plan each platform interprets; tests
  are CoUnit test FBs (codesys) or test FBs (matiec).
- 2026-12-06: name `mt4plc`; Python 3.12; platforms `codesys` (release 1) and `matiec` (release 2,
  rejected with a message in release 1); mutmut in WSL; no backward compatibility; no CI for now;
  credentials in a git-ignored `.env`; agents may run CODESYS, one run at a time; the CoUnit harness
  design is kept for codesys; tests are written new; reference projects R1–R6.
