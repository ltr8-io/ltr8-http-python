"""
The values of an ``Accept`` field, RFC 9110 section 12.5.1: a media range, its weight, and the
field, a list of ranges; and the read of a range, which answers a fault and raises nothing.
"""

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any, NamedTuple, Self, cast, final

from ltr8.unicode_units import code_point_length

from ._errors import AcceptReason, accept_constraint_error, accept_syntax_error
from ._fields import element_end, element_start
from ._media_type import MediaType, written, written_length
from ._read import (
    UPPER_BOUND,
    SyntaxFault,
    judge_name,
    length_fault,
    lower,
    read_parameters,
    span,
    subtype_end,
)

ONE = 1000
_ANY = "*"


class AcceptFault(NamedTuple):
    """Why a text is no media range or no ``Accept`` field, and where."""

    reason: AcceptReason
    at: int


class Found(NamedTuple):
    """A media range read: its type and subtype in lower case, its parameters and its weight."""

    type: str
    subtype: str
    parameters: dict[str, str]
    weight: int


def weight_of(text: str, start: int, end: int) -> int | AcceptFault:
    """
    The weight that the value of ``q`` over the range is, in thousandths, by RFC 9110 section
    12.4.2's ``qvalue``: ``0`` or ``1``, then ``.`` and up to three digits, and no more than 1. A
    quoted value is no ``qvalue``: its quote is the first character refused.
    """
    if start == end:
        return AcceptFault("WEIGHT", start)
    units = str.__getitem__(text, start)
    if units not in "01":
        return AcceptFault("WEIGHT", start)
    at = start + 1
    if at == end:
        return ONE if units == "1" else 0
    if str.__getitem__(text, at) != ".":
        return AcceptFault("WEIGHT", at)
    at += 1
    weight = ONE if units == "1" else 0
    highest = "0" if units == "1" else "9"
    place = 100
    while place > 0 and at < end:
        digit = str.__getitem__(text, at)
        if not "0" <= digit <= highest:
            return AcceptFault("WEIGHT", at)
        weight += (ord(digit) - 48) * place
        place //= 10
        at += 1
    return weight if at == end else AcceptFault("WEIGHT", at)


