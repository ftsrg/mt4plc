"""Safe source-level mutation of copied native CODESYS 4 projects.

Copied (plan §9.0, copy-first) from the old tool, ``adapters/codesys4_mutation.py`` at the commit
pinned in ``docs/reference-pins.md``: the harness part (project copy, interface, wrapper, mutant
copies, helper mutant copies, shadow suite, ``MUT_RUNNER``). Not copied (dead in the CODESYS 4
flow): ``create_mutant_project``, ``remove_generated_artifacts``, ``write_generated_artifacts``,
``generate_native_auxiliary_mutants``, ``_rename_declaration`` and the helpers that wrote objects
of the old XML model (``_write_object`` ... ``_property_source``).

Changes (listed in the phase 4 report):

* imports and names; mutants are mt4plc's :class:`~mt4plc.model.Mutant` (``id``, ``line``,
  ``col``, ``original``, ``replacement``, ``ref``) and object names use its id as it is;
* approved change (plan §3.3a): several targets in one ``MUT_RUNNER``.
  :func:`generate_native_artifacts` no longer writes the runner; it returns the mutants it made
  copies for, and :func:`write_runner` writes one ``MUT_RUNNER`` for every target of the run.
  Target ``k`` (1-based) has ``fbReal_T<k>`` / ``fbTestSuiteReal_T<k>`` and one
  ``fbMutant_<id>_T<k>`` / ``fbTestSuiteMutant_<id>_T<k>`` per mutant it evaluates;
* approved change (TODO.md, Decided 2026-12-07): the user's METHODs and PROPERTYs of the FB under
  test are carried on the interface (declarations), the wrapper (forwarding to ``fbReal``) and the
  mutant copies (their text, with the FB's variables renamed as in ``Call``), and a mutant located
  in a METHOD or PROPERTY file mutates that file in its copy. A helper FB's METHODs and PROPERTYs
  are copied into its mutant copies the same way;
* approved change (plan §3.3a, a target FB may be another target's helper): a helper's renamed
  mutant copy is ``<helper>_HMut_<id>`` (was ``<helper>_Mut_<id>``), so it cannot clash with the
  harness copy ``<FB>_Mut_<id>`` of the same mutant when the helper is also a target of the run.
  The c4-cli error classification still finds the id (it looks for ``Mut_<id>``);
* approved change (TODO.md, Decided 2026-12-10): state 12 of ``MUT_RUNNER`` matches a suite by the
  end of its name (``RIGHT(name, n) = '<instance>'``), not by ``FIND(...) > 0``, which also matched
  ``..._T10`` for ``..._T1``;
* approved changes after checkpoint 3 (no change of output): ``in_section = True`` in
  ``_rename_in_bodies`` (the ``startswith("END_VAR")`` test was always false there); the encoding
  names come from ``mt4plc.textfile``; ``# pragma: no mutate`` on equivalent mutants, with rows in
  ``docs/mutation-exclusions.md``;
* :func:`schedule_runner` is copied from the old ``core/manager.py``
  (``_schedule_native_runner``), as a function of the project root;
* fix (phase 4 clean-room finding): every generated file is written with LF line endings
  (``newline="\\n"``); the old code wrote CRLF under Windows text defaults;
* fix (phase 4 clean-room finding): an FB helper's mutant copy is declared in the target's copy
  whatever the spacing (``h : H;``). The old pattern ``\\b:\\s*H\\s*;`` needed a word character
  right before the colon, so ``h : H;`` kept the original FB and its mutants could never be
  killed (R3's 7 ``DELAY`` mutants in the campaign and in the old tool).
* fix (phase 4 review, M1): the helper redirection (FUNCTION calls, FB declarations) is applied
  to the target's METHOD/PROPERTY files in the copy as well, not only to its main text; a helper
  reached only through a METHOD stayed the original, and its mutants were wrongly live.
  ``_replace_pou_calls`` became ``_redirect_helper``;
* fix (phase 4 review, M2): FB helper declarations with an initial value (``h : H := (...);``)
  and arrays (``ARRAY [..] OF H;``) are redirected too, and a FUNCTION_BLOCK helper with no
  declaration redirected in the target or its children is a :class:`Codesys4MutationError`
  (before, its mutants were silently live).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from mt4plc.model import Mutant
from mt4plc.platforms.codesys.layout import (
    Codesys4ProjectLayout,
    Codesys4SourceFile,
    to_extended_path,
    to_normal_path,
)
from mt4plc.textfile import ENCODING, ENCODING_SIG

_IGNORED_COPY_DIRECTORIES = {
    ".bootapp",
    ".compileContexts",
    ".intermediate",
    ".library-cache",
}
_USER_CHILD_KINDS = ("meth", "prop")
_GENERATED_CHILDREN = {"CALL", "FB_INIT"}
_LOCAL_SECTION = re.compile(
    r"(?ims)^[ \t]*VAR(?:_TEMP|_STAT|_INST)?\b[^\r\n]*$.*?^[ \t]*END_VAR[ \t]*$\r?\n?"
)
_ACCESSOR_HEADER = re.compile(
    r"(?im)^[ \t]*PROPERTY_(GET|SET)[ \t]+([A-Za-z_]\w*)[ \t]*:[ \t]*([^\r\n]+?)[ \t]*$"
)
_METHOD_HEADER = re.compile(
    r"(?im)^[ \t]*METHOD\b(?:[ \t]+(?:PUBLIC|PRIVATE|PROTECTED|INTERNAL|FINAL|ABSTRACT))*"
    r"[ \t]+([A-Za-z_]\w*)[ \t]*(?::[ \t]*([^\r\n]+?))?[ \t]*$"
)


class Codesys4MutationError(ValueError):
    """Raised when a native mutation cannot be mapped unambiguously."""


@dataclass(frozen=True)
class RunnerTarget:
    """One target of a ``MUT_RUNNER``: its generated objects and the mutants it evaluates."""

    target_name: str
    wrapper_name: str
    shadow_name: str
    mutant_ids: tuple[str, ...]


def copy_native_project(
    layout: Codesys4ProjectLayout,
    output_root: str | Path,
) -> Path:
    """Copy one native project without generated caches."""
    destination_root = to_extended_path(Path(output_root).expanduser().resolve())
    if destination_root.exists():
        raise FileExistsError(f"Native project output already exists: {destination_root}")
    shutil.copytree(
        to_extended_path(layout.project_root),
        destination_root,
        ignore=_ignore_generated_directories,
    )
    _copy_library_cache(layout.project_root, destination_root)
    return to_normal_path(destination_root)


def _copy_library_cache(source_root: Path, destination_root: Path) -> None:
    """Copy the CODESYS cache, including Windows paths near MAX_PATH."""
    source_cache = to_normal_path(source_root) / ".library-cache"
    if not source_cache.exists():
        return
    destination_cache = to_normal_path(destination_root) / ".library-cache"
    if os.name == "nt":  # pragma: no mutate block - runs only on Windows; mutmut runs in WSL
        try:
            result = subprocess.run(
                [
                    "robocopy",
                    str(source_cache),
                    str(destination_cache),
                    "/E",
                    "/COPY:DAT",
                    "/R:0",
                    "/W:0",
                    "/NFL",
                    "/NDL",
                    "/NJH",
                    "/NJS",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError as error:
            raise RuntimeError("Unable to copy the CODESYS library cache") from error
        if result.returncode >= 8:
            raise RuntimeError(
                "Unable to copy the CODESYS library cache with robocopy:\n"
                + (result.stderr or result.stdout)
            )
        return
    shutil.copytree(to_extended_path(source_cache), to_extended_path(destination_cache))


def interface_name_for(target_name: str) -> str:
    """The generated interface of a target FB (``FB_X`` -> ``ITF_X``)."""
    return f"ITF_{target_name[3:] if target_name.startswith('FB_') else target_name}"


def generate_native_artifacts(
    layout: Codesys4ProjectLayout,
    project_root: str | Path,
    target_name: str,
    suite_name: str,
    mutants: Sequence[Mutant],
    auxiliary_mutants: Sequence[tuple[str, Sequence[Mutant]]] | None = None,
) -> RunnerTarget:
    """Generate the mutation harness of one target directly in CODESYS 4 source files.

    Returns what :func:`write_runner` needs for this target; the runner itself is written once
    for all targets of a run.
    """
    application = to_extended_path(project_root) / "Application.iecapp^"
    source = _find_source(layout, target_name)
    original = to_extended_path(source.path).read_text(encoding=ENCODING_SIG)
    children = _user_children(layout, target_name)
    interface_name = interface_name_for(target_name)
    wrapper_name = f"{target_name}_Wrapper"
    shadow_name = f"{suite_name}_Shadow"

    _write_interface_from_pou(application, interface_name, original, children)
    _write_pou_copy(
        application,
        wrapper_name,
        original,
        target_name,
        interface_name,
        call_body=f"{target_name}_Wrapper_Call",
        children=children,
    )
    mutants_directory = application / "Mutants"
    mutants_directory.mkdir(exist_ok=True)
    for mutant in mutants:
        if mutant.ref.child is None:
            mutated = _mutated_source(original, mutant)
            mutated_children = children
        else:
            mutated = original
            mutated_children = _mutated_children(children, mutant)
        name = f"{target_name}_Mut_{mutant.id}"
        _write_pou_copy(
            mutants_directory,
            name,
            mutated,
            target_name,
            interface_name,
            call_body=_implementation_body(mutated),
            children=mutated_children,
        )

    for auxiliary_name, dependency_mutants in auxiliary_mutants or []:
        auxiliary_source = to_extended_path(_find_source(layout, auxiliary_name).path).read_text(
            encoding=ENCODING_SIG
        )
        auxiliary_children = _user_children(layout, auxiliary_name)
        is_function = _is_function_source(auxiliary_source)
        for mutant in dependency_mutants:
            safe = mutant.id
            auxiliary_mutant_name = f"{auxiliary_name}_HMut_{safe}"
            if mutant.ref.child is None:
                mutated_auxiliary = _mutated_source(auxiliary_source, mutant)
                mutated_auxiliary_children = auxiliary_children
            else:
                mutated_auxiliary = auxiliary_source
                mutated_auxiliary_children = _mutated_children(auxiliary_children, mutant)
            renamed_auxiliary = _rename_pou_declaration(
                mutated_auxiliary,
                auxiliary_name,
                auxiliary_mutant_name,
            )
            if is_function:
                renamed_auxiliary = _replace_function_result_references(
                    renamed_auxiliary,
                    auxiliary_name,
                    auxiliary_mutant_name,
                )
            auxiliary_suffix = ".fn.st" if is_function else ".fb.st"
            (mutants_directory / f"{auxiliary_mutant_name}{auxiliary_suffix}").write_text(
                renamed_auxiliary,
                encoding=ENCODING, newline="\n",
            )
            (mutants_directory / f"{auxiliary_mutant_name}{auxiliary_suffix}^").mkdir(
                exist_ok=True
            )
            for child, text in mutated_auxiliary_children:
                (
                    mutants_directory / f"{auxiliary_mutant_name}{auxiliary_suffix}^"
                    / child.path.name
                ).write_text(text, encoding=ENCODING, newline="\n")

            target_variant, redirected = _redirect_helper(
                original, auxiliary_name, auxiliary_mutant_name, is_function
            )
            variant_children = []
            for child, text in children:
                child_text, count = _redirect_helper(
                    text, auxiliary_name, auxiliary_mutant_name, is_function
                )
                variant_children.append((child, child_text))
                redirected += count
            if not is_function and redirected == 0:
                raise Codesys4MutationError(
                    f"The function block helper {auxiliary_name} is not declared in "
                    f"{target_name} or its METHODs/PROPERTYs in a form the harness can "
                    f"redirect (name : {auxiliary_name};, name : {auxiliary_name} := ...; or "
                    f"ARRAY [...] OF {auxiliary_name};), so its mutants cannot be evaluated"
                )
            target_variant_name = f"{target_name}_Mut_{safe}"
            _write_pou_copy(
                mutants_directory,
                target_variant_name,
                target_variant,
                target_name,
                interface_name,
                call_body=_implementation_body(target_variant),
                children=variant_children,
            )

    suite_source = to_extended_path(_find_source(layout, suite_name).path).read_text(encoding=ENCODING_SIG)
    shadow = re.sub(
        r"FUNCTION_BLOCK\s+[A-Za-z_][A-Za-z0-9_]*(?:\s+EXTENDS\s+[A-Za-z_][A-Za-z0-9_.]*)?",  # pragma: no mutate - IGNORECASE: any case
        f"FUNCTION_BLOCK {shadow_name} EXTENDS coUnit.FB_TestSuite",
        suite_source,
        count=1,
        flags=re.IGNORECASE,
    ).replace(f": {target_name};", f": {interface_name};")
    (application / f"{shadow_name}.fb.st").write_text(
        _with_terminator(shadow, "fb"), encoding=ENCODING, newline="\n"
    )
    (application / f"{shadow_name}.fb.st^").mkdir(exist_ok=True)
    for child in _children_for(layout, suite_name):
        body = to_extended_path(child.path).read_text(encoding=ENCODING_SIG)
        body = re.sub(r"\b(sut)\s*\(\s*\)", r"\1.Call()", body)
        destination = application / f"{shadow_name}.fb.st^" / child.path.name
        destination.write_text(body, encoding=ENCODING, newline="\n")

    runner_mutants = list(mutants)
    for _, dependency_mutants in auxiliary_mutants or []:
        runner_mutants.extend(dependency_mutants)
    return RunnerTarget(
        target_name, wrapper_name, shadow_name, tuple(m.id for m in runner_mutants)
    )


def _user_children(
    layout: Codesys4ProjectLayout, object_name: str
) -> list[tuple[Codesys4SourceFile, str]]:
    """The METHOD and PROPERTY files of a POU, with their text."""
    return [
        (child, to_extended_path(child.path).read_text(encoding=ENCODING_SIG))
        for child in _children_for(layout, object_name)
        if child.object_kind in _USER_CHILD_KINDS
    ]


def _mutated_children(
    children: list[tuple[Codesys4SourceFile, str]], mutant: Mutant
) -> list[tuple[Codesys4SourceFile, str]]:
    """``children`` with ``mutant`` applied to the file it is located in."""
    name = PurePosixPath(mutant.ref.file).name.lower()
    found = [child for child, _ in children if child.path.name.lower() == name]
    if len(found) != 1:
        raise Codesys4MutationError(
            f"Mutant {mutant.id}: no METHOD or PROPERTY file {mutant.ref.file}"
        )
    return [
        (child, _mutated_source(text, mutant) if child is found[0] else text)
        for child, text in children
    ]


def _method_signature(text: str) -> str:
    """A METHOD's header and parameter sections (no local sections, no body)."""
    end = _last_end_var(text)
    declaration = text[:end] if end else text.splitlines()[0]
    return _LOCAL_SECTION.sub("", declaration).rstrip()


