"""tests/fixtures holds no generated CODESYS build output (checkpoint 6, TODO "Build leftovers").

A c4-cli build run on a fixture itself (2026-12-07) left ``.library-cache/`` and
``Application.iecapp^/.compileContexts/`` in R6's ``.fbsdev``; the tests that copy the fixture whole
then failed far from the cause. This test names the leftovers instead. The names are the
never-copy list of AGENTS.md ("Secrets") and .gitignore, plus the build folders the harness
leaves out of a copy (docs/contracts/codesys-harness.md): git ignores them, so only this test sees
them. ``Devices/.devDesc-cache`` is on the list since 2026-12-16: the device descriptions are
CODESYS GmbH's files and are not redistributed; a copy gets them from the local installation
(tests/device_cache.py).
"""

from __future__ import annotations

import shutil
from fnmatch import fnmatch
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"
GENERATED_FOLDERS = frozenset(
    {".library-cache", ".compileContexts", ".bootapp", ".intermediate", ".devDesc-cache"}
)
GENERATED_FILES = ("*.precompilecache", "*.compileinfo", "*.bootinfo*", "*.opt")


def leftovers(root: Path) -> list[str]:
    """The generated entries under ``root`` (a generated folder once, not its content), sorted,
    as paths relative to ``root`` with ``/``."""
    found: list[str] = []

    def walk(folder: Path) -> None:
        for entry in sorted(folder.iterdir()):
            name = entry.name
            if name in GENERATED_FOLDERS or any(fnmatch(name, p) for p in GENERATED_FILES):
                found.append(entry.relative_to(root).as_posix())
            elif entry.is_dir():
                walk(entry)

    walk(root)
    return found


def check_clean(root: Path) -> None:
    """Fail with a message naming every generated entry under ``root``."""
    found = leftovers(root)
    assert not found, (
        f"{root} holds generated CODESYS build output: {', '.join(found)}. A build ran inside a "
        "fixture: delete these, and copy the fixture to build/ before building it (AGENTS.md, "
        "CODESYS)."
    )


def test_the_fixtures_hold_no_build_output() -> None:
    check_clean(FIXTURES)


# The check itself, on copies.


def test_a_copy_of_a_fixture_with_a_library_cache_fails_naming_the_folder(
    tmp_path: Path,
) -> None:
    # R6, where it happened; a copy of all of tests/fixtures exceeds MAX_PATH under %TEMP% (R1).
    copy = tmp_path / "R6_handmade"
    shutil.copytree(FIXTURES / "reference" / "R6_handmade", copy)
    check_clean(copy)  # the copy is as clean as the fixture
    fbsdev = copy / "R6_handmade.fbsdev"
    assert fbsdev.is_dir()
    (fbsdev / ".library-cache" / "lib").mkdir(parents=True)
    (fbsdev / ".library-cache" / "lib" / "x.library").write_bytes(b"")
    with pytest.raises(AssertionError) as info:
        check_clean(copy)
    message = str(info.value)
    assert "R6_handmade.fbsdev/.library-cache." in message
    assert "copy the fixture to build/ before building it" in message
    assert "x.library" not in message  # the folder is named, not its content


@pytest.mark.parametrize(
    "relative",
    [
        "p.fbsdev/.library-cache",
        "p.fbsdev/Application.iecapp^/.compileContexts",
        "p.fbsdev/Application.iecapp^/.bootapp",
        "p.fbsdev/Application.iecapp^/.intermediate",
        "p.fbsdev/Devices/.devDesc-cache",
    ],
)
def test_each_generated_folder_is_found(tmp_path: Path, relative: str) -> None:
    (tmp_path / relative / "inner").mkdir(parents=True)
    (tmp_path / "p.fbsdev" / "Application.iecapp^" / "POU.st").parent.mkdir(
        parents=True, exist_ok=True
    )
    (tmp_path / "p.fbsdev" / "Application.iecapp^" / "POU.st").write_bytes(b"")
    assert leftovers(tmp_path) == [relative]


@pytest.mark.parametrize(
    "name",
    [
        "Application.precompilecache",
        "Application.compileinfo",
        "Application.bootinfo",
        "Application.bootinfo_guids",
        "throwaway-AllUsers.opt",
    ],
)
def test_each_generated_file_is_found(tmp_path: Path, name: str) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / name).write_bytes(b"")
    (tmp_path / "out" / "Application.st").write_bytes(b"")
    assert leftovers(tmp_path) == [f"out/{name}"]


def test_look_alikes_are_not_found(tmp_path: Path) -> None:
    for relative in (
        "p/Devices/devDesc-cache/d.xml",  # no leading dot
        "p/notes.options",
        "p/library-cache/x",  # no leading dot
        "p/opt/x",
    ):
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_bytes(b"")
    assert leftovers(tmp_path) == []
