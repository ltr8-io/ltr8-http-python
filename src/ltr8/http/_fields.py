"""
RFC 9110 section 5's grammar of a field, as questions a caller asks of a text apart from any media
type: a ``tchar`` and a ``token``, a field's whitespace, the runs of each, the list rule of section
5.6.1, a ``quoted-string``, the writer of a parameter's value, and a ``field-value``.

Each question of a text takes ``pos`` and ``endpos`` as ``re.Pattern.match`` takes them, and an
index it answers counts code points from the start of the text given. A refusal is a
``FieldSyntaxError``; a question whose name begins ``try_`` or ``is_`` answers in place of one, and
makes no exception. No pattern has a group: each is one class of ASCII characters, run along the
text with ``match(text, pos, endpos)``.
"""

import re
import sys
from typing import NamedTuple

from ._errors import FieldReason, field_error
from ._read import TOKEN, cut, span

_END = sys.maxsize
_TCHARS = frozenset("!#$%&'*+-.^_`|~0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")
_OWS = re.compile(r"[ \t]*")
# RFC 9110 section 5.6.4's qdtext without obs-text, and the character a quoted-pair may escape.
_QDTEXT = re.compile(r"[\t \x21\x23-\x5b\x5d-\x7e]*")
_PAIRED = re.compile(r"[\t \x21-\x7e]")
# What a quoted value may hold, quoted or escaped, and what a field value may: a tab and the
# printable characters of ASCII, the space among them.
_QUOTABLE = re.compile(r"[\t\x20-\x7e]*")
_TOKEN_RUN = re.compile(r"[A-Za-z0-9!#$%&'*+\-.^_`|~]+")
_ESCAPED = re.compile(r'["\\]')
# What ends the step over a list's element: a comma or the quote that opens a quoted string.
_LIST_STOP = re.compile(r'[,"]')


class FieldFault(NamedTuple):
    """Why a text is no quoted string or field value, and where."""

    reason: FieldReason
    at: int


def _char(char: object) -> str:
    if not isinstance(char, str):
        raise TypeError(f"char must be a str, not {type(char).__name__}")
    if str.__len__(char) != 1:
        raise ValueError(f"char must be one character, and is of {str.__len__(char)}")
    return str.__getitem__(char, 0)


def is_tchar(char: str, /) -> bool:
    """
    Whether the one character is RFC 9110 section 5.6.2's ``tchar``: a letter or a digit of ASCII,
    or one of ``! # $ % & ' * + - . ^ _ ` | ~``. It is no class of the host's.

    Raises:
        TypeError: if ``char`` is no ``str``.
        ValueError: if it is not one character.
    """
    return _char(char) in _TCHARS


def is_ows_char(char: str, /) -> bool:
    """
    Whether the one character is a field's whitespace, a space or a tab: the characters of RFC 9110
    section 5.6.3's ``OWS``, ``RWS`` and ``BWS``, and not ``str.isspace``'s.

    Raises:
        TypeError: if ``char`` is no ``str``.
        ValueError: if it is not one character.
    """
    return _char(char) in " \t"


def _run(pattern: re.Pattern[str], text: str, start: int, end: int) -> int:
    found = pattern.match(text, start, end)
    return start if found is None else found.end()


def token_end(text: str, /, pos: int = 0, endpos: int = _END) -> int:
    """
    Where the run of ``tchar`` that begins at ``pos`` ends, no later than ``endpos``: ``pos`` where
    the character there is none. The token is ``text[pos:token_end(text, pos)]`` where that is not
    empty.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    return _run(TOKEN, text, start, end)


def token_start(text: str, /, pos: int = 0, endpos: int = _END) -> int:
    """
    Where the run of ``tchar`` that ends at ``endpos`` begins, no earlier than ``pos``: ``endpos``
    where the character before it is none. It reads from ``endpos`` to the left.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    at = end
    while at > start and str.__getitem__(text, at - 1) in _TCHARS:
        at -= 1
    return at


def ows_end(text: str, /, pos: int = 0, endpos: int = _END) -> int:
    """
    Where the run of spaces and tabs that begins at ``pos`` ends, no later than ``endpos``: the
    step past ``OWS``.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    return _run(_OWS, text, start, end)


def ows_start(text: str, /, pos: int = 0, endpos: int = _END) -> int:
    """
    Where the run of spaces and tabs that ends at ``endpos`` begins, no earlier than ``pos``. It
    reads from ``endpos`` to the left.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    return ows_back(text, start, end)