def _accessors(text: str) -> list[tuple[str, str, str]]:
    """``(GET|SET, name, type)`` of every accessor of a PROPERTY file."""
    return [
        (match.group(1).upper(), match.group(2), match.group(3))
        for match in _ACCESSOR_HEADER.finditer(text)
    ]


def _forwarding_call(signature: str, name: str) -> str:
    """``fbReal.<name>(...)`` passing every parameter of ``signature`` through."""
    arguments = []
    for variable, _, section_kind in _interface_variables(signature):
        operator = "=>" if section_kind == "OUTPUT" else ":="
        arguments.append(f"{variable} {operator} {variable}")
    return f"fbReal.{name}({', '.join(arguments)})"


def _write_interface_from_pou(
    application: Path,
    name: str,
    source: str,
    children: Sequence[tuple[Codesys4SourceFile, str]] = (),
) -> None:
    properties = [
        (variable, data_type)
        for variable, data_type, section_kind in _interface_variables(source)
        if section_kind != "IN_OUT"
    ]
    body = [f"INTERFACE {name}", "END_INTERFACE", ""]
    (application / f"{name}.itf").write_text("\n".join(body), encoding=ENCODING, newline="\n")
    interface_children = application / f"{name}.itf^"
    interface_children.mkdir(exist_ok=True)
    for var, typ in properties:
        (interface_children / f"{var}.prop").write_text(
            f"PROPERTY_GET {var} : {typ.strip()}\nEND_PROPERTY\n\n"
            f"PROPERTY_SET {var} : {typ.strip()}\nEND_PROPERTY\n",
            encoding=ENCODING, newline="\n",
        )
    (interface_children / "Call.meth").write_text(
        "METHOD Call\nVAR_INPUT\nEND_VAR\nEND_METHOD\n",
        encoding=ENCODING, newline="\n",
    )
    (interface_children / "FB_Init.meth").write_text(
        "METHOD FB_Init : BOOL\nVAR_INPUT\n"
        "    bInitRetains : BOOL;\n"
        "    bInCopyCode : BOOL;\n"
        "END_VAR\nEND_METHOD\n",
        encoding=ENCODING, newline="\n",
    )
    for child, text in children:
        if child.object_name.upper() in _GENERATED_CHILDREN:
            continue
        if child.object_kind == "meth":
            (interface_children / f"{child.object_name}.meth").write_text(
                _with_terminator(_method_signature(text), "meth"), encoding=ENCODING, newline="\n"
            )
        else:
            (interface_children / f"{child.object_name}.prop").write_text(
                "\n".join(
                    f"PROPERTY_{accessor} {prop} : {typ}\nEND_PROPERTY\n"
                    for accessor, prop, typ in _accessors(text)
                ),
                encoding=ENCODING, newline="\n",
            )


