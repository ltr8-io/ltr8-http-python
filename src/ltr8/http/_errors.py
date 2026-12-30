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
    "PARAMETER",
    "PARAMETER_NAME",
    "UNCLOSED_QUOTE",
    "QUOTED_PAIR",
    "QUOTED_CHARACTER",
    "NO_VALUE",
    "DUPLICATE_PARAMETER",
]
# A minor version may add a constraint; a caller that matches every constraint keeps a default arm.
Constraint: TypeAlias = Literal["MIN_LENGTH", "MAX_LENGTH", "TYPES", "SUFFIXES"]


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
            - ``'PARAMETER'``: under ``refuse_parameters``, a parameter begins at ``index``, after
              a ``;`` and the spaces and tabs that follow it. It is met before any fault of the
              parameter's own; an empty parameter, as of ``a/b;``, is none. A write of a
              ``MediaType`` with a parameter is refused for it with no ``index``.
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
            ``pos`` and ``endpos`` gave. It is None in two cases, which name no position: for
            ``'NO_SLASH'``, and for ``'PARAMETER'`` of a write of a ``MediaType``, which writes no
            text the caller gave. It is an ``int`` for every other refusal.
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
    that a format reads or writes is one that its ``types`` or ``suffixes`` refuse. The refusal
    holds nothing of the text and no media type: a caller who wants the media type reads the text
    with no option on it, and asks ``is_writable`` of the format, or gives it a ``write_refusal``
    of its own, which is handed the constraint broken.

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
    message = _MESSAGES[reason] if at is not None else _UNPLACED.get(reason, _MESSAGES[reason])
    return MediaTypeSyntaxError(message.format(at), reason, at)


_MESSAGES: dict[Reason, str] = {
    "NO_SLASH": "the text holds no '/'",
    "MEDIA_RANGE": "the '*' at index {0} makes a media range, which is no media type",
    "TYPE_LENGTH": "the type, from index {0}, is empty or of more than 127 characters",
    "TYPE_CHARACTER": "the character at index {0} is not one that a type admits there",
    "SUBTYPE_LENGTH": "the subtype, from index {0}, is empty or of more than 127 characters",
    "SUBTYPE_CHARACTER": "the character at index {0} is not one that a subtype admits there",
    "TRAILING_WHITESPACE": "the text ends in whitespace, from index {0}, after no ';'",
    "SEPARATOR": "the character at index {0} is neither ';' nor the end of the text",
    "PARAMETER": "a parameter begins at index {0}, and refuse_parameters refuses one",
    "PARAMETER_NAME": "the parameter is not a name and '=', and index {0} is where they end",
    "UNCLOSED_QUOTE": "the quoted value that opens at index {0} is never closed",
    "QUOTED_PAIR": "the '\\' at index {0} is not followed by a tab, a space or a visible character",
    "QUOTED_CHARACTER": "the character at index {0} is not one that a quoted value holds",
    "NO_VALUE": "index {0} is where a quoted value or a token character is missing after the '='",
    "DUPLICATE_PARAMETER": "the parameter at index {0} repeats the name of an earlier one",
}
# The message of a reason where it names no position: a write of a value refused for a parameter.
_UNPLACED: dict[Reason, str] = {
    "PARAMETER": "the media type has a parameter, and refuse_parameters refuses one",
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
    "TYPES": "the type of the media type is not one of types",
    "SUFFIXES": "the subtype of the media type is none of suffixes and has none of them",
}


# The field grammar's reasons. A minor version may add one.
FieldReason: TypeAlias = Literal[
    "NO_OPENING_QUOTE",
    "UNCLOSED_QUOTE",
    "QUOTED_PAIR",
    "QUOTED_CHARACTER",
    "AFTER_CLOSING_QUOTE",
    "LEADING_WHITESPACE",
    "TRAILING_WHITESPACE",
    "CR_LF_OR_NUL",
    "CONTROL",
    "BEYOND_ASCII",
]


