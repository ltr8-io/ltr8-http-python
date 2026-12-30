"""
The read of a media type's text: the range, the length, the order the contract judges in, and the
fault. It answers where the parts stand and the parameters, or a fault, and raises nothing for a
text: a fault is a plain tuple, which only a raising read makes an exception of.

No pattern has a group, so none has a way back to keep or a possessive group that CPython 3.11.0 to
3.11.4 mishandles: each is one class of characters, run along the text with ``match(text, pos,
endpos)``. The loop over the parameters is Python's, and takes a step for each, and each step
reads a run in C.
"""

import re
from operator import index
from typing import NamedTuple, TypeGuard

from ltr8.unicode_units import is_longer_than_code_points, is_shorter_than_code_points

from ._errors import Constraint, Reason

MAX_LENGTH = 1024
UPPER_BOUND = 8 * MAX_LENGTH
NAME_LENGTH = 127

# RFC 6838 section 4.2's restricted-name, a first character and then the rest, each an ASCII range.
_FIRST = "A-Za-z0-9"
_REST = r"A-Za-z0-9!#$&\-^_.+"
NAME = re.compile(f"[{_FIRST}][{_REST}]{{0,{NAME_LENGTH - 1}}}")
_NAME_RUN = re.compile(f"[{_FIRST}][{_REST}]*")
# RFC 9110 section 5.6.2's tchar.
TOKEN = re.compile(r"[A-Za-z0-9!#$%&'*+\-.^_`|~]*")
# What ends a subtype: the ``;`` of the parameters, and the whitespace before one.
_SUBTYPE_END = re.compile(r"[; \t]")
# RFC 9110 section 5.6.3's OWS.
_OWS = re.compile(r"[ \t]*")
# RFC 9110 section 5.6.4's qdtext without obs-text, and the character a quoted-pair may escape.
_QDTEXT = re.compile(r"[\t \x21\x23-\x5b\x5d-\x7e]*")
_PAIRED = re.compile(r"[\t \x21-\x7e]")


class SyntaxFault(NamedTuple):
    """Why a text is no media type, and where: ``at`` is None for ``NO_SLASH``, and for
    ``PARAMETER`` of a write of a ``MediaType``, which judges no text."""

    reason: Reason
    at: int | None


class LengthFault(NamedTuple):
    """The bound on the length that a text breaks, judged before any character is read."""

    constraint: Constraint
    bound: int


class Parts(NamedTuple):
    """Where a media type's parts stand in the text, and its parameters, read."""

    slash: int
    subtype_end: int
    # Each name in lower case, to its value, in the order the text gives them.
    parameters: dict[str, str]


def is_str(given: object) -> TypeGuard[str]:
    """
    Whether ``given`` is a ``str``, of a subclass or not, asked of its type: ``isinstance`` asks an
    object's ``__class__`` where its type is not one, which an object may answer itself.
    """
    return issubclass(type(given), str)