def _write_user_children(
    children_directory: Path,
    children: Sequence[tuple[Codesys4SourceFile, str]],
    is_wrapper: bool,
    renames: dict[str, str],
) -> None:
    """The user's METHODs and PROPERTYs on a wrapper (forwarding) or a mutant copy (copied)."""
    for child, text in children:
        if is_wrapper and child.object_kind == "meth":
            signature = _method_signature(text)
            header = _METHOD_HEADER.search(signature)
            call = _forwarding_call(signature, child.object_name)
            statement = (
                f"{child.object_name} := {call};" if header and header.group(2) else f"{call};"
            )
            contents = f"{signature}\n\n    {statement}\nEND_METHOD\n"
        elif is_wrapper:
            contents = "\n".join(
                f"PROPERTY_GET {prop} : {typ}\n    {prop} := fbReal.{prop};\nEND_PROPERTY\n"
                if accessor == "GET"
                else f"PROPERTY_SET {prop} : {typ}\n    fbReal.{prop} := {prop};\nEND_PROPERTY\n"
                for accessor, prop, typ in _accessors(text)
            )
        else:
            contents = _rename_in_bodies(text, renames)
        (children_directory / child.path.name).write_text(contents, encoding=ENCODING, newline="\n")


def _rename_in_bodies(text: str, renames: dict[str, str]) -> str:
    """Rename the FB's variables in a METHOD/PROPERTY text, outside its headers and sections.

    Names the child declares itself (parameters, locals) shadow the FB's and are kept.
    """
    declared = {
        name.upper()
        for section in re.findall(
            r"(?ims)^[ \t]*VAR\w*\b(.*?)^[ \t]*END_VAR",  # pragma: no mutate - (?i): any case
            text,
        )
        for name in re.findall(r"(?m)^\s*([A-Za-z_]\w*)\s*:", section)
    }
    active = {k: v for k, v in renames.items() if k.upper() not in declared}
    lines = text.splitlines(keepends=True)
    in_section = False  # pragma: no mutate - only tested for truth: None is as false
    for index, line in enumerate(lines):
        stripped = line.strip().upper()
        if in_section:
            in_section = not stripped.startswith("END_VAR")
            continue
        if re.match(r"VAR\w*\b", stripped):
            in_section = True
            continue
        if re.match(r"(METHOD|PROPERTY_GET|PROPERTY_SET|END_METHOD|END_PROPERTY)\b", stripped):
            continue
        lines[index] = _rename_variable_references(line, active)
    return "".join(lines)


