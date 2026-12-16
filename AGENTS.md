# AGENTS.md: rules for everyone working on mt4plc (people and AI agents)

mt4plc is a mutation testing tool for PLC programs. Start with the [README](README.md) (install,
walkthrough, development setup) and [`docs/architecture.md`](docs/architecture.md) (packages, data
flow, platforms). Design decisions are recorded in [`docs/adr/`](docs/adr/README.md); the
behaviour of the tool-facing CODESYS and PLCverif modules is specified in
[`docs/contracts/`](docs/contracts/). Open questions and planned work are GitHub issues.

## Ground rules

1. **Decisions are recorded, not made silently.** A change of behaviour, a new option or a new
   platform gets an ADR in `docs/adr/` or an issue with context, options and a recommendation. If
   work cannot wait for an answer, take the most reversible option and mark it `provisional` in
   the code and the issue.
2. **Tests are written from the specification**, not from the implementation: never take an
   expected value from running the code under test (snapshots excepted; every snapshot change is
   reviewed). A change to a module with a contract in `docs/contracts/` updates the contract first.
3. **Never loosen a gate** to get green: the coverage and mutation thresholds,
   `# pragma: no cover` / `# pragma: no mutate` without a reason, accepted snapshots, the mutation
   exclusions in [`docs/mutation-exclusions.md`](docs/mutation-exclusions.md). If one has to
   change, say so and why in the pull request.
4. **Done means `nox -s gates` passes locally** (tests, coverage, import-linter, pragma check,
   ANTLR sync, mutation). A pull request says which gates ran and their result.

## Secrets

- Credentials and machine paths live only in `.env` (git-ignored); `.env.example` names the keys.
  Never read `.env` into a conversation, a log or a commit.
- The pre-commit hooks reject any commit that contains the `.env` password or a `.env` file, and
  detect-secrets scans everything else. Install them (`pre-commit install`) before the first
  commit.
- Fixtures never contain credentials, personal paths, CODESYS caches or build output
  (`.library-cache`, `Devices/.devDesc-cache`, `.compileContexts`, `.opt`, `.precompilecache`,
  `.compileinfo`, `.bootinfo*`), and no third-party code without its licence in
  [`tests/fixtures/reference/NOTICE.md`](tests/fixtures/reference/NOTICE.md).

## CODESYS

- **One CODESYS job at a time per machine.** mt4plc takes the machine-wide lock itself. During
  development, wrap every command that starts CODESYS 3.5, c4-cli or the virtual PLC (including
  `pytest -m codesys`) in `python tools/codesys_lock.py run --label '<what>' -- <command>`.
  Python code that drives CODESYS takes the same lock (`mt4plc.platforms.codesys.lock`).
- Agents: single CODESYS runs are fine; ask before a batch over several projects.
- **Never build inside `tests/fixtures`.** Copy the fixture to `build/` first, fill its device
  cache from your CODESYS installation (`uv run python -m tests.device_cache <copy.fbsdev>`), and
  build the copy. `tests/test_fixtures_clean.py` fails on leftovers and names them.
- The virtual PLC service is started and stopped through `CODESYSControlSysTray.exe`, which works
  without administrator rights.

## Git

- One logical change per commit, small and often. Work on a branch and open a pull request
  against `main`.
- A commit made with an AI agent ends with a `Co-Authored-By` trailer that names the model, for
  example:

  ```
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  ```

## Environment

- Windows 10 or 11 for the `codesys` platform, PowerShell or Git Bash. Python 3.12 through uv.
- mutmut needs `fork()`: `nox -s mutate` runs it in WSL (`Ubuntu-24.04`) with Python 3.12 and uv.
- The CODESYS Script Engine API reference ships with CODESYS (online help, "ScriptEngine"); the
  scripts mt4plc generates are in `src/mt4plc/platforms/codesys/templates/`.
