"""pre-commit hook: refuse to commit any file containing the CODESYS password from `.env`.

detect-secrets catches credential-shaped strings; this catches the one real secret we know about,
whatever it looks like. The value is read here and never printed.

Usage (pre-commit passes the staged file names): python tools/check_env_secret.py FILE...
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

KEYS = ("MT4PLC_CODESYS_PASSWORD",)
MIN_LEN = 4  # shorter values would match too much to be meaningful


def load_secrets(env_file: Path) -> list[bytes]:
    values: list[str] = [os.environ[k] for k in KEYS if os.environ.get(k)]
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() in KEYS:
                val = val.strip().strip('"').strip("'")
                if val:
                    values.append(val)
    return [v.encode("utf-8") for v in values if len(v) >= MIN_LEN]


def main(files: list[str]) -> int:
    root = Path(__file__).resolve().parents[1]
    secrets = load_secrets(root / ".env")
    if not secrets:
        return 0
    bad = []
    for name in files:
        p = Path(name)
        if p.name == ".env" or not p.is_file():
            continue
        data = p.read_bytes()
        if any(s in data for s in secrets):
            bad.append(name)
    if bad:
        print("Refusing to commit: these files contain the CODESYS password from .env:", file=sys.stderr)
        for b in bad:
            print(f"  {b}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