def _write_pou_copy(
    directory: Path,
    name: str,
    source: str,
    original_name: str,
    interface_name: str,
    call_body: str | None = None,
    children: Sequence[tuple[Codesys4SourceFile, str]] = (),
) -> None:
    variables = _interface_variables(source)
    exposed_variables = [
        (variable, data_type, section_kind)
        for variable, data_type, section_kind in variables
        if section_kind != "IN_OUT"
    ]
    output_variables = {
        variable
        for variable, _, section_kind in variables
        if section_kind == "OUTPUT"
    }
    is_wrapper = call_body == f"{original_name}_Wrapper_Call"
    declaration = source[: _last_end_var(source)]
    for variable, _, section_kind in variables:
        if section_kind == "IN_OUT":
            continue
        declaration = re.sub(
            rf"\b{re.escape(variable)}\b",
            _mutant_variable_name(variable),
            declaration,
        )
    if is_wrapper:
        source = (
            f"FUNCTION_BLOCK {name} IMPLEMENTS {interface_name}\n"
            "VAR_INPUT\nEND_VAR\nVAR_OUTPUT\nEND_VAR\nVAR\n"
            f"    fbReal : {original_name};\nEND_VAR\n"
        )
    else:
        source = re.sub(
            rf"^(FUNCTION_BLOCK)\s+{re.escape(original_name)}\b",
            rf"\1 {name} IMPLEMENTS {interface_name}",
            declaration,
            count=1,
            flags=re.IGNORECASE | re.MULTILINE,
        )
    path = directory / f"{name}.fb.st"
    path.write_text(_with_terminator(source, "fb"), encoding=ENCODING, newline="\n")
    children_directory = directory / f"{name}.fb.st^"
    children_directory.mkdir(exist_ok=True)
    for variable, data_type, _ in exposed_variables:
        if is_wrapper:
            getter = f"  {variable} := fbReal.{variable};"
            setter = "" if variable in output_variables else f"  fbReal.{variable} := {variable};"
        else:
            internal_name = _mutant_variable_name(variable)
            getter = f"  {variable} := {internal_name};"
            setter = f"  {internal_name} := {variable};"
        (children_directory / f"{variable}.prop.st").write_text(
            f"PROPERTY_GET {variable} : {data_type}\n"
            f"{getter}\nEND_PROPERTY\n\n"
            f"PROPERTY_SET {variable} : {data_type}\n"
            f"{setter}\nEND_PROPERTY\n",
            encoding=ENCODING, newline="\n",
        )
    renames = {
        variable: _mutant_variable_name(variable)
        for variable, _, _ in exposed_variables
    }
    if is_wrapper:
        call_body = "fbReal();"
    else:
        call_body = _rename_variable_references(call_body or "", renames)
    (children_directory / "Call.meth.st").write_text(
        "METHOD Call\nVAR_INPUT\nEND_VAR\n\n"
        f"{call_body or ''}\nEND_METHOD\n",
        encoding=ENCODING, newline="\n",
    )
    user_children = [
        (child, text)
        for child, text in children
        if child.object_name.upper() not in _GENERATED_CHILDREN
    ]
    (children_directory / "FB_Init.meth.st").write_text(
        "METHOD FB_Init : BOOL\nVAR_INPUT\n"
        "    bInitRetains : BOOL;\n"
        "    bInCopyCode : BOOL;\n"
        "END_VAR\nEND_METHOD\n",
        encoding=ENCODING, newline="\n",
    )
    _write_user_children(children_directory, user_children, is_wrapper, renames)


