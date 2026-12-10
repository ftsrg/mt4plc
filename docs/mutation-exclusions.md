# Mutation exclusions (plan §6.3)

Every `# pragma: no mutate` in `src/` has a row here, and every row names the argument why no input
can tell the mutant from the original. A row that cannot state such an argument does not belong
here: the mutant is killed by a test or the code is simplified. Every diff to this file is reviewed
at the §9.2 "Ongoing" checkpoint.

The pragma is put on the single line (or the single argument line of an exploded call) it covers,
so that the other mutants of the statement stay in the run. mutmut skips every mutant of a node that
starts on a pragma line, including "drop this argument" mutants.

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
| 11 | `platforms/base.py` `PlatformRegistry.__getitem__`, `location.partition(":")` | `rpartition(":")` | A registry location is `"<module>:<attribute>"`, which has exactly one colon; module names and attribute names cannot contain one. `partition` and `rpartition` split a string with one separator identically. The pragma also covers the `":"` literal on that line, which tests would kill (a wrong separator fails to import the CODESYS platform). |
| 13 | `app/verify.py` `verify_plcverif`, `summary.json` `encoding=ENCODING` (phase 5, added by the builder; row added by the triager; **proposal: the author decides**) | `encoding=None`, argument dropped | The text written is `json.dumps(items, indent=2)` with its default `ensure_ascii=True` plus `"\n"`: pure ASCII, whatever the classifier details contain (non-ASCII is escaped as `\uXXXX`), as in 7. The `newline="\n"` argument next to it stays mutated and is tested under Windows defaults (`test_the_summary_file`). |
| 20 | `plcverif/outcomes.py` `classify`, the `""` of `txt = cli_log_text or ""` (phase 5b, triage proposal P6; author: exclusion) | `"XXXX"` | The literal replaces only a missing or empty log. With `"XXXX"` instead: no line starts with `Error: `, so rule 3 (parse error) finds nothing; `Timeout\. \[NuSMV`, `does not contain any content` and `NumberFormatException` do not occur in `XXXX`; the job-timeout pattern is searched in `txt + " " + error`, and since it starts with `P` and holds no `X`, a match cannot use the X characters: it lies in the error text either way. The `cli_log_text is None` branch reads the argument, not `txt`, and the last rule joins `errs`, which is empty either way. The `or` (its `and` mutant) starts on the line above and stays mutated. |
| 21 | `plcverif/outcomes.py` `classify`, the separator `" "` of `" ".join(dash)` in the `(line:col)` search (P8; author: exclusion) | `"XX XX"`; the pragma also covers the mutant that drops `dash` from `join` | `\((\d+):\d+\)` matches only `(`, digits, `:` and `)`. Neither separator holds one of them, so no match spans two items, and `re.search` returns the first match of the first item that has one: the same line number for both separators. The `join` call cannot be split from its receiver literal, so its drop-the-argument mutant (a `TypeError`, killable) is covered too. |
| 22 | `plcverif/outcomes.py` `classify`, the `""` of `str(summary_item.get("error") or "")` (P9; author: exclusion) | `"XXXX"` | The text searched is `txt + " " + <this>`. The job-timeout pattern ends in `seconds`, so a match cannot end inside `XXXX`, and a match that ends before it is found either way (the search is not anchored). The `or` (its `and` mutant) starts on the line above and stays mutated. |
| 23 | `plcverif/harness.py` `export_comparison_sources`, the section names `"INPUT"` and `"OUTPUT"` (P12; author: exclusion) | `"input"`, `"output"`; the pragma also covers `"XXINPUTXX"` / `"XXOUTPUTXX"` and dropping the argument | `_interface_variables` looks for `(?is)\bVAR_<section>\b`, which is case-insensitive: the lower-case names find the same section. The other mutants on these lines (no section found; `TypeError`) are killable but cannot be split off from the literal argument. |

Row 12 (the default `baseline: bool = True` of the stub `CodesysRunner.check`) was removed in
phase 4: the stub is replaced by `platforms/codesys/runner.py`, whose `check` reads `baseline`, and
`tests/unit/platforms/codesys/test_runner.py` calls it without the argument and expects the baseline
run, so the `False` mutant is killed. No pragma is left there. Row 13 keeps its number.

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
literals (P11), and the rest are listed in the phase 5b report. Rows 14-19 and from 50 on belong to
other phase 5b work packages.
