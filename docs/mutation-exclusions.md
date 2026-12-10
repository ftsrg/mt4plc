# Mutation exclusions (plan §6.3)

Every `# pragma: no mutate` in `src/` has a row here, and every row names the argument why no input
can tell the mutant from the original. A row that cannot state such an argument does not belong
here: the mutant is killed by a test or the code is simplified. Every diff to this file is reviewed
at the §9.2 "Ongoing" checkpoint.

The pragma is put on the single line (or the single argument line of an exploded call) it covers,
so that the other mutants of the statement stay in the run. mutmut skips every mutant of a node that
starts on a pragma line, including "drop this argument" mutants.

**Collateral.** mutmut also skips the mutants of every node that *contains* a pragma line (the whole
call, the whole statement), and the sibling-argument mutants of the same call. Where such a mutant
is not equivalent (a test kills it), the row says so under "Collateral". Hiding a killed mutant
lowers numerator and denominator of the score by one each, so it cannot raise the score; it does
mean that a later regression in that one mutant would not be seen, which the clean-room tests of
the same statement still catch. Rows 53 to 80 were checked mutant by mutant with a static
comparison of the mutant lists before and after the pragma (`mutmut`'s generator, no test run).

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
| 50 | `platforms/codesys/counit.py` `sanitize_test_method_name`, `test_name.encode("utf-8")` (copied; phase 3 report P1) | `encode("UTF-8")` | Same as 3. The statement is split so that the pragma covers only the `encode` line; `hexdigest()[:8]` stays mutated. |
| 51 | `platforms/codesys/counit.py` `format_iec_literal`, the default `no_type = ""` of `(target_type or no_type)` (phase 3 report P3) | `no_type = "XXXX"` | `target_upper` is only compared with `STRING`, `WSTRING`, `TIME` and the prefix `ARRAY`. `""` and `"XXXX"` match none of them, so every default that matches none gives the same result. The default is its own statement, `no_type = ""`, and the pragma is on that line only: it hides the `"XXXX"` mutant of the literal. The `or` is on the next line, so `or` -> `and` and the other mutants of `target_upper` stay in the run. |
| 52 | `platforms/codesys/counit.py` `format_iec_literal`, the hex pattern `r"0x([0-9a-fA-F]+)"` (phase 3 report P4) | `[0-9a-fa-f]`, `[0-9A-FA-F]`, `0X(` | `re.sub` is called with `flags=re.IGNORECASE`, so the letter cases of `x` and of the hex class are the same set of texts, and the replacement `16#\1` keeps the matched digits. The pragma is on the pattern argument's own line and mutmut skips every mutant of that string, so the `"XX...XX"` mutant of the pattern is skipped too; it is not equivalent, and the hex tests of `test_counit.py` (clauses of rule 2) are what would kill it. |

| 53 | `platforms/codesys/c4cli.py` `compile`, the pattern `r"Build complete -- 0 errors\b"` (copied) | `build complete -- 0 errors\b`, `BUILD COMPLETE -- 0 ERRORS\b` | The call has `re.IGNORECASE`, so the letter case of the pattern does not matter; `\b` is unchanged by the two spellings. **Collateral** (mutmut hides every mutant of the call that contains the pragma line): `re.search(None, ...)`, the dropped pattern argument and `"XX...XX"`; tests with `Build complete -- 0 errors` in the output kill them. |
| 54 | `c4cli.py` `compile`, `has_error = False` | `has_error = None` | `has_error` is only used as `if has_error`; `None` and `False` are both false. **Collateral**: `False` -> `True` (killed by the success tests). |
| 55 | `platforms/codesys/conversion.py` `convert_source_file`, TYPE pattern `r"(?is)^\s*TYPE\s+...END_TYPE"` (copied) | lower-cased pattern, `(?IS)`, `[A-ZA-Z]` | The `(?i)` flag makes every letter of the pattern match both cases, so a lower-cased pattern, an upper-cased flag letter and a repeated range select the same texts. **Collateral**: `re.search(None, ...)`, dropped argument, `= None`, `"XX...XX"` (killed by any TYPE test). |
| 56 | `conversion.py` `convert_source_file`, FUNCTION pattern `r"(?im)^\s*FUNCTION\s+...([^\r\n]+)"` | same as 55 | Same as 55 (`(?i)`). Same collateral. |
| 57 | `conversion.py` `_declaration_end`, `r"(?ims)^\s*(?:VAR(?:_[A-Z]+)*|VAR_CONFIG)\b.*?^\s*END_VAR\b"` | same as 55 | Same as 55 (`(?i)`; `VAR_[a-z]+` matches as `VAR_[A-Z]+` does). Same collateral (`= None`, `list(None)`, `finditer(None, ...)`, dropped argument, `"XX...XX"`). |
| 58 | `conversion.py` `_declaration_end`, `return 0` | `return 1` | The result is the offset in the body from which the declaration part is cut; the body starts with the header's line break (the header regex ends at a line break), so offset 0 and offset 1 cut the same text once `strip()` is applied to it. |
| 59 | `conversion.py` `_strip_property_terminator`, `r"(?im)^\s*END_PROPERTY\s*$"` | lower-cased pattern, `(?IM)` | Same as 55 (`(?i)`). **Collateral**: `re.sub(None, ...)`, dropped argument, `"XX...XX"`. |
| 60 | `platforms/codesys/harness.py` `generate_native_artifacts`, the shadow-suite header pattern `FUNCTION_BLOCK\s+...` | lower-cased pattern, `[A-ZA-Z]` | The call is `re.sub(..., flags=re.IGNORECASE)`, so the letter case of the pattern does not matter. **Collateral**: `shadow = None`, `re.sub(None, ...)`, dropped argument, `"XX...XX"` (killed by H-T12). |
| 61 | `harness.py` `_rename_in_bodies`, `r"(?ims)^[ \t]*VAR\w*\b(.*?)^[ \t]*END_VAR"` | lower-cased pattern, `(?IMS)` | `(?i)`: any case. **Collateral**: `declared = None`, `re.findall(None, ...)`, dropped argument, `"XX...XX"`. |
| 62 | `harness.py` `_rename_in_bodies`, `in_section = False` | `in_section = None` | Only used as `if in_section`. **Collateral**: `False` -> `True` (killed by H-T10 tests). |
| 63 | `harness.py` `_interface_variables`, `r"(?is)VAR_(INPUT|OUTPUT|IN_OUT)(.*?)END_VAR"` | lower-cased pattern, `(?IS)` | `(?i)`: any case; the groups are used with `.upper()`. **Collateral**: `re.findall(None, ...)`, dropped argument, `"XX...XX"`. |
| 64 | `harness.py` `_implementation_body`, the two patterns `(?im)^\s*END_VAR\s*$` and `(?im)^\s*END_FUNCTION_BLOCK\s*$` | lower-cased pattern, `(?IM)` | `(?i)`: any case. **Collateral**: `re.split(None, ...)`, `re.sub(None, ...)`, dropped arguments, `"XX...XX"`, `"XXXX"` for the replacement of the second (all killed by H-T3 / H-U2 tests). |
| 65 | `harness.py` `_implementation_body`, `return ""` of `if not parts:` | `return "XXXX"` | Dead: `re.split` returns at least one part, so `parts` is never empty and the branch is never taken. |
| 66 | `harness.py` `_last_end_var`, `r"(?im)^\s*END_VAR\s*$"` | lower-cased pattern, `(?IM)` | `(?i)`: any case. **Collateral**: `= None`, `list(None)`, `finditer(None, ...)`, dropped argument, `"XX...XX"`. |
| 67 | `harness.py` `schedule_runner`, `scheduled = False` | `scheduled = None` | Only used as `if not scheduled`; `None` is falsy as `False` is. **Collateral**: `False` -> `True` (killed by H-T14 tests). |
| 68 | `harness.py` `_with_terminator`, the `itf`, `prg`, `prop` branches and the `else: raise` | `!=`, `"XXitfXX"`, `terminator = None`, `"XX...XX"`, lower-case, `Codesys4MutationError(None)` | Dead: the function is called with `"fb"` (lines of the shadow suite and mutant copies) and `"meth"` only, so those branches are never taken. **Collateral**: the `!=`/`==` mutants of the `if` header of the `itf` and `prg`/`prop` tests also change the result for `"fb"`/`"meth"` (killed by H-T3) and are hidden with the header. |
| 69 | `harness.py` `_is_function_source`, `r"(?im)^\s*FUNCTION\s+"` | lower-cased pattern, `(?IM)` | `(?i)`: any case. **Collateral**: `bool(None)`, `re.search(None, ...)`, dropped argument, `"XX...XX"`. |
| 70 | `harness.py` `_mutated_source`, `found = False` | `found = None` | Only used as `if not found`. **Collateral**: `False` -> `True` (killed by H-T13 tests). |
| 71 | `harness.py` `_copy_library_cache`, the block `if os.name == "nt":` with the `robocopy` call (`# pragma: no mutate block`) | every mutant of the condition, the command line, the exit-code handling and the error texts | Runs only on Windows; mutmut runs in WSL, where the block is never executed, so no test in the mutation run can see these mutants. Covered by the Windows tests `test_robocopy_exit_codes` in `tests/unit/platforms/codesys/test_harness.py` and the H-T15 tests in `test_harness_triage.py` (run by `nox -s tests` on Windows). |
| 72 | `platforms/codesys/layout.py` `discover_codesys4_project`, the `"*"` of `project_root.rglob("*")` | `rglob(None)`, `"XX*XX"` | `rglob(None)` also yields the `.fbsdev` root itself, which is a directory whose name does not end with `.iecapp^`, so the filter on the next line drops it. `"XX*XX"` is **not equivalent** (collateral: it finds no `.iecapp^` folder, killed by every layout test); the pragma hides it with its siblings (`sorted(None)`, `application_roots = None`). |
| 73 | `layout.py` `_describe_source_file`, the `TYPE` alias pattern `r"(?im)^\s*TYPE\s+([A-Za-z_]...)\s*:"` | lower-cased pattern, `(?IM)`, `[A-ZA-Z]` | `(?i)`: any case. **Collateral**: `alias_match = None`, `re.search(None, ...)`, dropped argument, `"XX...XX"`. |
| 74 | `layout.py` `_infer_object_metadata`, the `"."` of `.lstrip(".")` | `lstrip("XX.XX")` | The text is a suffix like `.fb` (after `removesuffix(".st")`); `"XX.XX"` strips `X` and `.`, and no object suffix has an upper-case `X` right after its dot, so the result is the same. **Collateral**: `lstrip(None)` (killed: it keeps the dot). |
| 75 | `layout.py` `_task_groups`, the default `False` of `task.get("watchdogEnable", False)` | `get("watchdogEnable", None)` | The value goes through `bool(...)`, and `bool(None)` is `False`. **Collateral**: `False` -> `True` (killed by the layout tests of a task without `watchdogEnable`). |
| 76 | `platforms/codesys/scriptengine.py` `_render_template`, `key=len` and `reverse=True` of the sort of the marker names | `key=None`, dropped, `reverse=False`/`None`, dropped | The sort only decides the order of the alternatives of one regex. The markers are `__NAME__` with single underscores inside, none is a prefix of another, so any order matches the same text. The pragma is on each argument line. **Collateral**: `sorted(...)` with a dropped argument and the `markers = None` style mutants of enclosing nodes. |
| 77 | `scriptengine.py` `_Drain._read`, the type strings of the two `cast(...)` calls | `"XX...XX"`, lower-case, upper-case | `typing.cast` returns its second argument unchanged and never looks at the first at run time. **Collateral**: the dropped first argument `cast(stream)` (a `TypeError`) and the statement-level `text = None` / `pipe = None` (killed). |
| 78 | `scriptengine.py` `_Drain._read`, the `8192` of `pipe.read1(8192)` | `read1(8193)` | `read1(n)` returns at most `n` bytes, whatever is available once any is; the size changes how a stream is chunked, not what is read (the decoder is incremental). **Collateral**: `read1(None)` (a `TypeError`), `lambda: None` and `iter(None, b"")` (killed). |
| 79 | `scriptengine.py` `_kill_tree`, the block `if os.name == "nt":` with `taskkill` (`# pragma: no mutate block`) | every mutant of the condition, command line and exit handling | Runs only on Windows; mutmut runs in WSL. Covered by the Windows tests of `taskkill` in `tests/unit/platforms/codesys/test_scriptengine.py` (run by `nox -s tests` on Windows). |
| 80 | `platforms/codesys/lock.py` `_try_lock` and `_unlock`, `handle.seek(0)` and `msvcrt.locking(...)` | every mutant of the two calls | Runs only on Windows (`sys.platform == "win32"`); mutmut runs in WSL. Covered by the Windows test `test_real_os_lock_excludes_a_second_holder` in `tests/unit/platforms/codesys/test_lock.py`. |

The gaps in the numbering (14-19 for phase 5 package A, 20-49 for the PLCverif package C) are intended: the packages were written in parallel and each has its own range.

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
