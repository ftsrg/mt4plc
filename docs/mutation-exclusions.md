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
| 14 | `platforms/codesys/runner.py` `CodesysRunner._original`, the `folder` argument of `_Original(...)` on the path where the original does not compile (phase 4b; proposed by the phase 4 triager, decided by the author 2026-12-10) | `None` | `_Original.folder` is read only by `_baseline`, and `check` calls `_baseline` only when the original compiled (`original.ok`). A record whose `ok` is `False` never reaches a read of its folder, so `None` and the work folder give the same results, files and messages. |
| 15 | `platforms/codesys/outcomes.py` `diagnostics`, `while index < len(lines)` (phase 4b; proposed by the phase 4 triager, decided by the author 2026-12-10) | `<` -> `<=` | At `index == len(lines)` one more pass runs: `_locations(lines, len(lines))` finds no location (its own loop does not start), so the pass only increments `index` and the loop ends. Nothing is appended and nothing else changes, so every output is the same. |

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