def written_weight(weight: int) -> str:
    """The shortest ``qvalue`` of a weight in thousandths: ``1``, ``0``, or ``0.`` and digits."""
    if weight in (0, ONE):
        return "1" if weight == ONE else "0"
    digits = []
    place = 100
    while weight > 0:
        digits.append(chr(48 + weight // place))
        weight %= place
        place //= 10
    return "0." + "".join(digits)


def _is_star(text: str, start: int, end: int) -> bool:
    return end - start == 1 and str.__getitem__(text, start) == _ANY


def read_range(text: str, start: int, end: int) -> Found | AcceptFault:
    """The media range that the range of the text is, or the first fault in the contract's order."""
    slash = str.find(text, "/", start, end)
    if slash < 0:
        return AcceptFault("NO_SLASH", start)
    sub = slash + 1
    found_end = subtype_end(text, sub, end)
    any_subtype = _is_star(text, sub, found_end)
    # A star type stands only before a star subtype: ``*/html`` is no range, and its ``*`` no
    # character of a type.
    any_type = any_subtype and _is_star(text, start, slash)
    fault: SyntaxFault | None = None
    if not any_type:
        fault = judge_name(text, start, slash, "TYPE_LENGTH", "TYPE_CHARACTER")
    if fault is None and not any_subtype:
        fault = judge_name(text, sub, found_end, "SUBTYPE_LENGTH", "SUBTYPE_CHARACTER")
    if fault is not None:
        return _fault(fault)
    weight_at: list[int] = []
    parameters = read_parameters(text, found_end, end, weight_at)
    if isinstance(parameters, SyntaxFault):
        return _fault(parameters)
    weight = ONE
    if weight_at:
        read = weight_of(text, weight_at[0], weight_at[1])
        if isinstance(read, AcceptFault):
            return read
        weight = read
    return Found(
        _ANY if any_type else lower(text, start, slash),
        _ANY if any_subtype else lower(text, sub, found_end),
        {name: parameters[name] for name in sorted(parameters)},
        weight,
    )


def read_field(text: str, start: int, end: int) -> list[Found] | AcceptFault:
    """The media ranges of an ``Accept`` field over the range, by RFC 9110's list rule, in order;
    the first range refused decides the fault."""
    ranges: list[Found] = []
    first = element_start(text, start, end)
    while first < end:
        last = element_end(text, first, end)
        found = read_range(text, first, last)
        if isinstance(found, AcceptFault):
            return found
        ranges.append(found)
        first = element_start(text, last, end)
    return ranges


def _fault(fault: SyntaxFault) -> AcceptFault:
    # The parameters and the names give no ``NO_SLASH`` and no ``MEDIA_RANGE``, and each an index.
    if fault.at is None or fault.reason in ("NO_SLASH", "MEDIA_RANGE"):
        raise AssertionError("a media range's part refused with no place")
    return AcceptFault(cast(AcceptReason, fault.reason), fault.at)


def _kind(media_range: "MediaRange") -> int:
    return 0 if media_range._type == _ANY else 1 if media_range._subtype == _ANY else 2


@final
class MediaRange:
    """
    A media range, an element of an ``Accept`` field, RFC 9110 section 12.5.1: a type, a subtype,
    either of which may be ``*``, parameters, and a weight. ``*`` as a type stands only before
    ``*`` as a subtype. It is immutable and hashable, and made by a read and by nothing else:
    ``MediaRange(...)`` is a ``TypeError``. Two are equal where their type, subtype, parameters and
    weight are, however each was spelled. ``str(media_range)`` is its canonical text.
    """

    __slots__ = ("_parameters", "_subtype", "_type", "_weight")

    _type: str
    _subtype: str
    _parameters: Mapping[str, str]
    _weight: int

    def __init_subclass__(cls, **kwargs: object) -> None:
        raise TypeError("a MediaRange cannot be subclassed")

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        raise TypeError("a MediaRange is made by a read: AcceptFormat.read_media_range reads one")

    @classmethod
    def _made(cls, found: Found) -> Self:
        media_range = object.__new__(cls)
        object.__setattr__(media_range, "_type", found.type)
        object.__setattr__(media_range, "_subtype", found.subtype)
        object.__setattr__(media_range, "_parameters", MappingProxyType(found.parameters))
        object.__setattr__(media_range, "_weight", found.weight)
        return media_range

    @classmethod
    def _restore(cls, text: str) -> Self:
        # The canonical text, which is no longer than the text read, read again: a pickle makes no
        # range that a read does not.
        start, end = span(text, 0, str.__len__(text))
        long = length_fault(text, start, end, 0, UPPER_BOUND)
        if long is not None:
            raise accept_constraint_error(
                "MAX_LENGTH", long.bound, code_point_length(text, start, end)
            )
        found = read_range(text, start, end)
        if isinstance(found, AcceptFault):
            raise accept_syntax_error(found.reason, found.at)
        return cls._made(found)

    @property
    def type(self) -> str:
        """The type, in lower case, or ``*``."""
        return self._type

    @property
    def subtype(self) -> str:
        """The subtype, in lower case, or ``*``."""
        return self._subtype

    @property
    def parameters(self) -> Mapping[str, str]:
        """
        Each parameter's name, in lower case, to its value, as a media type's are, in ascending
        order of the name, and without the weight: ``q``, in any case, is no parameter of a range.
        """
        return self._parameters

    @property
    def weight(self) -> int:
        """The weight, in thousandths, 0 to 1,000: 1,000 where no ``q`` is given."""
        return self._weight

    def matches(self, media_type: MediaType, /) -> bool:
        """
        Whether the media type is in the range: its type is the range's or the range's is ``*``,
        its subtype likewise, and each parameter of the range is one of the media type's, of an
        equal value.

        Raises:
            TypeError: if ``media_type`` is no ``MediaType``.
        """
        if type(media_type) is not MediaType:
            raise TypeError(f"a MediaType is wanted, not a {type(media_type).__name__}")
        if self._type not in (_ANY, media_type.type) or self._subtype not in (
            _ANY,
            media_type.subtype,
        ):
            return False
        held = media_type.parameters
        return all(held.get(name) == value for name, value in self._parameters.items())

    def _precedes(self, other: "MediaRange") -> bool:
        """Whether this range is more specific than ``other``: ``type/subtype`` over ``type/*``
        over ``*/*``, and of one kind, the one of more parameters."""
        kind, other_kind = _kind(self), _kind(other)
        if kind != other_kind:
            return kind > other_kind
        return len(self._parameters) > len(other._parameters)

    def _length(self) -> int:
        """The length of the canonical text, which is ASCII, without its being made."""
        count = str.__len__(self._type) + 1 + str.__len__(self._subtype)
        for name, value in self._parameters.items():
            count += 2 + str.__len__(name) + written_length(value)
        if self._weight != ONE:
            count += 3 + str.__len__(written_weight(self._weight))
        return count

    def __str__(self) -> str:
        """
        The canonical text: the type, ``/``, the subtype and the parameters, as a media type's
        canonical text, then ``;q=`` and the shortest text of the weight where it is not 1.
        """
        parameters = "".join(
            f";{name}={written(value)}" for name, value in self._parameters.items()
        )
        weight = "" if self._weight == ONE else f";q={written_weight(self._weight)}"
        return f"{self._type}/{self._subtype}{parameters}{weight}"

    def __repr__(self) -> str:
        return f"<MediaRange {str(self)!r}>"

    def _key(self) -> tuple[object, ...]:
        return (self._type, self._subtype, tuple(self._parameters.items()), self._weight)

    def __eq__(self, other: object) -> bool:
        # No class derives from this one, and ``isinstance`` would ask ``other.__class__``.
        if type(other) is not MediaRange:
            return NotImplemented
        return self._key() == other._key()

    def __hash__(self) -> int:
        return hash((MediaRange, *self._key()))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a MediaRange does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a MediaRange does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    def __reduce__(self) -> tuple[Any, ...]:
        return MediaRange._restore, (str(self),)


@final
class Accept:
    """
    The value of an ``Accept`` field, RFC 9110 section 12.5.1: its media ranges, in the order the
    field gives them. An empty field is an ``Accept`` of no range. It is immutable and hashable,
    and made by a read and by nothing else: ``Accept(...)`` is a ``TypeError``. Two are equal where
    their ranges are, in order. ``str(accept)`` is its canonical text, the ranges' joined by
    ``", "``, whatever its length.
    """

    __slots__ = ("_ranges",)

    _ranges: tuple[MediaRange, ...]

    def __init_subclass__(cls, **kwargs: object) -> None:
        raise TypeError("an Accept cannot be subclassed")

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        raise TypeError("an Accept is made by a read: AcceptFormat.read reads one")

    @classmethod
    def _of(cls, ranges: Iterable[MediaRange]) -> Self:
        held = tuple(ranges)
        for media_range in held:
            if type(media_range) is not MediaRange:
                raise TypeError(f"a MediaRange is wanted, not a {type(media_range).__name__}")
        accept = object.__new__(cls)
        object.__setattr__(accept, "_ranges", held)
        return accept

    @classmethod
    def _made(cls, found: list[Found]) -> Self:
        return cls._of(MediaRange._made(each) for each in found)

    @property
    def ranges(self) -> tuple[MediaRange, ...]:
        """The media ranges, in the order the field gives them."""
        return self._ranges

    def weight(self, media_type: MediaType, /) -> int:
        """
        The weight the field gives the media type, in thousandths: that of the most specific range
        that matches it, ``type/subtype`` over ``type/*`` over ``*/*`` and, of one kind, the range
        of more parameters; of ranges equally specific, the first. It is 0 where no range matches,
        and so of an empty field.

        Raises:
            TypeError: if ``media_type`` is no ``MediaType``.
        """
        if type(media_type) is not MediaType:
            raise TypeError(f"a MediaType is wanted, not a {type(media_type).__name__}")
        decides: MediaRange | None = None
        for media_range in self._ranges:
            if (decides is None or media_range._precedes(decides)) and media_range.matches(
                media_type
            ):
                decides = media_range
        return 0 if decides is None else decides._weight

    def _length(self) -> int:
        """The length of the canonical text, without its being made."""
        ranges = self._ranges
        count = 2 * (len(ranges) - 1) if ranges else 0
        return count + sum(media_range._length() for media_range in ranges)

    def __str__(self) -> str:
        """The canonical text: each range's, joined by ``", "``; the empty text of no range."""
        return ", ".join(str(media_range) for media_range in self._ranges)

    def __repr__(self) -> str:
        return f"<Accept {str(self)!r}>"

    def __eq__(self, other: object) -> bool:
        # No class derives from this one, and ``isinstance`` would ask ``other.__class__``.
        if type(other) is not Accept:
            return NotImplemented
        return self._ranges == other._ranges

    def __hash__(self) -> int:
        return hash((Accept, self._ranges))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("an Accept does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("an Accept does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    def __reduce__(self) -> tuple[Any, ...]:
        # The ranges, each pickled as its canonical text: the field's own text may be longer than
        # the greatest maximum, once a space follows each comma.
        return Accept._of, (self._ranges,)
