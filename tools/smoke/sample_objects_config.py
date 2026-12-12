"""Phase 4b round 2: a scratch copy of SampleObjects that `mt4plc init` and `check` accept.

Usage (no lock needed; it runs no tool):
    uv run python tools/smoke/sample_objects_config.py

The SampleObjects fixture has no test FB and no `mt4plc.toml`. This copies it to
`build/p4b_objects/` (git-ignored, inside the repository so that the `.env` lookup finds the
repository root), adds a stub test FB `TS_Sample` (EXTENDS FB_TestSuite, one `sampleFB` instance)
and a config with the target `sampleFB`. `check` on it is expected to exit 5: the CODESYS 3.5 build
does not carry the GVL and the non-alias DUTs yet (author decision 2026-12-10).
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "reference" / "SampleObjects"
DEST = ROOT / "build" / "p4b_objects"
TEST_FB = (
    "FUNCTION_BLOCK TS_Sample EXTENDS FB_TestSuite\nVAR\n    sut : sampleFB;\nEND_VAR\n\n"
    "END_FUNCTION_BLOCK\n"
)
CONFIG = (
    '[project]\nplatform = "codesys"\npath = "SampleObjects.fbsdev"\n\n'
    '[[target]]\nfb = "sampleFB"\ntest = "TS_Sample"\n\n'
    '[codesys]\ngateway = "Gateway-1"\ndevice = "0001"\n'
)


def main() -> None:
    shutil.rmtree(DEST, ignore_errors=True)
    shutil.copytree(FIXTURE, DEST)
    app = DEST / "SampleObjects.fbsdev" / "Application.iecapp^"
    (app / "TS_Sample.fb.st").write_bytes(TEST_FB.encode())
    (DEST / "mt4plc.toml").write_bytes(CONFIG.encode())
    print(f"made {DEST / 'mt4plc.toml'}")


if __name__ == "__main__":
    main()