def ows_back(text: str, start: int, end: int) -> int:
    """Where the spaces and tabs that end at ``end`` begin, no earlier than ``start``."""
    at = end
    while at > start and str.__getitem__(text, at - 1) in " \t":
        at -= 1
    return at


def is_token(text: str, /, pos: int = 0, endpos: int = _END) -> bool:
    """
    Whether the text, or the range of it, is RFC 9110 section 5.6.2's ``token``: one or more
    ``tchar``. It is not RFC 9651's Token.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    return end > start and _run(TOKEN, text, start, end) == end


def is_field_name(text: str, /, pos: int = 0, endpos: int = _END) -> bool:
    """
    Whether the text, or the range of it, is a field name, RFC 9110 section 5.1's ``token``. A
    field name compares without ASCII case, which this does not judge.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    return is_token(text, pos, endpos)


def list_element_start(text: str, /, pos: int = 0, endpos: int = _END) -> int:
    """
    Where the next element of a list begins, at or after ``pos``, no later than ``endpos``: RFC
    9110 section 5.6.1's list, read as section 5.6.1.2 has a recipient read it. The commas, the
    whitespace beside them and the empty elements between them are stepped over; ``endpos`` where no
    element is left. Whitespace at the list's start that no comma follows is the element's. With
    ``list_element_end``, a caller walks a list's elements in place::

        start = list_element_start(text)
        while start < len(text):
            end = list_element_end(text, start)
            ...  # the element is text[start:end], not empty
            start = list_element_start(text, end)

    It is RFC 9110's list and not RFC 9651's List, for a field whose elements are tokens,
    parameters and quoted strings, as ``Accept``'s are.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    return element_start(text, start, end)


def element_start(text: str, start: int, end: int) -> int:
    """``list_element_start`` of a range already held to the text."""
    at = start
    after_comma = False
    while True:
        following = _run(_OWS, text, at, end)
        if following < end and str.__getitem__(text, following) == ",":
            at = following + 1
            after_comma = True
        else:
            # After a comma the whitespace is the rule's; at the list's start it is the element's.
            return following if after_comma or following == at else at


def list_element_end(text: str, /, pos: int = 0, endpos: int = _END) -> int:
    """
    Where the element of a list that begins at ``pos`` ends, no later than ``endpos``: before the
    whitespace before the first comma outside a quoted string, or ``endpos`` where no comma follows.
    A ``"`` opens a quoted string wherever it stands outside one; within it a ``\\`` takes the
    character after it, and a comma separates nothing. A quoted string is stepped over and not
    judged, and one never closed runs to ``endpos``.

    Raises:
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    start, end = span(text, pos, endpos)
    return element_end(text, start, end)


def element_end(text: str, start: int, end: int) -> int:
    """``list_element_end`` of a range already held to the text."""
    at = start
    while True:
        found = _LIST_STOP.search(text, at, end)
        if found is None:
            return end
        at = found.start()
        if str.__getitem__(text, at) == ",":
            return ows_back(text, start, at)
        closed = _quoted_end(text, at, end)
        if closed < 0:
            return end
        at = closed


def _quoted_end(text: str, opening: int, end: int) -> int:
    """The place after the ``"`` that closes the one at ``opening``, stepping over each escape."""
    at = opening + 1
    while at < end:
        character = str.__getitem__(text, at)
        if character == '"':
            return at + 1
        at += 2 if character == "\\" and at + 1 < end else 1
    return -1


def _quoted(text: str, start: int, end: int) -> tuple[str, int] | FieldFault:
    """What the quoted string that opens at ``start`` quotes, and the place after its close."""
    if start == end or str.__getitem__(text, start) != '"':
        return FieldFault("NO_OPENING_QUOTE", start)
    at = start + 1
    stretches: list[str] = []
    kept = at
    while True:
        at = _run(_QDTEXT, text, at, end)
        if at == end:
            return FieldFault("UNCLOSED_QUOTE", start)
        character = str.__getitem__(text, at)
        if character == '"':
            break
        if character != "\\":
            return FieldFault("QUOTED_CHARACTER", at)
        if at + 1 == end or _PAIRED.match(text, at + 1, end) is None:
            return FieldFault("QUOTED_PAIR", at)
        stretches.append(cut(text, kept, at))
        kept = at + 1
        at += 2
    stretches.append(cut(text, kept, at))
    return "".join(stretches), at + 1


def _quoted_string(text: str, pos: int, endpos: int) -> str | FieldFault:
    start, end = span(text, pos, endpos)
    found = _quoted(text, start, end)
    if isinstance(found, FieldFault):
        return found
    value, after = found
    if after != end:
        return FieldFault("AFTER_CLOSING_QUOTE", after)
    return value


