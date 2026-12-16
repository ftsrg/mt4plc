"""PLCverif's STEP 7 dialect: rewriting a job's sources so that its parser accepts them (phase 5b).

New code (phase 5b, author's decision 2026-12-10: "R3: normalise now, as part of the PLCverif
step"). PLCverif reads the comparison job with its STEP 7 (SCL) front end, which rejects some
CODESYS constructs. :func:`adapt` rewrites all the texts of one job together, so that the names
stay consistent across them:

1. **Type aliases are inlined.** STEP 7 knows only ``TYPE <name> STRUCT ... END_STRUCT END_TYPE``
   (the parser expects ``STRUCT`` after ``TYPE <name> :``). A CODESYS alias
   ``TYPE <name> : <type>; END_TYPE`` whose type is not a ``STRUCT`` and not an enumeration
   (``(...)``) is removed from the declarations, and every use of ``<name>`` as a type becomes
   ``<type>``. A use as a type is a name after ``:`` (not ``:=``), ``OF`` or ``TO`` (``ARRAY ...
   OF``, ``POINTER TO``, ``REFERENCE TO``), not followed by ``.``, ``(`` or ``#``, **in a
   declaration part only**: a ``VAR...END_VAR`` block (every kind), a ``TYPE...END_TYPE`` block,
   or the header line of a FUNCTION, METHOD or PROPERTY (its return type). Bodies are never
   rewritten, so a CASE or jump label (``1: x := 2;``) and a FOR bound (``TO n``) keep their
   names (code review). An initial value of the alias (``:= ...``) is dropped, as rule 3 of the
   copied normalization drops initial values. Aliases of aliases are resolved, also when an
   alias's whole type is another alias (``TYPE B : A; END_TYPE``), through any chain. R3:
   ``TYPE oscat_delay_buf : ARRAY [0..31] OF REAL; END_TYPE``.
2. **Identifiers that STEP 7 reserves are renamed** to ``S7_<name>`` (``S7<n>_<name>`` if that is
   taken), everywhere, members included (``buff.OK`` follows ``OK : BOOL``). The reserved names are
   :data:`RESERVED_WORDS` and the shapes of :func:`is_reserved`.
3. **Positional calls of the job's own FUNCTIONs get parameter names.** STEP 7 allows an unnamed
   argument only when it is the single one; ``INC1(i, N)`` fails to parse ("mismatched input ','
   expecting ')'", then "missing ';' at 'N'"). A call of a FUNCTION defined in the job's texts
   that declares only ``VAR_INPUT`` parameters, with two or more arguments, none of them named,
   and exactly as many arguments as inputs, becomes ``INC1(X := i, N := N)`` (IEC 61131-3 binds
   positional arguments to the inputs in declaration order). Calls of anything else are left as
   they are.

Comments, pragmas (``{...}``) and string literals are never rewritten, and are skipped when
looking for names, calls and argument separators.

**Where the reserved names come from.** PLCverif's own grammar, in the plugin
``cern.plcverif.plc.step7_1.0.0.202606301242.jar`` of the installed PLCverif CLI:
``Step7Language.xtext`` and the generated lexer ``InternalStep7LanguageLexer.g``. Its keywords are
case-insensitive. A keyword can be a name only if the rule ``IdLike`` lists it (the ``StlKeyword``
mnemonics such as ``A``, ``I``, ``X``, ``L``, ``S``, ``SET``, ``INC``, ``SIN``; the SCL keywords
``BY``, ``CONTINUE``, ``DO``, ``EXIT``, ``FOR``, ``GOTO``, ``REPEAT``, ``RETURN``, ``TO``; the
memory prefixes such as ``I``, ``MX``, ``IW``). :data:`RESERVED_WORDS` is every other keyword,
minus the IEC 61131-3 / CODESYS keywords and type names (``IF``, ``AND``, ``INT``, ``TIME``,
``DIV``, ``EN``, ``RETAIN``, ...), which never occur as names in CODESYS code: renaming those would
rename keywords. Words of doubtful CODESYS status were left out (kept as they are), so that a
keyword is never renamed; such a name, if used, still gives PLCverif's parse error. Besides the
words, the lexer turns some identifier shapes into other tokens (:func:`is_reserved`).

**Found while checking R3 (phase 5b, TODO.md).** ``N`` is not reserved (a job using ``N`` as a
variable verifies); R3's "missing ';' at 'N'" comes from the positional calls (point 3). R3 also
calls ``LIMIT`` and ``INT_TO_REAL``, which this PLCverif CLI does not resolve ("The called unit ''
is not a valid function or function block"): those calls are left as they are.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

# STEP 7 keywords (PLCverif's lexer) that cannot be names there, but can be in CODESYS.
RESERVED_WORDS = frozenset(
    {
        "AUTHOR",
        "BEGIN",
        "BLD",
        "BLOCK_DB",
        "BLOCK_FB",
        "BLOCK_FC",
        "BLOCK_SDB",
        "BR",
        "CONST",
        "COUNTER",
        "DATA_BLOCK",
        "DB",  # with "[" the lexer reads DB[ / DD[ / DW[ as an indexed data block field
        "DD",
        "DTL",
        "DW",
        "END_CONST",
        "END_DATA_BLOCK",
        "END_LABEL",
        "END_ORGANIZATION_BLOCK",
        "FAMILY",
        "JL",
        "KNOW_HOW_PROTECT",
        "LABEL",
        "MCR",  # "MCR(" is a token
        "MCRA",
        "MCRD",
        "NAME",
        "NETWORK",
        "NIL",
        "NOP",
        "OK",
        "ORGANIZATION_BLOCK",
        "OS",
        "OV",
        "RET_VAL",
        "S5TIME",
        "STEP7V55",
        "STW",
        "TIA1200",
        "TIA1500",
        "TIA300",
        "TIMER",
        "TITLE",
        "VAR_CONSTANT",
        "VAR_GLOBAL_INPUT",
        "VAR_GLOBAL_OUTPUT",
        "VERSION",
        "VOID",
    }
)

# Identifier shapes the lexer reads as other tokens (checked on the upper-case name):
# a memory address (MW10, IB0, PQW2), a data block field (DBW4, DW2), a timer or counter (T1,
# C5), and anything starting with REGION / END_REGION (read up to the end of the line).
_RESERVED_SHAPE = re.compile(
    r"(?:(?:I|Q|M|L|PQ|PI)[BDW]\d[\d_]*|DB[BDW]\d[\d_]*|D[DW]\d[\d_]*|[TC]\d[\d_]*"
    r"|(?:END_)?REGION\w*)"
)

PREFIX = "S7"

# A comment ``(* *)`` / ``//``, a pragma ``{ }``, or a string literal ``'...'`` / ``"..."``.
_SKIPPED = re.compile(
    r"\(\*.*?\*\)|//[^\n]*|\{[^}]*\}|'(?:\$.|[^'$])*'|\"(?:\$.|[^\"$])*\"", re.DOTALL
)
# A name: not after a letter, digit, "_" or "#", not before "#" (``INT#5``, ``T#5s``, ``16#FF``).
_NAME = re.compile(r"(?<![\w#])(?P<name>[A-Za-z_]\w*)(?![\w#])")
# A name where a type is named: after ":" (not ":="), "OF" or "TO" (``POINTER TO``), and not
# followed by "#", "." or "(" (a literal, a member access or a call).
_TYPE_USE = re.compile(
    r"(?::(?!=)|\b(?:OF|TO)\b)\s*(?P<name>[A-Za-z_]\w*)(?![\w#.(])", re.IGNORECASE
)
# The parts of a text where types are named: VAR blocks (VAR, VAR_INPUT, VAR_GLOBAL, ...), TYPE
# blocks, and the header line of a FUNCTION, METHOD or PROPERTY (its return type).
_DECLARATION_PART = re.compile(
    r"\bVAR(?:_(?:INPUT|OUTPUT|IN_OUT|GLOBAL|TEMP|STAT|INST|EXTERNAL|CONFIG|ACCESS))?\b"
    r".*?\bEND_VAR\b|\bTYPE\b.*?\bEND_TYPE\b"
    r"|^[ \t]*(?:FUNCTION|METHOD|PROPERTY)\b[^\n]*",
    re.IGNORECASE | re.DOTALL | re.MULTILINE,
)
_BARE_NAME = re.compile(r"[A-Za-z_]\w*")
_ALIAS = re.compile(r"\bTYPE\s+([A-Za-z_]\w*)\s*:(.*?)\bEND_TYPE\b", re.IGNORECASE | re.DOTALL)
_FUNCTION = re.compile(r"^\s*FUNCTION\s+([A-Za-z_]\w*)\s*:", re.IGNORECASE)
_SECTION = re.compile(r"\bVAR_(INPUT|OUTPUT|IN_OUT)\b(.*?)\bEND_VAR\b", re.IGNORECASE | re.DOTALL)
_DECLARED = re.compile(
    r"^\s*(?:(?:CONSTANT|RETAIN|PERSISTENT)\s+)*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*:",
    re.IGNORECASE,
)
_CALL = re.compile(r"(?<![\w.#])([A-Za-z_]\w*)\s*\(")
_OPEN = "(["
_CLOSE = ")]"


def is_reserved(name: str) -> bool:
    """Whether PLCverif's STEP 7 parser cannot read ``name`` as a name (case-insensitive)."""
    upper = name.upper()
    return upper in RESERVED_WORDS or _RESERVED_SHAPE.fullmatch(upper) is not None


