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
- [ ] **Open R6 once in CODESYS 4** when the phase 0 agent has built it: does it compile, and does
      `TS_Valve` / `TS_Pump` pass?
- [ ] **Branch name**: the repo starts on `master`. Rename to `main` before the first push? (Recommend
      yes; cheap now, before worktrees and branches exist.)
- [ ] **Killing CODESYS processes** (phase 0 smoke report): the campaign's
      `restart_codesys_control_service` first runs `taskkill /F /IM CODESYS.exe`, which also kills any
      CODESYS window you have open and any other session's run. Copy-first (§9.0) would keep it as is.
      Recommendation: change it to kill only the process mt4plc started (as the old `_run_script`
      already does). This is a change beyond §9.0's allowed list, so it needs your approval.
- [ ] **Windows long paths** are off (`LongPathsEnabled = 0`). The smoke tests hit MAX_PATH when
      copying R1 into `%TEMP%`. mt4plc will handle it either way (`\\?\` prefixes, short work roots;
      `core.longpaths` is on for this repo). Enabling it system-wide (admin, one registry value) removes
      a class of failures in tools that do not use `\\?\`. Recommendation: enable it.

### From phase 0 (provisional, decided by the orchestrator; confirm or override)
- [ ] `provisional` **Tool versions in the check record**: c4-cli has no single product version
      (`version --verbose` lists 27 components). Record the compiler component (3.5.22.30 today) plus a
      hash of the full component table.
- [ ] `provisional` **PLC login proof**: phase 0 proved a device-level login with the `.env`
      credentials (S4). The application-level login is proven by phase 4's `check` on R1; no separate
      smoke test.
- [ ] **3.5 project for R1–R5**: none exists; it is produced by the conversion (§3.3 `check` step 2).
      Phase 4 must confirm whether the copied materializer needs a base/template 3.5 project (S4 had
      to use an old campaign `.project`). If it does, that template becomes a fixture: question for the
      author then.
- [ ] **Start-up overhead**: about 20 s per c4-cli call and 20–30 s per CODESYS 3.5 start. Phase 4 timings
      will show its share; a persistent session (c4-cli lists a JsonRpcService component) is a later
      optimisation, not release 1.
- Phase 4 notes from the smoke tests: `projects.primary` was `None` despite `--project=`
  (`projects.open(path, None, True)` was needed); `project.find("Device")` found nothing (recursive
  `get_children` filtered by `is_device` worked); systray `start:` returns rc=1 even on success, so
  success is judged by polling the service state; mutmut 3.10 renamed `paths_to_mutate`/`tests_dir` to
  `source_paths`/`pytest_add_cli_args_test_selection`.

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
- [ ] **c4-ws layout** of the reference pairs: the five directories exist (see
      `docs/reference-pins.md`). Still to confirm: the `.fbsdev` location inside each, the test FB
      names, and where the PLCverif outputs are stored (phase 0 agent).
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
