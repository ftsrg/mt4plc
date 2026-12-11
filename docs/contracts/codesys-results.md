# Contract: `mt4plc.platforms.codesys.results` (copied, plan §9.0)

Parses the CoUnit xUnit report that the generated `MUT_RUNNER` produces.

Source: the old tool, `adapters/result_parser.py` at the pinned commit. Changes: a local outcome
enum; mt4plc ids; suites per target of a run (approved multi-target change, plan §3.3a);
per-target baseline failures.

## Report layout (observed, CoUnit 1.2.0 on CODESYS Control Win 3.5.21.50)

`<testsuites ...><testsuite name=... tests=... failures=...><testcase name="<test>"
classname="<device>.Application.MUT_RUNNER.<instance>" status="PASS|FAIL">[<failure
message="..." type="..."/>]</testcase>...</testsuite>...</testsuites>`. Only `<testcase>` elements
and their `classname` matter; the document may have a namespace (tags are compared without it).

Instances: target `k` (1-based) of a run has `fbTestSuiteReal_T<k>` (the unmutated tests) and
`fbTestSuiteMutant_<id>_T<k>` per mutant it evaluates, `<id>` = `m_` + 8 lower-case hex digits.
A suite name followed by a letter, digit or `_` is a different suite (`..._T1` does not match
`..._T12` or `..._T1x`).

## Interface

- `CoUnitResultParser()`:
  - `parse_xunit_statuses(path, check_baseline=True) -> dict[tuple[str, int], MutantStatus]`:
    `(mutant id, k)` -> `LIVE` (all its testcases passed), `DEAD` (a testcase has a `<failure>`),
    `ERROR` (a testcase has an `<error>`); combined over the testcases of the suite with
    `ERROR` > `DEAD` > `LIVE`. Testcases of other suites are ignored. With `check_baseline=True`,
    any failing or erroring testcase in a `fbTestSuiteReal_T<k>` suite raises
    `CoUnitBaselineFailure` first.
  - `parse_xunit_report(path) -> dict[tuple[str, int], bool]`: `True` where the status is `LIVE`
    (baseline checked).
  - `baseline_targets(path) -> set[int]`: the `k` of every `fbTestSuiteReal_T<k>` with a testcase.
  - `baseline_failures(path) -> dict[int, tuple[str, ...]]`: per `k`, one entry per failing or
    erroring baseline testcase, in report order: `"<test name>: <message>"` (the `<error>`'s
    message if there is one, else the `<failure>`'s), or `"<test name>"` when the message is
    empty; `<unnamed test>` when the testcase has no name. Targets without failures are absent.
- `CoUnitBaselineFailure(failures)`: `.failures` as above; the message is
  `"Original CoUnit test suite failed; mutation results are invalid. <n> baseline test(s) failed:
  T<k>: <entry>; ..."` sorted by `k`.
- `MutantStatus` (`StrEnum`): `LIVE = "live"`, `DEAD = "dead"`, `ERROR = "error"`.

An unreadable or malformed file raises the XML parser's error (`ET.ParseError`) or `OSError`.

## Fixtures

- Old-tool reports (single target, old suite names, not matched by these patterns):
  `<c4-ws>/<pair>/mutation_output/reports/raw_counit_results.xml` (inventory in
  `tests/fixtures/reference/RECORDED_OUTPUTS.md` section 3): use them for the document layout.
- Phase 4 records a two-target report from R6 under `tests/fixtures/codesys_outputs/` (see its
  `SOURCE.md`); small reports in the layout above are easily written in `tmp_path`.

## Mutation triage clauses (phase 4)

Written by the triager from the phase 4 mutation run; each was checked against the copied code.

- **R-T1 (namespaced reports).** `parse_xunit_statuses` and `baseline_targets` find
  `<testcase>`, `<failure>` and `<error>` elements by their local name, so a report whose root
  declares a default namespace (`<testsuites xmlns="urn:x">`) gives the same statuses and targets
  as the same report without it. Quirk (kept, copy-first): `baseline_failures` (and the
  baseline check of `parse_xunit_statuses`) finds the testcases by local name too, but looks for
  their `failure`/`error` children **without** a namespace, so in such a report a failing
  baseline test counts only when its `<failure>`/`<error>` element has no namespace
  (`<failure xmlns="" message="m"/>`); with the default namespace it is not seen.
- **R-T2 (other testcases do not hide baseline failures).** Testcases of other suites (mutant
  suites, testcases without a `classname`) anywhere in the report, also before a failing
  baseline testcase, are skipped and the baseline failures after them are still reported.

## Checkpoint 3 clean-up

Decided by the author on 2026-12-10 (TODO.md). **No behaviour change and no new clauses.** The namespace strip of an
element tag (`tag.rsplit("}", 1)[-1]`, five places) is one private helper, `_local_name`
(`tag.rpartition("}")[2]`), with the same result (a tag has at most one `}`; a tag without one is
returned whole). Clause R-U1: nothing in the interface, the inputs, the outputs or the error cases
above changes; the existing tests pass unchanged.
