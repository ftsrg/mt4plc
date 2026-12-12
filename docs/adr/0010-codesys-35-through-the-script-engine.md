# ADR 0010: CODESYS 3.5 work goes through the Script Engine; no XML

- Status: accepted
- Date: 2026-12-06
- Source: plan "Decisions from the author (2026-12-06)", §1 goal 4, §2.1, §4 (converting to 3.5
  in one Script Engine pass)

## Context

Projects are written in CODESYS 4 (`.fbsdev` folders, built by c4-cli), but CoUnit tests run on
CODESYS 3.5 and its virtual PLC (CODESYS Control Win). The old tool had an XML model
(PLCopenXML, `pou_factory`, XSDs). The CODESYS Python API covers creating objects, writing source,
building, logging in, running and uploading files.

## Decision

- Every CODESYS 3.5 step is a Script Engine job (`CODESYS.exe --runscript`, headless): create a
  3.5 project from the converted CODESYS 4 sources, build it, then log in, start, poll and upload
  the xUnit report. Nothing is exported to or imported from XML.
- The three proven Script Engine templates and their filling code are copied as-is
  (`platforms/codesys/scriptengine.py`, `templates/`); see [ADR 0001](0001-clean-rewrite-with-copy-first.md).
- All decisions are made in CPython, before a job is written or after its result is read. The
  IronPython scripts stay thin and are excluded from the mutation gate.
- c4-cli compiles the CODESYS 4 project first (the "gate"); its errors are mapped to mutants.

## Consequences

- CODESYS 3.5 is required for `check` and `run` on the `codesys` platform.
- Each CODESYS 3.5 start costs 20-30 s and each c4-cli call about 20 s; a persistent session is an
  optimisation after release 1 (`TODO.md`, "Later").
- Replacing the three templates by one static runner with a JSON job file is an optional later
  clean-up, done only when real CODESYS runs can verify it (`TODO.md`).
