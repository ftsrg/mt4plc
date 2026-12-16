"""The ``codesys`` renderer: a test plan becomes a CoUnit test FB (plan §3.4).

``render`` returns the files of one suite, never written into the user's sources (the use case
stores them under ``.mt4plc/rendered/`` and the runner copies them into a working copy):

* ``<app>/TS_<fb>_<plan short id>.fb.st``: the suite FB (``EXTENDS CoUnit.FB_TestSuite``) with one
  instance ``sut`` of the FB under test;
* ``<app>/TS_<fb>_<plan short id>.fb.st^/<method>.meth.st``: one test method per plan case;

and the manifest: plan id, renderer, the semantics below, and ``testN`` -> the qualified test
method names (``<suite>.<method>``, as a run reports its ``killing_tests``).

The text of literals, methods and the suite FB is the campaign's code (:mod:`.counit`, copied); this
module is the glue: plan rows -> tests, the FB's interface -> variable types, names, manifest.

Semantics (written into the manifest): see :data:`SEMANTICS`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mt4plc.errors import ConfigError
from mt4plc.plans import Manifest
from mt4plc.platforms.base import RenderedTests
from mt4plc.platforms.codesys.counit import (
    Tests,
    generate_test_method_st,
    sanitize_iec_identifier,
    sanitize_test_method_name,
    suite_fb_st,
)
from mt4plc.platforms.codesys.project import CodesysProject

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mt4plc.config.schema import Target
    from mt4plc.plans import TestPlan
    from mt4plc.platforms.base import Project

RENDERER = "codesys/counit@1"
# A case name longer than this (as a method name) is replaced by a hash: CODESYS 4 projects keep
# one file per method in a deep folder tree, and Windows paths are short.
MAX_METHOD_NAME = 24
SEMANTICS = {
    "mapping": "one test method per plan case; the states of the case run in one method",
    "init": "the FB under test is initialised (FB_Init) at the start of each test",
    "cycle": "one call of the FB per state, in state order; inputs are set before the call",
    "inputs": "VAR_IN_OUT and array inputs are passed through variables of the suite FB",
    "outputs": "the expected outputs of a state are checked right after its call (AssertEquals)",
    "real_comparison": "REAL and LREAL are equal within 0.0001",
    "time": "no time passes between states",
}


def method_names(cases: Sequence[str]) -> dict[str, str]:
    """The test method name of each plan case (distinct, case-insensitively; IEC identifiers).

    ``test0`` becomes ``Test0``; a name that does not start with ``Test`` gets ``Test_`` in front.
    A name that is too long or already taken is replaced by the campaign's hash name ``m_<hash>``.
    """
    names: dict[str, str] = {}
    taken: set[str] = set()
    for case in cases:
        name = sanitize_iec_identifier(case)
        name = name[0].upper() + name[1:]
        if not name.upper().startswith("TEST"):
            name = f"Test_{name}"
        if len(name) > MAX_METHOD_NAME or name.upper() in taken:
            name = sanitize_test_method_name(case)
        names[case] = name
        taken.add(name.upper())
    return names


def _tests(plan: TestPlan, names: dict[str, str]) -> Tests:
    tests: Tests = {}
    for case in plan.cases:
        states = tests.setdefault(names[case], {})
        for row in plan.rows_of(case):
            state = states.setdefault(row.state, {"i": [], "o": []})
            state[row.direction].append((row.var, row.value))
    return tests


class CounitRenderer:
    def render(self, plan: TestPlan, target: Target, project: Project) -> RenderedTests:
        if not isinstance(project, CodesysProject):
            raise TypeError("the codesys renderer renders into CODESYS 4 projects")
        if plan.target.upper() != target.fb.upper():
            raise ConfigError(f"the plan is for {plan.target}, but the target is {target.fb}")
        ref = project.resolve(target.fb)
        interface = project.interface(ref)
        variables = (*interface.inputs, *interface.outputs, *interface.in_outs, *interface.locals)
        var_types = {v.name.upper(): v.type for v in variables}
        in_out_vars = {v.name.upper() for v in interface.in_outs}

        suite = f"TS_{ref.pou}_{plan.short_id}"
        names = method_names(plan.cases)
        tests = _tests(plan, names)
        base = f"{project.app}/{suite}.fb.st"
        files = {base: suite_fb_st(suite, ref.pou, tests, var_types, in_out_vars)}
        for method, states in tests.items():
            text = generate_test_method_st(method, states, var_types, in_out_vars)
            files[f"{base}^/{method}.meth.st"] = text
        manifest = Manifest(
            plan_id=plan.id,
            renderer=RENDERER,
            test_fb=suite,
            cases={case: (f"{suite}.{names[case]}",) for case in plan.cases},
            semantics=SEMANTICS,
            files=tuple(sorted(files)),
        )
        return RenderedTests(files=files, manifest=manifest)
