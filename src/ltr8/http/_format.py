"""
The format of a media type: one immutable object that reads a text as a media type and writes one,
under one set of options. The read answers a fault and raises nothing; this module turns a fault
into what the format's refusal answers, raised outside any ``except`` block.
"""

import sys
from collections.abc import Callable, Iterable
from functools import partial
from operator import index
from typing import Any, ClassVar, Protocol, TypeVar, cast, final

from ltr8.unicode_units import code_point_length

from ._errors import Constraint, Reason, constraint_error, syntax_error
from ._media_type import MediaType, written_length
from ._read import (
    MAX_LENGTH,
    UPPER_BOUND,
    LengthFault,
    Parts,
    SyntaxFault,
    cut,
    is_name,
    is_str,
    length_fault,
    lower,
    parts_of,
    slash_of,
    span,
    subtype_end,
)

T = TypeVar("T")

_END = sys.maxsize


def whole(name: str, given: object, upper: int) -> int | None:
    """An option of a length as a plain ``int``, or None where it is unset."""
    if given is None:
        return None
    # A bool is an int in Python, and no number of code points. The type is asked of the object's
    # own type, since ``isinstance`` asks its ``__class__``, which may claim another.
    kind = type(given)
    if not issubclass(kind, int) or issubclass(kind, bool):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    # A plain int, made before it is compared: an ``int`` subclass may compare as it likes, and an
    # ``IntEnum`` would otherwise be shown and pickled as itself.
    number = int.__index__(cast(int, given))
    if number < 0:
        raise ValueError(f"{name} is below 0")
    if number > upper:
        raise ValueError(f"{name} is above {upper}, the upper bound")
    return number


def lengths(max_length: object, min_length: object) -> tuple[int, int]:
    """The least and the most a format admits, each at its value where it is unset."""
    most = whole("max_length", max_length, UPPER_BOUND)
    if most == 0:
        raise ValueError("max_length is 0, and admits nothing")
    least = whole("min_length", min_length, UPPER_BOUND)
    ceiling = MAX_LENGTH if most is None else most
    if least is not None and least > ceiling:
        raise ValueError("min_length is above max_length, set or by default")
    return (0 if least is None else least), ceiling


def refusal(name: str, given: object, methods: tuple[str, ...]) -> None:
    """Refuses a refusal object that lacks a method its protocol names."""
    for method in methods:
        if not callable(getattr(given, method, None)):
            raise TypeError(f"{name} has no method {method}, which a refusal answers")


def _names(option: str, given: object) -> frozenset[str] | None:
    if given is None:
        return None
    # Of the type, and not ``isinstance``, which asks an object's ``__class__``.
    if issubclass(type(given), str | bytes | bytearray | memoryview):
        raise TypeError(
            f"{option} must be an iterable of str, and a {type(given).__name__} is not read as one"
        )
    if not issubclass(type(given), Iterable):
        raise TypeError(f"{option} must be an iterable of str, not {type(given).__name__}")
    names: set[str] = set()
    for position, name in enumerate(cast(Iterable[object], given)):
        if not is_str(name):
            raise TypeError(f"{option}[{position}] must be a str, not {type(name).__name__}")
        # A plain str first, by ``str``'s own ``__str__``, so that no method of a subclass is run,
        # its ``__eq__`` and ``__hash__`` among them, and none is held.
        plain = str.__str__(name)
        if not is_name(plain):
            raise ValueError(f"{option}[{position}] is not a restricted-name")
        if option == "suffixes" and "+" in plain:
            raise ValueError(f"{option}[{position}] holds a '+'")
        # A name is ASCII, judged above, so that its lower case is ASCII's.
        names.add(str.lower(plain))
    if not names:
        raise ValueError(f"{option} is empty, and admits nothing")
    return frozenset(names)


def made(answer: T) -> T:
    """What a value function answered, which is not None."""
    if answer is None:
        raise TypeError("the value function answered None, which no read answers")
    return answer


