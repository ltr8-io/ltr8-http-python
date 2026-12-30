"""
The format as a caller meets it: a refusal of its own and what it is handed, the quiet reads that
make no exception, the write rule, the writes of a text and of its parts, and a binding made by
shape alone.
"""

import inspect
import pickle
import random
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import FrameType
from typing import Any, get_args, get_type_hints

import pytest

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeFormat,
    MediaTypeParserError,
    MediaTypeSyntaxError,
    Reason,
)
from tests import LONE, STANDARD

_LIBRARY = str(Path(MediaTypeFormat.__init__.__code__.co_filename).parent)


class Caught(Exception):
    """A caller's own refusal, which holds what it was handed."""

    def __init__(self, *handed: object) -> None:
        super().__init__(*handed)
        self.handed = handed


class Refusal:
    """A refusal of the caller's, read or write, answering its exception with all it is handed."""

    def __init__(self) -> None:
        self.calls = 0

    def syntax(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("syntax", *handed)

    def length(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("length", *handed)

    def constraint(self, *handed: object) -> Exception:
        self.calls += 1
        return Caught("constraint", *handed)


def _caught(call: Callable[[], object]) -> tuple[object, ...]:
    with pytest.raises(Caught) as caught:
        call()
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    return caught.value.handed


def _parts(text: str, pos: int, endpos: int, slash: int, subtype_end: int) -> tuple[int, ...]:
    return (pos, endpos, slash, subtype_end)


def _reads(fmt: MediaTypeFormat) -> list[Callable[..., object]]:
    return [
        fmt.read,
        fmt.read_str,
        lambda text, *rest: fmt.read_value(text, _parts, *rest),
    ]


def test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why() -> None:
    reader = Refusal()
    fmt = MediaTypeFormat(max_length=12, types=["text"], read_refusal=reader)
    text = "\U0001f600 a/b;c"
    for read in _reads(fmt):
        handed = _caught(lambda read=read: read(text, 2))  # type: ignore[misc]
        assert handed[0] == "syntax"
        assert handed[1] is text
        assert handed[2:] == (2, 7, fmt, "PARAMETER_NAME", 7)
        handed = _caught(lambda read=read: read(text, 2, 3))  # type: ignore[misc]
        assert handed == ("syntax", text, 2, 3, fmt, "NO_SLASH", None)
        long = "a/b;c=" + "d" * 20
        handed = _caught(lambda read=read, long=long: read(long, 0, 99))  # type: ignore[misc]
        assert handed == ("length", long, 0, 26, fmt, "MAX_LENGTH", 26, 12)
        # Characters beyond U+FFFF are counted in code points, one each.
        wide = 'a/b;c="' + "\U0001f600" * 10 + '"'
        handed = _caught(lambda read=read, wide=wide: read(wide))  # type: ignore[misc]
        assert handed[1] is wide
        assert handed[2:] == (0, 18, fmt, "MAX_LENGTH", 18, 12)
        # An option on the value is handed where the parts stand, as indexes into the text.
        other = "xx Image/SVG"
        handed = _caught(lambda read=read, other=other: read(other, 3))  # type: ignore[misc]
        assert handed[1] is other
        assert handed[2:] == (3, 12, fmt, "TYPES", 8, 12)
        # The subtype ends where its parameters begin, and not at the range's end.
        other = "Image/SV;a=b"
        handed = _caught(lambda read=read, other=other: read(other))  # type: ignore[misc]
        assert handed[2:] == (0, 12, fmt, "TYPES", 5, 8)
    assert reader.calls == 18


def test_a_read_refusal_of_a_minimum_is_handed_the_count_and_the_bound() -> None:
    fmt = MediaTypeFormat(min_length=6, read_refusal=Refusal())
    assert _caught(lambda: fmt.read("a/\U0001f600\U0001f600")) == (
        "length",
        "a/\U0001f600\U0001f600",
        0,
        4,
        fmt,
        "MIN_LENGTH",
        4,
        6,
    )


def test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception() -> None:
    reader, writer = Refusal(), Refusal()
    texts = [
        "text",
        "a/*",
        "a/b;c",
        "a/b;c=" + "d" * 9000,
        f'a/b;c="{LONE}"',
        "a/b ",
        'a/b;c="\\',
        "a/b;c=1;C=2",
        "\U000000e9/b",
        "a/b;" + ";".join(f"n{n}=1" for n in range(200)) + ";n0=2",
    ]
    for options in ({}, {"max_length": 8}, {"types": ["x"]}, {"refuse_parameters": True}):
        fmt = MediaTypeFormat(read_refusal=reader, write_refusal=writer, **options)
        for text in texts:
            with _no_exception_raised():
                assert fmt.try_read(text) is None
                assert fmt.try_read_str(text) is None
                assert fmt.try_read_value(text, _parts) is None
                assert fmt.is_valid(text) is False
                assert fmt.is_writable_str(text) is False
                assert fmt.is_writable_value(text, 0, len(text), 1, 3) is False
        with _no_exception_raised():
            long = STANDARD.read("a/b;c=" + "d" * 1000)
            assert fmt.is_writable(long) is not bool(options)
            # Parts that are not where a read finds them are not writable, and raise nothing.
            assert fmt.is_writable_value("a/b", 0, 3, 2, 3) is False
            assert fmt.is_writable_value("a/b", 0, 3, 1, 2) is False
    assert (reader.calls, writer.calls) == (0, 0)


@contextmanager
def _no_exception_raised() -> Iterator[None]:
    # Every exception raised in a frame of Python is an event of the tracer, caught or not. The
    # frames held are this library's.
    raised: list[str] = []

    def trace(frame: FrameType, event: str, argument: Any) -> Any:
        if event == "exception" and _LIBRARY in frame.f_code.co_filename:
            raised.append(f"{argument[0].__name__} in {frame.f_code.co_name}")
        return trace

    before = sys.gettrace()
    sys.settrace(trace)
    try:
        yield
    finally:
        sys.settrace(before)
    assert raised == []


def test_a_wrong_type_still_raises_from_a_quiet_read() -> None:
    for read in (STANDARD.try_read, STANDARD.try_read_str, STANDARD.is_valid):
        with pytest.raises(TypeError):
            read(b"a/b")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            read("a/b", 1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        STANDARD.is_writable("a/b")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        STANDARD.is_writable_value("a/b", 0, 3, 1.0, 3)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        STANDARD.is_writable_str(b"a/b")  # type: ignore[arg-type]


def test_a_write_refusal_is_handed_text_and_never_the_media_type() -> None:
    writer = Refusal()
    fmt = MediaTypeFormat(max_length=10, suffixes=["json"], write_refusal=writer)
    assert _caught(lambda: fmt.write_str("a/b;c")) == ("syntax", "a/b;c", fmt, "PARAMETER_NAME", 5)
    assert _caught(lambda: fmt.write_str("ab")) == ("syntax", "ab", fmt, "NO_SLASH", None)
    assert _caught(lambda: fmt.write_str("a/b;c=12345")) == ("length", fmt, "MAX_LENGTH", 11, 10)
    text = "Text/Plain"
    handed = _caught(lambda: fmt.write_str(text))
    assert handed == ("constraint", text, fmt, "SUFFIXES", 4, 10)
    assert handed[1] is text
    # A media type is handed as its canonical text, made only for the refusal, and its length
    # is counted and not made.
    media_type = STANDARD.read('Text/Plain; A="b"')
    assert _caught(lambda: fmt.write(media_type)) == (
        "length",
        fmt,
        "MAX_LENGTH",
        14,
        10,
    )
    plain = STANDARD.read("Text/Plain")
    assert _caught(lambda: fmt.write(plain)) == (
        "constraint",
        "text/plain",
        fmt,
        "SUFFIXES",
        4,
        10,
    )
    # The parts of a range are handed the range's text, each index from its start, and the
    # caller's own text where the range is all of it.
    field = "Content-Type: a/b;c"
    assert _caught(lambda: fmt.write_value(field, 14, 19, 15, 17)) == (
        "syntax",
        "a/b;c",
        fmt,
        "PARAMETER_NAME",
        5,
    )
    handed = _caught(lambda: fmt.write_value(text, 0, 10, 4, 10))
    assert handed == ("constraint", text, fmt, "SUFFIXES", 4, 10)
    assert handed[1] is text

    # A slice of a whole plain ``str`` is that ``str``: a subclass shows a copy where one is made.
    class Text(str):
        __slots__ = ()

    own = Text("Text/Plain")
    handed = _caught(lambda: fmt.write_value(own, 0, 10, 4, 10))
    assert handed[1] is own
    handed = _caught(lambda: fmt.write_value(own, -1, 99, 4, 10))
    assert handed[1] is own
    handed = _caught(lambda: fmt.write_value(own, 1, 10, 4, 10))
    assert type(handed[1]) is str
    assert _caught(lambda: fmt.write_value("a/b;c=12345", 0, 99, 1, 3)) == (
        "length",
        fmt,
        "MAX_LENGTH",
        11,
        10,
    )
    least = MediaTypeFormat(min_length=12, write_refusal=writer)
    assert _caught(lambda: least.write(plain)) == ("length", least, "MIN_LENGTH", 10, 12)
    assert writer.calls == 13


def test_refuse_parameters_refuses_as_syntax_and_a_value_as_its_text() -> None:
    reader, writer = Refusal(), Refusal()
    fmt = MediaTypeFormat(
        refuse_parameters=True, types=["x"], read_refusal=reader, write_refusal=writer
    )
    text = "\U0001f600 a/b; c=d"
    for read in _reads(fmt):
        handed = _caught(lambda read=read: read(text, 2))  # type: ignore[misc]
        assert handed[1] is text
        assert handed[2:] == (2, 10, fmt, "PARAMETER", 7)
    assert reader.calls == 3
    # A media type is handed as its canonical text, with the index the read of that text gives,
    # before the option on the type is judged. A write of a text keeps the read's index.
    media_type = STANDARD.read('Text/Plain; A="b c"')
    assert _caught(lambda: fmt.write(media_type)) == (
        "syntax",
        'text/plain;a="b c"',
        fmt,
        "PARAMETER",
        11,
    )
    assert _caught(lambda: fmt.read('text/plain;a="b c"'))[5:] == ("PARAMETER", 11)
    assert _caught(lambda: fmt.write_str("a/b; c=d")) == ("syntax", "a/b; c=d", fmt, "PARAMETER", 5)
    field = "Content-Type: a/b; c=d"
    assert _caught(lambda: fmt.write_value(field, 14, 22, 15, 17)) == (
        "syntax",
        "a/b; c=d",
        fmt,
        "PARAMETER",
        5,
    )
    assert writer.calls == 3
    # The library's own: of a range, the index from the larger text's start.
    own = MediaTypeFormat(refuse_parameters=True)
    writes: list[tuple[Callable[[], str], int]] = [
        (lambda: own.write(media_type), 11),
        (lambda: own.write_str("a/b; c=d"), 5),
        (lambda: own.write_value(field, 14, 22, 15, 17), 19),
    ]
    for write, index in writes:
        with pytest.raises(MediaTypeSyntaxError) as refused:
            write()
        assert (refused.value.reason, refused.value.index) == ("PARAMETER", index)
        assert str(refused.value) == (
            f"a parameter begins at index {index}, and refuse_parameters refuses one"
        )
    assert not own.is_writable(media_type)
    assert not own.is_writable_str("a/b; c=d")
    assert not own.is_writable_value(field, 14, 22, 15, 17)
    assert own.write(STANDARD.read("a/b")) == "a/b"
    assert own.write_value("x a/b; ", 2, 7, 3, 5) == "a/b; "


def test_parts_that_no_read_hands_are_a_value_error_after_the_length() -> None:
    for parts in ((2, 3), (1, 2), (1, 4), (-1, 3), (3, 3)):
        with pytest.raises(ValueError, match=r"^slash and subtype_end are not where") as raised:
            STANDARD.write_value("a/b", 0, 3, *parts)
        assert type(raised.value) is ValueError
        assert not STANDARD.is_writable_value("a/b", 0, 3, *parts)
    # With no slash in the range, the parts are its end, and the write is refused for it.
    with pytest.raises(MediaTypeSyntaxError) as refused:
        STANDARD.write_value("ab", 0, 2, 2, 2)
    assert (refused.value.reason, refused.value.index) == ("NO_SLASH", None)
    with pytest.raises(ValueError, match=r"^slash and subtype_end"):
        STANDARD.write_value("ab", 0, 2, -1, 2)
    # The length is judged first, whatever the parts.
    with pytest.raises(MediaTypeConstraintError) as broken:
        MediaTypeFormat(max_length=2).write_value("a/b", 0, 3, 0, 0)
    assert broken.value.constraint == "MAX_LENGTH"
    # The subtype ends at the range's end, and not at the text's.
    assert STANDARD.write_value("a/bc", 0, 3, 1, 3) == "a/b"


# A range refused for each reason a read gives, at the range's first index, within it, and at its
# last, and the end, where the reason names it.
_REFUSED_RANGES = (
    ("@ext/plain", "TYPE_CHARACTER", 0),
    ("text/pl@in", "SUBTYPE_CHARACTER", 7),
    ("text/plai@", "SUBTYPE_CHARACTER", 9),
    ("/plain", "TYPE_LENGTH", 0),
    ("text/", "SUBTYPE_LENGTH", 5),
    ("text/plain ", "TRAILING_WHITESPACE", 10),
    ('text/plain;a=b"', "SEPARATOR", 14),
    ("text/plain;a b", "PARAMETER_NAME", 12),
    # Read and written under refuse_parameters, as the reason is that option's.
    ("text/plain ; a b", "PARAMETER", 13),
    ('text/plain;a="b', "UNCLOSED_QUOTE", 13),
    ('text/plain;a="\\\x01"', "QUOTED_PAIR", 14),
    ('text/plain;a="\x01"', "QUOTED_CHARACTER", 14),
    ("text/plain;a=", "NO_VALUE", 13),
    ("text/plain;a=1;A=2", "DUPLICATE_PARAMETER", 15),
    ("*/plain", "MEDIA_RANGE", 0),
    ("text/*", "MEDIA_RANGE", 5),
    ("textplain", "NO_SLASH", None),
)


def _found_parts(text: str, pos: int, endpos: int) -> tuple[int, int]:
    """Where a read finds the ``/`` and the subtype's end in the range, by the hub's rule."""
    slash = text.find("/", pos, endpos)
    if slash < 0:
        return endpos, endpos
    end = slash + 1
    while end < endpos and text[end] not in "; \t":
        end += 1
    return slash, end


def test_a_write_by_parts_of_a_range_refuses_at_the_index_the_read_of_the_range_gives() -> None:
    reasons = {reason for _, reason, _ in _REFUSED_RANGES}
    assert reasons == set(get_args(Reason))
    for given, reason, at in _REFUSED_RANGES:
        refuse = reason == "PARAMETER"
        fmt = MediaTypeFormat(refuse_parameters=refuse)
        # Text on both sides, a character beyond U+FFFF before, that a read past either end takes.
        text = "x\U0001f600" + given + "@;a"
        pos, endpos = 2, 2 + len(given)
        slash, subtype_end = _found_parts(text, pos, endpos)
        with pytest.raises(MediaTypeSyntaxError) as read:
            fmt.read(text, pos, endpos)
        with pytest.raises(MediaTypeSyntaxError) as written:
            fmt.write_value(text, pos, endpos, slash, subtype_end)
        expected = None if at is None else pos + at
        assert (read.value.reason, read.value.index) == (reason, expected), given
        assert (written.value.reason, written.value.index) == (reason, expected), given
        # The message names the same index, counted in the caller's own text.
        assert str(written.value) == str(read.value), given
        assert not fmt.is_writable_value(text, pos, endpos, slash, subtype_end)
        # The library's refusal given by its name is the library's refusal.
        named = MediaTypeFormat(
            refuse_parameters=refuse, write_refusal=MediaTypeFormat.DEFAULT_WRITE_REFUSAL
        )
        with pytest.raises(MediaTypeSyntaxError) as by_name:
            named.write_value(text, pos, endpos, slash, subtype_end)
        assert by_name.value.index == expected
        # A caller's refusal is handed the range's text, its index from that text's start.
        mine = MediaTypeFormat(refuse_parameters=refuse, write_refusal=Refusal())
        with pytest.raises(Caught) as caught:
            mine.write_value(text, pos, endpos, slash, subtype_end)
        assert caught.value.handed == ("syntax", given, mine, reason, at), given
        # The text and the index handed are a pair: what stands at the index of the range's text is
        # what stands at the library's index of the caller's text, up to the range's end.
        handed_text, handed_at = caught.value.handed[1], caught.value.handed[4]
        if expected is not None:
            assert handed_text[handed_at:] == text[expected:endpos], given


def test_the_librarys_refusals_hold_nothing_of_what_they_are_handed() -> None:
    secret = "SECRET/\U0001f600"
    for call in (
        lambda: STANDARD.read(secret),
        lambda: MediaTypeFormat(max_length=3).read(secret),
        lambda: MediaTypeFormat(types=["a"]).read("SECRET/x"),
        lambda: STANDARD.write_str(secret),
        lambda: MediaTypeFormat(types=["a"]).write_str("SECRET/x"),
        lambda: MediaTypeFormat(types=["a"]).write(STANDARD.read("SECRET/x")),
        lambda: MediaTypeFormat(max_length=3).write_value(secret, 0, 8, 6, 8),
    ):
        with pytest.raises((MediaTypeSyntaxError, MediaTypeConstraintError)) as caught:
            call()
        error = caught.value
        assert type(error) in {MediaTypeSyntaxError, MediaTypeConstraintError}
        assert "SECRET" not in str(error).upper()
        assert "SECRET" not in repr(error.args).upper()
        assert all(type(arg) in {str, int, type(None)} for arg in error.args)
        assert error.__context__ is None
        assert error.__cause__ is None
        assert "SECRET" not in repr(vars(error)).upper()
    # The library's refusal ignores what it is handed but the bound and the count: the same error
    # for any text.
    read = MediaTypeFormat.DEFAULT_READ_REFUSAL
    one = read.syntax("a/b;c", 0, 5, STANDARD, "PARAMETER_NAME", 5)
    two = read.syntax("other", 1, 3, MediaTypeFormat(max_length=9), "PARAMETER_NAME", 5)
    assert one.args == two.args
    assert one.args[0] == "the parameter is not a name and '=', and index 5 is where they end"
    assert read.length("x", 0, 1, STANDARD, "MAX_LENGTH", 3000, 1024).args == (
        "the text is of more code points than max_length 1024",
        "MAX_LENGTH",
        1024,
        3000,
    )
    assert read.constraint("x/y", 0, 3, STANDARD, "TYPES", 1, 3).args == (
        "the type of the media type is not one of types",
        "TYPES",
        None,
        None,
    )
    write = MediaTypeFormat.DEFAULT_WRITE_REFUSAL
    assert write.length(STANDARD, "MIN_LENGTH", 1, 4).args == (
        "the text is of fewer code points than min_length 4",
        "MIN_LENGTH",
        4,
        1,
    )
    assert write.syntax("a/b;c", STANDARD, "PARAMETER_NAME", 5).args == one.args
    assert write.constraint("x/y", STANDARD, "SUFFIXES", 1, 3).args[1:] == ("SUFFIXES", None, None)


_PIECES = [
    "a",
    "B",
    "/",
    ";",
    "=",
    " ",
    "\t",
    '"',
    "\\",
    "+",
    "*",
    "json",
    "Text",
    "c=d",
    'q="x\\"y"',
    "\U000000e9",
    "\U0001f600",
    LONE,
    ",",
    "!",
]


def _texts(seed: int, count: int) -> Iterator[str]:
    """Media types of names, parameters and whitespace, most read, some with a piece more."""
    random_ = random.Random(seed)
    names = ["a", "B", "Text", "json", "x+json", "a+b", "vnd.x", "image", "c-d", "!x"]
    values = ["1", "B", '""', '"a b"', '"x\\"y"', '"\\\\"', "json", '"\U000000e9"']
    for _ in range(count):
        parts = [random_.choice(names), "/", random_.choice(names)]
        for _ in range(random_.randrange(0, 4)):
            parts += [random_.choice(["", " ", "\t "]), ";", random_.choice(["", " "])]
            if random_.random() < 0.8:
                parts += [random_.choice(names), "=", random_.choice(values)]
        if random_.random() < 0.3:
            parts.insert(random_.randrange(0, len(parts) + 1), random_.choice(_PIECES))
        yield "".join(parts)


def _formats(seed: int) -> Iterator[MediaTypeFormat]:
    random_ = random.Random(seed)
    while True:
        try:
            yield MediaTypeFormat(
                max_length=random_.choice([None, 3, 8, 20, 8192]),
                min_length=random_.choice([None, 0, 3, 6, 12]),
                refuse_parameters=random_.choice([None, False, True]),
                types=random_.choice([None, ["a"], ["text", "b"]]),
                suffixes=random_.choice([None, ["json"], ["a", "b"]]),
            )
        except ValueError:
            continue


def test_what_a_format_reads_it_writes_and_reads_back_but_for_the_least_length() -> None:
    read = shorter = 0
    formats = _formats(21)
    for text in _texts(22, 30_000):
        fmt = next(formats)
        media_type = fmt.try_read(text)
        if media_type is None:
            assert not fmt.is_writable_str(text)
            continue
        read += 1
        # The text as read is written as given, and by the parts a value function is handed.
        assert fmt.write_str(text) == text
        parts = fmt.read_value(text, _parts)
        assert fmt.write_value(text, *parts) == text
        assert fmt.is_writable_value(text, *parts)
        # The media type is written to its canonical text, which reads back to it, and is never
        # longer than the text read: it is refused only where it is shorter than the least.
        written = str(media_type)
        assert len(written) <= len(text)
        if fmt.is_writable(media_type):
            assert fmt.write(media_type) == written
            assert fmt.read(written) == media_type
        else:
            shorter += 1
            assert len(written) < fmt.min_length
            with pytest.raises(MediaTypeConstraintError) as refused:
                fmt.write(media_type)
            assert (refused.value.constraint, refused.value.bound) == ("MIN_LENGTH", fmt.min_length)
    assert read > 1_000
    assert shorter > 10


def test_a_refused_write_answers_nothing_and_a_written_text_reads_back() -> None:
    checked = syntax = 0
    formats = _formats(23)
    wide = MediaTypeFormat(max_length=8192)
    for text in _texts(24, 30_000):
        media_type = wide.try_read(text)
        if media_type is None:
            continue
        fmt = next(formats)
        writable = fmt.is_writable(media_type)
        if not writable:
            # Refused as a read of the canonical text is refused: of the same kind, for the same
            # constraint and bound, or the same reason at the same index.
            with pytest.raises(MediaTypeParserError) as write:
                fmt.write(media_type)
            with pytest.raises(MediaTypeParserError) as read:
                fmt.read(str(media_type))
            assert type(read.value) is type(write.value)
            assert vars(read.value).keys() - {"count"} == vars(write.value).keys() - {"count"}
            for name in vars(read.value).keys() - {"count"}:
                assert getattr(read.value, name) == getattr(write.value, name)
            if isinstance(write.value, MediaTypeSyntaxError):
                assert write.value.reason == "PARAMETER"
                assert type(write.value.index) is int
                syntax += 1
            continue
        written = fmt.write(media_type)
        checked += 1
        assert written == str(media_type)
        assert fmt.read(written) == media_type
        assert fmt.read_str(written) == fmt.write_str(written) == written
    assert checked > 500
    assert syntax > 100


def test_a_value_function_is_called_once_after_the_text_is_judged_and_never_answers_none() -> None:
    calls: list[tuple[object, ...]] = []

    def value(*handed: Any) -> int:
        calls.append(handed)
        return len(calls)

    text = "xx Text/Plain;a=b"
    assert STANDARD.read_value(text, value, 3) == 1
    assert calls == [(text, 3, 17, 7, 13)]
    assert calls[0][0] is text
    calls.clear()
    fmt = MediaTypeFormat(types=["image"])
    with pytest.raises(MediaTypeConstraintError):
        fmt.read_value(text, value, 3)
    assert fmt.try_read_value(text, value, 3) is None
    assert STANDARD.try_read_value("a/b;c", value) is None
    assert calls == []
    # A value function that answers None breaks its type, and is held to it at run time.
    nothing: Any = lambda *handed: None  # noqa: E731
    reads: list[Callable[..., object]] = [STANDARD.read_value, STANDARD.try_read_value]
    for read in reads:
        with pytest.raises(TypeError, match=r"^the value function answered None"):
            read("a/b", nothing)


def test_the_range_is_held_to_the_text_and_a_default_end_is_its_end() -> None:
    text = "a/b;c=d"
    handed: list[tuple[int, ...]] = []

    def value(text: str, pos: int, endpos: int, slash: int, subtype_end: int) -> int:
        handed.append((pos, endpos, slash, subtype_end))
        return 0

    for pos, endpos in ((0, sys.maxsize), (-5, 99), (0, 7), (-1, 2**70)):
        STANDARD.read_value(text, value, pos, endpos)
    STANDARD.read_value(text, value)
    assert handed == [(0, 7, 1, 3)] * 5
    assert STANDARD.write_value(text, -3, 99, 1, 3) == text
    assert STANDARD.write_value(text, 0, sys.maxsize, 1, 3) == text
    # An end before the start is the empty range at the start.
    with pytest.raises(MediaTypeSyntaxError) as refused:
        STANDARD.read(text, 4, 2)
    assert (refused.value.reason, refused.value.index) == ("NO_SLASH", None)
    refusal = Refusal()
    fmt = MediaTypeFormat(read_refusal=refusal)
    assert _caught(lambda: fmt.read(text, 4, 2)) == (
        "syntax",
        text,
        4,
        4,
        fmt,
        "NO_SLASH",
        None,
    )
    assert _caught(lambda: fmt.read(text, 50)) == (
        "syntax",
        text,
        7,
        7,
        fmt,
        "NO_SLASH",
        None,
    )
    assert fmt.read(text, -9, 3) == STANDARD.read("a/b")
    assert fmt.read_str(text, -9, 3) == "a/b"


def test_a_format_is_shared_between_threads() -> None:
    fmt = MediaTypeFormat(types=["text", "image"], max_length=64)
    texts = [f"text/x{n};a={n}" if n % 2 else f"image/y{n}" for n in range(200)]
    errors: list[BaseException] = []

    def work() -> None:
        try:
            for text in texts * 20:
                media_type = fmt.read(text)
                assert fmt.write(media_type) == text
                assert fmt.write_str(text) == text
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


def test_a_format_of_the_callers_refusals_compares_and_pickles_by_them() -> None:
    reader = Refusal()
    fmt = MediaTypeFormat(read_refusal=reader)
    assert fmt == MediaTypeFormat(read_refusal=reader)
    assert fmt != MediaTypeFormat(read_refusal=Refusal())
    assert fmt != STANDARD
    assert repr(fmt).startswith("MediaTypeFormat(read_refusal=<")
    # The write refusal is of the format as much as the read refusal is.
    writer = Refusal()
    writing = MediaTypeFormat(write_refusal=writer)
    assert writing == MediaTypeFormat(write_refusal=writer)
    assert hash(writing) == hash(MediaTypeFormat(write_refusal=writer))
    assert writing != MediaTypeFormat(write_refusal=Refusal())
    assert writing != STANDARD
    # The library's own are the format of none.
    assert (
        MediaTypeFormat(
            read_refusal=MediaTypeFormat.DEFAULT_READ_REFUSAL,
            write_refusal=MediaTypeFormat.DEFAULT_WRITE_REFUSAL,
        )
        == STANDARD
    )
    assert pickle.loads(pickle.dumps(STANDARD)) == STANDARD
    with pytest.raises(TypeError, match="read_refusal has no method syntax, which a refusal"):
        MediaTypeFormat(read_refusal=object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="write_refusal has no method syntax"):
        MediaTypeFormat(write_refusal=3)  # type: ignore[arg-type]

    class Half:
        def syntax(self, *handed: object) -> Exception:
            return ValueError()

        def length(self, *handed: object) -> Exception:
            return ValueError()

    with pytest.raises(TypeError, match="read_refusal has no method constraint"):
        MediaTypeFormat(read_refusal=Half())  # type: ignore[arg-type]


# A caller that binds a field's type to one read and one write, by shape and with no table of
# names, as a serializer of a schema would.


def _bindings(fmt: MediaTypeFormat) -> dict[str, tuple[Callable[..., Any], Callable[..., Any]]]:
    """For each type a read answers, the one read of a text and the one write of that type."""
    reads: dict[Any, list[Callable[..., Any]]] = {}
    writes: dict[Any, list[Callable[..., Any]]] = {}
    for name, member in inspect.getmembers(fmt, inspect.ismethod):
        if name.startswith("_"):
            continue
        hints = get_type_hints(member)
        parameters = list(inspect.signature(member).parameters.values())
        answer = hints.get("return")
        # A quiet read answers a union with None, and the check a bool: neither is a read bound.
        shape = [p.name for p in parameters] == ["text", "pos", "endpos"]
        if shape and answer is not bool and not getattr(answer, "__args__", None):
            reads.setdefault(answer, []).append(member)
        if (
            len(parameters) == 1
            and answer is str
            and parameters[0].kind is parameters[0].POSITIONAL_ONLY
        ):
            writes.setdefault(hints[parameters[0].name], []).append(member)
    assert all(len(found) == 1 for found in [*reads.values(), *writes.values()]), (reads, writes)
    return {answer.__name__: (found[0], writes[answer][0]) for answer, found in reads.items()}


def test_a_caller_binds_each_type_by_shape() -> None:
    for fmt in (STANDARD, MediaTypeFormat(types=["text"]), MediaTypeFormat(max_length=8192)):
        bound = _bindings(fmt)
        assert sorted(bound) == ["MediaType", "str"]
        read, write = bound["MediaType"]
        media_type = read("Text/Plain;A=b")
        assert type(media_type) is MediaType
        assert write(media_type) == "text/plain;a=b"
        read_str, write_str = bound["str"]
        assert write_str(read_str("Text/Plain;A=b")) == "Text/Plain;A=b"
