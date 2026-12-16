"""
The read of a media type's text: the range, the length, the order the contract judges in, and the
refusal. It answers the parts of the media type; nothing here makes one.

No pattern has a group, so none has a way back to keep or a possessive group that CPython 3.11.0 to
3.11.4 mishandles: each is one class of characters, run along the text with ``match(text, pos,
endpos)``. The loop over the parameters is Python's, and takes a step for each, and each step
reads a run in C.
"""

import re
import sys
from operator import index
from typing import NamedTuple

from ltr8.unicode_units import is_longer_than_code_points, is_shorter_than_code_points

from ._errors import Constraint, MediaTypeConstraintError, MediaTypeSyntaxError, Reason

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

_Parts = tuple[str, str, dict[str, str]]


class Limits(NamedTuple):
    """The length a read admits, in code points. They are already admitted."""

    least: int
    most: int


def span(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """
    The range of ``text`` that ``pos`` and ``endpos`` give, each held to the text as ``re`` holds
    it. Where ``endpos`` is before ``pos`` the range is empty, at ``pos``.
    """
    if not isinstance(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    # By ``str``'s own method, which a subclass cannot override.
    size = str.__len__(text)
    start = min(max(index(pos), 0), size)
    return start, max(min(index(endpos), size), start)


def read(text: str, limits: Limits, pos: int = 0, endpos: int = sys.maxsize) -> _Parts:
    """The type, the subtype and the parameters of the media type that the range is."""
    start, end = span(text, pos, endpos)
    _judge_length(text, start, end, limits)
    slash = str.find(text, "/", start, end)
    if slash < 0:
        raise _syntax("NO_SLASH", None)
    sub = slash + 1
    sub_end = _end_of_subtype(text, sub, end)
    # A range is a media range before its characters are judged: ``*`` is no character of a name.
    if slash == start + 1 and _at(text, start) == "*":
        raise _syntax("MEDIA_RANGE", start)
    if sub_end == sub + 1 and _at(text, sub) == "*":
        raise _syntax("MEDIA_RANGE", sub)
    _judge_name(text, start, slash, "TYPE_LENGTH", "TYPE_CHARACTER")
    _judge_name(text, sub, sub_end, "SUBTYPE_LENGTH", "SUBTYPE_CHARACTER")
    parameters = _read_parameters(text, sub_end, end)
    return (
        _lower(text, start, slash),
        _lower(text, sub, sub_end),
        {name: parameters[name] for name in sorted(parameters)},
    )


def is_name(text: str) -> bool:
    """Whether the whole text is a ``restricted-name``."""
    if not isinstance(text, str):
        raise TypeError(f"the text must be a str, not {type(text).__name__}")
    return NAME.fullmatch(text) is not None


def _run(pattern: re.Pattern[str], text: str, start: int, end: int) -> int:
    """Where the run of characters that the pattern admits ends. The patterns may run empty."""
    run = pattern.match(text, start, end)
    if run is None:
        raise AssertionError("a run that may be empty did not match")
    return run.end()


def _at(text: str, position: int) -> str:
    # By ``str``'s own method, which a subclass cannot override.
    return str.__getitem__(text, position)


def _cut(text: str, start: int, end: int) -> str:
    """The range as a plain ``str``."""
    return str.__getitem__(text, slice(start, end))


def _lower(text: str, start: int, end: int) -> str:
    # The range is ASCII, judged already, so that lower case is ASCII's and no other script's.
    return str.lower(_cut(text, start, end))


def _end_of_subtype(text: str, start: int, end: int) -> int:
    found = _SUBTYPE_END.search(text, start, end)
    return end if found is None else found.start()


def _judge_name(text: str, start: int, end: int, length: Reason, character: Reason) -> None:
    if end - start < 1 or end - start > NAME_LENGTH:
        raise _syntax(length, start)
    run = _NAME_RUN.match(text, start, end)
    stop = start if run is None else run.end()
    if stop != end:
        raise _syntax(character, stop)


def _read_parameters(text: str, start: int, end: int) -> dict[str, str]:
    """Each parameter's name, in lower case, and its value, from ``start`` to ``end``."""
    found: dict[str, str] = {}
    place = start
    while True:
        after = _run(_OWS, text, place, end)
        if after == end:
            if after > place:
                raise _syntax("TRAILING_WHITESPACE", place)
            return found
        if _at(text, after) != ";":
            raise _syntax("SEPARATOR", after)
        first = _run(_OWS, text, after + 1, end)
        if first == end:
            return found
        if _at(text, first) == ";":
            place = first
            continue
        stop = _run(TOKEN, text, first, end)
        if stop in (first, end) or _at(text, stop) != "=":
            raise _syntax("PARAMETER_NAME", stop)
        begin = stop + 1
        if begin == end:
            raise _syntax("NO_VALUE", begin)
        if _at(text, begin) == '"':
            value, place = _read_quoted(text, begin, end)
        else:
            place = _run(TOKEN, text, begin, end)
            if place == begin:
                raise _syntax("NO_VALUE", begin)
            value = _cut(text, begin, place)
        name = _lower(text, first, stop)
        # After the value, so that a fault in it is met first, and before what follows it.
        if name in found:
            raise _syntax("DUPLICATE_PARAMETER", first)
        # RFC 9110 section 8.3.2: charset names are matched case-insensitively.
        found[name] = value.lower() if name == "charset" else value


def _read_quoted(text: str, start: int, end: int) -> tuple[str, int]:
    """The value of the quoted string that opens at ``start``, and the place after its close."""
    place = start + 1
    # The value is the stretches between the backslashes, each backslash dropped and the character
    # it escapes kept as the first of the next stretch.
    stretches: list[str] = []
    kept = place
    while True:
        place = _run(_QDTEXT, text, place, end)
        if place == end:
            raise _syntax("UNCLOSED_QUOTE", start)
        character = _at(text, place)
        if character == '"':
            break
        if character != "\\":
            raise _syntax("QUOTED_CHARACTER", place)
        if place + 1 == end or _PAIRED.match(text, place + 1, end) is None:
            raise _syntax("QUOTED_PAIR", place)
        stretches.append(_cut(text, kept, place))
        kept = place + 1
        place += 2
    if not stretches:
        return _cut(text, kept, place), place + 1
    stretches.append(_cut(text, kept, place))
    return "".join(stretches), place + 1


def _judge_length(text: str, start: int, end: int, limits: Limits) -> None:
    # The least is judged first, and before any character of the text is looked at.
    # The length is the range's code points, a lone surrogate one, by ltr8-unicode-units.
    if is_shorter_than_code_points(text, limits.least, start, end):
        raise _constraint("MIN_LENGTH", limits.least)
    if is_longer_than_code_points(text, limits.most, start, end):
        raise _constraint("MAX_LENGTH", limits.most)


def _syntax(reason: Reason, at: int | None) -> MediaTypeSyntaxError:
    # Raised where it is made and held by no name, so that the error, its traceback and the frame
    # are no cycle that waits for the collector.
    return MediaTypeSyntaxError(_MESSAGES[reason].format(at), reason, at)


_MESSAGES: dict[Reason, str] = {
    "NO_SLASH": "the text holds no '/'",
    "MEDIA_RANGE": "the '*' at index {0} makes a media range, which is no media type",
    "TYPE_LENGTH": "the type, from index {0}, is empty or of more than 127 characters",
    "TYPE_CHARACTER": "the character at index {0} is not one that a type admits there",
    "SUBTYPE_LENGTH": "the subtype, from index {0}, is empty or of more than 127 characters",
    "SUBTYPE_CHARACTER": "the character at index {0} is not one that a subtype admits there",
    "TRAILING_WHITESPACE": "the text ends in whitespace, from index {0}, after no ';'",
    "SEPARATOR": "the character at index {0} is neither ';' nor the end of the text",
    "PARAMETER_NAME": "the parameter is not a name and '=', and index {0} is where they end",
    "UNCLOSED_QUOTE": "the quoted value that opens at index {0} is never closed",
    "QUOTED_PAIR": "the '\\' at index {0} is not followed by a tab, a space or a visible character",
    "QUOTED_CHARACTER": "the character at index {0} is not one that a quoted value holds",
    "NO_VALUE": "index {0} is where a quoted value or a token character is missing after the '='",
    "DUPLICATE_PARAMETER": "the parameter at index {0} repeats the name of an earlier one",
}


def _constraint(name: Constraint, limit: int) -> MediaTypeConstraintError:
    if name == "MIN_LENGTH":
        message = f"the text is of fewer code points than min_length {limit}"
    else:
        message = f"the text is of more code points than max_length {limit}"
    return MediaTypeConstraintError(message, name, limit)