def _interface_variables(source: str) -> list[tuple[str, str, str]]:
    variables: list[tuple[str, str, str]] = []
    for section_kind, section in re.findall(
        r"(?is)VAR_(INPUT|OUTPUT|IN_OUT)(.*?)END_VAR",  # pragma: no mutate - (?i): any case
        source,
    ):
        variables.extend(
            (name, data_type.split(":=", 1)[0].strip(), section_kind.upper())
            for name, data_type in re.findall(
                r"^\s*([A-Za-z_]\w*)\s*:\s*([^;]+);", section, re.M
            )
        )
    return variables


def _rename_variable_references(
    source: str,
    replacements: dict[str, str],
) -> str:
    """Rename local interface variables without changing member references."""
    for variable, replacement in replacements.items():
        pattern = re.compile(rf"(?<![\w.]){re.escape(variable)}\b", re.IGNORECASE)

        def replace(match: re.Match[str]) -> str:
            end = match.end()
            if re.match(r"\s*:=", source[end:]):
                prefix = source[:match.start()].rstrip()
                if prefix.endswith(("(", ",")):
                    return match.group(0)
            return replacement

        source = pattern.sub(replace, source)
    return source


def _mutant_variable_name(variable: str) -> str:
    return f"_mut_{variable.lstrip('_')}"