def mask(text: str) -> str:
    """``text`` with comments, pragmas and string literals blanked to spaces (line breaks kept).

    The result has the length of ``text``, so positions found in it are positions in ``text``.
    """
    return _SKIPPED.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _replace_names(
    text: str,
    pattern: re.Pattern[str],
    names: Mapping[str, str],
    within: Sequence[tuple[int, int]] | None = None,
) -> str:
    """``text`` with each ``pattern`` match (its group ``name``) found in ``names`` replaced.

    ``names`` has upper-case keys; the match is looked up in upper case. With ``within`` (spans of
    ``text``), only a name that starts inside one of them is replaced.
    """
    # From the last match back, so that the positions of the earlier matches stay valid.
    for match in reversed(list(pattern.finditer(mask(text)))):
        start = match.start("name")
        if within is not None and not any(begin <= start < end for begin, end in within):
            continue
        new = names.get(match.group("name").upper())
        if new is not None:
            text = text[:start] + new + text[match.end("name") :]
    return text


def _inline_aliases(text: str, aliases: Mapping[str, str]) -> str:
    """``text`` with each alias used as a type in a declaration part replaced by its type."""
    parts = [m.span() for m in _DECLARATION_PART.finditer(mask(text))]
    return _replace_names(text, _TYPE_USE, aliases, parts)


