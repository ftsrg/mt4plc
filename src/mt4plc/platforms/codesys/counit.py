"""The CoUnit test code of a plan: literals, one test method per plan case, the suite FB.

**Copied (plan §9.0)** from the measurement campaign's ``src/codesys/c4_builder.py``
(``CodesysV4Builder``, commit 1549d9883f1b672dcda50ec08de90fb1a4de16c1):
``sanitize_iec_identifier``, ``sanitize_test_method_name``, ``infer_type``,
``format_iec_literal``, ``generate_test_method_st``, and the suite FB text that
``generate_v4_test_project`` builds (here ``suite_fb_st``). The function
bodies and the generated text are the campaign's. The contract is
``docs/contracts/counit.md``; the changes beyond names and types are listed in the phase 3 report.

Changes after checkpoint 3 (approved by the author, 2026-12-10; no change of output): P2, the dead
``if ...isdigit(): return "INT"`` of ``infer_type`` is gone; P5, ``format_iec_literal`` tests only
``startswith('"')`` in the branch where the value is wrapped in quotes; P6, the suffix of a state
is left out only for ``none`` (``----`` and ``""`` give the same identifier either way). P1, P3 and
P4 are ``# pragma: no mutate`` with rows in ``docs/mutation-exclusions.md``.

Nothing here reads or writes files: the glue to plans, projects and manifests is ``renderer.py``.
"""

from __future__ import annotations

import hashlib
import re

# One state of a test: {'i': [(variable, value)], 'o': [(variable, value)]}.
type State = dict[str, list[tuple[str, str]]]
# One test: state name -> State. All tests: test (method) name -> test.
type Test = dict[str, State]
type Tests = dict[str, Test]


def sanitize_iec_identifier(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_]", "_", name)
    clean = re.sub(r"_+", "_", clean)
    clean = clean.strip("_")
    if not clean or clean[0].isdigit():
        clean = f"var_{clean}"
    return clean


def sanitize_test_method_name(test_name: str) -> str:
    """
    Ensures a test method name complies with IEC 61131-3 identifier rules:
    - Must not contain consecutive underscores ('__')
    - Kept very short (<= 12 chars) to prevent Windows MAX_PATH (260 char) collisions
      in deep CODESYS 4 directory hierarchies (*.fb.st^/*.meth.st)
    - Deterministic and collision-free
    """
    data = test_name.encode("utf-8")  # pragma: no mutate - "UTF-8" is utf-8
    h = hashlib.md5(data).hexdigest()[:8]
    return f"m_{h}"


def infer_type(val_str: str) -> str:
    val_str = val_str.strip()
    val_upper = val_str.upper()
    if val_upper in ["TRUE", "FALSE"]:
        return "BOOL"
    if val_upper.startswith("T#") or val_upper.startswith("TIME#"):
        return "TIME"
    if (
        val_upper.startswith("STRING_TO_DWORD")
        or val_upper.startswith("16#")
        or val_upper.startswith("0X")
    ):
        return "DWORD"
    if val_upper.startswith("STRING_TO_WORD"):
        return "WORD"
    if val_upper.startswith("STRING_TO_BYTE"):
        return "BYTE"
    if "." in val_str:
        return "REAL"
    if val_str.startswith("["):
        return "ARRAY"
    if val_str.startswith("'") or val_str.startswith('"'):
        return "STRING"
    return "INT"


def format_iec_literal(val_str: str, target_type: str | None = None) -> str:
    val_str = val_str.strip()
    no_type = ""  # pragma: no mutate - only compared with type names: any other text is the same
    target_upper = (target_type or no_type).upper()
    is_string_type = target_upper in ["STRING", "WSTRING"]

    # Strip extraneous wrapping quotes if not a string
    wrapped = (val_str.startswith('"') and val_str.endswith('"')) or (
        val_str.startswith("'") and val_str.endswith("'")
    )
    if not is_string_type and wrapped:
        inner = val_str[1:-1].strip()
        if (
            inner.startswith("[")
            or target_upper.startswith("ARRAY")
            or inner.upper() in ["TRUE", "FALSE"]
            or "#" in inner
            or inner.lstrip("-").isdigit()
        ):
            val_str = inner

    # Format hex
    val_str = re.sub(
        r"0x([0-9a-fA-F]+)",  # pragma: no mutate - IGNORECASE makes the letter cases the same
        r"16#\1",
        val_str,
        flags=re.IGNORECASE,
    )
    # Format time
    if target_upper == "TIME" and not (
        val_str.upper().startswith("T#") or val_str.upper().startswith("TIME#")
    ):
        val_str = f"T#{val_str}"
    # Format string
    if target_upper == "STRING":
        if not (
            (val_str.startswith("'") and val_str.endswith("'"))
            or (val_str.startswith('"') and val_str.endswith('"'))
        ):
            val_str = f"'{val_str}'"
        elif val_str.startswith('"'):
            val_str = f"'{val_str[1:-1]}'"
    return val_str