def parse_quoted_string(text: str, /, pos: int = 0, endpos: int = _END) -> str:
    """
    The text that the whole of the text, or the range of it, quotes as RFC 9110 section 5.6.4's
    ``quoted-string``: the characters between the quotes, each ``quoted-pair`` read as the character
    after its ``\\``. ``obs-text`` is refused, as every character beyond ASCII is.

    Raises:
        FieldSyntaxError: with the first fault from the left: ``NO_OPENING_QUOTE``,
            ``UNCLOSED_QUOTE``, ``QUOTED_PAIR``, ``QUOTED_CHARACTER`` or ``AFTER_CLOSING_QUOTE``.
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    found = _quoted_string(text, pos, endpos)
    if isinstance(found, FieldFault):
        raise field_error(found.reason, found.at)
    return found


def try_parse_quoted_string(text: str, /, pos: int = 0, endpos: int = _END) -> str | None:
    """As ``parse_quoted_string``, with None in place of a refusal. A wrong type raises."""
    found = _quoted_string(text, pos, endpos)
    return None if isinstance(found, FieldFault) else found


def is_quoted_string(text: str, /, pos: int = 0, endpos: int = _END) -> bool:
    """Whether ``parse_quoted_string`` reads the text, and does not refuse it."""
    return not isinstance(_quoted_string(text, pos, endpos), FieldFault)


def token_or_quoted_string(value: str, /) -> str:
    """
    The value as RFC 9110 section 5.6.6 writes a parameter's value: itself where it is a ``token``,
    and otherwise ``"``, the value with a ``\\`` before each ``"`` and ``\\``, and ``"``. The empty
    value is ``""``.

    Raises:
        FieldSyntaxError: ``QUOTED_CHARACTER`` at the first character of the value that no quoted
            string can hold, quoted or escaped: a control other than a tab, DEL, or a character
            beyond ASCII.
        TypeError: if the value is no ``str``.
    """
    if not isinstance(value, str):
        raise TypeError(f"the value must be a str, not {type(value).__name__}")
    size = str.__len__(value)
    held = _run(_QUOTABLE, value, 0, size)
    if held != size:
        raise field_error("QUOTED_CHARACTER", held)
    plain = cut(value, 0, size)
    if _TOKEN_RUN.fullmatch(plain) is not None:
        return plain
    return '"' + _ESCAPED.sub(lambda match: "\\" + match[0], plain) + '"'


def _field_value(text: str, pos: int, endpos: int) -> str | FieldFault:
    start, end = span(text, pos, endpos)
    if start < end and str.__getitem__(text, start) in " \t":
        return FieldFault("LEADING_WHITESPACE", start)
    stop = _run(_QUOTABLE, text, start, end)
    if stop < end:
        character = str.__getitem__(text, stop)
        if character in "\r\n\x00":
            return FieldFault("CR_LF_OR_NUL", stop)
        if character < " " or character == "\x7f":
            return FieldFault("CONTROL", stop)
        return FieldFault("BEYOND_ASCII", stop)
    trimmed = ows_back(text, start, end)
    if trimmed < end:
        return FieldFault("TRAILING_WHITESPACE", trimmed)
    return cut(text, start, end)


def parse_field_value(text: str, /, pos: int = 0, endpos: int = _END) -> str:
    """
    The text, or the range of it, as it is given, a plain ``str``, where it is RFC 9110 section
    5.5's ``field-value``: visible ASCII characters with spaces and tabs between them and none at
    either end. It may be empty. Every control but a tab is refused, and so is ``obs-text``.

    Raises:
        FieldSyntaxError: with the first fault from the left: whitespace that begins it,
            ``LEADING_WHITESPACE``; then each character in turn, ``CR_LF_OR_NUL``, ``CONTROL`` or
            ``BEYOND_ASCII``; then whitespace that ends it, ``TRAILING_WHITESPACE``.
        TypeError: if the text is no ``str`` or an index is no ``int``.
    """
    found = _field_value(text, pos, endpos)
    if isinstance(found, FieldFault):
        raise field_error(found.reason, found.at)
    return found


def try_parse_field_value(text: str, /, pos: int = 0, endpos: int = _END) -> str | None:
    """As ``parse_field_value``, with None in place of a refusal. A wrong type raises."""
    found = _field_value(text, pos, endpos)
    return None if isinstance(found, FieldFault) else found


def is_field_value(text: str, /, pos: int = 0, endpos: int = _END) -> bool:
    """Whether ``parse_field_value`` reads the text, and does not refuse it."""
    return not isinstance(_field_value(text, pos, endpos), FieldFault)