@dataclass(frozen=True)
class Adapted:
    """The texts of one job, rewritten for PLCverif.

    ``pous`` are in the given order. ``declarations`` too, with ``None`` for a declaration that
    held only type aliases (it is left out of the job). ``renamed`` maps the upper-case project
    name to its new name, ``original`` the new name back to the project's spelling.
    """

    pous: tuple[str, ...]
    declarations: tuple[str | None, ...]
    renamed: Mapping[str, str] = field(default_factory=dict)
    original: Mapping[str, str] = field(default_factory=dict)

    def name(self, project_name: str) -> str:
        """The name PLCverif sees for ``project_name``."""
        return self.renamed.get(project_name.upper(), project_name)


def _split_aliases(text: str) -> tuple[dict[str, str], str]:
    """The aliases of a declaration text (upper-case name -> type), and the text without them."""
    aliases: dict[str, str] = {}
    found: list[re.Match[str]] = []
    for match in _ALIAS.finditer(mask(text)):
        body = match.group(2).partition(":=")[0].strip().rstrip(";").strip()
        if not body or body.upper().startswith("STRUCT") or body.startswith("("):
            continue
        aliases[match.group(1).upper()] = " ".join(body.split())
        found.append(match)
    # From the last alias back, so that the positions of the earlier ones stay valid.
    for match in reversed(found):
        text = text[: match.start()] + text[match.end() :]
    return aliases, text


def _resolve(aliases: dict[str, str]) -> dict[str, str]:
    """Aliases whose types name other aliases, inlined (as many rounds as there are aliases).

    An alias's type is type text throughout: a type that is just another alias's name
    (``TYPE B : A;``) is replaced whole, and a name after ``OF`` or ``TO`` inside it too.
    """
    for _ in aliases:
        aliases = {k: _resolve_type(v, aliases) for k, v in aliases.items()}
    return aliases


def _resolve_type(body: str, aliases: Mapping[str, str]) -> str:
    """One round of :func:`_resolve` on one alias's type."""
    if _BARE_NAME.fullmatch(body):
        return aliases.get(body.upper(), body)
    return _replace_names(body, _TYPE_USE, aliases)


def _used_names(texts: Iterable[str]) -> dict[str, str]:
    """Upper-case name -> first spelling, for every name (members included) in ``texts``."""
    seen: dict[str, str] = {}
    for text in texts:
        for match in _NAME.finditer(mask(text)):
            seen.setdefault(match.group("name").upper(), match.group("name"))
    return seen


def _reserved_renames(texts: Sequence[str]) -> tuple[dict[str, str], dict[str, str]]:
    # A new name avoids every name of the job. Two new names never meet: they are made from
    # different upper-case names, each starting with a letter (every reserved word and shape
    # does), so "S7_<a>", "S7<n>_<b>" and "S7<m>_<c>" differ wherever the "_" or the number does.
    used = _used_names(texts)
    renamed: dict[str, str] = {}
    original: dict[str, str] = {}
    for upper in sorted(u for u in used if is_reserved(u)):
        spelling = used[upper]
        new = f"{PREFIX}_{spelling}"
        number = 1
        while new.upper() in used:
            number += 1
            new = f"{PREFIX}{number}_{spelling}"
        renamed[upper] = new
        original[new] = spelling
    return renamed, original


