"""A part of a larger text, read by ``pos`` and ``endpos`` as ``re`` takes them."""

import gc
import sys
import tracemalloc
from typing import Any

import pytest

from ltr8.http import MediaTypeConstraintError, MediaTypeFormat, MediaTypeSyntaxError
from tests import LONE, STANDARD

READS = [
    STANDARD.read,
    MediaTypeFormat().read,
    MediaTypeFormat(max_length=8192).read,
]


def _refused(read: Any, text: str, *arguments: Any) -> tuple[str, int | None]:
    with pytest.raises(MediaTypeSyntaxError) as raised:
        read(text, *arguments)
    return raised.value.reason, raised.value.index


@pytest.mark.parametrize("read", READS)
def test_what_stands_around_a_part_changes_no_answer(read: Any) -> None:
    part = "text/plain;a=b"
    for before, after in (
        ("", ""),
        ("\U000000e9", LONE),
        ('"*/;', ';"'),
        ("\U0001f600" * 3, "\\"),
        (" ", " "),
        ("a/b;c=", "=d"),
    ):
        larger = before + part + after
        start = len(before)
        assert read(larger, start, start + len(part)) == STANDARD.read(part)
        # The keywords are as ``re`` names them.
        assert read(larger, pos=start, endpos=start + len(part)) == STANDARD.read(part)


@pytest.mark.parametrize("read", READS)
def test_an_index_counts_from_the_start_of_the_text_in_code_points(read: Any) -> None:
    larger = "\U0001f600\U000000e9text/plain;a=;b=c\U0001f600"
    assert _refused(read, larger, 2, 2 + len("text/plain;a=;b=c")) == ("NO_VALUE", 2 + 13)
    assert _refused(read, larger, 2, 2 + len("text/plain;a")) == ("PARAMETER_NAME", 2 + 12)
    assert _refused(read, larger, 2, 2 + len("text/plain;a=")) == ("NO_VALUE", 2 + 13)
    assert _refused(read, larger, 0, 8) == ("TYPE_CHARACTER", 0)
    assert _refused(read, larger, 1, 8) == ("TYPE_CHARACTER", 1)
    # The end of a part that holds no slash is no position.
    assert _refused(read, larger, 2, 6) == ("NO_SLASH", None)
    assert _refused(read, "a/b;c=d", 0, 5) == ("PARAMETER_NAME", 5)
    assert _refused(read, "xxa/b;c=d", 2, 4) == ("SUBTYPE_LENGTH", 4)
    assert _refused(read, "xxa/b ", 2) == ("TRAILING_WHITESPACE", 5)


@pytest.mark.parametrize("read", READS)
def test_pos_and_endpos_are_held_to_the_text_as_re_holds_them(read: Any) -> None:
    assert read("a/b", -5) == STANDARD.read("a/b")
    assert read("a/b", 0, 100) == STANDARD.read("a/b")
    assert read("a/b", -5, 3) == STANDARD.read("a/b")
    assert read("a/b", 0, sys.maxsize) == STANDARD.read("a/b")
    assert read("a/b", 0, 2**100) == STANDARD.read("a/b")
    assert read("xa/b", 1, 2**100) == STANDARD.read("a/b")
    assert _refused(read, "a/b", 3, 100) == ("NO_SLASH", None)
    assert _refused(read, "a/b", 100) == ("NO_SLASH", None)
    # Where the end is before the start the range is empty, at the start.
    assert _refused(read, "a/b", 2, 1) == ("NO_SLASH", None)
    assert _refused(read, "a/b", -1, -1) == ("NO_SLASH", None)
    assert _refused(read, "a/b", 2**100) == ("NO_SLASH", None)


@pytest.mark.parametrize("read", READS)
def test_a_position_that_is_no_int_is_a_type_error(read: Any) -> None:
    for position in (1.0, "1", None, b"1", [1]):
        with pytest.raises(TypeError):
            read("a/b", position)
        with pytest.raises(TypeError):
            read("a/b", 0, position)

    # A bool is an int, and an object with ``__index__`` is one.
    class Indexed:
        def __index__(self) -> int:
            return 1

    assert read("xa/b", Indexed()) == STANDARD.read("a/b")


def test_the_length_of_a_part_is_its_own() -> None:
    padding = "x" * 3_000
    part = "a/b;c=" + "d" * 1018
    assert len(part) == 1024
    larger = padding + part + padding
    assert STANDARD.read(larger, 3_000, 3_000 + 1024).parameters == {"c": "d" * 1018}
    with pytest.raises(MediaTypeConstraintError) as raised:
        STANDARD.read(larger, 3_000, 3_000 + 1025)
    assert raised.value.constraint == "MAX_LENGTH"
    assert MediaTypeFormat(min_length=1025, max_length=2000).try_read(larger, 3_000, 4_024) is None
    # A larger text of no media type, whose part is one, is read; the other way about is not.
    assert STANDARD.is_valid(larger, 3_000, 3_000 + 1024) is True
    assert STANDARD.is_valid(larger) is False
    assert STANDARD.try_read(larger, 0, 3_000) is None


def test_the_other_reads_take_the_range_too() -> None:
    larger = "\U000000e9a/b\U000000e9"
    for read in (
        STANDARD.try_read,
        STANDARD.is_valid,
        MediaTypeFormat().try_read,
    ):
        assert read(larger, 1, 4)
        assert not read(larger, 0, 4)
        assert not read(larger, 1, 5)


def test_a_part_is_read_without_a_copy_of_the_rest() -> None:
    padding = "x" * 10_000_000
    larger = padding + "text/plain;a=b" + padding
    start = len(padding)
    gc.collect()
    tracemalloc.start()
    try:
        STANDARD.read(larger, start, start + 14)
        MediaTypeFormat().read(larger, start, start + 14)
        STANDARD.read(larger, start, start + 15)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 5_000, peak
