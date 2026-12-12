"""The local gates (plan §6.4). The sessions are the contract; a later CI only calls them.

* ``nox -s tests``: all non-integration tests with branch coverage (>= 90 % overall, >= 95 % per
  pure package), import-linter and the pragma check.
* ``nox -s mutate -- <package> ...``: mutmut 3 inside WSL on a clone of the current branch's
  committed HEAD, >= 85 % per package (plan §6.3). No packages: every mutated package. The
  clone keeps mutmut's cached results between runs, but mutmut traces every test again on each
  run (fresh stats; the last ones kept as ``mutants/mutmut-stats.json.prev``; see
  ``tools/mutate_wsl.sh`` and ``tools/gates.py fresh-stats``).
* ``nox -s gates``: tests, a full mutation run and the ANTLR sync check.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import nox

nox.options.default_venv_backend = "uv"
nox.options.sessions = ["tests"]
nox.options.reuse_existing_virtualenvs = True

ROOT = Path(__file__).resolve().parent
PYTHON = "3.12"
WSL_DISTRO = "Ubuntu-24.04"
COVERAGE_OVERALL = 90
COVERAGE_PER_PACKAGE = 95
MUTATION_SCORE = 85
# Plan §6.2: the pure packages with the per-package coverage gate.
PURE_PACKAGES = ["config", "model", "analysis", "mutation", "plans", "app", "report", "plcverif"]
# "core" is the top-level modules (src/mt4plc/textfile.py, errors.py; tools/gates.py CORE_MODULES):
# gated for coverage and mutation like a package (checkpoint 3, 2026-12-10).
GATED_PACKAGES = [*PURE_PACKAGES, "core"]
# Plan §6.3: the mutated packages (platforms: the pure parts of platforms/codesys and base.py).
MUTATED_PACKAGES = [*GATED_PACKAGES, "platforms"]


def _sync(session: nox.Session) -> None:
    session.run_install(
        "uv",
        "sync",
        "--frozen",
        "--group",
        "dev",
        env={"UV_PROJECT_ENVIRONMENT": session.virtualenv.location},
    )


def _tests(session: nox.Session) -> None:
    _sync(session)
    session.run("python", "tools/check_pragmas.py")
    session.run("lint-imports")
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    session.run(
        "pytest",
        "--cov=mt4plc",
        "--cov-branch",
        "--cov-report=term-missing:skip-covered",
        f"--cov-report=json:{build / 'coverage.json'}",
        f"--cov-fail-under={COVERAGE_OVERALL}",
        *session.posargs,
    )
    session.run(
        "python",
        "tools/gates.py",
        "coverage",
        str(build / "coverage.json"),
        "--min",
        str(COVERAGE_PER_PACKAGE),
        *GATED_PACKAGES,
    )


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _wsl_path(path: Path) -> str:
    """``C:\\Users\\x`` -> ``/mnt/c/Users/x``."""
    posix = path.resolve().as_posix()
    drive, _, rest = posix.partition(":")
    return f"/mnt/{drive.lower()}{rest}"


def _mutate(session: nox.Session, packages: list[str]) -> None:
    unknown = sorted(set(packages) - set(MUTATED_PACKAGES))
    if unknown:
        session.error(f"not mutated packages: {', '.join(unknown)}; choose from {MUTATED_PACKAGES}")
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        session.error("mutate needs a branch (detached HEAD)")
    common = Path(_git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    if _git("status", "--porcelain", "--untracked-files=no"):
        session.warn("uncommitted changes are not mutated: the WSL clone uses the committed HEAD")
    session.run(
        "wsl",
        "-d",
        WSL_DISTRO,
        "--",
        "bash",
        _wsl_path(ROOT / "tools" / "mutate_wsl.sh"),
        _wsl_path(common),
        branch,
        str(MUTATION_SCORE),
        *(packages or MUTATED_PACKAGES),
        external=True,
    )


@nox.session(python=PYTHON)
def tests(session: nox.Session) -> None:
    """All non-integration tests, coverage gates, import-linter, pragma check."""
    _tests(session)


@nox.session(python=False)
def mutate(session: nox.Session) -> None:
    """Mutation gate in WSL: ``nox -s mutate -- app report`` (no arguments: every package)."""
    _mutate(session, list(session.posargs))


@nox.session(python=PYTHON)
def gates(session: nox.Session) -> None:
    """tests + full mutation run + ANTLR sync check (plan §6.4)."""
    _tests(session)
    session.run("python", "tools/antlr_sync.py")
    _mutate(session, [])
