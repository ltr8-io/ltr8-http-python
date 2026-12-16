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
    Raised by every read that refuses a text, and by a parser that refuses a media type. It is
    always a ``MediaTypeSyntaxError`` or a ``MediaTypeConstraintError``.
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
    Raised when a text is of fewer code points than the ``min_length`` of a parser or of more
    than its ``max_length``, or than the default maximum where none is set, and when a media type
    that a parser reads is one that its ``allow_parameters``, ``types`` or ``suffixes`` refuse. The
    refusal holds nothing of the text and no media type: a caller who wants the media type reads
    the text with no option on it and asks ``MediaTypeParser.violation``.

    Attributes:
        constraint: The option broken. ``'MAX_LENGTH'`` is also the default maximum, where no
            option is set.
        bound: The figure the text's length was held to, in code points, an ``int``, for
            ``'MIN_LENGTH'`` and ``'MAX_LENGTH'``; ``None`` for every other constraint. It is the
            bound and nothing of the text.
    """

    constraint: Constraint
    bound: int | None

    def __init__(self, message: str, constraint: Constraint, bound: int | None = None) -> None:
        super().__init__(message, constraint, bound)
        self.constraint = constraint
        self.bound = bound

    def __str__(self) -> str:
        return str(self.args[0])
