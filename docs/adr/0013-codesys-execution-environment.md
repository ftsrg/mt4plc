# ADR 0013: CODESYS execution: one job per machine, a restarted virtual PLC, short work folders

- Status: accepted (work folder clean-up is provisional)
- Date: 2026-12-06 (one run at a time; non-admin PLC restart); 2026-12-07 (kill only our process;
  long paths stay off); 2026-12-10 (a restart must reach STOPPED); 2026-12-12 (120 s stop wait)
- Source: plan §3.3b, §9; [`AGENTS.md`](../../AGENTS.md) "CODESYS"; [`TODO.md`](../../TODO.md)
  "Decided" 2026-12-06, 2026-12-07, 2026-12-10 (checkpoint 3-5, "Phase 4"), 2026-12-12; "Phase 4"
  item "Work folders" (provisional)

## Context

A machine has one CODESYS 3.5 installation and one virtual PLC. Two jobs at once break each
other. The PLC service cannot be stopped with `sc.exe` by a user without administrator rights.
CODESYS 3.5 does not accept long paths, and Windows long paths are off on the author's machine.

## Decision

- **One CODESYS job at a time per machine.** The runner holds a machine-wide OS file lock
  (`%LOCALAPPDATA%\mt4plc\codesys.lock`, `platforms/codesys/lock.py`) for every CODESYS step. The
  developer tool `tools/codesys_lock.py` takes the same lock; mt4plc does not take it again when it
  runs under that tool.
- Separately, `.mt4plc/run.lock` allows one `check`, `run` or `verify` per project
  ([ADR 0018](0018-seams-for-a-web-ui.md)).
- **The virtual PLC is restarted before every PLC execution** (the baseline of `check`, the
  execution of `run`), with the campaign's code, copied as-is (`plcservice.py`). Start and stop go
  through `CODESYSControlSysTray.exe` when `sc.exe` is denied. A restart must see the service
  `STOPPED` (wait up to 120 s) and then `RUNNING`, or the command fails (exit 4).
- mt4plc kills only the CODESYS process it started, never every `CODESYS.exe`.
- Builds run in short work folders, `%LOCALAPPDATA%\mt4plc\w\<key>` (`c<key>` for checks,
  `r<key>` for runs; the key is a short hash). Long paths use the `\\?\` form. The logs and xUnit report of a run are
  copied to `.mt4plc/work/<run id>/`.

## Consequences

- A second `mt4plc check` or `run` on the same machine waits for the lock and says so on stderr.
- `MT4PLC_PLC_SERVICE` must name the service; `MT4PLC_PLC_SYSTRAY` is needed without administrator
  rights.
- Work folders are emptied when reused and never deleted (provisional, `TODO.md` "Work folders").
