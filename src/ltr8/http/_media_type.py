"""The value, a media type, and the judgement of a name alone."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, Self, final

from ltr8.unicode_units import code_point_length

from ._errors import constraint_error, syntax_error
from ._read import UPPER_BOUND, Parts, is_name, is_str, length_fault, lower, parts_of, span

_TOKEN = re.compile(r"[A-Za-z0-9!#$%&'*+\-.^_`|~]+")
_ESCAPED = re.compile(r'["\\]')
_UPPER_TO_LOWER = {code: code + 32 for code in range(ord("A"), ord("Z") + 1)}


def written(value: str) -> str:
    """A value as a token where it is a non-empty run of token characters, else quoted."""
    if _TOKEN.fullmatch(value) is not None:
        return value
    return '"' + _ESCAPED.sub(lambda match: "\\" + match[0], value) + '"'


def written_length(value: str) -> int:
    """The length of ``written(value)``, which is ASCII, without its being made."""
    if _TOKEN.fullmatch(value) is not None:
        return str.__len__(value)
    return str.__len__(value) + 2 + str.count(value, '"') + str.count(value, "\\")


@final
class MediaType:
    """
    A media type, RFC 9110 section 8.3.1, with the names of RFC 6838 section 4.2: a type, a
    subtype and parameters. It is immutable and hashable. Two are equal where their type, subtype
    and parameters are, so that ``Text/Plain`` and ``text/plain`` are, and so are ``a=b`` and
    ``a="b"``. It is made by a read and by nothing else: ``MediaType(...)`` is a ``TypeError``.

    It holds the type and the subtype in lower case, and the parameters as a few small strings; it
    keeps nothing of the text it was read from. ``str(media_type)`` is its canonical text, as
    ``MediaTypeFormat.write`` writes it, whatever its length.
    """

    __slots__ = ("_parameters", "_subtype", "_type")

    _type: str
    _subtype: str
    _parameters: Mapping[str, str]

    def __init_subclass__(cls, **kwargs: object) -> None:
        # ``@final`` binds a type checker alone. A subclass could override what a format's judgement
        # and ``__eq__`` read, or make a value with a ``__new__`` of its own that no read made.
        raise TypeError("a MediaType cannot be subclassed")

    def __new__(cls, *args: object, **kwargs: object) -> Self:
        raise TypeError("a MediaType is made by a read: MediaTypeFormat.read reads one")

    @classmethod
    def _of(cls, type_: str, subtype: str, parameters: dict[str, str]) -> Self:
        media_type = object.__new__(cls)
        object.__setattr__(media_type, "_type", type_)
        object.__setattr__(media_type, "_subtype", subtype)
        object.__setattr__(media_type, "_parameters", MappingProxyType(parameters))
        return media_type

    @classmethod
    def _made(cls, text: str, start: int, parts: Parts) -> Self:
        """The media type a read found, its type and subtype folded and its parameters sorted."""
        found = parts.parameters
        return cls._of(
            lower(text, start, parts.slash),
            lower(text, parts.slash + 1, parts.subtype_end),
            {name: found[name] for name in sorted(found)},
        )

    @classmethod
    def _restore(cls, text: str) -> Self:
        # What a pickle holds is the canonical text, which is no longer than the text read, so the
        # greatest maximum admits it. It is read again, and so a pickle makes no media type that a
        # read does not.
        start, end = span(text, 0, str.__len__(text))
        long = length_fault(text, start, end, 0, UPPER_BOUND)
        if long is not None:
            raise constraint_error(long.constraint, long.bound, code_point_length(text, start, end))
        parts = parts_of(text, start, end)
        if not isinstance(parts, Parts):
            raise syntax_error(parts.reason, parts.at)
        return cls._made(text, start, parts)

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
        if not is_str(name):
            raise TypeError(f"the name must be a str, not {type(name).__name__}")
        # A plain str, so that no ``__hash__`` or ``__eq__`` of a subclass is asked by the lookup.
        plain = str.__str__(name)
        # A name beyond ASCII is no parameter's, and a lower case of it by ``str.lower`` is not
        # ASCII's.
        if not str.isascii(plain):
            return None
        return self._parameters.get(str.translate(plain, _UPPER_TO_LOWER))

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
            f";{name}={written(value)}" for name, value in self._parameters.items()
        )
        return f"{self._type}/{self._subtype}{parameters}"

    def __repr__(self) -> str:
        return f"<MediaType {str(self)!r}>"

    def __eq__(self, other: object) -> bool:
        # No class derives from this one, and ``isinstance`` would ask ``other.__class__``.
        if type(other) is not MediaType:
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
