# Running the mt4plc rewrite with agents

Companion to [`mt4plc_refactor_plan.md`](../mt4plc_refactor_plan.md) §9. It says **who** does each
part of the plan, **in what order**, and **what is enforced by tooling** rather than by agent
discipline.

## 1. Roles

One **orchestrator** session (the main Claude Code session) plans the work packages, starts the
agents, merges their branches, and hands checkpoints to the author. It writes little code itself.
The agents are defined in `.claude/agents/`:

| Agent | Does | May read | Enforced by |
|---|---|---|---|
| `builder` | Implements one work package in its own worktree; copy-first per §9.0; writes `docs/contracts/<module>.md` for every copied module and the tests for non-copied code | Everything except secrets | Guard hook (secrets, CODESYS lock) |
| `clean-room-tester` | Writes the new test suite for copied modules from the contract and recorded fixtures only (§6.0) | Contracts, public signatures, fixtures | Guard hook blocks the old repo, campaign code and the files in `.claude/cleanroom.json` |
| `triager` | Mutation gate, survivor triage, phase report | Everything except secrets | Its prompt; the author reviews every exclusion (§9.2) |
| `codesys-runner` | Real c4-cli / CODESYS 3.5 / virtual-PLC runs, one at a time | Everything except secrets | `tools/codesys_lock.py` (machine-wide), guard hook |

At most three agents run at once.

## 2. Order

```
P0 fixtures + smoke tests ─► P1 skeleton ─► [author: checkpoint 1] ─► P2 config/core ─► [author: checkpoint 2]
                                                                        │
     ┌──────────────────────────────────────────────────────────────────┼───────────────────────────┐
 worktree A: P4 CODESYS runner                         worktree B: P3 renderer → P6 reports   worktree C: P5 PLCverif
 builder → clean-room-tester → codesys-runner (lock)   builder (c4-cli builds only)           builder → clean-room-tester
     └──────────────► [author: checkpoints 3/4/5] ──► P7 docs ──► release review ◄─────────────────┘
```

- Phase 4 depends only on phase 2 (plan §5). Phases 3, 4 and 5 run in parallel worktrees on
  branches `phase-<N>-<topic>`.
- Phase 6 runs against the `fake` platform and the session schema, so it does not wait for phase 4.
- Every phase ends with the same pipeline: `builder` → (`clean-room-tester` for copied modules) →
  `nox -s tests` → `triager` (mutation gate, triage, `docs/phase-reports/phase-<N>.md`) →
  `/code-review` on the phase diff → orchestrator merges → author checkpoint (§9.2).

## 3. Phase 0 in detail

Phase 0 is the only phase not described as code in the plan. It runs in this order:

1. **Repo hygiene** (done 2026-12-06): `.gitignore`, `.env.example`, git-ignored `.env`, `AGENTS.md`,
   `TODO.md`, agent definitions, guard hook, CODESYS lock, `docs/reference-pins.md`.
2. **Secret scanning before any fixture commit**: pre-commit with detect-secrets and a local hook
   that rejects any staged content containing the `.env` password (`tools/check_env_secret.py`).
3. **Smoke tests** (`codesys-runner`, one at a time; results go into `docs/phase-reports/phase-0.md`):
   - S1: `python tools/codesys_lock.py run -- c4-cli ...` builds R1 unchanged.
   - S2: CODESYS 3.5 starts headless (`--noUI`), runs a trivial Script Engine script that writes a
     file, and exits without a dialog.
   - S3: the campaign's systray-based restart brings `CODESYS Control Win V3 - x64` to RUNNING
     from this non-elevated session.
   - S4: a login to the virtual PLC with the `.env` credentials (needs `.env` filled).
   - S5: mutmut runs in WSL on a toy package, started from Windows.
   - S6: the ANTLR tool version matches the old repo's `antlr4-python3-runtime` (>=4.13).
   - S7: the guard hook sees `agent_type` for subagent tool calls (run one `clean-room-tester` with
     `MT4PLC_GUARD_DEBUG=1` and try a forbidden read). If the field is absent, the clean-room
     restriction falls back to a separate headless session with its own deny rules.
4. **Fixtures** (`builder`): copy R1–R5 per plan §5.0 into `tests/fixtures/reference/`, with the
   never-copy list applied; generate `expected.toml` from `campaign.db` with a script kept next to
   the fixtures; record the c4-ws layout and test FB names (closes that `TODO.md` item).
5. **R6** (`builder`): the handmade project per §5.0, its hand-derived `expected.toml`, built with
   c4-cli (S1 path). Then the author opens it once in CODESYS 4.
6. **Recorded tool outputs** for the tool-boundary tests (§6.1): c4-cli error logs, CODESYS message
   dumps, xUnit files, runtime faults, PLCverif logs per outcome class, harvested from `c4-ws` and
   the campaign, scrubbed of personal paths.

## 4. Enforcement that does not rely on agent discipline

| Rule (source) | Mechanism |
|---|---|
| No credentials read or committed (§3.1) | Deny rules + guard hook on `.env` / `campaign_config.yaml`; detect-secrets; `.env`-password pre-commit check |
| One CODESYS run at a time (§9) | `tools/codesys_lock.py` (OS file lock in `%LOCALAPPDATA%\mt4plc`, released on process death, shared by all worktrees); guard hook blocks visible direct invocations; phase 4's subprocess wrapper takes the same lock |
| Tests for copied code are clean-room (§6.0) | `clean-room-tester` agent + guard hook + `.claude/cleanroom.json` |
| Never push (author) | Deny rule on `git push` |
| Gates are not loosened (§9) | Triager prompt; phase report lists every pragma, exclusion and snapshot; author review at each checkpoint |
| Copied code changes only within §9.0 | Phase 4 checkpoint: diff of each copied file against `git show <pin>:<path>` |

## 5. What the author does

- Before phase 0 smoke test S4: fill `.env`.
- Apply `docs/proposed-claude-settings.json` as `.claude/settings.json`.
- After phase 0: open R6 in CODESYS 4.
- Checkpoints in plan §9.2 (phase 1 matters most), and answers in `TODO.md`.
- Approve CODESYS batches over several projects (single runs need no approval).
