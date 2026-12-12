# Mutation exclusions (plan §6.3)

Every `# pragma: no mutate` in `src/` has a row here, and every row names the argument why no input
can tell the mutant from the original. A row that cannot state such an argument does not belong
here: the mutant is killed by a test or the code is simplified. Every diff to this file is reviewed
at the §9.2 "Ongoing" checkpoint.

The pragma is put on the single line (or the single argument line of an exploded call) it covers,
so that the other mutants of the statement stay in the run. mutmut skips every mutant of a node that
starts on a pragma line, including "drop this argument" mutants.

**Rule (author, 2026-12-10): no pragma hides a mutant that a test kills or could kill.** mutmut
skips a mutant when the node it changes *starts* on a pragma line, and also when the mutant removes
or replaces a node that contains such a node: a pragma on an argument line hides the whole call's
`... = None`, `f(None, ...)` and dropped-argument mutants too, and a pragma on a literal hides its
`"XX...XX"` mutant. So a pragma is only used where **every** mutant it hides is equivalent (or dead
code, or code the mutation run cannot execute, rows 53-55). Where an equivalent mutant cannot be
isolated like that, it has no pragma and no row: it is a survivor left on purpose, and the phase
report names it with its argument (`docs/phase-reports/cleanup-checkpoint3.md`). Which mutants each
pragma hides is checked with a static comparison of mutmut's mutant list with and without the
pragmas (no tests run).

| # | Where | Mutants | Why no input can distinguish them |
|---|---|---|---|
| 1 | `mutation/ids.py` `identity_key`, `ensure_ascii=False` | `ensure_ascii=None` | `json.dumps` tests `ensure_ascii` for truthiness only; `None` and `False` both select the non-ASCII-escaping encoder. |
| 2 | `mutation/ids.py` `identity_key`, the `":"` of `separators=(",", ":")` | `"XX:XX"` | `separators` is `(item_separator, key_separator)`. The identity is a JSON array (`fields` is a list), which has no key/value pairs, so the key separator is never written. The item separator `","` stays mutated. |
| 3 | `mutation/ids.py` `mutant_id`, `encode("utf-8")` | `encode("UTF-8")` | Python resolves codec names case-insensitively through `codecs.lookup`; `"UTF-8"` and `"utf-8"` are the same codec. |
| 4 | `model/source.py` `sha256_text`, `encode("utf-8")` | `encode("UTF-8")` | Same as 3. |
| 5 | `config/load.py` `parse_config`, `data.decode("utf-8")` | `decode("UTF-8")` | Same as 3. |
| 6 | `app/workspace.py` `save_session`, `with_suffix(".json.tmp")` | `with_suffix(".JSON.TMP")` | The temporary file is renamed over `session.json` (`os.replace`) before the method returns. Nothing reads its name; a differently spelled name is the same file for the code and for every test. |
| 7 | `app/workspace.py` `save_session`, `encoding=ENCODING` | `encoding=None`, argument dropped, `"UTF-8"` | The text written is `json.dumps(...)` with its default `ensure_ascii=True` plus `"\n"`: pure ASCII. Every encoding Python selects (UTF-8, or a Windows ANSI code page, or the Linux locale) is an ASCII superset, so the bytes are the same. The `newline="\n"` argument next to it stays mutated and is tested under Windows defaults. |
| 8 | `app/workspace.py` `save_rendered`, manifest `encoding=ENCODING` | same | The manifest is `json.dumps(manifest.to_json(), indent=2)`: pure ASCII, as in 7. |
| 9 | `app/runlock.py` `_create`, `encoding=ENCODING` | same | The lock record is `json.dump(asdict(holder))`: pure ASCII, as in 7. |
| 10 | `app/check.py` `init`, the `ws.config.config_hash` argument of the fresh `Session` | `None` | `init` hands the session to `save_session`, which replaces `config_hash` by `config.config_hash` (`with_config_hash`) before anything is written or returned. The constructor argument is overwritten before it can be seen. |
| 13 | `app/verify.py` `verify_plcverif`, `summary.json` `encoding=ENCODING` (phase 5, added by the builder; row added by the triager; **proposal: the author decides**) | `encoding=None`, argument dropped | The text written is `json.dumps(items, indent=2)` with its default `ensure_ascii=True` plus `"\n"`: pure ASCII, whatever the classifier details contain (non-ASCII is escaped as `\uXXXX`), as in 7. The `newline="\n"` argument next to it stays mutated and is tested under Windows defaults (`test_the_summary_file`). |
| 20 | `plcverif/outcomes.py` `classify`, the `""` of `txt = cli_log_text or ""` (phase 5b, triage proposal P6; author: exclusion). The `""` is alone on its line; it is the only node that starts there, and an empty string has no case mutants, so the pragma hides this one mutant only | `"XXXX"` | The literal replaces only a missing or empty log. With `"XXXX"` instead: no line starts with `Error: `, so rule 3 (parse error) finds nothing; `Timeout\. \[NuSMV`, `does not contain any content` and `NumberFormatException` do not occur in `XXXX`; the job-timeout pattern is searched in `txt + " " + error`, and since it starts with `P` and holds no `X`, a match cannot use the X characters: it lies in the error text either way. The `cli_log_text is None` branch reads the argument, not `txt`, and the last rule joins `errs`, which is empty either way. The `or` (its `and` mutant) starts on the line above and stays mutated. |
| 22 | `plcverif/outcomes.py` `classify`, the `""` of `str(summary_item.get("error") or "")` (P9; author: exclusion). Alone on its line as in 20: the pragma hides this one mutant only | `"XXXX"` | The text searched is `txt + " " + <this>`. The job-timeout pattern ends in `seconds`, so a match cannot end inside `XXXX`, and a match that ends before it is found either way (the search is not anchored). The `or` (its `and` mutant) starts on the line above and stays mutated. |


