"""Clean-room tests of the harness's "Mutation triage clauses (checkpoint 3)": H-U8, H-U9, H-U10.

docs/contracts/codesys-harness.md. Every expected text is the contract's, or is the contract's
text with the substitution the clause names (the helper, the target name). The tests of H-U8 run
under ``windows_text_defaults`` (cp1252 for ``Path.open`` without ``encoding``, CRLF for writes
without ``newline``) and read the generated files as bytes.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from mt4plc.platforms.codesys.harness import (
    Codesys4MutationError,
    RunnerTarget,
    generate_native_artifacts,
    write_runner,
)
from mt4plc.platforms.codesys.layout import Codesys4ProjectLayout, to_extended_path
from tests.unit.platforms.codesys.test_harness import mutant, names_in, runner_text
from tests.unit.platforms.codesys.test_harness_triage import (
    FB_INIT_TEXT,
    SINGLE_RUNNER,
    fb_project,
    suite_text,
    tm,
)


def raw(layout: Codesys4ProjectLayout, rel: str) -> bytes:
    return to_extended_path(layout.application_root / rel).read_bytes()


def utf8(text: str) -> bytes:
    return text.encode("utf-8")


# `q := a + 1;` is line 9 and `+` is column 8 (counted by hand in the FB below)
FB_A_TEMPLATE = (
    "FUNCTION_BLOCK FB_T\n"
    "VAR_INPUT\n"
    "  a : INT ({comment});\n"
    "END_VAR\n"
    "VAR_OUTPUT\n"
    "  q : INT;\n"
    "END_VAR\n"
    "\n"
    "q := a + 1;\n"
    "END_FUNCTION_BLOCK\n"
)
PLUS_MUTANT = tm("m_0000c3a1", 9, 8, "+", "-")


# ============================================================================== H-U8 item 1


@pytest.mark.usefixtures("windows_text_defaults")
class TestHU8InterfaceVariableTypeText:
    @pytest.mark.parametrize("comment", ["* Prüfung *", "* Pruefung *"], ids=["non-ascii", "ascii"])
    def test_the_interface_property_and_the_wrapper_property(
        self, tmp_path: Path, comment: str
    ) -> None:
        layout = fb_project(tmp_path, FB_A_TEMPLATE.format(comment=comment))
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [PLUS_MUTANT])
        type_text = f"INT ({comment})"
        assert raw(layout, "ITF_T.itf^/a.prop") == utf8(
            f"PROPERTY_GET a : {type_text}\nEND_PROPERTY\n\n"
            f"PROPERTY_SET a : {type_text}\nEND_PROPERTY\n"
        )
        assert raw(layout, "FB_T_Wrapper.fb.st^/a.prop.st") == utf8(
            f"PROPERTY_GET a : {type_text}\n  a := fbReal.a;\nEND_PROPERTY\n\n"
            f"PROPERTY_SET a : {type_text}\n  fbReal.a := a;\nEND_PROPERTY\n"
        )

    def test_the_type_text_is_in_every_mutant_copy_as_utf8_without_cr(self, tmp_path: Path) -> None:
        layout = fb_project(tmp_path, FB_A_TEMPLATE.format(comment="* Prüfung *"))
        mutants = [PLUS_MUTANT, tm("m_0000c3a2", 9, 6, "a", "1")]
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", mutants)
        for m in mutants:
            data = raw(layout, f"Mutants/FB_T_Mut_{m.id}.fb.st^/a.prop.st")
            assert utf8("INT (* Prüfung *)") in data
            assert b"\r" not in data
        for rel in ("ITF_T.itf^/a.prop", "FB_T_Wrapper.fb.st^/a.prop.st"):
            assert b"\r" not in raw(layout, rel)


# ============================================================================== H-U8 item 2

METHOD_OPEN = (
    "METHOD Open : BOOL\nVAR_INPUT\n  x : INT; // {note}\nEND_VAR\n  Open := TRUE;\nEND_METHOD\n"
)
FB_PLAIN = FB_A_TEMPLATE.format(comment="* x *").replace("INT (* x *)", "INT")


@pytest.mark.usefixtures("windows_text_defaults")
class TestHU8InterfaceMethod:
    @pytest.mark.parametrize("note", ["Prüfung", "Pruefung"], ids=["non-ascii", "ascii"])
    def test_a_note_in_the_declaration_part(self, tmp_path: Path, note: str) -> None:
        layout = fb_project(
            tmp_path, FB_PLAIN, {"FB_T.fb.st^/Open.meth.st": METHOD_OPEN.format(note=note)}
        )
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [])
        assert raw(layout, "ITF_T.itf^/Open.meth") == utf8(
            f"METHOD Open : BOOL\nVAR_INPUT\n  x : INT; // {note}\nEND_VAR\nEND_METHOD\n"
        )

    def test_a_non_ascii_character_only_in_the_body_does_not_reach_the_file(
        self, tmp_path: Path
    ) -> None:
        method = (
            "METHOD Open : BOOL\nVAR_INPUT\n  x : INT;\nEND_VAR\n  Open := TRUE; // Prüfung\n"
            "END_METHOD\n"
        )
        layout = fb_project(tmp_path, FB_PLAIN, {"FB_T.fb.st^/Open.meth.st": method})
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [])
        data = raw(layout, "ITF_T.itf^/Open.meth")
        assert data == utf8("METHOD Open : BOOL\nVAR_INPUT\n  x : INT;\nEND_VAR\nEND_METHOD\n")
        assert data.isascii()


# ============================================================================== H-U8 item 3


@pytest.mark.usefixtures("windows_text_defaults")
class TestHU8InterfaceProperty:
    @pytest.mark.parametrize("note", ["ä", "ae"], ids=["non-ascii", "ascii"])
    def test_a_user_property_of_t(self, tmp_path: Path, note: str) -> None:
        prop = (
            f"PROPERTY_GET P : INT (* {note} *)\n  P := 1;\nEND_PROPERTY\n\n"
            f"PROPERTY_SET P : INT (* {note} *)\nEND_PROPERTY\n"
        )
        layout = fb_project(tmp_path, FB_PLAIN, {"FB_T.fb.st^/P.prop.st": prop})
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [])
        data = raw(layout, "ITF_T.itf^/P.prop")
        assert data == utf8(
            f"PROPERTY_GET P : INT (* {note} *)\nEND_PROPERTY\n\n"
            f"PROPERTY_SET P : INT (* {note} *)\nEND_PROPERTY\n"
        )
        assert b"\r" not in data


# ============================================================================== H-U8 item 4


@pytest.mark.usefixtures("windows_text_defaults")
def test_hu8_the_interface_file_of_a_target_with_a_non_ascii_name(tmp_path: Path) -> None:
    # Discovery accepts only ASCII names (as in H-U4): the layout is built by hand from one that
    # was discovered, with the target's file renamed on disk.
    layout = fb_project(tmp_path, FB_PLAIN.replace("FB_T", "FB_Pruf"), name="FB_Pruf")
    source = next(s for s in layout.source_files if s.object_name == "FB_Pruf")
    renamed = source.path.with_name("FB_Prüf.fb.st")
    renamed.write_bytes(utf8(FB_PLAIN.replace("FB_T", "FB_Prüf")))
    source.path.unlink()
    moved = dataclasses.replace(
        source,
        path=renamed,
        relative_path=source.relative_path.with_name("FB_Prüf.fb.st"),
        object_name="FB_Prüf",
    )
    others = tuple(s for s in layout.source_files if s is not source)
    hand_built = dataclasses.replace(layout, source_files=(*others, moved))
    (hand_built.application_root / "TS_T.fb.st").write_bytes(utf8(suite_text("FB_Prüf", "TS_T")))
    generate_native_artifacts(hand_built, hand_built.project_root, "FB_Prüf", "TS_T", [])
    assert raw(hand_built, "ITF_Prüf.itf") == utf8("INTERFACE ITF_Prüf\nEND_INTERFACE\n")


# ============================================================================== H-U8 item 5

FB_WITH_HELPER = (
    "FUNCTION_BLOCK FB_T\n"
    "VAR_INPUT\n    a : INT;\nEND_VAR\n"
    "VAR_OUTPUT\n    q : INT;\nEND_VAR\n"
    "VAR\n    h : FB_H;\nEND_VAR\n"
    "\n"
    "q := a + 1;\n"
    "END_FUNCTION_BLOCK\n"
)
# line 9 `y := x + 1; (* .. *)`, `+` at column 8; METHOD file line 6 `M := k + 1; ...`, `+` at col 8
HELPER_MAIN = (
    "FUNCTION_BLOCK FB_H\n"
    "VAR_INPUT\n    x : INT;\nEND_VAR\n"
    "VAR_OUTPUT\n    y : INT;\nEND_VAR\n"
    "\n"
    "y := x + 1; (* {note} *)\n"
    "END_FUNCTION_BLOCK\n"
)
HELPER_METHOD = (
    "METHOD M : INT\nVAR_INPUT\n    k : INT;\nEND_VAR\n\nM := k + 1; (* {note} *)\nEND_METHOD\n"
)
HELPER_PROPERTY = "PROPERTY_GET P : INT (* {note} *)\n    P := 1;\nEND_PROPERTY\n"


@pytest.mark.usefixtures("windows_text_defaults")
class TestHU8HelperCopy:
    @pytest.mark.parametrize("note", ["Prüfung", "Pruefung"], ids=["non-ascii", "ascii"])
    def test_the_method_and_property_files_of_a_helper_copy(
        self, tmp_path: Path, note: str
    ) -> None:
        method = HELPER_METHOD.format(note=note)
        prop = HELPER_PROPERTY.format(note=note)
        layout = fb_project(
            tmp_path,
            FB_WITH_HELPER,
            {
                "FB_H.fb.st": HELPER_MAIN.format(note=note),
                "FB_H.fb.st^/M.meth.st": method,
                "FB_H.fb.st^/P.prop.st": prop,
            },
        )
        in_main = mutant("m_0000c3b1", "FB_H", "FB_H.fb.st", 9, 8, "+", "-")
        in_method = mutant("m_0000c3b2", "FB_H", "FB_H.fb.st^/M.meth.st", 6, 8, "+", "-", child="M")
        generate_native_artifacts(
            layout, layout.project_root, "FB_T", "TS_T", [], [("FB_H", [in_main, in_method])]
        )
        # a mutant in the helper's main text: its METHOD and PROPERTY files are as they are
        base = "Mutants/FB_H_HMut_m_0000c3b1.fb.st^"
        assert raw(layout, f"{base}/M.meth.st") == utf8(method)
        assert raw(layout, f"{base}/P.prop.st") == utf8(prop)
        # a mutant in the METHOD: that file has the replacement, the property file is as it is
        base = "Mutants/FB_H_HMut_m_0000c3b2.fb.st^"
        assert raw(layout, f"{base}/M.meth.st") == utf8(method.replace("k + 1", "k - 1"))
        assert raw(layout, f"{base}/P.prop.st") == utf8(prop)
        for mutant_id in ("m_0000c3b1", "m_0000c3b2"):
            copy = f"Mutants/FB_H_HMut_{mutant_id}.fb.st"
            for rel in (copy, f"{copy}^/M.meth.st", f"{copy}^/P.prop.st"):
                assert b"\r" not in raw(layout, rel), rel
        assert utf8(f"(* {note} *)") in raw(layout, "Mutants/FB_H_HMut_m_0000c3b1.fb.st")


# ============================================================================== H-U8 item 6


@pytest.mark.usefixtures("windows_text_defaults")
def test_hu8_the_runner_with_non_ascii_names(tmp_path: Path) -> None:
    target = RunnerTarget("FB_Prüf", "FB_Prüf_Wrapper", "TS_Prüf_Shadow", ("m_00000001",))
    root = tmp_path / "run" / "R.fbsdev"
    (root / "Application.iecapp^").mkdir(parents=True)
    write_runner(root, [target])
    data = (root / "Application.iecapp^" / "MUT_RUNNER.prg.st").read_bytes()
    assert utf8("    fbReal_T1 : FB_Prüf_Wrapper;\n") in data
    assert b"\r" not in data
    # the whole file is the contract's text of H-T2 with the three names substituted
    expected = (
        SINGLE_RUNNER.replace("FB_Valve_Wrapper", "FB_Prüf_Wrapper")
        .replace("TS_Valve_Shadow", "TS_Prüf_Shadow")
        .replace("FB_Valve_Mut_", "FB_Prüf_Mut_")
    )
    assert data == utf8(expected)
    assert runner_text(tmp_path / "again", [target]) == expected


# ============================================================================== H-U9

USER_CALL = "METHOD {name}\nVAR_INPUT\n  y : INT;\nEND_VAR\nEND_METHOD\n"
GENERATED_NAMES = {"a.prop", "q.prop", "Call.meth", "FB_Init.meth"}
INTERFACE_CALL = "METHOD Call\nVAR_INPUT\nEND_VAR\nEND_METHOD\n"


def flat(text: str) -> str:
    return " ".join(text.split())


class TestHU9GeneratedChildrenOfTheInterface:
    @pytest.mark.parametrize("name", ["Call", "call", "CALL", "cAlL"])
    def test_a_user_method_called_call(self, tmp_path: Path, name: str) -> None:
        layout = fb_project(
            tmp_path,
            FB_PLAIN,
            {f"FB_T.fb.st^/{name}.meth.st": USER_CALL.format(name=name)},
        )
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [])
        assert names_in(layout, "ITF_T.itf^") == GENERATED_NAMES  # exact names, no second file
        assert raw(layout, "ITF_T.itf^/Call.meth") == utf8(INTERFACE_CALL)
        # H-T3: the wrapper's Call is the generated one as well
        assert raw(layout, "FB_T_Wrapper.fb.st^/Call.meth.st") == utf8(
            "METHOD Call\nVAR_INPUT\nEND_VAR\n\nfbReal();\nEND_METHOD\n"
        )

    @pytest.mark.parametrize("name", ["FB_Init", "fb_init", "FB_INIT", "Fb_Init"])
    def test_a_user_method_called_fb_init(self, tmp_path: Path, name: str) -> None:
        method = f"METHOD {name} : BOOL\nVAR_INPUT\n  y : INT;\nEND_VAR\nEND_METHOD\n"
        layout = fb_project(tmp_path, FB_PLAIN, {f"FB_T.fb.st^/{name}.meth.st": method})
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [])
        assert names_in(layout, "ITF_T.itf^") == GENERATED_NAMES
        generated = raw(layout, "ITF_T.itf^/FB_Init.meth").decode("utf-8")
        assert flat(generated) == (
            "METHOD FB_Init : BOOL VAR_INPUT bInitRetains : BOOL; bInCopyCode : BOOL; "
            "END_VAR END_METHOD"
        )
        assert "y : INT" not in generated
        assert raw(layout, "FB_T_Wrapper.fb.st^/FB_Init.meth.st") == utf8(FB_INIT_TEXT)

    def test_both_at_once_and_a_following_user_method(self, tmp_path: Path) -> None:
        extra = {
            "FB_T.fb.st^/call.meth.st": USER_CALL.format(name="call"),
            "FB_T.fb.st^/fb_init.meth.st": (
                "METHOD fb_init : BOOL\nVAR_INPUT\n  y : INT;\nEND_VAR\nEND_METHOD\n"
            ),
            "FB_T.fb.st^/Open.meth.st": METHOD_OPEN.format(note="n"),
        }
        layout = fb_project(tmp_path, FB_PLAIN, extra)
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [])
        assert names_in(layout, "ITF_T.itf^") == GENERATED_NAMES | {"Open.meth"}
        assert raw(layout, "ITF_T.itf^/Call.meth") == utf8(INTERFACE_CALL)


# ============================================================================== H-U10

FB_SS = "FUNCTION_BLOCK FB_T\nVAR\n  s : INT;\nEND_VAR\n  s := 1; // aß"  # no line break at the end


def test_hu10_a_token_that_does_not_fit_in_the_rest_of_the_line_is_a_mismatch(
    tmp_path: Path,
) -> None:
    layout = fb_project(tmp_path, FB_SS)
    assert FB_SS.split("\n")[4] == "  s := 1; // aß"  # line 5, 15 characters: column 20 is past it
    bad = mutant("m_0000c3d1", "FB_T", "FB_T.fb.st", 5, 20, "SS", "x")
    with pytest.raises(Codesys4MutationError) as caught:
        generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [bad])
    assert str(caught.value) == ("Mutation token mismatch in FB_T at 5:20: expected 'SS', found ''")


def test_hu10_the_same_token_that_is_present_is_found(tmp_path: Path) -> None:
    # Control for the clause above: `SS` really in the text at the given column is replaced.
    fb = "FUNCTION_BLOCK FB_T\nVAR\n  s : INT;\nEND_VAR\n  s := 1; // aSS"
    layout = fb_project(tmp_path, fb)
    # `  s := 1; // aSS`: `a` is column 14, the first `S` column 15
    good = mutant("m_0000c3d2", "FB_T", "FB_T.fb.st", 5, 15, "SS", "xx")
    generate_native_artifacts(layout, layout.project_root, "FB_T", "TS_T", [good])
    # the implementation of T is in the copy's Call method
    text = raw(layout, "Mutants/FB_T_Mut_m_0000c3d2.fb.st^/Call.meth.st").decode("utf-8")
    assert "// a xx" in text  # a space is added: the replacement starts with a letter after `a`
