"""The value, and the parsers made from options."""

import re
import sys
from collections.abc import Iterable, Mapping
from functools import partial
from types import MappingProxyType
from typing import Any, Self, final

from ._errors import Constraint, MediaTypeConstraintError, MediaTypeParserError
from ._read import MAX_LENGTH, UPPER_BOUND, Limits, is_name, read

_TOKEN = re.compile(r"[A-Za-z0-9!#$%&'*+\-.^_`|~]+")
_ESCAPED = re.compile(r'["\\]')
_UPPER_TO_LOWER = {code: code + 32 for code in range(ord("A"), ord("Z") + 1)}
_DEFAULT = Limits(0, MAX_LENGTH)


def _written(value: str) -> str:
    """A value as a token where it is a non-empty run of token characters, else quoted."""
    if _TOKEN.fullmatch(value) is not None:
        return value
    return '"' + _ESCAPED.sub(lambda match: "\\" + match[0], value) + '"'


@final
class MediaType:
    """
    A media type, RFC 9110 section 8.3.1, with the names of RFC 6838 section 4.2: a type, a
    subtype and parameters. It is immutable and hashable. Two are equal where their type, subtype
    and parameters are, so that ``Text/Plain`` and ``text/plain`` are, and so are ``a=b`` and
    ``a="b"``. It is made by a read and by nothing else: ``MediaType(...)`` is a ``TypeError``.

    It holds the type and the subtype in lower case, and the parameters as a few small strings; it
    keeps nothing of the text it was read from. Reading and writing a media type are not limited in
    length but by what a parser is given.
    """

    __slots__ = ("_parameters", "_subtype", "_type")

    _type: str
    _subtype: str
    _parameters: Mapping[str, str]

    def __init_subclass__(cls, **kwargs: object) -> None:
        # ``@final`` binds a type checker alone. A subclass could override what ``violation`` and
        # ``__eq__`` read, or make a value with a ``__new__`` of its own that no read made.
        raise TypeError("a MediaType cannot be subclassed")

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        raise TypeError("a MediaType is made by a read: MediaType.parse reads a text")

    @classmethod
    def _of(cls, type_: str, subtype: str, parameters: dict[str, str]) -> Self:
        media_type = object.__new__(cls)
        object.__setattr__(media_type, "_type", type_)
        object.__setattr__(media_type, "_subtype", subtype)
        object.__setattr__(media_type, "_parameters", MappingProxyType(parameters))
        return media_type

    @classmethod
    def parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self:
        """
        Reads a media type, ``type "/" subtype parameters``. The type and the subtype are RFC 6838's
        ``restricted-name``, of 1 to 127 characters. The parameters are RFC 9110's
        ``*( OWS ";" OWS [ parameter ] )``: a name of token characters, ``=``, and a token or a
        quoted string without ``obs-text``. A name that appears twice, without ASCII case, a media
        range (a type or subtype ``*``) and whitespace at the end are refused. The text is held to
        the default maximum, 1,024 octets of UTF-8, before any character is read:
        ``MediaTypeParser`` raises it, to 8,192 at most.

        ``pos`` and ``endpos`` read a part of a larger text with no copy of the rest, as
        ``re.Pattern.match`` takes them: a negative one is 0 and one past the text is its end. The
        whole part has to be a media type, and an index counts from the start of the text.

        Raises:
            MediaTypeSyntaxError: if the text is not a media type.
            MediaTypeConstraintError: if it is of more octets than the default maximum.
            TypeError: if the text is not a ``str``, which bytes are not, or an index is no ``int``.
        """
        return cls._of(*read(text, _DEFAULT, pos, endpos))

    @classmethod
    def try_parse(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> Self | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return cls._of(*read(text, _DEFAULT, pos, endpos))
        except MediaTypeParserError:
            return None

    @classmethod
    def is_valid(cls, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return cls.try_parse(text, pos, endpos) is not None

    @classmethod
    def _restore(cls, text: str) -> Self:
        # What a pickle holds is the canonical text, which is no longer than the text read, so the
        # greatest maximum admits it. It is read again, and so a pickle makes no media type that a
        # read does not.
        return cls._of(*read(text, Limits(0, UPPER_BOUND)))

    @property
    def type(self) -> str:
        """The type, in lower case."""
        return self._type

    @property
    def subtype(self) -> str:
        """The subtype, in lower case."""
        return self._subtype

    @property
    def parameters(self) -> Mapping[str, str]:
        """
        Each parameter's name, in lower case, to its value, in ascending order of the name by code
        points. A value is a token as written or a quoted string without its quotes, with each
        quoted-pair read to the character it escapes, and the value of ``charset`` is in lower
        case. It is a read-only mapping that holds no name twice.
        """
        return self._parameters

    def parameter(self, name: str, /) -> str | None:
        """
        The value of the parameter of the name, in any ASCII case, or None where there is none. The
        case is ASCII's: ``\\u212a`` is not ``k``.

        Raises:
            TypeError: if the name is not a ``str``.
        """
        if not isinstance(name, str):
            raise TypeError(f"the name must be a str, not {type(name).__name__}")
        # A name beyond ASCII is no parameter's, and a lower case of it by ``str.lower`` is not
        # ASCII's.
        if not str.isascii(name):
            return None
        return self._parameters.get(str.translate(name, _UPPER_TO_LOWER))

    @property
    def suffix(self) -> str | None:
        """
        RFC 6839's structured syntax suffix: the text after the last ``+`` of the subtype, which is
        empty where the subtype ends in ``+``, or None where it holds none.
        """
        subtype = self._subtype
        plus = subtype.rfind("+")
        return None if plus < 0 else subtype[plus + 1 :]

    def __str__(self) -> str:
        """
        The canonical text: the type, ``/``, the subtype, then each parameter in ascending order
        of its name, ``;``, the name, ``=`` and the value, a token where it is a non-empty run of
        token characters and otherwise a quoted string, with no whitespace.
        """
        parameters = "".join(
            f";{name}={_written(value)}" for name, value in self._parameters.items()
        )
        return f"{self._type}/{self._subtype}{parameters}"

    def __repr__(self) -> str:
        return f"MediaType.parse({str(self)!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MediaType):
            return NotImplemented
        return (self._type, self._subtype, self._parameters) == (
            other._type,
            other._subtype,
            other._parameters,
        )

    def __hash__(self) -> int:
        return hash((MediaType, self._type, self._subtype, tuple(self._parameters.items())))

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a MediaType does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a MediaType does not change")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: object) -> Self:
        return self

    def __reduce__(self) -> tuple[Any, ...]:
        return MediaType._restore, (str(self),)


def is_media_type_name(text: str, /) -> bool:
    """
    Whether the whole text is RFC 6838 section 4.2's ``restricted-name``: 1 to 127 characters, the
    first a letter or a digit and each other a letter, a digit or one of ``! # $ & - ^ _ . +``. A
    letter and a digit are ASCII's. A media type's type, subtype and suffix are such names.

    Raises:
        TypeError: if the text is not a ``str``, which bytes are not.
    """
    return is_name(text)


def _whole(name: str, given: object, upper: int) -> int | None:
    if given is None:
        return None
    # A bool is an int in Python, and no number of octets.
    if not isinstance(given, int) or isinstance(given, bool):
        raise TypeError(f"{name} must be an int, not {type(given).__name__}")
    # A plain int, made before it is compared: an ``int`` subclass may compare as it likes, and an
    # ``IntEnum`` would otherwise be shown and pickled as itself.
    whole = int.__index__(given)
    if whole < 0:
        raise ValueError(f"{name} is below 0")
    if whole > upper:
        raise ValueError(f"{name} is above {upper}, the upper bound")
    return whole


def _names(option: str, given: object) -> tuple[str, ...] | None:
    if given is None:
        return None
    if isinstance(given, str | bytes | bytearray | memoryview):
        raise TypeError(
            f"{option} must be an iterable of str, and a {type(given).__name__} is not read as one"
        )
    if not isinstance(given, Iterable):
        raise TypeError(f"{option} must be an iterable of str, not {type(given).__name__}")
    names: set[str] = set()
    for position, name in enumerate(given):
        if not isinstance(name, str):
            raise TypeError(f"{option}[{position}] must be a str, not {type(name).__name__}")
        # A plain str first, so that no method of a subclass is run and none is held.
        plain = str.__getitem__(name, slice(None))
        if not is_name(plain):
            raise ValueError(f"{option}[{position}] is not a restricted-name")
        if option == "suffixes" and "+" in plain:
            raise ValueError(f"{option}[{position}] holds a '+'")
        # A name is ASCII, judged above, so that its lower case is ASCII's.
        names.add(str.lower(plain))
    if not names:
        raise ValueError(f"{option} is empty, and admits nothing")
    return tuple(sorted(names))


@final
class MediaTypeParser:
    """
    Reads a media type as ``MediaType.parse`` does, with options. It is immutable, so it may be
    shared between threads. Two parsers made of the same options, once resolved, are equal, and
    equal parsers answer every text alike: ``types=["B", "a", "a"]`` and ``types=("b", "a")`` make
    one parser, and so do ``max_length=1024`` and none. ``min_length=3`` makes another.
    Every option is by keyword and is unset where it is None.

    ``max_length`` and ``min_length`` count the code points of the text, a lone surrogate one, and
    are judged before any character is read: a text of a length they refuse is refused whatever
    else is wrong with it. ``max_length`` is 1,024 where it is not set, and 8,192 is the most it
    can be. ``min_length`` is 0 where it is not set. The others judge the media type read, in this
    order, and the first broken is the constraint named: ``allow_parameters=False`` admits a media
    type of no parameter, ``types`` one whose type is one of the names, and ``suffixes`` one whose
    subtype is one of the names or ends in ``+`` and one. The names are compared without ASCII case,
    and a list is a set.

    The properties answer the options as they are held: ``max_length``, ``min_length`` and
    ``allow_parameters`` at their values where they were not set (1,024, 0 and True), and
    ``types`` and ``suffixes`` as a tuple of the names in lower case, without a repeat, in
    ascending order, or None where they were not set.

    The options are refused where ``types`` or ``suffixes`` is empty, where ``min_length`` is below
    0, where ``max_length`` is 0, below 0 or above 8,192, where ``min_length`` is above the
    ``max_length``, set or by default, where a name of ``types`` or ``suffixes`` is no
    ``restricted-name``, and where a name of ``suffixes`` holds a ``+``.

    Args:
        max_length: The most code points, or None.
        min_length: The fewest, or None.
        allow_parameters: False to admit no parameter, or None.
        types: The type names to admit: any iterable of ``str`` but a ``str``, or None.
        suffixes: The suffix names to admit, as ``types``, or None.

    Raises:
        TypeError: if an option is of a wrong type, a ``bool`` for a length among them.
        ValueError: if the options admit nothing.
    """

    __slots__ = ("_allow", "_least", "_most", "_suffix_set", "_suffixes", "_type_set", "_types")

    _most: int
    _least: int
    _allow: bool
    _types: tuple[str, ...] | None
    _suffixes: tuple[str, ...] | None
    _type_set: frozenset[str] | None
    _suffix_set: frozenset[str] | None

    def __init_subclass__(cls, **kwargs: object) -> None:
        # See ``MediaType``: ``violation`` and ``__eq__`` read this class's own fields.
        raise TypeError("a MediaTypeParser cannot be subclassed")

    def __init__(
        self,
        *,
        max_length: int | None = None,
        min_length: int | None = None,
        allow_parameters: bool | None = None,
        types: Iterable[str] | None = None,
        suffixes: Iterable[str] | None = None,
    ) -> None:
        most = _whole("max_length", max_length, UPPER_BOUND)
        if most == 0:
            raise ValueError("max_length is 0, and admits nothing")
        least = _whole("min_length", min_length, UPPER_BOUND)
        ceiling = MAX_LENGTH if most is None else most
        if least is not None and least > ceiling:
            raise ValueError("min_length is above max_length, set or by default")
        if allow_parameters is not None and not isinstance(allow_parameters, bool):
            raise TypeError(
                f"allow_parameters must be a bool, not {type(allow_parameters).__name__}"
            )
        held_types = _names("types", types)
        held_suffixes = _names("suffixes", suffixes)
        _set = object.__setattr__
        _set(self, "_most", ceiling)
        _set(self, "_least", 0 if least is None else least)
        # ``bool.__bool__`` is not asked of a subclass: ``bool`` has none.
        _set(self, "_allow", True if allow_parameters is None else bool(allow_parameters))
        _set(self, "_types", held_types)
        _set(self, "_suffixes", held_suffixes)
        _set(self, "_type_set", None if held_types is None else frozenset(held_types))
        _set(self, "_suffix_set", None if held_suffixes is None else frozenset(held_suffixes))

    @property
    def max_length(self) -> int:
        """The most octets of UTF-8 that the parser admits: 1,024 where none was set."""
        return self._most

    @property
    def min_length(self) -> int:
        """The fewest octets of UTF-8 that the parser admits: 0 where none was set."""
        return self._least

    @property
    def allow_parameters(self) -> bool:
        """False where only a media type with no parameter is admitted, and True otherwise."""
        return self._allow

    @property
    def types(self) -> tuple[str, ...] | None:
        """The type names admitted, in lower case, without a repeat, ascending, or None."""
        return self._types

    @property
    def suffixes(self) -> tuple[str, ...] | None:
        """The suffix names admitted, in lower case, without a repeat, ascending, or None."""
        return self._suffixes

    def parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> MediaType:
        """
        As ``MediaType.parse`` reads, held to the options in place of the defaults.

        Raises:
            MediaTypeSyntaxError: if the text is not a media type.
            MediaTypeConstraintError: if its length or its media type is one the options refuse.
            TypeError: if the text is not a ``str`` or an index is no ``int``.
        """
        media_type = MediaType._of(*read(text, Limits(self._least, self._most), pos, endpos))
        broken = self.violation(media_type)
        if broken is not None:
            raise _refusal(broken)
        return media_type

    def try_parse(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> MediaType | None:
        """As ``parse``, with None in place of either refusal. A wrong type still raises."""
        try:
            return self.parse(text, pos, endpos)
        except MediaTypeParserError:
            return None

    def is_valid(self, text: str, /, pos: int = 0, endpos: int = sys.maxsize) -> bool:
        """Whether ``parse`` reads the text, or the part of it, without a refusal."""
        return self.try_parse(text, pos, endpos) is not None

    def violation(self, media_type: MediaType, /) -> Constraint | None:
        """
        The option that the media type breaks, the first of ``'ALLOW_PARAMETERS'``, ``'TYPES'``
        and ``'SUFFIXES'``, or None. The lengths are of a text and no media type has one: they are
        never named.

        Raises:
            TypeError: if the argument is not a ``MediaType``.
        """
        if not isinstance(media_type, MediaType):
            raise TypeError(f"a MediaType is wanted, not a {type(media_type).__name__}")
        if not self._allow and media_type._parameters:
            return "ALLOW_PARAMETERS"
        if self._type_set is not None and media_type._type not in self._type_set:
            return "TYPES"
        if self._suffix_set is not None and not self._suffixed(media_type._subtype):
            return "SUFFIXES"
        return None

    def _suffixed(self, subtype: str) -> bool:
        names = self._suffix_set or frozenset()
        if subtype in names:
            return True
        plus = subtype.rfind("+")
        return plus >= 0 and subtype[plus + 1 :] in names

    def _given(self) -> dict[str, Any]:
        """The options that are not what unset is, which make this parser when given."""
        given: dict[str, Any] = {
            "max_length": self._most,
            "min_length": self._least,
            "allow_parameters": self._allow,
            "types": self._types,
            "suffixes": self._suffixes,
        }
        unset: dict[str, Any] = {
            "max_length": MAX_LENGTH,
            "min_length": 0,
            "allow_parameters": True,
            "types": None,
            "suffixes": None,
        }
        return {name: option for name, option in given.items() if option != unset[name]}

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MediaTypeParser):
            return NotImplemented
        return self._key() == other._key()

    def _key(self) -> tuple[object, ...]:
        return (self._most, self._least, self._allow, self._types, self._suffixes)

    def __hash__(self) -> int:
        return hash((MediaTypeParser, *self._key()))

    def __repr__(self) -> str:
        options = ", ".join(f"{name}={option!r}" for name, option in self._given().items())
        return f"MediaTypeParser({options})"

    def __setattr__(self, name: str, value: object) -> None:
        raise AttributeError("a MediaTypeParser does not change")

    def __delattr__(self, name: str) -> None:
        raise AttributeError("a MediaTypeParser does not change")

    def __reduce__(self) -> tuple[Any, ...]:
        return partial(MediaTypeParser, **self._given()), ()


_REFUSALS: dict[str, str] = {
    "ALLOW_PARAMETERS": "the media type has a parameter, and allow_parameters is False",
    "TYPES": "the type of the media type is not one of types",
    "SUFFIXES": "the subtype of the media type is none of suffixes and has none of them",
}


def _refusal(constraint: Constraint) -> MediaTypeConstraintError:
    return MediaTypeConstraintError(_REFUSALS[constraint], constraint)
