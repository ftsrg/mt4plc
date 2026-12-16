"""The PLCverif source set of one mutant: what is compared, and with which other sources.

New code (phase 5): it replaces the old tool's ``prepare_plcverif_sources`` (in its manager, not a
copied module), rewritten against the ``Project`` protocol. The comparison harness itself and the
SCL normalization are the copied :mod:`mt4plc.plcverif.harness`.

A mutant is always judged by its effect on the **target FB** (the FB under test), as the CoUnit
tests judge it:

* ``original``: the target FB as it is, normalized for PLCverif;
* ``mutant``: a renamed copy of the target FB (``<fb>_Mut_<mutant id>``) in which the mutant is
  applied. For a mutant in a helper POU (``mutate_helpers``) the helper is copied and renamed
  with the mutant applied, and so is every POU on a call path from the target FB to it, each copy
  calling the renamed copies (phase 5, provisional: TODO.md). A mutated POU that the target FB
  does not reach cannot be judged on it: :func:`comparison_set` raises :class:`SourceSetError`
  rather than compare the target with an unchanged copy of itself;
* the dependencies: every POU the target FB reaches (any identifier of its text that names a POU,
  transitively), unchanged, plus the declarations (data types, global variables) that the
  included sources name, or that have no name.

Texts are normalized first (CRLF to LF, then :meth:`VerifExporter.normalize_plcverif_source`).
Renaming and identifier search skip comments and string literals; a name after ``.`` (a member)
is never renamed. ST names are case-insensitive, and so is the matching here.

Last, all the texts of the set go through :func:`mt4plc.plcverif.step7.adapt` together (phase 5b):
type aliases are inlined (an alias-only declaration is left out), names PLCverif's STEP 7 parser
reserves are renamed, and positional calls of the set's own functions get parameter names.
:attr:`SourceSet.names` maps each renamed name back to the project's spelling.

A helper mutant is judged on the target **transitively**: every POU on a call path to the helper,
however deep, gets a mutant copy. The CoUnit harness of the codesys platform reaches only helpers
the target calls directly, so PLCverif may report a counterexample for a helper two calls deep
that no CoUnit test observes that way. The author keeps the transitive rule (2026-12-10).
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from mt4plc.model.source import offset_of, sha256_text
from mt4plc.mutation import apply
from mt4plc.plcverif import step7
from mt4plc.plcverif.harness import VerifExporter
from mt4plc.textfile import ENCODING

if TYPE_CHECKING:
    from pathlib import Path

    from mt4plc.model import Mutant, PouSource

MUTANT_INFIX = "_Mut_"
DEPENDENCY_DIR = "dependencies"

# A comment ``(* ... *)`` / ``// ...``, or a string literal ``'...'`` / ``"..."`` ($ escapes).
# One capturing group, so that ``split`` gives code and skipped parts in turn (code first).
_SKIPPED = re.compile(r"(\(\*.*?\*\)|//[^\n]*|'(?:\$.|[^'$])*'|\"(?:\$.|[^\"$])*\")", re.DOTALL)
_IDENTIFIER = re.compile(r"(?<![\w.])[A-Za-z_]\w*")
_TYPE_NAME = re.compile(r"^\s*TYPE\s+([A-Za-z_]\w*)", re.IGNORECASE)

# Resolves an identifier to (POU name as declared, POU text), or None when it names no POU. Names
# are case-insensitive: the declared name equals the identifier but for case.
type Resolver = Callable[[str], tuple[str, str] | None]


class SourceSetError(ValueError):
    """The source set of a mutant cannot be built (outcome ``source_generation_error``)."""


@dataclass(frozen=True)
class SourceSet:
    """What PLCverif gets for one mutant (texts normalized, LF line endings).

    ``dependencies`` maps file names (relative to the job folder, ``/``-separated) to texts, in
    the order PLCverif is given them. ``target`` and ``mutant_name`` are the names PLCverif sees;
    ``names`` maps each name renamed for PLCverif (:mod:`mt4plc.plcverif.step7`) to the project's
    spelling.
    """

    target: str
    mutant_name: str
    original_text: str
    mutant_text: str
    dependencies: tuple[tuple[str, str], ...]
    names: tuple[tuple[str, str], ...] = ()

    def project_name(self, name: str) -> str:
        """The project's name for a name PLCverif reports (unchanged if it was not renamed).

        Case-insensitive, as ST names are: ``S7_OK`` finds the project's ``Ok`` renamed ``S7_Ok``.
        """
        return {new.upper(): old for new, old in self.names}.get(name.upper(), name)


def normalize(text: str) -> str:
    """LF line endings, then the copied PLCverif normalization."""
    return VerifExporter.normalize_plcverif_source(text.replace("\r\n", "\n"))


def _code_parts(text: str) -> Iterator[tuple[bool, str]]:
    """``text`` split into (is_code, part): comments and string literals are not code."""
    for index, part in enumerate(_SKIPPED.split(text)):
        yield index % 2 == 0, part


def identifiers(text: str) -> set[str]:
    """The identifiers of ``text`` (upper case), outside comments and strings, not members."""
    found: set[str] = set()
    for is_code, part in _code_parts(text):
        if is_code:
            found.update(m.group(0).upper() for m in _IDENTIFIER.finditer(part))
    return found


def rename(text: str, names: Mapping[str, str]) -> str:
    """``text`` with every identifier in ``names`` (case-insensitive keys) replaced."""
    wanted = {key.upper(): value for key, value in names.items()}

    def replace(match: re.Match[str]) -> str:
        return wanted.get(match.group(0).upper(), match.group(0))

    return "".join(
        _IDENTIFIER.sub(replace, part) if is_code else part for is_code, part in _code_parts(text)
    )


def mutant_name(pou: str, mutant_id: str) -> str:
    return f"{pou}{MUTANT_INFIX}{mutant_id}"


def mutated_pou_text(source: PouSource, mutant: Mutant) -> str:
    """The text of the POU (its extent) with ``mutant`` applied.

    Raises :class:`mt4plc.mutation.MutationMismatch` when the source no longer has the token.
    """
    mutated = apply(source.text, mutant)
    start = offset_of(source.text, source.extent.start)
    end = offset_of(source.text, source.extent.end) + len(mutant.replacement) - len(mutant.original)
    return mutated[start:end]


def _reachable(target: str, resolve: Resolver) -> dict[str, tuple[str, str]]:
    """Upper-case name -> (name, normalized text) of the target and every POU it reaches."""
    found = resolve(target)
    if found is None:
        raise SourceSetError(f"{target} is not a POU of the project")
    pous = {found[0].upper(): (found[0], normalize(found[1]))}
    queue = [found[0].upper()]
    while queue:
        _, text = pous[queue.pop()]
        for name in sorted(identifiers(text) - pous.keys()):  # upper case, new
            hit = resolve(name)
            if hit is not None:
                pous[name] = (hit[0], normalize(hit[1]))
                queue.append(name)
    return pous


def reaches(target: str, pou: str, resolve: Resolver) -> bool:
    """Whether ``pou`` is ``target`` or a POU that ``target`` reaches (case-insensitive).

    ``False`` when ``target`` is not a POU of the project.
    """
    try:
        return pou.upper() in _reachable(target, resolve)
    except SourceSetError:
        return False


def _on_paths_to(mutated: str, pous: Mapping[str, tuple[str, str]]) -> set[str]:
    """The POUs (upper-case names) that reach ``mutated``, ``mutated`` included."""
    refs = {key: identifiers(text) & pous.keys() for key, (_, text) in pous.items()}
    chain = {mutated.upper()} & pous.keys()
    todo = list(chain)
    while todo:
        callee = todo.pop()
        for key, used in refs.items():
            if callee in used and key not in chain:
                chain.add(key)
                todo.append(key)
    return chain


def _declarations(
    declarations: Sequence[str], sources: Sequence[str]
) -> list[tuple[str | None, str]]:
    """The declarations to include, as (name or None, normalized text), in their given order."""
    texts = [normalize(text) for text in declarations]
    named = [(_declared_name(text), text) for text in texts]
    names = [(i, name.upper()) for i, (name, _) in enumerate(named) if name is not None]
    included = {i for i, (name, _) in enumerate(named) if name is None}
    todo = [*sources, *(named[i][1] for i in included)]  # texts whose names are not looked up yet
    while todo:
        used = identifiers(todo.pop())
        for i, name in names:
            if name in used and i not in included:
                included.add(i)
                todo.append(named[i][1])
    return [named[i] for i in sorted(included)]


def _declared_name(text: str) -> str | None:
    match = _TYPE_NAME.match(text)
    return None if match is None else match.group(1)


def comparison_set(
    *,
    target: str,
    mutated_pou: str,
    mutated_text: str,
    mutant_id: str,
    resolve: Resolver,
    declarations: Sequence[str] = (),
) -> SourceSet:
    """The source set comparing the target FB with its mutant (see the module docstring).

    ``mutated_text`` is the text of ``mutated_pou`` with the mutant applied.
    """
    pous = _reachable(target, resolve)
    target_key = target.upper()
    target_name = pous[target_key][0]
    if mutated_pou.upper() not in pous:
        # The mutant copy would be the target unchanged, and PLCverif would "prove" it equivalent.
        raise SourceSetError(
            f"{mutated_pou} is not reached from the body of {target_name}: "
            f"PLCverif cannot judge mutant {mutant_id} on {target_name}"
        )
    chain = _on_paths_to(mutated_pou, pous)
    renamed = {pous[key][0]: mutant_name(pous[key][0], mutant_id) for key in chain}
    mutated = normalize(mutated_text)

    def mutant_copy(key: str) -> str:
        text = mutated if key == mutated_pou.upper() else pous[key][1]
        return rename(text, renamed)

    pou_files: list[tuple[str, str]] = []  # (POU name, text), the target and its copy excluded
    for key, (name, text) in pous.items():
        if key != target_key:
            pou_files.append((name, text))
    for key in sorted(chain - {target_key}):
        pou_files.append((renamed[pous[key][0]], mutant_copy(key)))
    included_texts = [text for _, text in pous.values()] + [mutant_copy(k) for k in chain]
    declared = _declarations(declarations, included_texts)
    adapted = step7.adapt(
        [pous[target_key][1], mutant_copy(target_key), *(text for _, text in pou_files)],
        [text for _, text in declared],
    )
    # adapt returns the texts in the order it was given them, one for one
    original_text, mutant_text, *pou_texts = adapted.pous
    dependencies = [
        (f"{DEPENDENCY_DIR}/{adapted.name(name)}.scl", pou_texts[index])
        for index, (name, _) in enumerate(pou_files)
    ]
    for index, (declared_name, _) in enumerate(declared):
        adapted_text = adapted.declarations[index]
        if adapted_text is None:  # only type aliases, inlined
            continue
        file = adapted.name(declared_name) if declared_name else f"declaration_{index + 1}"
        dependencies.append((f"{DEPENDENCY_DIR}/{file}.scl", adapted_text))

    return SourceSet(
        target=adapted.name(target_name),
        mutant_name=adapted.name(renamed[target_name]),
        original_text=original_text,
        mutant_text=mutant_text,
        dependencies=tuple(dependencies),
        names=tuple(adapted.original.items()),
    )


def source_set_hash(source_set: SourceSet) -> str:
    """One hash (``sha256:<hex>``) over everything the job of ``source_set`` is given.

    It covers the original and the mutant of the target, every dependency (the POUs the target
    reaches, the mutant copies on the call path, the declarations) with its file name, and the
    renamed names. An ``equivalent`` verdict rests on all of them, so it goes stale when this hash
    changes (phase 6; the analysis records it as ``sources_hash``).
    """
    return sha256_text(
        json.dumps(
            [
                source_set.target,
                source_set.mutant_name,
                source_set.original_text,
                source_set.mutant_text,
                [list(pair) for pair in source_set.dependencies],
                [list(pair) for pair in source_set.names],
            ]
        )
    )


def write_source_set(source_set: SourceSet, job_dir: Path) -> list[Path]:
    """Write the set into ``job_dir``; the files in the order PLCverif is given them.

    The original, the mutant and the harness ``test.scl`` are written by the copied
    :meth:`VerifExporter.export_comparison_sources`; it raises ``ValueError`` when the target FB
    declares no inputs and no outputs.
    """
    paths = VerifExporter().export_comparison_sources(
        source_set.original_text,
        source_set.mutant_text,
        source_set.target,
        source_set.mutant_name,
        job_dir,
    )
    for name, text in source_set.dependencies:
        path = job_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.rstrip() + "\n", encoding=ENCODING, newline="\n")
        paths.append(path)
    return paths