def _implementation_body(source: str) -> str:
    parts = re.split(
        r"(?im)^\s*END_VAR\s*$",  # pragma: no mutate - (?i): any case
        source,
    )
    if not parts:
        return ""  # pragma: no mutate - dead: re.split returns at least one part
    body = parts[-1]
    return re.sub(
        r"(?im)^\s*END_FUNCTION_BLOCK\s*$",  # pragma: no mutate - (?i): any case
        "",
        body,
    )


def _last_end_var(source: str) -> int:
    matches = list(
        re.finditer(
            r"(?im)^\s*END_VAR\s*$",  # pragma: no mutate - (?i): any case
            source,
        )
    )
    return matches[-1].end() if matches else 0



def _suite_name_is(instance: str) -> str:
    """The ST condition "the suite's name is ``instance``" (checkpoint 3, exact match).

    CoUnit names a suite ``<device>.Application.MUT_RUNNER.<instance>``, so the name ends with the
    instance name. ``FIND(name, instance) > 0`` also matched ``..._T10`` for ``..._T1``; the end of
    the name is compared instead.
    """
    return f"RIGHT(stResults.TestSuiteResults[i].Name, {len(instance)}) = '{instance}'"


def write_runner(
    project_root: str | Path,
    targets: Sequence[RunnerTarget],
) -> None:
    """Write one ``MUT_RUNNER`` for every target of the run (approved change, plan §3.3a)."""
    application = to_extended_path(project_root) / "Application.iecapp^"
    declarations = []
    initializers = []
    flags = []
    checks = []
    for number, target in enumerate(targets, start=1):
        real = f"fbReal_T{number}"
        suite = f"fbTestSuiteReal_T{number}"
        declarations.extend(
            [f"    {real} : {target.wrapper_name};",
             f"    {suite} : {target.shadow_name};",
             f"    bBaselinePassed_T{number} : BOOL;"]
        )
        initializers.append(f"            {suite}(sut := {real});")
        checks.append(
            f"        IF {_suite_name_is(suite)} THEN\n"
            f"            bBaselinePassed_T{number} := "
            f"(stResults.TestSuiteResults[i].NumberOfFailedTests = 0);\n"
            "        END_IF;"
        )
        for mutant_id in target.mutant_ids:
            safe = f"{mutant_id}_T{number}"
            mutant_name = f"{target.target_name}_Mut_{mutant_id}"
            declarations.extend(
                [f"    fbMutant_{safe} : {mutant_name};",
                 f"    fbTestSuiteMutant_{safe} : {target.shadow_name};",
                 f"    bMutant_{safe}Killed : BOOL;"]
            )
            initializers.append(
                f"            fbTestSuiteMutant_{safe}(sut := fbMutant_{safe});"
            )
            flags.append(f"            bMutant_{safe}Killed := FALSE;")
            checks.append(
                f"        IF {_suite_name_is(f'fbTestSuiteMutant_{safe}')} THEN\n"
                f"            bMutant_{safe}Killed := "
                f"(stResults.TestSuiteResults[i].NumberOfFailedTests > 0);\n"
                "        END_IF;"
            )
    body = "\n".join([
        "PROGRAM MUT_RUNNER", "VAR",
        "    iState : INT := 0;",
        "    bStart : BOOL := TRUE;",
        *declarations,
        "    stResults : CoUnit.ST_TestSuiteResults;",
        "    i : UINT;", "END_VAR", "",
        "CASE iState OF", "0:", "    IF bStart THEN",
        "        bStart := FALSE;", *flags, *initializers,
        "        iState := 10;", "    END_IF;", "10:",
        "    IF CoUnit.GVL_coUnit.coUnitRunner.AllTestSuitesFinished THEN",
        "        iState := 11;", "    END_IF;", "11:",
        "    stResults := CoUnit.GVL_coUnit.coUnitRunner.TestResults.TestSuiteResults;",
        "    iState := 12;", "12:",
        "    FOR i := 1 TO CoUnit.GVL_coUnit.NumberOfInitializedTestSuites DO",
        *checks, "    END_FOR;", "END_CASE;",
        "CoUnit.RUN();", "END_PROGRAM", "",
    ])
    (application / "MUT_RUNNER.prg.st").write_text(body, encoding=ENCODING, newline="\n")


