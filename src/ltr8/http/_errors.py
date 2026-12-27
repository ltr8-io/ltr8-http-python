"""The refusals of a text, and the types of what they carry."""

from typing import Literal, TypeAlias

# A minor version may add a reason; a caller that matches every reason keeps a default arm.
Reason: TypeAlias = Literal[
    "NO_SLASH",
    "MEDIA_RANGE",
    "TYPE_LENGTH",
    "TYPE_CHARACTER",
    "SUBTYPE_LENGTH",
    "SUBTYPE_CHARACTER",
    "TRAILING_WHITESPACE",
    "SEPARATOR",
    "PARAMETER_NAME",
    "UNCLOSED_QUOTE",
    "QUOTED_PAIR",
    "QUOTED_CHARACTER",
    "NO_VALUE",
    "DUPLICATE_PARAMETER",
]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal["MIN_LENGTH", "MAX_LENGTH", "ALLOW_PARAMETERS", "TYPES", "SUFFIXES"]


class MediaTypeParserError(ValueError):
    """
    Raised by a ``MediaTypeFormat`` of the library's refusals where it refuses a text, a media
    type or a write. It is always a ``MediaTypeSyntaxError`` or a ``MediaTypeConstraintError``.
    It keeps the name of 1.0.0, where a parser raised it.
    """


class MediaTypeSyntaxError(MediaTypeParserError):
    """
    Raised when a text is not a media type.

    ``str(error)``, the message, is for reading and may be logged whatever the text: it holds
    numbers and no character of the text. No attribute holds the text. The traceback of an error
    that was caught does, as any exception's does: ``error.with_traceback(None)`` lets go of it.

    Attributes:
        reason: Why the text was refused: the first fault that the order of the contract meets,
            which is the ``/``, then a media range, then the type, then the subtype, then each
            parameter from the left.

            - ``'NO_SLASH'``: the text holds no ``/``.
            - ``'MEDIA_RANGE'``: the type or the subtype is ``*``.
            - ``'TYPE_LENGTH'``: the type is empty or of more than 127 characters.
            - ``'TYPE_CHARACTER'``: the character at ``index`` is not one that RFC 6838's
              ``restricted-name`` admits there, in the type.
            - ``'SUBTYPE_LENGTH'``: the subtype is empty or of more than 127 characters.
            - ``'SUBTYPE_CHARACTER'``: as ``'TYPE_CHARACTER'``, in the subtype.
            - ``'TRAILING_WHITESPACE'``: the text ends in spaces or tabs after no ``;``.
            - ``'SEPARATOR'``: the character at ``index`` is neither ``;`` nor the end of the text.
            - ``'PARAMETER_NAME'``: a parameter is not a name of token characters and then ``=``.
            - ``'UNCLOSED_QUOTE'``: the quoted value that opens at ``index`` is never closed.
            - ``'QUOTED_PAIR'``: the ``\\`` at ``index`` is not followed by a tab, a space or a
              visible ASCII character.
            - ``'QUOTED_CHARACTER'``: a quoted value holds the character at ``index``, a control,
              DEL or a character beyond ASCII.
            - ``'NO_VALUE'``: the ``=`` before ``index`` is followed by neither a quoted value nor
              a token character.
            - ``'DUPLICATE_PARAMETER'``: the parameter that begins at ``index`` is named, without
              ASCII case, as an earlier one is.
        index: Where, as an index of code points into the text passed, and not into the part that
            ``pos`` and ``endpos`` gave. It is None for ``'NO_SLASH'``, which names no position,
            and an ``int`` for every other reason.
    """

    reason: Reason
    index: int | None

    def __init__(self, message: str, reason: Reason, index: int | None) -> None:
        # All three are the exception's args, so that it pickles and copies as any exception does.
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class MediaTypeConstraintError(MediaTypeParserError):
    """
    Raised when a text is of fewer code points than the ``min_length`` of a format or of more
    than its ``max_length``, or than the default maximum where none is set, and when a media type
    that a format reads or writes is one that its ``allow_parameters``, ``types`` or ``suffixes``
    refuse. The refusal holds nothing of the text and no media type: a caller who wants the media
    type reads the text with no option on it, and asks ``is_writable`` of the format, or
    gives it a ``write_refusal`` of its own, which is handed the constraint broken.

    Attributes:
        constraint: The option broken. ``'MAX_LENGTH'`` is also the default maximum, where no
            option is set.
        bound: The figure the text's length was held to, in code points, an ``int``, for
            ``'MIN_LENGTH'`` and ``'MAX_LENGTH'``; ``None`` for every other constraint. It is the
            bound and nothing of the text.
        count: The length the bound was held against, in code points, an ``int``, for
            ``'MIN_LENGTH'`` and ``'MAX_LENGTH'``: of the text or the range read, or of the text a
            write would have written. ``None`` for every other constraint. A number, and nothing
            of the text.
    """

    constraint: Constraint
    bound: int | None
    count: int | None

    def __init__(
        self,
        message: str,
        constraint: Constraint,
        bound: int | None = None,
        count: int | None = None,
    ) -> None:
        super().__init__(message, constraint, bound, count)
        self.constraint = constraint
        self.bound = bound
        self.count = count

    def __str__(self) -> str:
        return str(self.args[0])


def syntax_error(reason: Reason, at: int | None) -> MediaTypeSyntaxError:
    """The library's refusal of a text, which holds its reason and index and nothing of it."""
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


def constraint_error(
    name: Constraint, bound: int | None = None, count: int | None = None
) -> MediaTypeConstraintError:
    """The library's refusal for an option: a length, with its bound and the count held to it, or
    an option on the value."""
    if name == "MIN_LENGTH":
        message = f"the text is of fewer code points than min_length {bound}"
    elif name == "MAX_LENGTH":
        message = f"the text is of more code points than max_length {bound}"
    else:
        message = _REFUSALS[name]
    return MediaTypeConstraintError(message, name, bound, count)


_REFUSALS: dict[Constraint, str] = {
    "ALLOW_PARAMETERS": "the media type has a parameter, and allow_parameters is False",
    "TYPES": "the type of the media type is not one of types",
    "SUFFIXES": "the subtype of the media type is none of suffixes and has none of them",
}
