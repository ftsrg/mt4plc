# ADR 0001: A clean rewrite; proven tool-facing code is copied as-is

- Status: accepted
- Date: 2026-12-06
- Source: plan §4, §9.0, §8; [`TODO.md`](../../TODO.md) "Decided" 2026-12-06 (name, Python 3.12,
  no backward compatibility, tests written new)

## Context

mt4plc replaces the `plcmutation` tool. The old tool mixes config, environment and state in one
`latest.json`, depends on an XML model, and its tests are not trusted. Some of its code (and some
of the measurement campaign's) talks to CODESYS, c4-cli and PLCverif and has worked on real
projects. Only real tool runs can verify such code again.

## Decision

- mt4plc is a **clean rewrite**. There is no backward compatibility: not with the old CLI, its
  session files, its module structure or its behaviour.
- The old repo and the campaign are **references**, read at the commits pinned in
  [`docs/reference-pins.md`](../reference-pins.md).
- **Copy-first** (plan §9.0): the code on the §9.0 list (Script Engine templates and their filling
  code, materializer and conversion, c4-cli gate, the CoUnit harness, the xUnit parser, the
  virtual-PLC handling, the PLCverif harness, CLI, results and outcome classifier, the CoUnit
  rendering) is copied and then changed only as §9.0 allows. Every other change is listed in a
  phase report.
- **Every test is written new.** Tests of copied code are written by a separate clean-room tester
  from the contracts in [`docs/contracts/`](../contracts/) and recorded tool outputs.
- Python 3.12 (`requires-python = ">=3.12,<3.13"`), managed with uv.

## Consequences

- Copied modules keep the old layout and control flow; their quirks are written into their
  contracts "as found", and fixes are explicit, listed changes.
- Each copied module has a contract file; the contract is the clean-room tester's only input.
- Copied modules carry lint exemptions (`pyproject.toml`, `[tool.ruff.lint.per-file-ignores]`).
- Old `latest.json` saves cannot be read.
