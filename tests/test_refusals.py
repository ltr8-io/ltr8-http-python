"""What a refusal holds: its reason and index, a message that quotes nothing, and no text."""

import contextlib
import copy
import gc
import pickle
import sys
import traceback
from collections.abc import Callable
from typing import Any, get_args

import pytest

import ltr8.http as library
from ltr8.http import (
    MediaTypeConstraintError,
    MediaTypeFormat,
    MediaTypeParserError,
    MediaTypeSyntaxError,
)
from tests import STANDARD

SECRET = "SECRETx"
REFUSING = MediaTypeFormat(refuse_parameters=True)

# A text of each reason, the secret in it, and the reason and index it is refused at, read by
# ``STANDARD`` but for ``PARAMETER``, which ``REFUSING`` reads.
SAMPLES: dict[str, tuple[str, int | None]] = {
    "NO_SLASH": (SECRET, None),
    "MEDIA_RANGE": (f"{SECRET}/*", 8),
    "TYPE_LENGTH": ("/" + SECRET, 0),
    "TYPE_CHARACTER": (f"{SECRET}@/b", 7),
    "SUBTYPE_LENGTH": (f"{SECRET}/", 8),
    "SUBTYPE_CHARACTER": (f"{SECRET}/b@", 9),
    "TRAILING_WHITESPACE": (f"{SECRET}/b \t", 9),
    "SEPARATOR": (f"{SECRET}/b c", 10),
    "PARAMETER": (f"{SECRET}/b; {SECRET}=1", 11),
    "PARAMETER_NAME": (f"{SECRET}/b;c", 11),
    "UNCLOSED_QUOTE": (f'{SECRET}/b;c="d', 12),
    "QUOTED_PAIR": (f'{SECRET}/b;c="\\\x01"', 13),
    "QUOTED_CHARACTER": (f'{SECRET}/b;c="\x01"', 13),
    "NO_VALUE": (f"{SECRET}/b;c=;", 12),
    "DUPLICATE_PARAMETER": (f"{SECRET}/b;c=1;C=2", 14),
}
MESSAGES = {
    "NO_SLASH": "the text holds no '/'",
    "MEDIA_RANGE": "the '*' at index 8 makes a media range, which is no media type",
    "TYPE_LENGTH": "the type, from index 0, is empty or of more than 127 characters",
    "TYPE_CHARACTER": "the character at index 7 is not one that a type admits there",
    "SUBTYPE_LENGTH": "the subtype, from index 8, is empty or of more than 127 characters",
    "SUBTYPE_CHARACTER": "the character at index 9 is not one that a subtype admits there",
    "TRAILING_WHITESPACE": "the text ends in whitespace, from index 9, after no ';'",
    "SEPARATOR": "the character at index 10 is neither ';' nor the end of the text",
    "PARAMETER": "a parameter begins at index 11, and refuse_parameters refuses one",
    "PARAMETER_NAME": "the parameter is not a name and '=', and index 11 is where they end",
    "UNCLOSED_QUOTE": "the quoted value that opens at index 12 is never closed",
    "QUOTED_PAIR": "the '\\' at index 13 is not followed by a tab, a space or a visible character",
    "QUOTED_CHARACTER": "the character at index 13 is not one that a quoted value holds",
    "NO_VALUE": "index 12 is where a quoted value or a token character is missing after the '='",
    "DUPLICATE_PARAMETER": "the parameter at index 14 repeats the name of an earlier one",
}


def _format(reason: str) -> MediaTypeFormat:
    return REFUSING if reason == "PARAMETER" else STANDARD


def _refusal(text: str, fmt: MediaTypeFormat = STANDARD) -> MediaTypeSyntaxError:
    try:
        fmt.read(text)
    except MediaTypeSyntaxError as error:
        return error
    raise AssertionError(f"{text!r} was read")


def test_every_reason_has_a_sample_and_a_message() -> None:
    assert list(SAMPLES) == list(get_args(library.Reason)) == list(MESSAGES)
    assert len(SAMPLES) == 15
    # The sample of PARAMETER is read without the option.
    assert STANDARD.read(SAMPLES["PARAMETER"][0]).parameter(SECRET) == "1"


@pytest.mark.parametrize("reason", SAMPLES)
def test_the_reason_the_index_and_the_message_are_these(reason: str) -> None:
    text, index = SAMPLES[reason]
    error = _refusal(text, _format(reason))
    assert (error.reason, error.index) == (reason, index)
    assert (error.index is None) is (reason == "NO_SLASH")
    assert reason == "NO_SLASH" or type(error.index) is int
    assert str(error) == MESSAGES[reason]
    assert SECRET not in str(error)
    # A range that starts past 0, and a character beyond ASCII before it, move the index and no
    # other word of the message.
    shifted = "\U0001f600\U000000e9" + text
    moved = None
    try:
        _format(reason).read(shifted, 2)
    except MediaTypeSyntaxError as raised:
        moved = raised
    assert moved is not None
    assert moved.reason == reason
    assert moved.index == (None if index is None else index + 2)
    expected = MESSAGES[reason]
    if index is not None:
        expected = expected.replace(f"index {index}", f"index {index + 2}")
    assert str(moved) == expected


