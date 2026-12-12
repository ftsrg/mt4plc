"""PreToolUse guard for mt4plc agent sessions (stdlib only).

Blocks (exit 2, reason on stderr, which Claude sees):
  1. secrets: any tool touching `.env` (not `.env.example`) or `campaign_config.yaml`;
  2. CODESYS: shell commands that start CODESYS 3.5, the PLC systray/service, `pytest -m codesys`
     or `mt4plc check|run` without going through `tools/codesys_lock.py`;
  3. clean room: for the `clean-room-tester` subagent, reads of the old repo, the campaign code and
     the implementation files listed in `.claude/cleanroom.json`.

Set MT4PLC_GUARD_DEBUG=1 to append each hook input's top-level keys to
%LOCALAPPDATA%/mt4plc/guard-debug.log (used to verify which fields the harness sends).
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys
from pathlib import Path

SECRET_RE = re.compile(r"(?i)(?:^|[\\/\s\"'=])\.env(?!\.example)(?![\w.])|campaign_config\.yaml")

CODESYS_RE = re.compile(
    r"(?i)("
    r"codesys\.exe"
    r"|codesyscontrolsystray"
    r"|sc(?:\.exe)?\s+(?:start|stop)\s+[\"']?codesys"
    r"|pytest\b[^|;&\n]*\s-m\s+[\"']?[^\"'\s]*codesys"
    r"|\bmt4plc\s+(?:check|run)\b(?![^|;&\n]*--dry-run)"
    r")"
)
# Commands that only mention CODESYS (search, git, file listing) are not runs.
READ_ONLY_PREFIX = re.compile(
    r"^\s*(?:git|rg|grep|Select-String|Get-ChildItem|Get-Content|Test-Path|cat|ls|head|tail|echo|find)\b",
    re.I,
)

OLD_SOURCES = [
    "student-serban-bsc",
    "measurement-campaign/src",
    "measurement-campaign\\src",
]


def block(msg: str) -> None:
    print(f"[mt4plc guard] {msg}", file=sys.stderr)
    sys.exit(2)


def norm(p: str) -> str:
    return p.replace("\\", "/").lower()


def strings_of(tool_input: dict) -> list[str]:
    keys = ("command", "file_path", "path", "pattern", "glob", "notebook_path")
    return [str(tool_input[k]) for k in keys if tool_input.get(k)]


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def cleanroom_globs() -> list[str]:
    cfg = project_dir() / ".claude" / "cleanroom.json"
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [norm(g) for g in data.get("forbidden", [])]


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    if os.environ.get("MT4PLC_GUARD_DEBUG"):
        log = Path(os.environ.get("LOCALAPPDATA", ".")) / "mt4plc" / "guard-debug.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({k: data.get(k) for k in data if k != "tool_input"}) + "\n")

    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input") or {}
    texts = strings_of(tool_input)

    # 1. secrets
    for t in texts:
        if SECRET_RE.search(t):
            block(
                "Access to .env / campaign_config.yaml is not allowed: they hold credentials. "
                "Use .env.example for the key names; code reads .env at runtime via python-dotenv."
            )

    # 2. CODESYS mutex
    if tool in ("Bash", "PowerShell"):
        cmd = str(tool_input.get("command", ""))
        if (
            CODESYS_RE.search(cmd)
            and "codesys_lock.py" not in cmd
            and not READ_ONLY_PREFIX.match(cmd)
        ):
            block(
                "CODESYS runs must hold the machine-wide lock. Re-run as:\n"
                "  python tools/codesys_lock.py run --label '<phase/project/what>' "
                "-- <your command>\n"
                "Check who holds it with: python tools/codesys_lock.py status"
            )

    # 3. clean room
    if data.get("agent_type") == "clean-room-tester":
        forbidden = cleanroom_globs()
        for t in texts:
            n = norm(t)
            if any(s.replace("\\", "/").lower() in n for s in OLD_SOURCES):
                block(
                    "Clean-room tester: the old repo and campaign code are off limits "
                    "(plan section 6.0)."
                )
            for g in forbidden:
                if fnmatch.fnmatch(n, g) or fnmatch.fnmatch(n, "*/" + g) or g in n:
                    block(
                        f"Clean-room tester: '{t}' is an implementation file under test. "
                        "Work from docs/contracts/, the interface stubs and the fixtures."
                    )


if __name__ == "__main__":
    main()
