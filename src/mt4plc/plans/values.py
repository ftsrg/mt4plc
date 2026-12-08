"""The value column of a plan row: the quirks of Koziolek-style plans (plan §3.4).

A value is written by an LLM or by PLCverif and is not always valid IEC text.
:func:`normalize_value` turns the spellings seen in the campaign's plans into one canonical text,
so that the plan id (a hash of the normalized rows) does not depend on the spelling:

* surrounding whitespace is dropped;
* a value wrapped in double quotes (``"TRUE"``) or in quotes around an array (``'[1,2]'``) loses the
  wrapper (the CSV quoting itself is the CSV reader's job);
* an array ``[a, b, c]`` is written ``[a,b,c]``; a repetition ``n(x)`` inside an array is expanded
  (``[3(0),1]`` is ``[0,0,0,1]``; ``n(x, y)`` repeats the list); arrays may nest;
* scientific notation without a decimal point (``1e+38``) gets one (``1.0E+38``).

Everything else (``TRUE``, ``T#1s``, ``DWORD#16#0001``, ``'abc'``, ``-3.5``) is kept as written.
Normalizing is idempotent.
"""

from __future__ import annotations

import itertools
import re

from mt4plc.plans.errors import PlanFormatError

# An array larger than this is refused (a typo such as ``99999999(0)`` must not eat the memory).
MAX_ARRAY_ELEMENTS = 65_536

_SCIENTIFIC = re.compile(r"([+-]?\d+)[eE]([+-]?\d+)")
_REPETITION = re.compile(r"(\d+)\((.*)\)", re.DOTALL)


def normalize_value(value: str) -> str:
    """The canonical text of ``value`` (see the module docstring)."""
    text = value.strip()
    while True:  # each unwrapping makes the text shorter, so this ends
        unwrapped = _unwrap(text)
        if unwrapped == text:
            break
        text = unwrapped
    if _is_array(text):
        return _array(text)
    return _scalar(text)


def array_elements(value: str) -> list[str] | None:
    """The elements of a normalized array value, or ``None`` when ``value`` is not an array."""
    text = value.strip()
    if not _is_array(text):
        return None
    return _elements(text[1:-1])


def _unwrap(text: str) -> str:
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return text[1:-1].strip()
    if len(text) >= 4 and text.startswith("'[") and text.endswith("]'"):
        return text[1:-1].strip()
    return text


def _is_array(text: str) -> bool:
    return len(text) >= 2 and text[0] == "[" and text[-1] == "]"


def _scalar(text: str) -> str:
    match = _SCIENTIFIC.fullmatch(text)
    if match:
        return f"{match.group(1)}.0E{match.group(2)}"
    return text


def _array(text: str) -> str:
    return "[" + ",".join(_elements(text[1:-1])) + "]"


def _split(text: str) -> list[str]:
    """``text`` cut at the commas outside quotes, brackets and parentheses."""
    cuts = [-1]  # the index of each cutting comma, after a virtual one before the text
    depth = 0
    quote: str | None = None  # the quote character of the string we are in
    index = 0
    while index < len(text):
        char = text[index]
        if quote is not None:
            if char == "$":  # IEC escape: ``$'`` is a quote inside a string
                index += 1
            elif char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char in "[(":
            depth += 1
        elif char in "])":
            depth -= 1
        elif char == "," and depth == 0:
            cuts.append(index)
        index += 1
    return [text[start + 1 : end] for start, end in itertools.pairwise([*cuts, len(text)])]


def _elements(text: str) -> list[str]:
    """The normalized elements of an array's text (without its brackets), repetitions expanded."""
    found: list[str] = []
    for part in _split(text):
        item = part.strip()
        if not item:
            continue
        repetition = _REPETITION.fullmatch(item)
        if repetition:
            body = _elements(repetition.group(2))
            count = int(repetition.group(1))
            # Checked before the list is built, so that ``99999999(0)`` allocates nothing; the
            # total with the elements found so far is checked below, after the extend.
            if count * len(body) > MAX_ARRAY_ELEMENTS:
                raise PlanFormatError(f"an array of more than {MAX_ARRAY_ELEMENTS} elements")
            found.extend(body * count)
        else:
            found.append(_array(item) if _is_array(item) else _scalar(item))
        if len(found) > MAX_ARRAY_ELEMENTS:
            raise PlanFormatError(f"an array of more than {MAX_ARRAY_ELEMENTS} elements")
    return found