The gaps in the numbering (14-19 for phase 5 package A, 20-49 for the PLCverif package C) are intended: the packages were written in parallel and each has its own range.

| 50 | `platforms/codesys/conversion.py` `_declaration_end`, `return 0` (copied) | `return 1` | The only mutant of that line. The result is the offset from which the declaration part is cut; the body starts with the header's line break (the header regex ends at a line break), so offsets 0 and 1 cut the same text once `strip()` is applied to it. |
| 51 | `platforms/codesys/harness.py` `_implementation_body`, `return ""` of `if not parts:` | `return "XXXX"` | Dead code: `re.split` returns at least one part, so `parts` is never empty. The only mutant of that line. |
| 52 | `harness.py` `_with_terminator`, the bodies of the `itf` and `prg` branches (`terminator = "END_INTERFACE"`, `terminator = "END_PROGRAM"`), the whole `prop` branch (header and `terminator = "END_PROPERTY"`) and the `raise` of the `else` | `terminator = None`, `"XX...XX"`, lower-case, `!=`/`"XXpropXX"`/`"PROP"` on the `prop` header, `Codesys4MutationError(None)` | Dead code: the function is called with `"fb"` and `"meth"` only (the shadow suite, the wrapper and mutant copies, the METHOD files), and those two kinds are matched before `prop` and the `else` is reached; the `itf` and `prg` bodies would need those kinds. The `if kind == "itf"` and `elif kind == "prg"` headers carry no pragma: their `!=` mutants change the result for `"fb"`/`"meth"` and are killed, so their literal mutants (`"XXitfXX"`, `"ITF"`, `"XXprgXX"`, `"PRG"`, equivalent) stay in the run as survivors. |
| 53 | `harness.py` `_copy_library_cache`, the `robocopy` block inside `if os.name == "nt":` (`# pragma: no mutate start` / `end`; the `if` header is not covered) | every mutant of the `try`/`robocopy` call/`returncode >= 8` handling and the `return` | Runs only on Windows; mutmut runs in WSL, where the block is never executed. **These mutants are killable, by Windows tests**: `test_robocopy_exit_codes` in `tests/unit/platforms/codesys/test_harness.py` and the H-T15 tests in `test_harness_triage.py` (run by `nox -s tests` on Windows). Kept as an exception to the rule above, by the author's earlier decision for the Windows-only branches; the author may overrule. |
| 54 | `platforms/codesys/scriptengine.py` `_kill_tree`, the `taskkill` call inside `if os.name == "nt":` (`start` / `end`; the header is not covered) | every mutant of the `subprocess.run(["taskkill", ...])` statement | As 53: Windows only; covered by the Windows tests of `taskkill` in `tests/unit/platforms/codesys/test_scriptengine.py`. Same exception. |
| 55 | `platforms/codesys/lock.py` `_try_lock` and `_unlock`, `handle.seek(0)` and `msvcrt.locking(...)` | every mutant of the two calls | As 53: Windows only (`sys.platform == "win32"`); covered by `test_real_os_lock_excludes_a_second_holder` in `tests/unit/platforms/codesys/test_lock.py`. The two functions are also `# pragma: no cover`. Same exception. |

