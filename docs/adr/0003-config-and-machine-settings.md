# ADR 0003: The config names the project; machine settings and secrets live in `.env`

- Status: accepted (the `.env` lookup order is provisional)
- Date: 2026-12-06
- Source: plan §1 goal 2, §3.1; [`TODO.md`](../../TODO.md) "Decided" 2026-12-06 (credentials in a
  git-ignored `.env`), "Phase 4" item "Machine settings lookup" (provisional)

## Context

The old tool kept configuration, machine paths and credentials together. Configs are committed
with projects; tool paths and the PLC password are per machine and must never reach a repository
or a log.

## Decision

- `mt4plc.toml` names only what the project cannot provide: the platform and project path, the
  targets (`fb`, optional `mutate_helpers`, and exactly one of `test` or `plan`), `[mutation]`, and
  the platform section (`[codesys]`: `gateway`, `device`).
- Tool paths and credentials come from the environment: real environment variables first, then
  `.env` in the project folder, then `.env` in the repository root (in a linked git worktree also
  the main working tree's root). An empty value counts as not set. The key names are in
  [`.env.example`](../../.env.example).
- Validation is file-based and never starts a tool: `platform` first, then structure, then the
  name rules, then (with the project) the object rules.
- The PLC password reaches the CODESYS Script Engine job only through the child process
  environment, and is redacted from messages, logs and the session.

## Consequences

- `.env` and `*.env` are git-ignored; a pre-commit hook rejects the `.env` password, and
  detect-secrets scans the rest.
- The `.env` reader is mt4plc's own (a subset of python-dotenv's format, no escapes decoded), so
  Windows paths stay as written.
- The config hash covers the `[codesys]` connection settings, so changing them asks for a new
  `check`.
