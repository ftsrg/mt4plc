"""Fill a CODESYS 4 project copy's ``Devices/.devDesc-cache`` from the local CODESYS installations.

The reference fixtures do not carry the device descriptions: they are CODESYS GmbH's files, shipped
with CODESYS, and not redistributed here (TODO.md, publishing, 2026-12-16). c4-cli refuses to
compile without the description of the project's device (``FailedDevDescNotFoundInRepo``), so
whoever builds a copy of a fixture fills the cache first. Never run it on ``tests/fixtures``.

The device comes from ``Devices/DeviceTree.json`` (``identification``: ``type``, ``id``,
``version``, with any ``children``). Its description is looked up in device repositories, folders
laid out as ``<type>/<id>/<version>/<file>.xml``:

* the CODESYS 3.5 repository, ``%ProgramData%\\CODESYS\\Devices``;
* the device extensions of CODESYS 4, ``<c4-cli folder>\\extensions\\*\\*\\cdsV3Devs`` (the
  folder of ``MT4PLC_C4CLI``, else ``C:\\Program Files\\CODESYS-4``).

The first repository that has the device wins. The file is copied byte for byte as
``Devices/.devDesc-cache/<type>/<id>/<version>/device.devdesc.xml``, the name CODESYS 4 uses.

Usage on a copy::

    uv run python -m tests.device_cache build/x/R2_gen_bit/HUMAN_GEN_BIT_enhanced.fbsdev
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

CACHE = Path("Devices") / ".devDesc-cache"
CACHED_NAME = "device.devdesc.xml"
DEFAULT_C4_FOLDER = Path(r"C:\Program Files\CODESYS-4")
FIXTURES = Path(__file__).parent / "fixtures"


class DeviceCacheError(Exception):
    """A device of the project has no description in any repository."""


@dataclass(frozen=True, order=True)
class DeviceId:
    """A CODESYS device identification as in ``DeviceTree.json``."""

    type: int
    id: str
    version: str

    @property
    def folder(self) -> Path:
        return Path(str(self.type)) / self.id / self.version


def devices(fbsdev: Path) -> list[DeviceId]:
    """The devices of the project's device tree, each once, sorted."""
    tree = json.loads((fbsdev / "Devices" / "DeviceTree.json").read_text(encoding="utf-8-sig"))
    found: set[DeviceId] = set()

    def walk(node: Mapping[str, Any]) -> None:
        ident = node.get("identification")
        if ident is not None:
            found.add(DeviceId(int(ident["type"]), str(ident["id"]), str(ident["version"])))
        for child in node.get("children", ()):
            walk(child)

    walk(tree)
    return sorted(found)


def default_repositories(environ: Mapping[str, str] | None = None) -> list[Path]:
    """The device repositories of this machine's CODESYS 3.5 and CODESYS 4, in lookup order."""
    env = os.environ if environ is None else environ
    repositories = [Path(env.get("ProgramData", r"C:\ProgramData")) / "CODESYS" / "Devices"]
    cli = env.get("MT4PLC_C4CLI")
    c4 = Path(cli).parent if cli else DEFAULT_C4_FOLDER
    repositories.extend(sorted((c4 / "extensions").glob("*/*/cdsV3Devs")))
    return repositories


def _candidates(repository: Path, device: DeviceId) -> Iterator[Path]:
    folder = repository / device.folder
    if folder.is_dir():
        yield from sorted(p for p in folder.iterdir() if p.is_file() and p.suffix == ".xml")


def find(device: DeviceId, repositories: Sequence[Path]) -> Path | None:
    """The description of ``device``: the first ``.xml`` file of its folder in the first
    repository that has one, or ``None``."""
    for repository in repositories:
        for candidate in _candidates(repository, device):
            return candidate
    return None


def fill(fbsdev: Path, repositories: Sequence[Path] | None = None) -> list[Path]:
    """Copy the description of every device of ``fbsdev`` that its cache lacks.

    Returns the files written, sorted. Raises ``DeviceCacheError`` naming every device that no
    repository has; then nothing is written. Refuses a project inside ``tests/fixtures``.
    """
    if FIXTURES.resolve() in fbsdev.resolve().parents:
        raise ValueError(f"{fbsdev} is inside tests/fixtures: copy the fixture first")
    repos = default_repositories() if repositories is None else list(repositories)
    missing: list[DeviceId] = []
    plan: list[tuple[Path, Path]] = []
    for device in devices(fbsdev):
        target = fbsdev / CACHE / device.folder / CACHED_NAME
        if target.exists():
            continue
        source = find(device, repos)
        if source is None:
            missing.append(device)
        else:
            plan.append((source, target))
    if missing:
        names = ", ".join(f"({d.type}, {d.id}, {d.version})" for d in missing)
        searched = ", ".join(str(r) for r in repos) or "no repository"
        raise DeviceCacheError(
            f"no device description for {names} in {searched}. Install the device in CODESYS, "
            "or copy its description into Devices/.devDesc-cache by hand."
        )
    for source, target in plan:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    return sorted(target for _, target in plan)


def main(argv: Sequence[str]) -> int:
    if not argv:
        print("usage: python -m tests.device_cache <project.fbsdev> ...", file=sys.stderr)
        return 2
    for arg in argv:
        try:
            written = fill(Path(arg))
        except DeviceCacheError as error:
            print(f"{arg}: {error}", file=sys.stderr)
            return 1
        for path in written:
            print(f"wrote {path}")
        if not written:
            print(f"{arg}: cache complete")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
