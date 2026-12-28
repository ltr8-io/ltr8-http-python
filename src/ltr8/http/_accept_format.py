"""
The format of an ``Accept`` field: one immutable object that reads a field, or a media range
alone, and writes one, under a bound on the length. The read answers a fault and raises nothing;
this module turns a fault into what the format's refusal answers, raised outside any ``except``.
"""

import sys
from functools import partial
from typing import Any, ClassVar, Protocol, cast, final

from ltr8.unicode_units import code_point_length

from ._accept import Accept, AcceptFault, Found, MediaRange, read_field, read_range
from ._errors import AcceptConstraint, AcceptReason, accept_constraint_error, accept_syntax_error
from ._format import lengths, refusal
from ._read import MAX_LENGTH, LengthFault, cut, length_fault, span

_END = sys.maxsize


@final
class AcceptFormat:
    """
    Reads the value of an ``Accept`` field, RFC 9110 section 12.5.1, or a media range alone, and
    writes one, under a bound on the length. It is immutable, holds nothing of a read, and may be
    shared between threads as freely as the refusals it is made with; the library's may.

    A read takes a ``str``, and ``pos`` and ``endpos`` as ``re.Pattern.match`` takes them. An index
    counts code points from the start of the text given. The length of the range, in code points,
    is judged first, the least before the most; then the field's elements, by RFC 9110's list rule,
    from the left, the first refused deciding; and within one, the ``/``, the type, the subtype,
    each parameter from the left, and last the weight. A field of no element, the empty text among
    them, is an ``Accept`` of no range. A refused read raises what the format's ``read_refusal``
    answers; a read whose name begins ``try_`` answers None, and ``is_valid`` a ``bool``, and
    neither calls a refusal.

    A write answers the canonical text of a value, which a read of this format reads back to an
    equal one, judged by its length alone, counted and not made; or the text as given, judged as a
    read of it is. The canonical text of a field may be longer than the text read, by a space after
    each comma, so a field this format reads may be one it does not write: ``is_writable`` says.

    Args:
        max_length: The most code points of a text, 1 to 8,192: 1,024 where it is not given.
        min_length: The fewest, 0 to the ``max_length`` in force: 0 where it is not given.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` among them, or a refusal lacks a
            method it must have.
        ValueError: if the bounds admit nothing: ``max_length`` 0, below 0 or above 8,192, or
            ``min_length`` below 0 or above the ``max_length`` in force.
    """

    class ReadRefusal(Protocol):
        """
        What a read of an ``AcceptFormat`` raises for a text it refuses: each method answers the
        exception, and the format raises it, called by position and only where a read refuses.
        Each is handed the very ``str`` the read was given and the range read, then the format,
        then why. Nothing handed is to be kept past the call.
        """

        def syntax(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "AcceptFormat",
            reason: AcceptReason,
            index: int,
            /,
        ) -> Exception:
            """The exception for a range that is no field or no media range: the reason and its
            index into ``text``, not into the range."""
            ...

        def length(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "AcceptFormat",
            constraint: AcceptConstraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a range of a length the format refuses: ``'MIN_LENGTH'`` or
            ``'MAX_LENGTH'``, the range's code points, counted only for the refusal, and the
            bound in force."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of an ``AcceptFormat`` raises in place of a text it refuses, called by
        position and only where a write refuses. ``syntax`` is handed the caller's own ``str`` of
        ``write_str``; ``length`` is handed no text, only the count and the bound.
        """

        def syntax(
            self, text: str, fmt: "AcceptFormat", reason: AcceptReason, index: int, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses."""
            ...

        def length(
            self, fmt: "AcceptFormat", constraint: AcceptConstraint, count: int, bound: int, /
        ) -> Exception:
            """The exception for a write whose text is of a length the format refuses: the code
            points the text is of, of a value counted and not made, and the bound."""
            ...

    STANDARD: ClassVar["AcceptFormat"]
    """No option: RFC 9110's reading, 1,024 code points at most, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: an ``AcceptSyntaxError`` or an ``AcceptConstraintError``,
    holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: an ``AcceptSyntaxError`` or an
    ``AcceptConstraintError``, holding nothing of the value."""

    __slots__ = ("_least", "_most", "_read_refusal", "_write_refusal")

    _most: int
    _least: int
    _read_refusal: ReadRefusal
    _write_refusal: WriteRefusal

    def __init_subclass__(cls, **kwargs: object) -> None:
        raise TypeError("an AcceptFormat cannot be subclassed")

    def __init__(
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        least, most = lengths(max_length, min_length)
        reading = _READ if read_refusal is None else read_refusal
        writing = _WRITE if write_refusal is None else write_refusal
        refusal("read_refusal", reading, ("syntax", "length"))
        refusal("write_refusal", writing, ("syntax", "length"))
        setting = object.__setattr__
        setting(self, "_most", most)
        setting(self, "_least", least)
        setting(self, "_read_refusal", reading)
        setting(self, "_write_refusal", writing)

    @property
    def max_length(self) -> int:
        """The most code points of a text in force: what was given, or 1,024."""
        return self._most

    @property
    def min_length(self) -> int:
        """The fewest code points of a text in force: what was given, or 0."""
        return self._least

    # The reads.

    def read(self, text: str, /, pos: int = 0, endpos: int = _END) -> Accept:
        """
        The ``Accept`` that the text, or the range of it, is: its media ranges in order, each
        element of the list read as a media range. A field of no element is an ``Accept`` of no
        range.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default an
                ``AcceptSyntaxError`` or an ``AcceptConstraintError``.
            TypeError: if the text is no ``str`` or an index is no ``int``.
        """
        found, start, end = self._field(text, pos, endpos)
        if isinstance(found, list):
            return Accept._made(found)
        raise self._refused(text, start, end, found)

    def try_read(self, text: str, /, pos: int = 0, endpos: int = _END) -> Accept | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found, _, _ = self._field(text, pos, endpos)
        return Accept._made(found) if isinstance(found, list) else None

    def read_media_range(self, text: str, /, pos: int = 0, endpos: int = _END) -> MediaRange:
        """
        The media range that the whole text, or the range of it, is: one element alone, with no
        comma and no whitespace around it.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is no ``str`` or an index is no ``int``.
        """
        found, start, end = self._range(text, pos, endpos)
        if isinstance(found, Found):
            return MediaRange._made(found)
        raise self._refused(text, start, end, found)

    def try_read_media_range(
        self, text: str, /, pos: int = 0, endpos: int = _END
    ) -> MediaRange | None:
        """As ``read_media_range``, with None in place of a refusal. A wrong type raises."""
        found, _, _ = self._range(text, pos, endpos)
        return MediaRange._made(found) if isinstance(found, Found) else None

    def read_str(self, text: str, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The text, or the range of it, as it was given, a plain ``str``, judged as ``read`` judges
        it. It is not the canonical text.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is no ``str`` or an index is no ``int``.
        """
        found, start, end = self._field(text, pos, endpos)
        if isinstance(found, list):
            return cut(text, start, end)
        raise self._refused(text, start, end, found)

    def try_read_str(self, text: str, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        found, start, end = self._field(text, pos, endpos)
        return cut(text, start, end) if isinstance(found, list) else None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether ``read`` of the text, or the range of it, would answer, and not refuse it."""
        return isinstance(self._field(text, pos, endpos)[0], list)

    def is_valid_media_range(self, text: str, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether ``read_media_range`` of the text, or the range of it, would answer."""
        return isinstance(self._range(text, pos, endpos)[0], Found)

    # The writes.

    def write(self, accept: Accept, /) -> str:
        """
        The canonical text of the field, ``str(accept)``: each range's canonical text, joined by
        ``", "``, and the empty text of no range. It is judged by its length alone, counted and
        not made.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``length``, handed no text.
            TypeError: if ``accept`` is no ``Accept``.
        """
        if type(accept) is not Accept:
            raise TypeError(f"an Accept is wanted, not a {type(accept).__name__}")
        self._within(accept._length())
        return str(accept)

    def is_writable(self, accept: Accept, /) -> bool:
        """Whether ``write`` writes the field, and does not refuse it."""
        if type(accept) is not Accept:
            raise TypeError(f"an Accept is wanted, not a {type(accept).__name__}")
        return self._broken(accept._length()) is None

    def write_media_range(self, media_range: MediaRange, /) -> str:
        """
        The canonical text of the range, ``str(media_range)``, judged by its length alone.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``length``, handed no text.
            TypeError: if ``media_range`` is no ``MediaRange``.
        """
        if type(media_range) is not MediaRange:
            raise TypeError(f"a MediaRange is wanted, not a {type(media_range).__name__}")
        self._within(media_range._length())
        return str(media_range)

    def is_writable_media_range(self, media_range: MediaRange, /) -> bool:
        """Whether ``write_media_range`` writes the range, and does not refuse it."""
        if type(media_range) is not MediaRange:
            raise TypeError(f"a MediaRange is wanted, not a {type(media_range).__name__}")
        return self._broken(media_range._length()) is None

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse the
                text, for the same reason at the same index: its ``syntax``, handed the text
                itself, or its ``length``, handed the count and the bound and no text.
            TypeError: if the text is no ``str``.
        """
        found, start, end = self._field(text, 0, _END)
        if isinstance(found, list):
            return cut(text, start, end)
        if isinstance(found, AcceptFault):
            raise self._write_refusal.syntax(text, self, found.reason, found.at)
        count = code_point_length(text, 0, end)
        constraint = cast(AcceptConstraint, found.constraint)
        raise self._write_refusal.length(self, constraint, count, found.bound)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it whole."""
        return self.is_valid(text)

    # What the reads and the writes share.

    def _field(
        self, text: str, pos: int, endpos: int
    ) -> tuple[list[Found] | AcceptFault | LengthFault, int, int]:
        """The one judgement behind every read of a field and the write of a text."""
        start, end = span(text, pos, endpos)
        long = length_fault(text, start, end, self._least, self._most)
        return (read_field(text, start, end) if long is None else long), start, end

    def _range(
        self, text: str, pos: int, endpos: int
    ) -> tuple[Found | AcceptFault | LengthFault, int, int]:
        """The judgement behind every read of a media range alone."""
        start, end = span(text, pos, endpos)
        long = length_fault(text, start, end, self._least, self._most)
        return (read_range(text, start, end) if long is None else long), start, end

    def _broken(self, count: int) -> LengthFault | None:
        if count < self._least:
            return LengthFault("MIN_LENGTH", self._least)
        if count > self._most:
            return LengthFault("MAX_LENGTH", self._most)
        return None

    def _within(self, count: int) -> None:
        broken = self._broken(count)
        if broken is not None:
            constraint = cast(AcceptConstraint, broken.constraint)
            raise self._write_refusal.length(self, constraint, count, broken.bound)

    def _refused(
        self, text: str, start: int, end: int, fault: AcceptFault | LengthFault
    ) -> Exception:
        if isinstance(fault, AcceptFault):
            return self._read_refusal.syntax(text, start, end, self, fault.reason, fault.at)
        # Counted only now, for the refusal.
        count = code_point_length(text, start, end)
        constraint = cast(AcceptConstraint, fault.constraint)
        return self._read_refusal.length(text, start, end, self, constraint, count, fault.bound)

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._most != MAX_LENGTH:
            given["max_length"] = self._most
        if self._least != 0:
            given["min_length"] = self._least
        if self._read_refusal is not _READ:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not _WRITE:
            given["write_refusal"] = self._write_refusal
        return given

    def _key(self) -> tuple[object, ...]:
        return (self._most, self._least, self._read_refusal, self._write_refusal)

    def __eq__(self, other: object) -> bool:
        # No class derives from this one, and ``isinstance`` would ask ``other.__class__``.
        if type(other) is not AcceptFormat:
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((AcceptFormat, *self._key()))

    def __repr__(self) -> str:
        shown = ", ".join(f"{name}={option!r}" for name, option in self._given().items())
        return f"AcceptFormat({shown})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an AcceptFormat does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an AcceptFormat does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(AcceptFormat, **self._given()), ()


class _LibraryReadRefusal:
    """The library's refusal of a read, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: AcceptFormat,
        reason: AcceptReason,
        index: int,
        /,
    ) -> Exception:
        return accept_syntax_error(reason, index)

    def length(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: AcceptFormat,
        constraint: AcceptConstraint,
        count: int,
        bound: int,
        /,
    ) -> Exception:
        return accept_constraint_error(constraint, bound, count)

    def __repr__(self) -> str:
        return "AcceptFormat.DEFAULT_READ_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (AcceptFormat, "DEFAULT_READ_REFUSAL")


class _LibraryWriteRefusal:
    """The library's refusal of a write, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(
        self, text: str, fmt: AcceptFormat, reason: AcceptReason, index: int, /
    ) -> Exception:
        return accept_syntax_error(reason, index)

    def length(
        self, fmt: AcceptFormat, constraint: AcceptConstraint, count: int, bound: int, /
    ) -> Exception:
        return accept_constraint_error(constraint, bound, count)

    def __repr__(self) -> str:
        return "AcceptFormat.DEFAULT_WRITE_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (AcceptFormat, "DEFAULT_WRITE_REFUSAL")


_READ = _LibraryReadRefusal()
_WRITE = _LibraryWriteRefusal()
AcceptFormat.DEFAULT_READ_REFUSAL = _READ
AcceptFormat.DEFAULT_WRITE_REFUSAL = _WRITE
AcceptFormat.STANDARD = AcceptFormat()
