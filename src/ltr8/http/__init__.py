"""
Reads a media type as RFC 9110 section 8.3.1 writes it, with the names of RFC 6838 section 4.2 and
the structured syntax suffixes of RFC 6839, and writes it as one canonical text.

A ``MediaTypeFormat`` reads and writes under one set of options. ``MediaTypeFormat.STANDARD`` has
none: ``read`` reads a text strictly to a ``MediaType``, and ``write`` writes
one. A ``MediaType`` is a small immutable value of this library's own, since the standard library
has none that is exact: ``email.headerregistry`` reads more than the RFC does. It holds the type
and the subtype in lower case, the parameters by name in order, and the suffix.
``str(media_type)`` is its canonical text.

A refusal is what the format's refusal answers; the library's is a ``MediaTypeParserError``, which
is a ``ValueError``: a ``MediaTypeSyntaxError`` with a reason and an index, or a
``MediaTypeConstraintError`` that names the option broken. Beside each read is one whose name
begins ``try_``, which answers None in place of a refusal, and one that answers whether.

A text of more than 1,024 code points is refused before it is read, unless a format is made with a
larger ``max_length``, to 8,192 at most. A format takes the other options too: ``min_length``,
``refuse_parameters``, ``types`` and ``suffixes``.

An ``AcceptFormat`` reads the value of an ``Accept`` field, RFC 9110 section 12.5.1, to an
``Accept``, its ``MediaRange`` values in order, each with its weight; ``Accept.weight`` gives the
weight the field gives a media type. Its refusal is an ``AcceptParserError``, a ``ValueError``: an
``AcceptSyntaxError`` or an ``AcceptConstraintError``.

The grammar of a field, RFC 9110 section 5, is a set of functions apart from any media type: a
``tchar`` and a ``token``, a field's whitespace, the runs of each, the list rule, a
``quoted-string``, the writer of a parameter's value and a ``field-value``. Its refusal is a
``FieldSyntaxError``, a ``ValueError``.
"""

from ._accept import Accept, MediaRange
from ._accept_format import AcceptFormat
from ._errors import (
    AcceptConstraint,
    AcceptConstraintError,
    AcceptParserError,
    AcceptReason,
    AcceptSyntaxError,
    Constraint,
    FieldReason,
    FieldSyntaxError,
    MediaTypeConstraintError,
    MediaTypeParserError,
    MediaTypeSyntaxError,
    Reason,
)
from ._fields import (
    is_field_name,
    is_field_value,
    is_ows_char,
    is_quoted_string,
    is_tchar,
    is_token,
    list_element_end,
    list_element_start,
    ows_end,
    ows_start,
    parse_field_value,
    parse_quoted_string,
    token_end,
    token_or_quoted_string,
    token_start,
    try_parse_field_value,
    try_parse_quoted_string,
)
from ._format import MediaTypeFormat
from ._media_type import MediaType, is_media_type_name

__all__ = [
    "Accept",
    "AcceptConstraint",
    "AcceptConstraintError",
    "AcceptFormat",
    "AcceptParserError",
    "AcceptReason",
    "AcceptSyntaxError",
    "Constraint",
    "FieldReason",
    "FieldSyntaxError",
    "MediaRange",
    "MediaType",
    "MediaTypeConstraintError",
    "MediaTypeFormat",
    "MediaTypeParserError",
    "MediaTypeSyntaxError",
    "Reason",
    "is_field_name",
    "is_field_value",
    "is_media_type_name",
    "is_ows_char",
    "is_quoted_string",
    "is_tchar",
    "is_token",
    "list_element_end",
    "list_element_start",
    "ows_end",
    "ows_start",
    "parse_field_value",
    "parse_quoted_string",
    "token_end",
    "token_or_quoted_string",
    "token_start",
    "try_parse_field_value",
    "try_parse_quoted_string",
]

# Shown, and pickled, by the name a caller imports it by, a nested class by the package and its
# ``__qualname__``: ``MediaTypeFormat.ReadRefusal``.
for _public in (
    Accept,
    AcceptConstraintError,
    AcceptFormat,
    AcceptFormat.ReadRefusal,
    AcceptFormat.WriteRefusal,
    AcceptParserError,
    AcceptSyntaxError,
    FieldSyntaxError,
    MediaRange,
    MediaType,
    MediaTypeConstraintError,
    MediaTypeFormat,
    MediaTypeFormat.ReadRefusal,
    MediaTypeFormat.WriteRefusal,
    MediaTypeParserError,
    MediaTypeSyntaxError,
    is_field_name,
    is_field_value,
    is_media_type_name,
    is_ows_char,
    is_quoted_string,
    is_tchar,
    is_token,
    list_element_end,
    list_element_start,
    ows_end,
    ows_start,
    parse_field_value,
    parse_quoted_string,
    token_end,
    token_or_quoted_string,
    token_start,
    try_parse_field_value,
    try_parse_quoted_string,
):
    _public.__module__ = __name__
del _public