def _state_order(state_name: str) -> int:
    return int(re.sub(r"\D", "", state_name)) if re.search(r"\d+", state_name) else 0


def generate_test_method_st(
    unique_test_name: str,
    states: Test,
    var_types: dict[str, str],
    in_out_vars: set[str],
) -> str:
    meth_st = f"""METHOD {unique_test_name}
VAR_INPUT
END_VAR

CoUnit.TEST('{unique_test_name}');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
"""
    sorted_states = sorted(states.keys(), key=_state_order)
    is_single_state = len(sorted_states) == 1 and sorted_states[0] in ["----", "state0", "0"]

    for s_idx, state_name in enumerate(sorted_states):
        sdata = states[state_name]
        if not is_single_state:
            meth_st += f"\n// --- Cycle {s_idx} ({state_name}) ---\n"

        meth_st += "// Arrange: Inputs\n"
        in_out_args = []
        state_suffix = f"_{state_name}" if state_name != "none" else ""
        for var_name, value in sdata["i"]:
            v_upper = var_name.upper()
            target_type = var_types.get(v_upper)
            formatted_val = format_iec_literal(value, target_type)
            v_unique = sanitize_iec_identifier(f"{var_name}_{unique_test_name}{state_suffix}")

            if v_upper in in_out_vars:
                in_out_args.append(f"{var_name} := {v_unique}")
            elif formatted_val.startswith("["):
                meth_st += f"sut.{var_name} := {v_unique};\n"
            else:
                meth_st += f"sut.{var_name} := {formatted_val};\n"

        provided_in_out = {v.upper() for v, _ in sdata["i"] if v.upper() in in_out_vars}
        for missing_var in sorted(in_out_vars - provided_in_out):
            v_unique = sanitize_iec_identifier(f"{missing_var}_{unique_test_name}{state_suffix}")
            in_out_args.append(f"{missing_var} := {v_unique}")

        in_out_str = ", ".join(in_out_args)
        meth_st += f"\n// Act\nsut({in_out_str});\n\n// Assert: Outputs\n"

        for var_name, value in sdata["o"]:
            v_upper = var_name.upper()
            val_type = var_types.get(v_upper)
            if not val_type:
                val_type = infer_type(value)
            val_type = val_type.split("(")[0].strip().upper()
            if val_type.startswith("ARRAY"):
                val_type = "ARRAY"

            formatted_val = format_iec_literal(value, val_type)
            msg = (
                f"'{unique_test_name} failed for {var_name}'"
                if is_single_state
                else f"'{unique_test_name} [{state_name}] failed for {var_name}'"
            )

            if val_type in ["REAL", "LREAL"]:
                meth_st += (
                    f"AssertEquals_{val_type}({formatted_val}, sut.{var_name}, 0.0001, {msg});\n"
                )
            else:
                meth_st += f"AssertEquals_{val_type}({formatted_val}, sut.{var_name}, {msg});\n"

    meth_st += "\nCoUnit.TEST_FINISHED();\n\nEND_METHOD\n"
    return meth_st


def suite_fb_st(
    suite_name: str,
    sut_type: str,
    tests: Tests,
    var_types: dict[str, str],
    in_out_vars: set[str],
) -> str:
    """The suite FB: the SUT, the variables of VAR_IN_OUT and array inputs, one call per test."""
    fb_vars = []

    # Find in-out and array variables across all tests and states
    for unique_test_name, states in tests.items():
        for state_name, sdata in states.items():
            provided_in_out = set()
            state_suffix = f"_{state_name}" if state_name != "none" else ""
            for var_name, value in sdata["i"]:
                v_upper = var_name.upper()
                target_type = var_types.get(v_upper)
                formatted_val = format_iec_literal(value, target_type)
                v_unique = sanitize_iec_identifier(f"{var_name}_{unique_test_name}{state_suffix}")

                if v_upper in in_out_vars:
                    provided_in_out.add(v_upper)
                    vtype = target_type or "INT"
                    fb_vars.append(f"{v_unique} : {vtype} := {formatted_val};")
                elif formatted_val.startswith("["):
                    arr_type = target_type or "ARRAY [0..99] OF INT"
                    fb_vars.append(f"{v_unique} : {arr_type} := {formatted_val};")

            for missing_var in sorted(in_out_vars - provided_in_out):
                vtype = var_types.get(missing_var, "INT")
                v_unique = sanitize_iec_identifier(
                    f"{missing_var}_{unique_test_name}{state_suffix}"
                )
                fb_vars.append(f"{v_unique} : {vtype};")

    text = f"""FUNCTION_BLOCK {suite_name} EXTENDS CoUnit.FB_TestSuite
VAR_INPUT
\tsut: {sut_type};
END_VAR
VAR_OUTPUT
END_VAR
VAR
"""
    if fb_vars:
        text += "\t" + "\n\t".join(dict.fromkeys(fb_vars)) + "\n"
    text += "END_VAR\n\n"

    for test_name in tests:
        text += f"{test_name}();\n"
    text += "\nEND_FUNCTION_BLOCK\n"
    return text