def span(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    if not is_str(text):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    # By ``str``'s own method, which a subclass cannot override.
    size = str.__len__(text)
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def length_fault(text: str, start: int, end: int, least: int, most: int) -> LengthFault | None:
    """The bound the range's length breaks, the least first, or None."""
    # The length is the range's code points, a lone surrogate one, by ltr8-unicode-units, judged
    # before any character of the text is looked at.
    if is_shorter_than_code_points(text, least, start, end):
        return LengthFault("MIN_LENGTH", least)
    if is_longer_than_code_points(text, most, start, end):
        return LengthFault("MAX_LENGTH", most)
    return None


def parts_of(text: str, start: int, end: int, refuse: bool = False) -> Parts | SyntaxFault:
    """Where the parts of the media type that the range is stand, and its parameters. Under
    ``refuse``, ``refuse_parameters``, a parameter is refused for ``PARAMETER``."""
    slash = str.find(text, "/", start, end)
    if slash < 0:
        return SyntaxFault("NO_SLASH", None)
    sub = slash + 1
    sub_end = subtype_end(text, sub, end)
    # A range is a media range before its characters are judged: ``*`` is no character of a name.
    if slash == start + 1 and _at(text, start) == "*":
        return SyntaxFault("MEDIA_RANGE", start)
    if sub_end == sub + 1 and _at(text, sub) == "*":
        return SyntaxFault("MEDIA_RANGE", sub)
    fault = judge_name(text, start, slash, "TYPE_LENGTH", "TYPE_CHARACTER")
    if fault is None:
        fault = judge_name(text, sub, sub_end, "SUBTYPE_LENGTH", "SUBTYPE_CHARACTER")
    if fault is not None:
        return fault
    parameters = read_parameters(text, sub_end, end, refuse=refuse)
    if isinstance(parameters, SyntaxFault):
        return parameters
    return Parts(slash, sub_end, parameters)


def slash_of(text: str, start: int, end: int) -> int:
    """The first ``/`` of the range, or its end."""
    slash = str.find(text, "/", start, end)
    return end if slash < 0 else slash


def subtype_end(text: str, start: int, end: int) -> int:
    """Where the subtype from ``start`` ends: the first ``;``, space or tab, or the end."""
    found = _SUBTYPE_END.search(text, start, end)
    return end if found is None else found.start()


def is_name(text: str) -> bool:
    """Whether the whole text is a ``restricted-name``."""
    if not is_str(text):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    return NAME.fullmatch(text) is not None


def lower(text: str, start: int, end: int) -> str:
    # The range is ASCII, judged already, so that lower case is ASCII's and no other script's.
    return str.lower(cut(text, start, end))


def cut(text: str, start: int, end: int) -> str:
    """The range as a plain ``str``."""
    return str.__getitem__(text, slice(start, end))


def _run(pattern: re.Pattern[str], text: str, start: int, end: int) -> int:
    """Where the run of characters that the pattern admits ends. The patterns may run empty."""
    run = pattern.match(text, start, end)
    if run is None:
        raise AssertionError("a run that may be empty did not match")
    return run.end()


def _at(text: str, position: int) -> str:
    # By ``str``'s own method, which a subclass cannot override.
    return str.__getitem__(text, position)


def judge_name(
    text: str, start: int, end: int, length: Reason, character: Reason
) -> SyntaxFault | None:
    if end - start < 1 or end - start > NAME_LENGTH:
        return SyntaxFault(length, start)
    run = _NAME_RUN.match(text, start, end)
    stop = start if run is None else run.end()
    if stop != end:
        return SyntaxFault(character, stop)
    return None


def read_parameters(  # noqa: PLR0911, PLR0912 -- a fault for each reason, where it is met
    text: str, start: int, end: int, weight: list[int] | None = None, *, refuse: bool = False
) -> dict[str, str] | SyntaxFault:
    """
    Each parameter's name, in lower case, and its value, from ``start`` to ``end``. Where
    ``weight`` is given, a media range's, a parameter named ``q`` is no parameter: where its value
    stands, as written, is put in ``weight``, and a second is refused as a name repeated. Where
    ``refuse`` is true, the first parameter is refused for ``PARAMETER`` at its first character,
    and an empty one is none.
    """
    found: dict[str, str] = {}
    place = start
    while True:
        after = _run(_OWS, text, place, end)
        if after == end:
            if after > place:
                return SyntaxFault("TRAILING_WHITESPACE", place)
            return found
        if _at(text, after) != ";":
            return SyntaxFault("SEPARATOR", after)
        first = _run(_OWS, text, after + 1, end)
        if first == end:
            return found
        if _at(text, first) == ";":
            place = first
            continue
        # Before any fault of the parameter's own: under the option the grammar holds no parameter.
        if refuse:
            return SyntaxFault("PARAMETER", first)
        stop = _run(TOKEN, text, first, end)
        if stop in (first, end) or _at(text, stop) != "=":
            return SyntaxFault("PARAMETER_NAME", stop)
        begin = stop + 1
        if begin == end:
            return SyntaxFault("NO_VALUE", begin)
        if _at(text, begin) == '"':
            quoted = _read_quoted(text, begin, end)
            if isinstance(quoted, SyntaxFault):
                return quoted
            value, place = quoted
        else:
            place = _run(TOKEN, text, begin, end)
            if place == begin:
                return SyntaxFault("NO_VALUE", begin)
            value = cut(text, begin, place)
        name = lower(text, first, stop)
        # After the value, so that a fault in it is met first, and before what follows it.
        if weight is not None and name == "q":
            if weight:
                return SyntaxFault("DUPLICATE_PARAMETER", first)
            weight += (begin, place)
            continue
        if name in found:
            return SyntaxFault("DUPLICATE_PARAMETER", first)
        # RFC 9110 section 8.3.2: charset names are matched case-insensitively.
        found[name] = value.lower() if name == "charset" else value


def _read_quoted(text: str, start: int, end: int) -> tuple[str, int] | SyntaxFault:
    """The value of the quoted string that opens at ``start``, and the place after its close."""
    place = start + 1
    # The value is the stretches between the backslashes, each backslash dropped and the character
    # it escapes kept as the first of the next stretch.
    stretches: list[str] = []
    kept = place
    while True:
        place = _run(_QDTEXT, text, place, end)
        if place == end:
            return SyntaxFault("UNCLOSED_QUOTE", start)
        character = _at(text, place)
        if character == '"':
            break
        if character != "\\":
            return SyntaxFault("QUOTED_CHARACTER", place)
        if place + 1 == end or _PAIRED.match(text, place + 1, end) is None:
            return SyntaxFault("QUOTED_PAIR", place)
        stretches.append(cut(text, kept, place))
        kept = place + 1
        place += 2
    if not stretches:
        return cut(text, kept, place), place + 1
    stretches.append(cut(text, kept, place))
    return "".join(stretches), place + 1