def schedule_runner(project_root: str | Path) -> None:
    """Ensure the native C4 task invokes the generated mutation runner."""
    path = to_extended_path(project_root) / "Application.iecapp^" / "TaskConfiguration.json"
    if not path.is_file():
        raise FileNotFoundError(f"Native task configuration not found: {path}")
    data = json.loads(path.read_text(encoding=ENCODING))
    scheduled = False  # pragma: no mutate - only tested for truth: None is as false
    for group in data.get("taskGroups", []):
        tasks = group.get("tasks", {})
        for task in tasks.values():
            task["calls"] = ["MUT_RUNNER"] if not scheduled else []
            scheduled = True
    if not scheduled:
        raise ValueError("Native task configuration contains no tasks")
    path.write_text(json.dumps(data, indent=2) + "\n", encoding=ENCODING, newline="\n")


def _children_for(
    layout: Codesys4ProjectLayout,
    object_name: str,
) -> list[Codesys4SourceFile]:
    return [
        source
        for source in layout.source_files
        if source.parent_object_name == object_name
    ]


def _with_terminator(contents: str, kind: str) -> str:
    text = contents.rstrip()
    if kind == "itf":  # pragma: no mutate - dead: only "fb" and "meth" are ever passed
        terminator = "END_INTERFACE"  # pragma: no mutate - dead: only "fb" and "meth" are passed
    elif kind == "fb":
        terminator = "END_FUNCTION_BLOCK"
    elif kind == "prg":  # pragma: no mutate - dead: only "fb" and "meth" are ever passed
        terminator = "END_PROGRAM"  # pragma: no mutate - dead: only "fb" and "meth" are passed
    elif kind == "meth":
        terminator = "END_METHOD"
    elif kind == "prop":  # pragma: no mutate - dead: only "fb" and "meth" are ever passed
        terminator = "END_PROPERTY"  # pragma: no mutate - dead: only "fb" and "meth" are passed
    else:
        raise Codesys4MutationError(  # pragma: no mutate - dead: only "fb" and "meth" are passed
            f"Unsupported generated CODESYS object kind: {kind}"
        )
    if text.upper().endswith(terminator):
        return text + "\n"
    return text + f"\n{terminator}\n"


def _is_function_source(source: str) -> bool:
    """Return whether a source declares an IEC FUNCTION POU."""
    return bool(
        re.search(
            r"(?im)^\s*FUNCTION\s+",  # pragma: no mutate - (?i): any case
            source,
        )
    )


