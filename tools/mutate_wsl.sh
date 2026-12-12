#!/usr/bin/env bash
# Mutation run for `nox -s mutate` (plan §6.3, §6.4). Runs inside WSL (Ubuntu-24.04).
#
# Usage: mutate_wsl.sh <git dir> <branch> <min score> [package ...]
#
#   <git dir>   the repository's common .git folder as a WSL path (/mnt/c/...); fetching from it
#               works from any worktree, since every worktree's branches live there
#   <branch>    the branch to test; its committed HEAD is what gets mutated
#   <min score> the per-package gate, in percent
#   package     mt4plc packages to mutate (default: every mutated package); `core` is the top-level
#               modules
#
# The clone lives in the WSL filesystem (~/mt4plc-mutate/<branch>) because mutmut on /mnt/c is
# slow. It is synced by a local fetch. mutmut's cache (mutants/) and the venv are kept between
# runs, so unchanged mutants are not rerun. The stats (which tests reach which function) are
# collected fresh on every run; the last ones are kept as mutants/mutmut-stats.json.prev.
set -euo pipefail
# `wsl -- bash script` is not a login shell: add uv's default install folders to PATH.
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

GIT_DIR_WIN="$1"
BRANCH="$2"
MIN_SCORE="$3"
shift 3
PACKAGES=("$@")

CLONE="$HOME/mt4plc-mutate/${BRANCH//\//_}"
mkdir -p "$CLONE"
cd "$CLONE"
if [ ! -d .git ]; then
    git init -q .
fi
git -c safe.directory='*' fetch -q --force "$GIT_DIR_WIN" "refs/heads/$BRANCH:refs/mutate/$BRANCH"
git checkout -q --force --detach "refs/mutate/$BRANCH"
git clean -q -f -d -x -e mutants -e .venv
echo "mutate: $(git log -1 --format='%h %s') in $CLONE"

uv sync -q --frozen --group mutation

# Fresh stats on every run (author, checkpoint 6, 2026-12-12; provisional, TODO.md "Fresh mutmut
# stats"). Kept stats made a function new since the last run, reached by unchanged tests, "no
# tests". tools/gates.py fresh-stats copies the stats to mutmut-stats.json.prev and empties their
# test durations, so mutmut traces every test again (one traced test run) but still resets the
# cached results that test or config changes made wrong; the other cached results stay. Moving
# the file aside would skip those resets (see gates.fresh_stats).
uv run --no-sync python tools/gates.py fresh-stats mutants

# `core` stands for the top-level modules (textfile.py, errors.py): tools/gates.py knows them.
mapfile -t PATTERNS < <(uv run --no-sync python tools/gates.py patterns "${PACKAGES[@]}")

# mutmut stops timed-out mutants with SIGXCPU. WSL pipes every core dump to its crash collector
# (core_pattern "|/wsl-capture-crash"), which ignores `ulimit -c 0` and wrote ~750 MB per dump to
# %TEMP%\wsl-crashes until C: was full. A core limit of exactly 1 byte makes the kernel skip piped
# core dumps; verified on this machine (2026-12-07).
# mutmut's exit code is not the gate; the score per package is (tools/gates.py).
# mutmut starts one pytest child per CPU (16 here) by default; with ~14 GB RAM shared with Windows
# that ran the machine out of memory (2026-12-07). Cap it; override with MT4PLC_MUTATE_JOBS.
prlimit --core=1:1 -- uv run --no-sync mutmut run --max-children "${MT4PLC_MUTATE_JOBS:-4}" "${PATTERNS[@]}" > build-mutmut-run.log 2>&1 || {
    tail -40 build-mutmut-run.log
    echo "mutate: mutmut run failed" >&2
    exit 4
}
uv run --no-sync mutmut results --all true > build-mutmut-results.txt

# `suspicious` mutants (timing-sensitive; phase 1 saw 6-14 per run, all killed on rerun) are rerun
# once. mutmut 3.10 reruns a mutant that is named explicitly and replaces its stored result:
# __main__._run skips decided mutants only `if not mutant_names and result is not None`, and
# _register_mutant_result overwrites exit_code_by_key[name]; no need to clear mutants/*.meta.
# Names go as arguments, so mutmut treats them as exact keys (fnmatch on the same names).
mapfile -t SUSPICIOUS < <(uv run --no-sync python tools/gates.py suspicious build-mutmut-results.txt)
if [ "${#SUSPICIOUS[@]}" -gt 0 ]; then
    echo "mutate: rerunning ${#SUSPICIOUS[@]} suspicious mutants once"
    prlimit --core=1:1 -- uv run --no-sync mutmut run --max-children "${MT4PLC_MUTATE_JOBS:-4}" "${SUSPICIOUS[@]}" > build-mutmut-rerun.log 2>&1 || {
        tail -40 build-mutmut-rerun.log
        echo "mutate: mutmut rerun of suspicious mutants failed" >&2
        exit 4
    }
    uv run --no-sync mutmut results --all true > build-mutmut-results.txt
fi
uv run --no-sync python tools/gates.py mutation build-mutmut-results.txt --min "$MIN_SCORE" "${PACKAGES[@]}"