@final
class MediaTypeFormat:
    """
    Reads a media type, RFC 9110 section 8.3.1 with the names of RFC 6838 section 4.2, and writes
    one, under one set of options. It is immutable, holds nothing of a read, and may be shared
    between threads as freely as the refusals it is made with; the library's may.

    A read takes a ``str``, and ``pos`` and ``endpos``, as ``re.Pattern.match`` takes them, to read
    a part of a larger one: below 0 is 0, past the end is the end, and nothing outside the range is
    copied. An index counts code points from the start of the text given. The length of the range,
    in code points, a lone surrogate one, is judged first, the least before the most and before
    any character is read; then the grammar, in the order the contract gives its reasons, under
    ``refuse_parameters`` with no parameter in it; then the options on the media type, in the order
    ``types``, ``suffixes``. A refused read raises what the format's ``read_refusal`` answers. A
    read whose name begins ``try_`` answers None in place of refusing, and ``is_valid`` a
    ``bool``; neither calls a refusal or makes an exception.

    A write answers the text that a read of this format reads back to an equal value: of a
    ``MediaType`` its canonical text, ``str(media_type)``, and of a text or of the parts a value
    function is handed, the text as given. It refuses where that read would refuse the text, through
    the format's ``write_refusal``.

    So a media type this format reads is one it writes, for every option but the bound on the
    length: the canonical text may be shorter than ``min_length``, though the text read was within
    it, and ``is_writable`` answers False of it. The canonical text is never longer than
    the text read. ``read_str`` and ``write_str`` go both ways always.

    Args:
        max_length: The most code points of a text, 1 to 8,192: 1,024 where it is not given.
        min_length: The fewest, 0 to the ``max_length`` in force: 0 where it is not given.
        refuse_parameters: True to admit only a media type of no parameter, and to refuse one
            with a parameter as its syntax, for ``'PARAMETER'`` at the parameter's first
            character; an empty parameter, as of ``text/plain;``, is none. False, or None, admits
            parameters, as the standard does.
        types: The type names to admit, each a ``restricted-name``, compared without ASCII case:
            any iterable of ``str`` but a ``str``, or None to admit every type.
        suffixes: The structured syntax suffixes to admit, each a ``restricted-name`` without a
            ``+``: a subtype that is one of them, or ends in ``+`` and one of them. None admits
            every subtype.
        read_refusal: What a refused read raises: ``DEFAULT_READ_REFUSAL`` where it is not given.
        write_refusal: What a refused write raises: ``DEFAULT_WRITE_REFUSAL`` where it is not
            given.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` for a length among them, or a
            refusal lacks a method it must have.
        ValueError: if the options admit nothing: ``max_length`` 0, below 0 or above 8,192,
            ``min_length`` below 0 or above the ``max_length`` in force, ``types`` or ``suffixes``
            empty or naming what is no ``restricted-name``, or a name of ``suffixes`` that holds a
            ``+``.
    """

    class ReadRefusal(Protocol):
        """
        What a read of a ``MediaTypeFormat`` raises in place of a value for a text it refuses:
        each method answers the exception, and the format raises it. It is called only where a
        read refuses, never by a quiet read or ``is_valid``, and by position. Each method is handed
        the very ``str`` the read was given, the same reference, and the range read, then the
        format that refused, whose options it may read back, then why. Nothing handed is to be kept
        past the call.
        """

        def syntax(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "MediaTypeFormat",
            reason: Reason,
            index: int | None,
            /,
        ) -> Exception:
            """The exception for a range that is no media type: the reason and its index into
            ``text``, not into the range, or None for ``NO_SLASH``, which names no position."""
            ...

        def length(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "MediaTypeFormat",
            constraint: Constraint,
            count: int,
            bound: int,
            /,
        ) -> Exception:
            """The exception for a range of a length the format refuses, judged before anything
            else of it: ``'MIN_LENGTH'`` or ``'MAX_LENGTH'``, the range's code points, counted only
            for the refusal, and the bound in force."""
            ...

        def constraint(  # noqa: PLR0913, PLR0917 -- what was read, the format, and why
            self,
            text: str,
            pos: int,
            endpos: int,
            fmt: "MediaTypeFormat",
            constraint: Constraint,
            slash: int,
            subtype_end: int,
            /,
        ) -> Exception:
            """The exception for a media type the options on the value refuse: the first of
            ``'TYPES'`` and ``'SUFFIXES'`` it breaks, and where its ``/`` stands and its subtype
            ends, each an index into ``text``."""
            ...

    class WriteRefusal(Protocol):
        """
        What a write of a ``MediaTypeFormat`` raises in place of a text it refuses: each method
        answers the exception, and the format raises it, called by position and only where a
        write refuses. It is handed text and never a ``MediaType``: the caller's own ``str`` of
        ``write_str``, the range of ``write_value``, the caller's ``str`` where the range is all of
        it, or the canonical text of a ``MediaType`` that ``refuse_parameters`` or an option on the
        value refuses, made only for the refusal. Every index is counted from the start of the
        text handed. ``length`` is handed no text, only the count and the bound.
        """

        def syntax(
            self, text: str, fmt: "MediaTypeFormat", reason: Reason, index: int | None, /
        ) -> Exception:
            """The exception for a text to write as given that the format's read refuses, or for
            a ``MediaType`` with a parameter under ``refuse_parameters``: ``'PARAMETER'``, at the
            first parameter of its canonical text, where the read of that text refuses it."""
            ...

        def length(
            self, fmt: "MediaTypeFormat", constraint: Constraint, count: int, bound: int, /
        ) -> Exception:
            """The exception for a write whose text is of a length the format refuses: the code
            points the text is of, of a ``MediaType`` counted and not made, and the bound."""
            ...

        def constraint(
            self,
            text: str,
            fmt: "MediaTypeFormat",
            constraint: Constraint,
            slash: int,
            subtype_end: int,
            /,
        ) -> Exception:
            """The exception for a media type the options on the value refuse, its type
            ``text[:slash]`` and its subtype ending at ``subtype_end``."""
            ...

    STANDARD: ClassVar["MediaTypeFormat"]
    """No option: RFC 9110's reading, 1,024 code points at most, and the library's refusals."""
    DEFAULT_READ_REFUSAL: ClassVar[ReadRefusal]
    """The library's refusal of a read: a ``MediaTypeSyntaxError`` or a
    ``MediaTypeConstraintError``, holding nothing of the text."""
    DEFAULT_WRITE_REFUSAL: ClassVar[WriteRefusal]
    """The library's refusal of a write: a ``MediaTypeSyntaxError`` or a
    ``MediaTypeConstraintError``, holding nothing of the value."""

    __slots__ = (
        "_least",
        "_most",
        "_read_refusal",
        "_refuse",
        "_suffixes",
        "_types",
        "_write_refusal",
    )

    _most: int
    _least: int
    _refuse: bool
    _types: frozenset[str] | None
    _suffixes: frozenset[str] | None
    _read_refusal: ReadRefusal
    _write_refusal: WriteRefusal

    def __init_subclass__(cls, **kwargs: object) -> None:
        # ``@final`` binds a type checker alone, and a subclass could change what ``==`` reads.
        raise TypeError("a MediaTypeFormat cannot be subclassed")

    def __init__(  # noqa: PLR0913 -- the options, and the two refusals
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        refuse_parameters: bool | None = None,
        types: Iterable[str] | None = None,
        suffixes: Iterable[str] | None = None,
        read_refusal: ReadRefusal | None = None,
        write_refusal: WriteRefusal | None = None,
    ) -> None:
        least, most = lengths(max_length, min_length)
        # ``bool`` has no subclass, and its own type is asked: ``isinstance`` asks ``__class__``.
        if refuse_parameters is not None and type(refuse_parameters) is not bool:
            raise TypeError(
                f"refuse_parameters must be a bool, not {type(refuse_parameters).__name__}"
            )
        held_types = _names("types", types)
        held_suffixes = _names("suffixes", suffixes)
        reading = _READ if read_refusal is None else read_refusal
        writing = _WRITE if write_refusal is None else write_refusal
        refusal("read_refusal", reading, ("syntax", "length", "constraint"))
        refusal("write_refusal", writing, ("syntax", "length", "constraint"))
        setting = object.__setattr__
        setting(self, "_most", most)
        setting(self, "_least", least)
        # ``bool`` has no subclass, so ``is True`` is the one test of it.
        setting(self, "_refuse", refuse_parameters is True)
        setting(self, "_types", held_types)
        setting(self, "_suffixes", held_suffixes)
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

    @property
    def refuse_parameters(self) -> bool:
        """True where only a media type of no parameter is admitted, and False otherwise."""
        return self._refuse

    @property
    def types(self) -> frozenset[str] | None:
        """The type names admitted, in lower case, or None where every type is."""
        return self._types

    @property
    def suffixes(self) -> frozenset[str] | None:
        """The suffixes admitted, in lower case, or None where every subtype is."""
        return self._suffixes

    # The reads.

    def read(self, text: str, /, pos: int = 0, endpos: int = _END) -> MediaType:
        """
        The media type that the text, or the range of it, is, where the options admit it. It
        holds the type, the subtype and the names in lower case, the parameters in ascending order
        of their names, and nothing of the text around them.

        Raises:
            Exception: what the format's ``read_refusal`` answers, by default a
                ``MediaTypeSyntaxError`` or a ``MediaTypeConstraintError``.
            TypeError: if the text is no ``str``, which ``bytes`` is not, or an index is no
                ``int``.
        """
        found, start, end = self._judge(text, pos, endpos)
        if not isinstance(found, Parts):
            raise self._refused(text, start, end, found)
        return MediaType._made(text, start, found)

    def try_read(self, text: str, /, pos: int = 0, endpos: int = _END) -> MediaType | None:
        """As ``read``, with None in place of a refusal. A wrong type raises."""
        found, start, _ = self._judge(text, pos, endpos)
        return MediaType._made(text, start, found) if isinstance(found, Parts) else None

    def read_str(self, text: str, /, pos: int = 0, endpos: int = _END) -> str:
        """
        The text, or the range of it, as it was given, a plain ``str``, judged as
        ``read`` judges it. It is not the canonical text.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if the text is no ``str`` or an index is no ``int``.
        """
        found, start, end = self._judge(text, pos, endpos)
        if not isinstance(found, Parts):
            raise self._refused(text, start, end, found)
        return cut(text, start, end)

    def try_read_str(self, text: str, /, pos: int = 0, endpos: int = _END) -> str | None:
        """As ``read_str``, with None in place of a refusal. A wrong type raises."""
        found, start, end = self._judge(text, pos, endpos)
        return cut(text, start, end) if isinstance(found, Parts) else None

    def read_value(
        self,
        text: str,
        value: Callable[[str, int, int, int, int], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T:
        """
        What ``value`` makes of where the media type's parts stand, handed by position: the very
        ``text`` the read was given, the range read, ``pos`` and ``endpos`` held to the text,
        ``slash``, the index of the ``/`` that ends the type, and ``subtype_end``, where the
        subtype ends and the parameters, if any, begin. The type is ``text[pos:slash]`` and the
        subtype ``text[slash + 1:subtype_end]``, as written. It is called once, after the text
        and the options are judged, and never for a text refused. ``write_value`` takes the same
        parts.

        Raises:
            Exception: what the format's ``read_refusal`` answers.
            TypeError: if ``value`` answers None, which no read answers, the text is no ``str``,
                or an index is no ``int``.
        """
        found, start, end = self._judge(text, pos, endpos)
        if not isinstance(found, Parts):
            raise self._refused(text, start, end, found)
        return made(value(text, start, end, found.slash, found.subtype_end))

    def try_read_value(
        self,
        text: str,
        value: Callable[[str, int, int, int, int], T],
        /,
        pos: int = 0,
        endpos: int = _END,
    ) -> T | None:
        """As ``read_value``, with None in place of a refusal. An answer of None raises."""
        found, start, end = self._judge(text, pos, endpos)
        if not isinstance(found, Parts):
            return None
        return made(value(text, start, end, found.slash, found.subtype_end))

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = _END) -> bool:
        """Whether a read of the text, or the range of it, would answer, and not refuse it."""
        return isinstance(self._judge(text, pos, endpos)[0], Parts)

    # The writes.

    def write(self, media_type: MediaType, /) -> str:
        """
        The canonical text of the media type, ``str(media_type)``, which a read of this format
        reads back to an equal media type: the names in lower case, the parameters in ascending
        order of their names, each value a token where it is a non-empty run of token characters
        and quoted otherwise, with no whitespace. It is judged as a read of it would be, its length
        first, counted and not made, then a parameter under ``refuse_parameters``, and then the
        options on the value.

        Raises:
            Exception: what the format's ``write_refusal`` answers: its ``length``, handed no
                text, by default a ``MediaTypeConstraintError``; its ``syntax``, for
                ``'PARAMETER'`` at the first parameter of the canonical text, by default a
                ``MediaTypeSyntaxError``; or its ``constraint``, by default a
                ``MediaTypeConstraintError``. ``syntax`` and ``constraint`` are handed the
                canonical text, made only then.
            TypeError: if ``media_type`` is no ``MediaType``.
        """
        broken = self._unwritable(media_type)
        if broken is None:
            return str(media_type)
        if isinstance(broken, LengthFault):
            count = _canonical_length(media_type)
            raise self._write_refusal.length(self, broken.constraint, count, broken.bound)
        if isinstance(broken, SyntaxFault):
            raise self._write_refusal.syntax(str(media_type), self, broken.reason, broken.at)
        slash = str.__len__(media_type._type)
        raise self._write_refusal.constraint(
            str(media_type), self, broken, slash, slash + 1 + str.__len__(media_type._subtype)
        )

    def is_writable(self, media_type: MediaType, /) -> bool:
        """Whether ``write`` writes the media type, and does not refuse it."""
        return self._unwritable(media_type) is None

    def write_value(self, text: str, pos: int, endpos: int, slash: int, subtype_end: int, /) -> str:
        """
        The text of the range, as given, a plain ``str``, where ``read_value`` reads it and hands
        its value function these parts: ``pos`` and ``endpos`` held to the text as a read holds
        them, the ``/`` at ``slash``, and the subtype ending at ``subtype_end``. Where the range
        holds no ``/``, ``slash`` and ``subtype_end`` are each its end, and the write is refused
        for ``NO_SLASH``. The length of the range is judged first; then the parts, which must be
        where a read finds them; then the rest, as a read of the range judges it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse the
                range. The library's own refuses for the reason at the index the read of the range
                gives, counted from the start of ``text``. A caller's is handed the range's text,
                the caller's ``str`` where the range is all of it, with each index counted from
                the range's start; or, of its length, no text.
            ValueError: if the length is within the bounds and ``slash`` or ``subtype_end`` is not
                where a read finds it, which no read hands a value function.
            TypeError: if the text is no ``str`` or an index is no ``int``.
        """
        start, end = span(text, pos, endpos)
        found = self._parts(text, start, end, slash, subtype_end)
        if isinstance(found, Parts):
            return cut(text, start, end)
        if found is None:
            raise ValueError(
                "slash and subtype_end are not where a read of the range finds the media type's"
            )
        part = text if start == 0 and end == str.__len__(text) else cut(text, start, end)
        raise self._write_fault(part, start, found)

    def is_writable_value(
        self, text: str, pos: int, endpos: int, slash: int, subtype_end: int, /
    ) -> bool:
        """Whether ``write_value`` writes the parts: false too where it would raise a
        ``ValueError`` of its own. A wrong type raises."""
        start, end = span(text, pos, endpos)
        return isinstance(self._parts(text, start, end, slash, subtype_end), Parts)

    def write_str(self, text: str, /) -> str:
        """
        The text as it is given, a plain ``str``, where ``read_str`` reads it.

        Raises:
            Exception: what the format's ``write_refusal`` answers where the read would refuse the
                text, for the same reason at the same index: its ``syntax`` and ``constraint``,
                handed the text itself, or its ``length``, handed the count and the bound and no
                text.
            TypeError: if the text is no ``str``.
        """
        found, start, end = self._judge(text, 0, _END)
        if isinstance(found, Parts):
            return cut(text, start, end)
        raise self._write_fault(text, 0, found)

    def is_writable_str(self, text: str, /) -> bool:
        """Whether ``write_str`` writes the text: what ``is_valid`` answers of it whole."""
        return self.is_valid(text)

    # What the reads and the writes share.

    def _judge(
        self, text: str, pos: int, endpos: int
    ) -> tuple[Parts | SyntaxFault | LengthFault | Constraint, int, int]:
        """The one judgement behind every read and the write of a text, which raises nothing."""
        start, end = span(text, pos, endpos)
        return self._judged(text, start, end), start, end

    def _judged(
        self, text: str, start: int, end: int
    ) -> Parts | SyntaxFault | LengthFault | Constraint:
        long = length_fault(text, start, end, self._least, self._most)
        if long is not None:
            return long
        found = parts_of(text, start, end, self._refuse)
        if isinstance(found, SyntaxFault):
            return found
        broken = self._broken(text, start, found.slash, found.subtype_end)
        return found if broken is None else broken

    def _parts(
        self, text: str, start: int, end: int, slash: int, subtype_end: int
    ) -> Parts | SyntaxFault | LengthFault | Constraint | None:
        """What a write by parts finds: None where the parts are not where a read finds them."""
        slash, subtype_end = index(slash), index(subtype_end)
        long = length_fault(text, start, end, self._least, self._most)
        if long is not None:
            return long
        found = slash_of(text, start, end)
        if slash != found or subtype_end != (
            end if found == end else subtype_end_of(text, found, end)
        ):
            return None
        return self._judged(text, start, end)

    def _broken(self, text: str, start: int, slash: int, sub_end: int) -> Constraint | None:
        """
        The first option on the value that the media type of ``text`` breaks, whose type is
        ``[start, slash)`` and whose subtype ends at ``sub_end``, or None. A name is folded only
        where an option asks for it.
        """
        if self._types is not None and lower(text, start, slash) not in self._types:
            return "TYPES"
        if self._suffixes is not None and not _suffixed(
            lower(text, slash + 1, sub_end), self._suffixes
        ):
            return "SUFFIXES"
        return None

    def _unwritable(self, media_type: MediaType) -> LengthFault | SyntaxFault | Constraint | None:
        if type(media_type) is not MediaType:
            raise TypeError(f"a MediaType is wanted, not a {type(media_type).__name__}")
        count = _canonical_length(media_type)
        if count < self._least:
            return LengthFault("MIN_LENGTH", self._least)
        if count > self._most:
            return LengthFault("MAX_LENGTH", self._most)
        if self._refuse and media_type._parameters:
            # Where the read of the canonical text refuses it: after the type, ``/``, the subtype
            # and ``;``, which no whitespace follows.
            return SyntaxFault(
                "PARAMETER", str.__len__(media_type._type) + 2 + str.__len__(media_type._subtype)
            )
        if self._types is not None and media_type._type not in self._types:
            return "TYPES"
        if self._suffixes is not None and not _suffixed(media_type._subtype, self._suffixes):
            return "SUFFIXES"
        return None

    def _refused(
        self, text: str, start: int, end: int, fault: SyntaxFault | LengthFault | Constraint
    ) -> Exception:
        if isinstance(fault, SyntaxFault):
            return self._read_refusal.syntax(text, start, end, self, fault.reason, fault.at)
        if isinstance(fault, LengthFault):
            count = code_point_length(text, start, end)
            return self._read_refusal.length(
                text, start, end, self, fault.constraint, count, fault.bound
            )
        # Found again, only for the refusal: the text is a media type, so these stand.
        slash = slash_of(text, start, end)
        return self._read_refusal.constraint(
            text, start, end, self, fault, slash, subtype_end_of(text, slash, end)
        )

    def _write_fault(
        self, text: str, start: int, fault: SyntaxFault | LengthFault | Constraint
    ) -> Exception:
        """The write refusal of a range that starts at ``start`` of the caller's text, whose
        own text is ``text``. The library's own counts an index from the caller's text's start, as
        a read of the range does; a caller's is handed the range's text, an index from its start."""
        if isinstance(fault, SyntaxFault):
            if self._write_refusal is _WRITE:
                return syntax_error(fault.reason, fault.at)
            at = None if fault.at is None else fault.at - start
            return self._write_refusal.syntax(text, self, fault.reason, at)
        if isinstance(fault, LengthFault):
            # Counted only now, for the refusal.
            count = code_point_length(text, 0, str.__len__(text))
            return self._write_refusal.length(self, fault.constraint, count, fault.bound)
        size = str.__len__(text)
        slash = slash_of(text, 0, size)
        return self._write_refusal.constraint(
            text, self, fault, slash, subtype_end_of(text, slash, size)
        )

    def _given(self) -> dict[str, Any]:
        given: dict[str, Any] = {}
        if self._most != MAX_LENGTH:
            given["max_length"] = self._most
        if self._least != 0:
            given["min_length"] = self._least
        if self._refuse:
            given["refuse_parameters"] = True
        if self._types is not None:
            given["types"] = self._types
        if self._suffixes is not None:
            given["suffixes"] = self._suffixes
        if self._read_refusal is not _READ:
            given["read_refusal"] = self._read_refusal
        if self._write_refusal is not _WRITE:
            given["write_refusal"] = self._write_refusal
        return given

    def _key(self) -> tuple[object, ...]:
        return (
            self._most,
            self._least,
            self._refuse,
            self._types,
            self._suffixes,
            self._read_refusal,
            self._write_refusal,
        )

    def __eq__(self, other: object) -> bool:
        # No class derives from this one, and ``isinstance`` would ask ``other.__class__``.
        if type(other) is not MediaTypeFormat:
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((MediaTypeFormat, *self._key()))

    def __repr__(self) -> str:
        return f"MediaTypeFormat({_shown(self._given())})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a MediaTypeFormat does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a MediaTypeFormat does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        given = self._given()
        # A set is pickled in the order of the names, so that two equal formats pickle alike.
        for name in ("types", "suffixes"):
            if name in given:
                given[name] = tuple(sorted(given[name]))
        return partial(MediaTypeFormat, **given), ()


def subtype_end_of(text: str, slash: int, end: int | None = None) -> int:
    """Where the subtype after the ``/`` at ``slash`` ends."""
    return subtype_end(text, slash + 1, str.__len__(text) if end is None else end)


def _suffixed(subtype: str, suffixes: frozenset[str]) -> bool:
    """Whether a subtype in lower case is one of the suffixes, or ends in ``+`` and one."""
    if subtype in suffixes:
        return True
    plus = str.rfind(subtype, "+")
    return plus >= 0 and subtype[plus + 1 :] in suffixes


def _shown(given: dict[str, Any]) -> str:
    """The options given as keywords, a set of names in their order, so that a repr is one text."""
    shown = []
    for name, option in given.items():
        if isinstance(option, frozenset):
            names = ", ".join(repr(each) for each in sorted(option))
            shown.append(f"{name}=frozenset({{{names}}})")
        else:
            shown.append(f"{name}={option!r}")
    return ", ".join(shown)


def _canonical_length(media_type: MediaType) -> int:
    """The length of the canonical text, in code points, which are ASCII, without its being made."""
    count = str.__len__(media_type._type) + 1 + str.__len__(media_type._subtype)
    for name, value in media_type._parameters.items():
        count += 2 + str.__len__(name) + written_length(value)
    return count


class _LibraryReadRefusal:
    """The library's refusal of a read, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: MediaTypeFormat,
        reason: Reason,
        index: int | None,
        /,
    ) -> Exception:
        return syntax_error(reason, index)

    def length(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: MediaTypeFormat,
        constraint: Constraint,
        count: int,
        bound: int,
        /,
    ) -> Exception:
        return constraint_error(constraint, bound, count)

    def constraint(  # noqa: PLR0913, PLR0917 -- as the protocol takes them
        self,
        text: str,
        pos: int,
        endpos: int,
        fmt: MediaTypeFormat,
        constraint: Constraint,
        slash: int,
        subtype_end: int,
        /,
    ) -> Exception:
        return constraint_error(constraint)

    def __repr__(self) -> str:
        return "MediaTypeFormat.DEFAULT_READ_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (MediaTypeFormat, "DEFAULT_READ_REFUSAL")


class _LibraryWriteRefusal:
    """The library's refusal of a write, which holds nothing of what it is handed."""

    __slots__ = ()

    def syntax(
        self, text: str, fmt: MediaTypeFormat, reason: Reason, index: int | None, /
    ) -> Exception:
        return syntax_error(reason, index)

    def length(
        self, fmt: MediaTypeFormat, constraint: Constraint, count: int, bound: int, /
    ) -> Exception:
        return constraint_error(constraint, bound, count)

    def constraint(
        self,
        text: str,
        fmt: MediaTypeFormat,
        constraint: Constraint,
        slash: int,
        subtype_end: int,
        /,
    ) -> Exception:
        return constraint_error(constraint)

    def __repr__(self) -> str:
        return "MediaTypeFormat.DEFAULT_WRITE_REFUSAL"

    def __reduce__(self) -> tuple[Any, ...]:
        return getattr, (MediaTypeFormat, "DEFAULT_WRITE_REFUSAL")


_READ = _LibraryReadRefusal()
_WRITE = _LibraryWriteRefusal()
MediaTypeFormat.DEFAULT_READ_REFUSAL = _READ
MediaTypeFormat.DEFAULT_WRITE_REFUSAL = _WRITE
MediaTypeFormat.STANDARD = MediaTypeFormat()