@pytest.mark.parametrize("reason", SAMPLES)
def test_no_attribute_holds_the_text_and_the_context_and_cause_are_empty(reason: str) -> None:
    fmt = _format(reason)
    error = _refusal(SAMPLES[reason][0], fmt)
    assert error.__context__ is None
    assert error.__cause__ is None
    assert error.args == (MESSAGES[reason], reason, SAMPLES[reason][1])
    assert vars(error) == {"reason": reason, "index": SAMPLES[reason][1]}
    assert SECRET not in repr(error)
    assert SECRET not in "".join(traceback.format_exception_only(error))
    # The refusal answered by a format, and by the read that raises for a part, hold none either.
    for read in (
        MediaTypeFormat(refuse_parameters=fmt.refuse_parameters).read,
        lambda t: fmt.read(t, 0, len(t)),
    ):
        with pytest.raises(MediaTypeSyntaxError) as raised:
            read(SAMPLES[reason][0])
        assert raised.value.__context__ is None
        assert raised.value.__cause__ is None
        assert SECRET not in repr(raised.value.args)


def test_the_refusal_of_a_str_subclass_shows_nothing_of_its_own() -> None:
    class Loud(str):
        __slots__ = ()

        def __repr__(self) -> str:
            return "LOUD"

        def __str__(self) -> str:
            return "LOUD"

    for reason, (text, _) in SAMPLES.items():
        error = _refusal(Loud(text), _format(reason))
        assert str(error) == MESSAGES[reason]
        assert "LOUD" not in repr(error.args)


@pytest.mark.parametrize("reason", SAMPLES)
def test_pickles_and_copies_whole(reason: str) -> None:
    error = _refusal(SAMPLES[reason][0], _format(reason))
    for other in (
        *(pickle.loads(pickle.dumps(error, protocol)) for protocol in range(5)),
        copy.copy(error),
        copy.deepcopy(error),
    ):
        assert type(other) is MediaTypeSyntaxError
        assert (other.reason, other.index, str(other), other.args) == (
            error.reason,
            error.index,
            str(error),
            error.args,
        )


CONSTRAINTS: dict[str, tuple[Any, str, str]] = {
    "MIN_LENGTH": (
        MediaTypeFormat(min_length=20),
        "a/b",
        "the text is of fewer code points than min_length 20",
    ),
    "MAX_LENGTH": (
        MediaTypeFormat(max_length=2),
        "a/b",
        "the text is of more code points than max_length 2",
    ),
    "TYPES": (
        MediaTypeFormat(types=["text"]),
        f"{SECRET}/b",
        "the type of the media type is not one of types",
    ),
    "SUFFIXES": (
        MediaTypeFormat(suffixes=["json"]),
        f"a/{SECRET}",
        "the subtype of the media type is none of suffixes and has none of them",
    ),
}


def test_every_constraint_has_a_case() -> None:
    assert list(CONSTRAINTS) == list(get_args(library.Constraint))


@pytest.mark.parametrize("constraint", CONSTRAINTS)
def test_a_constraint_is_named_and_the_message_is_as_stated(constraint: str) -> None:
    fmt, text, message = CONSTRAINTS[constraint]
    with pytest.raises(MediaTypeConstraintError) as raised:
        fmt.read(text)
    error = raised.value
    assert error.constraint == constraint
    assert str(error) == message
    bound = {"MIN_LENGTH": 20, "MAX_LENGTH": 2}.get(constraint)
    assert error.bound == bound
    count = 3 if bound is not None else None
    assert error.count == count
    assert error.args == (message, constraint, bound, count)
    assert vars(error) == {"constraint": constraint, "bound": bound, "count": count}
    assert error.__context__ is None
    assert error.__cause__ is None
    assert SECRET not in repr(error)
    assert isinstance(error, MediaTypeParserError)
    assert isinstance(error, ValueError)
    other = pickle.loads(pickle.dumps(error))
    assert (type(other), other.constraint, str(other)) == (
        MediaTypeConstraintError,
        constraint,
        message,
    )
    assert copy.deepcopy(error).args == error.args
    # The default maximum is the one a text is held to where none is set.
    with pytest.raises(
        MediaTypeConstraintError,
        match=r"^the text is of more code points than max_length 1024$",
    ):
        STANDARD.read("a/b;c=" + "d" * 1030)


def _holds_secret(error: BaseException) -> bool:
    """Whether the secret is in any attribute, note, argument or link of the refusal."""
    seen: list[object] = [error.args, repr(error), str(error), error.__cause__, error.__context__]
    seen.append(getattr(error, "__notes__", None))
    seen.extend(getattr(error, name) for name in dir(error) if not name.startswith("__"))
    seen.extend(vars(error).values())
    return any(SECRET in repr(item) for item in seen)