The gaps in the numbering (rows 14-19 of phase 5 package A, 20-49 of the PLCverif package C, and the
removed row 11) are intended.

Row 11 (`platforms/base.py` `PlatformRegistry.__getitem__`, `partition(":")`) was removed on
2026-12-10: its pragma also hid `= None` and `partition(None)`, which tests kill. The equivalent
`rpartition` mutant is a survivor left on purpose. Rows 50-52 of the first version of this package
(counit P1, P3, P4) were removed for the same reason; their mutants are survivors left on purpose.

Row 12 (the default `baseline: bool = True` of the stub `CodesysRunner.check`) was removed in
phase 4: the stub is replaced by `platforms/codesys/runner.py`, whose `check` reads `baseline`, and
`tests/unit/platforms/codesys/test_runner.py` calls it without the argument and expects the baseline
run, so the `False` mutant is killed. No pragma is left there. Row 13 keeps its number.

Rows 14 (`runner.py` `_original`, the `folder` argument of `_Original(...)` when the original does
not compile) and 15 (`outcomes.py` `diagnostics`, `while index < len(lines)`) were added in phase 4b
and removed in its second round, under the author's rule of 2026-12-10: no pragma may hide a mutant
that a test kills or could kill. The pragma on the `folder,` line also hid `original = None` (the
assignment contains that line) and the dropped `folder` argument, and the one on the `while` line
hid `len(None)` and `len()`; each of these four raises (`None.ok`, a missing argument, `len` of
nothing or of `None`) where tests reach it. The two mutants the rows were about (`folder` ->
`None`, `<` -> `<=`) are now survivors left on purpose, listed with their argument in
`docs/phase-reports/phase-4b.md`. Later rows keep their numbers.

## Not a pragma: the `ENCODING` constant

`mt4plc/textfile.py` holds `ENCODING = "utf-8"`. The file readers and writers of `app/` pass
`encoding=ENCODING` instead of the literal. mutmut 3 only mutates code inside functions, so the
spelling mutant `"UTF-8"` (equivalent, see 3) is not generated for them, while the mutants that
matter (`encoding=None`, argument dropped) are, and are killed by tests that run under the text
defaults of a Windows machine (`windows_text_defaults` in `tests/conftest.py`). A pragma on the
argument line would also have hidden those two mutants. Rows 3 to 5 use a pragma only where the
line has nothing else to mutate.

Phase 5b removed the other equivalent mutants of the phase 5 triage (P1-P5, P7, P10, P11, P13,
P14) by simplifying the copied code instead of excluding them, without a behaviour change: lower-case
patterns with an inline `(?i)`, whose upper-case mutant `(?I)` is a regex error, replace the mixed-case
patterns under `re.IGNORECASE` (P1, P13, P14), `mt4plc.textfile.ENCODING` replaces the `"utf-8"`
literals (P11), and the rest are listed in the phase 5b report.

**No pragma may hide a mutant that a test kills or could kill** (author, 2026-12-10). mutmut 3.10
skips every mutant of every node that *starts* on a pragma line. Argument removal and the
`None` argument belong to the call node, and the `and`/`or` swap to the boolean operation, so a
literal alone on its own line (rows 20, 22) hides only its own string mutants. Where the literal's
node cannot be separated from a killable mutant, there is no pragma and the equivalent mutant stays
a survivor, listed in the phase report. Rows 21 and 23 (phase 5b, P8 and P12) were dropped for that
reason: P8's separator `" "` starts the `" ".join(dash)` call, whose `join(None)` mutant is killable,
and P12's `"INPUT"` / `"OUTPUT"` also have the killable `"XXINPUTXX"` / `"XXOUTPUTXX"` mutants. Rows
21 and 23 are left unused. Rows 14-19 and from 50 on belong to other phase 5b work packages.