class FieldSyntaxError(ValueError):
    """
    Raised by the field grammar where a text is no ``quoted-string`` or no ``field-value``, and
    where a value to write holds a character no quoted string can hold. It is no
    ``MediaTypeParserError``: no media type is read. The message holds numbers and no character of
    the text.

    Attributes:
        reason: Why, the first fault from the left.

            - ``'NO_OPENING_QUOTE'``: the text does not begin with ``"``, the empty text among them.
            - ``'UNCLOSED_QUOTE'``: no ``"`` closes the string that opens at ``index``.
            - ``'QUOTED_PAIR'``: the ``\\`` at ``index`` is not followed by a tab, a space or a
              visible ASCII character.
            - ``'QUOTED_CHARACTER'``: the character at ``index`` is one no quoted string holds: a
              control other than a tab, DEL, or a character beyond ASCII.
            - ``'AFTER_CLOSING_QUOTE'``: the text goes on after the closing ``"``.
            - ``'LEADING_WHITESPACE'``: a field value begins with a space or a tab.
            - ``'TRAILING_WHITESPACE'``: a field value ends in spaces or tabs, from ``index``.
            - ``'CR_LF_OR_NUL'``: a field value holds a CR, an LF or a NUL at ``index``.
            - ``'CONTROL'``: a field value holds another control, or DEL, at ``index``.
            - ``'BEYOND_ASCII'``: a field value holds a character beyond ASCII at ``index``.
        index: Where, as an index of code points into the text passed.
    """

    reason: FieldReason
    index: int

    def __init__(self, message: str, reason: FieldReason, index: int) -> None:
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


_FIELD_MESSAGES: dict[FieldReason, str] = {
    "NO_OPENING_QUOTE": "the text at index {0} does not begin with '\"'",
    "UNCLOSED_QUOTE": "the quoted string that opens at index {0} is never closed",
    "QUOTED_PAIR": "the '\\' at index {0} escapes no tab, space or visible character",
    "QUOTED_CHARACTER": "the character at index {0} is not one that a quoted string holds",
    "AFTER_CLOSING_QUOTE": "the text goes on at index {0}, after the closing '\"'",
    "LEADING_WHITESPACE": "the field value begins with whitespace, at index {0}",
    "TRAILING_WHITESPACE": "the field value ends in whitespace, from index {0}",
    "CR_LF_OR_NUL": "the field value holds a CR, an LF or a NUL at index {0}",
    "CONTROL": "the field value holds a control character at index {0}",
    "BEYOND_ASCII": "the field value holds a character beyond ASCII at index {0}",
}


def field_error(reason: FieldReason, at: int) -> FieldSyntaxError:
    """The field grammar's refusal, which holds its reason and index and nothing of the text."""
    return FieldSyntaxError(_FIELD_MESSAGES[reason].format(at), reason, at)


# The reasons of an Accept and a media range. A minor version may add one.
AcceptReason: TypeAlias = Literal[
    "NO_SLASH",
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
    "WEIGHT",
]
# The constraints of an Accept: its length alone. A minor version may add one.
AcceptConstraint: TypeAlias = Literal["MIN_LENGTH", "MAX_LENGTH"]


class AcceptParserError(ValueError):
    """
    Raised by an ``AcceptFormat`` of the library's refusals where it refuses a text or a write. It
    is always an ``AcceptSyntaxError`` or an ``AcceptConstraintError``. It is no
    ``MediaTypeParserError``: a field is no media type.
    """


