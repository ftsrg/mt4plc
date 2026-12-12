# AGENTS.md: rules for every agent working on mt4plc

mt4plc is a clean rewrite of the `plcmutation` tool. The spec is
[`mt4plc_refactor_plan.md`](mt4plc_refactor_plan.md) (the plan). How the work is split across agents
is in [`docs/agent-execution.md`](docs/agent-execution.md). Open questions live in
[`TODO.md`](TODO.md).

## Ground rules

1. **The plan is the spec.** Do not change it. If it is silent, ambiguous or wrong, add a `TODO.md`
   item (context, options, recommendation). If work cannot continue, take the most reversible option
   and mark it `provisional`. Never decide an open question silently.
2. **Old code is a reference, pinned.** The old repo and the campaign are read at the commits in
   [`docs/reference-pins.md`](docs/reference-pins.md). Copy only what plan §9.0 lists, then change only
   what §9.0 allows; list every other change in the phase report.
3. **Tests are written new** (plan §6.0). Never copy a test. Never take an expected value from running
   the implementation (snapshots excepted, and every snapshot change is listed for review). Tests for
   copied code are written by the `clean-room-tester` from `docs/contracts/`, not by whoever copied it.
4. **Never loosen a gate** to get green: thresholds, `# pragma: no cover` / `# pragma: no mutate`
   without a reason, accepted snapshots, mutation exclusions. All such changes appear in the phase
   report.
5. **Done means `nox -s gates` passes locally**, and the phase report in `docs/phase-reports/` holds
   its output.

## Secrets

- Credentials and machine paths live only in `.env` (git-ignored). Agents may not read `.env` or the
  campaign's `campaign_config.yaml`; a guard hook enforces this. Use `.env.example` for key names.
- The campaign code contains hardcoded credential defaults. When copying it, strip them in the same
  commit. A pre-commit hook rejects any commit containing the `.env` password; detect-secrets scans
  everything else.
- Fixtures never contain credentials, `.opt`, `.precompilecache`, `.compileinfo`, `.bootinfo*`,
  `.library-cache`, or `campaign_config.yaml`.

## CODESYS

- Allowed, **one run at a time** across all sessions and worktrees. Every CODESYS 3.5 / virtual-PLC
  command goes through `python tools/codesys_lock.py run --label '...' -- <cmd>`; a guard hook blocks
  direct invocations it can see. Code that drives CODESYS from Python must take the same lock.
- Single runs are fine at any time, including unattended. **Batches over several projects need the
  author's approval** (ask; the author approves remotely).
- Log every run (project, duration, result) in the phase report.
- Never build inside `tests/fixtures`: copy the fixture to `build/` first and build the copy. A
  build in place leaves git-ignored caches (`.library-cache`, `.compileContexts`, ...) that break
  the tests that copy the fixture; `tests/test_fixtures_clean.py` fails and names them.
- The virtual PLC service is started/stopped through `CODESYSControlSysTray.exe` (non-admin path),
  as in the campaign code.

## Git

- Commit small and often: one logical change per commit. **Never push.**
- End every commit message with a `Co-Authored-By` trailer that names the model that made the
  change (yours, not the orchestrator's), for example:

  ```
  Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
  ```
- Parallel phases run in git worktrees on branches `phase-<N>-<topic>`; the orchestrator merges.

## Environment

- Windows 11, PowerShell or Git Bash. Python 3.12 via uv (system Python is 3.14; do not use it for
  the project). mutmut runs only in WSL (`Ubuntu-24.04`), through `nox -s mutate`.
- The `codesys-python-api` skill (`.claude/skills/`) is the reference for the CODESYS Script Engine
  API.