def _rename_pou_declaration(
    contents: str,
    original_name: str,
    new_name: str,
) -> str:
    """Rename a top-level FUNCTION or FUNCTION_BLOCK declaration."""
    pattern = re.compile(
        rf"(?im)^(\s*(?:FUNCTION_BLOCK|FUNCTION)\s+)"
        rf"{re.escape(original_name)}(\b)"
    )
    renamed, count = pattern.subn(rf"\1{new_name}\2", contents, count=1)
    if count != 1:
        raise Codesys4MutationError(
            f"Could not rename native declaration for {original_name}"
        )
    return renamed


def _redirect_helper(
    source: str, helper: str, replacement: str, is_function: bool
) -> tuple[str, int]:
    """``source`` using ``replacement`` for ``helper``, and how many places were changed.

    A FUNCTION helper: its unqualified calls ``helper(`` (member calls are left alone). A
    FUNCTION_BLOCK helper: its instance declarations ``name : helper;``, ``name : helper :=
    (...);`` and ``ARRAY [...] OF helper;`` (any spacing, case-insensitive; also in METHOD-local
    VAR sections). Pointers and references to ``helper`` are left alone: they hold no instance.
    """
    if is_function:
        pattern = re.compile(rf"(?<![\w.]){re.escape(helper)}(?=\s*\()", flags=re.IGNORECASE)
        return pattern.subn(replacement, source)
    declaration = re.compile(
        rf"(:\s*|\bOF\s+){re.escape(helper)}(?=\s*(?:;|:=))", flags=re.IGNORECASE
    )
    return declaration.subn(lambda match: match.group(1) + replacement, source)


def _replace_function_result_references(
    source: str,
    original_name: str,
    new_name: str,
) -> str:
    """Rename a FUNCTION's implicit result variable after renaming its POU."""
    pattern = re.compile(
        rf"(?<![\w.]){re.escape(original_name)}(?!\w)",
        flags=re.IGNORECASE,
    )
    return pattern.sub(new_name, source)


def _ignore_generated_directories(
    directory: str,
    names: list[str],
) -> set[str]:
    """Keep generated CODESYS 4 caches out of retained mutant projects."""
    del directory
    return {
        name
        for name in names
        if name in _IGNORED_COPY_DIRECTORIES
    }


def _find_source(
    layout: Codesys4ProjectLayout,
    object_name: str,
) -> Codesys4SourceFile:
    matches = [
        source
        for source in layout.source_files
        if source.object_name == object_name and source.parent_object_name is None
    ]
    if len(matches) != 1:
        raise Codesys4MutationError(
            f"Expected exactly one top-level native source for {object_name}, "
            f"found {len(matches)}"
        )
    return matches[0]


def _mutated_source(contents: str, mutant: Mutant) -> str:
    lines = contents.splitlines(keepends=True)
    line_index = mutant.line - 1
    if line_index < 0 or line_index >= len(lines):
        raise Codesys4MutationError(
            f"Mutation line is outside source file: {mutant.pou} "
            f"(line {mutant.line})"
        )

    line = lines[line_index]
    column_index = mutant.col - 1
    end_index = column_index + len(mutant.original)
    actual = line[column_index:end_index]

    # if there is no match, try to find the token in the line (case-insensitive) and adjust the column index accordingly
    if actual.upper() != mutant.original.upper():
        token = mutant.original
        token_positions = [
            index
            for index in range(len(line) - len(token) + 1)
            if line[index:index + len(token)].upper() == token.upper()
        ]
        # if there are multiple matches, try to find the one that is closest to the original column index
        if len(token_positions) != 1:
            found = False  # pragma: no mutate - only tested for truth: None is as false
            for pos in token_positions:
                if abs(column_index - pos) <= 1:
                    column_index = pos
                    end_index = column_index + len(token)
                    found = True
                    break
            if not found:
                raise Codesys4MutationError(
                    f"Mutation token mismatch in {mutant.pou} at "
                    f"{mutant.line}:{mutant.col}: "
                    f"expected {token!r}, found {actual!r}"
                )
        else:
            column_index = token_positions[0]
            end_index = column_index + len(token)

    replacement = mutant.replacement
    if (
        replacement
        and replacement[0].isalnum()
        and column_index > 0
        and (line[column_index - 1].isalnum() or line[column_index - 1] == "_")
    ):
        replacement = " " + replacement
    if (
        replacement
        and replacement[-1].isalnum()
        and end_index < len(line)
        and (line[end_index].isalnum() or line[end_index] == "_")
    ):
        replacement = replacement + " "
    lines[line_index] = line[:column_index] + replacement + line[end_index:]
    return "".join(lines)