def function_inputs(text: str) -> tuple[str, tuple[str, ...]] | None:
    """``(name, inputs)`` of a FUNCTION text with only ``VAR_INPUT`` parameters, else ``None``.

    ``None`` too for a FUNCTION_BLOCK, a PROGRAM, a FUNCTION with ``VAR_OUTPUT`` or
    ``VAR_IN_OUT``, or a declaration this reader does not understand (``AT`` addresses).
    """
    masked = mask(text)
    header = _FUNCTION.match(masked)
    if header is None:
        return None
    inputs: list[str] = []
    for section in _SECTION.finditer(masked):
        if section.group(1).upper() != "INPUT":
            return None
        for declaration in section.group(2).split(";"):
            if not declaration.strip():
                continue
            declared = _DECLARED.match(declaration)
            if declared is None:
                return None
            inputs.extend(name.strip() for name in declared.group(1).split(","))
    return header.group(1), tuple(inputs)


def _arguments(masked: str, start: int) -> list[tuple[int, int]] | None:
    """The argument spans of the call whose ``(`` ends just before ``start``; None if unclosed.

    ``F()`` has one empty span, like ``F(x)`` one span: neither is rewritten.
    """
    spans: list[tuple[int, int]] = []
    depth = 0
    begin = start
    for index in range(start, len(masked)):
        char = masked[index]
        if char in _OPEN:
            depth += 1
        elif char in _CLOSE:
            if depth == 0:
                spans.append((begin, index))
                return spans
            depth -= 1
        elif char == "," and depth == 0:
            spans.append((begin, index))
            begin = index + 1
    return None


def _is_named(argument: str) -> bool:
    """Whether a (masked) argument assigns a parameter: ``:=`` or ``=>`` outside brackets."""
    depth = 0
    for index, char in enumerate(argument):
        if char in _OPEN:
            depth += 1
        elif char in _CLOSE:
            depth -= 1
        elif depth == 0 and argument.startswith((":=", "=>"), index):
            return True
    return False


def named_calls(text: str, functions: Mapping[str, Sequence[str]]) -> str:
    """``text`` with each positional call of a function in ``functions`` given parameter names.

    ``functions`` maps upper-case function names to their inputs in declaration order. A call is
    rewritten when it has two or more arguments, none named, and as many as the function has
    inputs. Nested calls are rewritten too, the innermost first.
    """
    while True:
        masked = mask(text)
        chosen: tuple[list[tuple[int, int]], Sequence[str]] | None = None
        for call in _CALL.finditer(masked):
            inputs = functions.get(call.group(1).upper())
            if inputs is None:
                continue
            spans = _arguments(masked, call.end())
            if (
                spans is None
                or len(spans) < 2  # a single argument may stay unnamed
                or len(spans) != len(inputs)
                or any(_is_named(masked[s:e]) for s, e in spans)
            ):
                continue
            chosen = (spans, inputs)  # the last one: no rewritable call inside it
        if chosen is None:
            return text
        spans, inputs = chosen  # as many spans as inputs
        for index in reversed(range(len(spans))):  # the last first: earlier positions stay valid
            begin, end = spans[index]
            argument = text[begin:end]
            indent = len(argument) - len(argument.lstrip())
            text = f"{text[: begin + indent]}{inputs[index]} := {text[begin + indent :]}"


def adapt(pous: Sequence[str], declarations: Sequence[str] = ()) -> Adapted:
    """Rewrite one job's POU texts and declaration texts for PLCverif (see the module docstring)."""
    aliases: dict[str, str] = {}
    kept: list[str] = []
    for text in declarations:
        found, rest = _split_aliases(text)
        aliases.update(found)
        kept.append(rest)
    aliases = _resolve(aliases)
    texts = [_inline_aliases(t, aliases) for t in [*pous, *kept]]
    renamed, original = _reserved_renames(texts)
    texts = [_replace_names(t, _NAME, renamed) for t in texts]
    functions = {}
    for text in texts[: len(pous)]:
        found_function = function_inputs(text)
        if found_function is not None:
            functions[found_function[0].upper()] = found_function[1]
    texts = [named_calls(t, functions) for t in texts]
    declared: list[str | None] = [t if t.strip() else None for t in texts[len(pous) :]]
    return Adapted(tuple(texts[: len(pous)]), tuple(declared), renamed, original)
