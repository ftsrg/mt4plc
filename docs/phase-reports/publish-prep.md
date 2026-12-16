# Publishing preparation (2026-12-16)

On `main`, by Claude Opus 5.5 with the author. Follows the advisor's pre-publication checklist and
the author's answers recorded in `TODO.md` ("Remote repo", 2026-12-16). Nothing was pushed.

## Commits on `main`

| Commit | What |
|---|---|
| `a11a404` | `TODO.md`: the author's answers and the new blockers |
| `deffa7d` | Fixtures: the 18 CODESYS device descriptions removed; `tests/device_cache.py` fills a copy's `Devices/.devDesc-cache` from the local CODESYS installations |
| `880daf4` | `LICENSE` (Apache-2.0), `NOTICE`, `CITATION.cff`, `tests/fixtures/reference/NOTICE.md`, the grammar credit in `st.g4`, README sections, licence metadata in `pyproject.toml` |
| `4e791ab` | `tools/smoke/s1`, `s4`: default paths under the home folder instead of a literal one |

## Device descriptions

The three description files in each of R1-R6 are byte-identical to files that CODESYS installs:
`4096/0000 0004/3.5.21.50` to the CODESYS 3.5 device repository (`%ProgramData%\CODESYS\Devices`),
`4096/0000 0001/3.5.22.30` and `4096/0000 0004/3.5.22.30` to the CODESYS 4 extension
`CODESYS.C4.GlobalDevices.Ext\3.5.22.30\cdsV3Devs`. c4-cli needs only the device of
`DeviceTree.json` (`4096, 0000 0004, 3.5.21.50`); the other two it finds itself.

`tests/device_cache.py` reads the device tree, looks the description up in the CODESYS 3.5
repository and then in the CODESYS 4 extensions, and copies it as
`Devices/.devDesc-cache/<type>/<id>/<version>/device.devdesc.xml`. It refuses a project inside
`tests/fixtures` and writes nothing when a device is missing. Users of `build_fixture.py`, the
contract test and the README walkthrough call it on their copy. `tests/test_fixtures_clean.py`
now flags a `.devDesc-cache` in the fixtures, and `.gitignore` ignores it.

The contract test's R6 copy goes to a fresh folder under `build/`, not `tmp_path`: mt4plc looks for
the machine settings in the project's repository (`config/env.py`), so a copy under `%TEMP%`
found none (first CODESYS run below).

## CODESYS runs

| # | What | Duration | Result |
|---|---|---|---|
| 1 | `build_fixture.py` on R2 (copy with the cache filled): `library restore`, `bootapp compile` | 51.8 s | exit 0, `Build complete -- 0 errors, 0 warnings` |
| 2 | `pytest -m codesys tests/contract/test_platform_contract.py`, R6 copied to `tmp_path` | 37.7 s | 2 failed: `set MT4PLC_C4CLI (looked in the environment)`, no machine settings found outside the repository; no CODESYS step ran |
| 3 | The same, R6 copied under `build/` | 506.1 s | 2 passed (`test_one_check_covers_every_target`, `test_prepare_requires_a_check`) |

All three under `tools/codesys_lock.py`; `tests/fixtures` was clean afterwards.

## Gates

- `pytest` (all non-integration tests) on `main` after the device-cache change: 4201 passed,
  4 skipped (the usual Windows/POSIX skips), 402.6 s.
- ruff and mypy on the changed tests: clean. ANTLR sync check after the grammar header: OK
  (8 files, ANTLR 4.13.2), so the generated parser is unchanged.
- The wheel builds with `License-Expression: Apache-2.0` and `LICENSE`, `NOTICE` as licence files.
- **Not run: the mutation gate.** No mutated code changed (`src/mt4plc` is untouched apart from a
  comment in the grammar, whose generated parser is identical). The test changes are a new test
  module and the R6 copy in the contract fixture. The scores of `release-review-gates.md` stand.
- **Not finished: `nox -s tests` on the squashed public `main`.** The run was stopped at 8 % when
  the machine ran low on memory (no failure up to then). It has to be run again before the push.

## History checks (whole history, before the rewrite)

- detect-secrets 1.5.0 over all 4305 blobs: findings only in `.secrets.baseline` (its own hashes)
  and in the `Libraries.lock.json` library hashes, both audited before.
- `tools/check_env_secret.py` over all blobs and all commit messages: exit 0. The check passes
  silently when it finds no password in `.env`; agents may not read `.env`, so whether it had one
  to compare is for the author to confirm.
- No e-mail address in any file; no UTF-16 copy of a personal path; seven files deleted in the
  history, all ordinary code and settings.

## The public repository

Built outside this repository by `build_publish.sh` in the sibling folder `mt4plc-publish-kit/`
(kept out of git: its rules name the paths it removes). It clones `main`, rewrites the history with
`git filter-repo` (drops `.claude/skills/codesys-python-api/` and every `.devDesc-cache`, replaces
the home-folder paths with `<USERPROFILE>`, removes the `Claude-Session:` lines from the messages),
names the result `development-history`, and makes `main` one parentless commit of its last tree
without `.claude/`, `TODO.md`, `docs/phase-reports/` and `docs/agent-execution.md`, with a new
`AGENTS.md` and the README adjusted for it. It then checks every object for leftovers. Author
identity on every commit: the author's GitHub e-mail, as decided. Result in `mt4plc-publish/`.

## Author decisions recorded

- Apache-2.0; NOTICE names "Contributors to the mt4plc project".
- `st.g4`: used with a credit to jc211/Siemens-SCL-Antlr-Grammar (the upstream repository has no
  licence file; the author decided to cite it).
- The supervisor is acknowledged, not listed as a contributor; the EKÖP funding sentence is in the
  README verbatim.
- Contact: the university e-mail; authorship: the GitHub e-mail.

## For the author

1. Run `nox -s tests` in `mt4plc-publish` on `main` (stopped for lack of memory).
2. Confirm `.env` holds the PLC password (see the history checks).
3. Read `README.md`, `NOTICE`, `CITATION.cff` and `AGENTS.md` on the public `main`.
4. Push both branches, then set the description and topics on GitHub (proposal below).
5. Make the repository public.

Proposed GitHub description: "Mutation testing for PLC programs: CODESYS 4 projects with CoUnit
tests, optional PLCverif equivalence checks." Topics: `mutation-testing`, `plc`, `iec-61131-3`,
`structured-text`, `codesys`, `software-testing`, `test-quality`, `plcverif`.