def test_no_path_of_a_refusal_holds_any_of_the_text() -> None:
    reads: list[Callable[[MediaTypeFormat, str], object]] = [
        lambda f, t: f.read(t),
        lambda f, t: MediaTypeFormat(refuse_parameters=f.refuse_parameters).read(t),
        lambda f, t: MediaTypeFormat(
            max_length=8192, min_length=2, refuse_parameters=f.refuse_parameters
        ).read(t),
        lambda f, t: f.read(t, 0, len(t)),
        lambda f, t: f.read("\U0001f600" + t, 1),
    ]
    refused = 0
    for reason, (text, _) in SAMPLES.items():
        for read in reads:
            with pytest.raises(MediaTypeSyntaxError) as raised:
                read(_format(reason), text)
            assert raised.value.reason == reason
            assert not _holds_secret(raised.value)
            refused += 1
    # A text past the limit, a text short of it, and a media type that an option refuses.
    for fmt, text in (
        (MediaTypeFormat(max_length=3), SECRET + "/b"),
        (MediaTypeFormat(min_length=40), SECRET + "/b"),
        (MediaTypeFormat(types=["text"]), SECRET + "/b"),
        (MediaTypeFormat(suffixes=["json"]), "a/" + SECRET),
    ):
        with pytest.raises(MediaTypeConstraintError) as limited:
            fmt.read(text)
        assert not _holds_secret(limited.value)
        refused += 1
    # A write of a media type with a parameter, which refuse_parameters refuses.
    with pytest.raises(MediaTypeSyntaxError) as written:
        REFUSING.write(STANDARD.read(f"{SECRET}/b;{SECRET}={SECRET}"))
    # At the first parameter of the canonical text, ``secretx/b;``, as its read refuses it.
    assert (written.value.reason, written.value.index) == ("PARAMETER", 10)
    assert str(written.value) == "a parameter begins at index 10, and refuse_parameters refuses one"
    assert written.value.args == (str(written.value), "PARAMETER", 10)
    assert not _holds_secret(written.value)
    refused += 1
    assert refused == 5 * 15 + 5
    # The type of a wrong argument is named, and nothing of the argument is.
    with pytest.raises(TypeError) as wrong:
        STANDARD.read(SECRET.encode())  # type: ignore[arg-type]
    assert SECRET not in str(wrong.value)


def test_the_error_types() -> None:
    assert MediaTypeSyntaxError.__mro__[1:3] == (MediaTypeParserError, ValueError)
    assert MediaTypeConstraintError.__mro__[1:3] == (MediaTypeParserError, ValueError)
    assert MediaTypeParserError.__mro__[1] is ValueError
    # A refusal is the type itself and is not wrapped in another.
    for reason, (text, _) in SAMPLES.items():
        assert type(_refusal(text, _format(reason))) is MediaTypeSyntaxError, reason


def test_says_the_same_where_the_digits_of_an_int_are_limited() -> None:
    before = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(640)
    try:
        for reason, (text, _) in SAMPLES.items():
            assert str(_refusal(text, _format(reason))) == MESSAGES[reason]
        with pytest.raises(MediaTypeConstraintError, match=r"max_length 2$"):
            MediaTypeFormat(max_length=2).read("a/bcd")
    finally:
        sys.set_int_max_str_digits(before)


def test_a_refusal_leaves_no_cycle_for_the_collector() -> None:
    gc.collect()
    gc.disable()
    try:
        for _ in range(200):
            for reason, (text, _) in SAMPLES.items():
                _format(reason).try_read(text)
                try:
                    _format(reason).read(text)
                except MediaTypeSyntaxError as error:
                    del error
            with contextlib.suppress(MediaTypeConstraintError):
                MediaTypeFormat(max_length=1).read("a/b")
        assert gc.collect() == 0
    finally:
        gc.enable()


def test_a_repeated_name_is_refused_after_its_value_is_read_and_before_what_follows() -> None:
    # The value's own fault is met first, and the repeat before the character after the value.
    def _reason(text: str) -> tuple[str, int | None]:
        with pytest.raises(MediaTypeSyntaxError) as raised:
            STANDARD.read(text)
        return raised.value.reason, raised.value.index

    assert _reason("a/b;c=1;C=") == ("NO_VALUE", 10)
    assert _reason('a/b;c=1;C="x') == ("UNCLOSED_QUOTE", 10)
    assert _reason('a/b;c=1;C="\\\x01"') == ("QUOTED_PAIR", 11)
    assert _reason("a/b;c=1;C=2") == ("DUPLICATE_PARAMETER", 8)
    assert _reason("a/b;c=1;C=2 ;") == ("DUPLICATE_PARAMETER", 8)
    assert _reason("a/b;c=1;C=2\x01") == ("DUPLICATE_PARAMETER", 8)
    assert _reason('a/b;c=1;C="2"x') == ("DUPLICATE_PARAMETER", 8)