class AcceptSyntaxError(AcceptParserError):
    """
    Raised when a text is no ``Accept`` field, or no media range read alone. The message holds
    numbers and no character of the text, and no attribute holds the text.

    Attributes:
        reason: Why: the first element refused decides, and within it the first fault that the
            order of the contract meets, the ``/``, the type, the subtype, each parameter from the
            left, and last the weight. The reasons of a media type keep their meanings, but that:

            - ``'NO_SLASH'``: the element holds no ``/``, and ``index`` is its first character.
            - ``'TYPE_LENGTH'``: the type is empty or of more than 127 characters.
            - ``'TYPE_CHARACTER'``: a ``*`` that is not the type of ``*/*`` among the characters.
            - ``'SUBTYPE_CHARACTER'``: a ``*`` that is not the whole subtype among them.
            - ``'DUPLICATE_PARAMETER'``: a second ``q`` among the names repeated.
            - ``'WEIGHT'``: the value of ``q`` is no ``qvalue``: ``index`` is the first character
              its grammar does not admit where it stands, the quote of a quoted value among them.
        index: Where, as an index of code points into the text passed, an ``int`` for every reason.
    """

    reason: AcceptReason
    index: int

    def __init__(self, message: str, reason: AcceptReason, index: int) -> None:
        super().__init__(message, reason, index)
        self.reason = reason
        self.index = index

    def __str__(self) -> str:
        return str(self.args[0])


class AcceptConstraintError(AcceptParserError):
    """
    Raised when a text, or the canonical text of a value to write, is of fewer code points than the
    format's ``min_length`` or of more than its ``max_length``. It holds nothing of the text.

    Attributes:
        constraint: ``'MIN_LENGTH'`` or ``'MAX_LENGTH'``, the default maximum among the second.
        bound: The figure the length was held to, in code points.
        count: The length held to it, in code points: of the text or the range read, or of the
            text a write would have written. Every constraint of an ``Accept`` is a length, so it
            is always an ``int``.
    """

    constraint: AcceptConstraint
    bound: int
    count: int

    def __init__(self, message: str, constraint: AcceptConstraint, bound: int, count: int) -> None:
        super().__init__(message, constraint, bound, count)
        self.constraint = constraint
        self.bound = bound
        self.count = count

    def __str__(self) -> str:
        return str(self.args[0])


_ACCEPT_MESSAGES: dict[AcceptReason, str] = {
    "NO_SLASH": "the media range that begins at index {0} holds no '/'",
    "TYPE_LENGTH": "the type of the media range, from index {0}, is empty or of more than 127 "
    "characters",
    "TYPE_CHARACTER": "the character at index {0} is not one that a type admits there",
    "SUBTYPE_LENGTH": "the subtype of the media range, from index {0}, is empty or of more than "
    "127 characters",
    "SUBTYPE_CHARACTER": "the character at index {0} is not one that a subtype admits there",
    "TRAILING_WHITESPACE": "the media range ends in whitespace, from index {0}, after no ';'",
    "SEPARATOR": "the character at index {0} is neither ';' nor the end of the media range",
    "PARAMETER_NAME": "the parameter is not a name and '=', and index {0} is where they end",
    "UNCLOSED_QUOTE": "the quoted value that opens at index {0} is never closed",
    "QUOTED_PAIR": "the '\\' at index {0} escapes no tab, space or visible character",
    "QUOTED_CHARACTER": "the character at index {0} is not one that a quoted value holds",
    "NO_VALUE": "index {0} is where a quoted value or a token character is missing after the '='",
    "DUPLICATE_PARAMETER": "the parameter at index {0} repeats the name of an earlier one",
    "WEIGHT": "the weight is no qvalue of 0 to 1 and up to three decimals, at index {0}",
}


def accept_syntax_error(reason: AcceptReason, at: int) -> AcceptSyntaxError:
    """The library's refusal of an Accept or a range, holding its reason and index alone."""
    return AcceptSyntaxError(_ACCEPT_MESSAGES[reason].format(at), reason, at)


def accept_constraint_error(
    name: AcceptConstraint, bound: int, count: int
) -> AcceptConstraintError:
    """The library's refusal of a length, holding its bound and the count, and nothing else."""
    least = name == "MIN_LENGTH"
    which = "fewer" if least else "more"
    option = "min_length" if least else "max_length"
    return AcceptConstraintError(
        f"the text is of {which} code points than {option} {bound}", name, bound, count
    )
