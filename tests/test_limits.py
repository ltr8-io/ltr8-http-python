"""The default maximum and its upper bound, the least, and the cost of a text over them."""

import gc
import itertools
import tracemalloc
from typing import Any

import pytest

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeParser,
    MediaTypeSyntaxError,
)
from tests import LONE, LONE_LOW
from tests.test_costs import MEASURE

descending = MEASURE.descending


def _verdict(read: Any, text: str, *arguments: Any) -> str:
    try:
        read(text, *arguments)
    except MediaTypeSyntaxError as error:
        return error.reason
    except MediaTypeConstraintError as error:
        return error.constraint
    return "read"


def _text(points: int) -> str:
    """A media type of exactly this many code points, a long value in its last parameter."""
    return "a/b;c=" + "d" * (points - 6)


def test_the_default_admits_1024_code_points_and_refuses_one_more() -> None:
    for read in (MediaType.parse, MediaTypeParser().parse):
        assert _verdict(read, _text(1023)) == "read"
        assert _verdict(read, _text(1024)) == "read"
        assert _verdict(read, _text(1025)) == "MAX_LENGTH"
    assert MediaType.try_parse(_text(1025)) is None
    assert MediaType.is_valid(_text(1025)) is False


def test_a_length_refusal_carries_the_bound_and_no_other_refusal_does() -> None:
    with pytest.raises(MediaTypeConstraintError) as longer:
        MediaType.parse(_text(1025))
    assert (longer.value.constraint, longer.value.bound) == ("MAX_LENGTH", 1024)
    with pytest.raises(MediaTypeConstraintError) as shorter:
        MediaTypeParser(min_length=9).parse("a/b")
    assert (shorter.value.constraint, shorter.value.bound) == ("MIN_LENGTH", 9)
    with pytest.raises(MediaTypeConstraintError) as raised:
        MediaTypeParser(types=["text"]).parse("a/b")
    assert (raised.value.constraint, raised.value.bound) == ("TYPES", None)
    assert str(longer.value).count("1025") == 0


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_a_text_is_counted_in_code_points_whatever_the_octets_of_its_characters(width: int) -> None:
    character = {1: "~", 2: "\U000000e9", 3: "\U000020ac", 4: "\U0001f600"}[width]
    # A quoted value holds none beyond ASCII: a text of 1,024 code points is refused for its
    # character, and one of 1,025 for its length, however many octets each character is.
    head = 'a/b;c="'
    fits = head + character * (1024 - len(head))
    assert len(fits) == 1024
    # The value is not closed, which is its own fault for a character of ASCII.
    verdict = "UNCLOSED_QUOTE" if width == 1 else "QUOTED_CHARACTER"
    assert _verdict(MediaType.parse, fits) == verdict
    assert _verdict(MediaType.parse, fits + "a") == "MAX_LENGTH"
    assert _verdict(MediaType.parse, fits[:-1]) == verdict
    # The same count, under a larger maximum: the text is refused for its form.
    assert _verdict(MediaTypeParser(max_length=1025).parse, fits + "a") == verdict
    # The least counts the same: a text of 1,024 code points is not short of 1,024.
    assert _verdict(MediaTypeParser(min_length=1024).parse, fits) == verdict
    assert _verdict(MediaTypeParser(min_length=1025, max_length=2000).parse, fits) == "MIN_LENGTH"


def test_a_lone_surrogate_counts_one_code_point_and_so_do_two_that_meet() -> None:
    head = 'a/b;c="'
    # 1,017 after the head are 1,024 code points; two of them side by side are two, not a pair.
    assert _verdict(MediaType.parse, head + LONE * 1017) == "QUOTED_CHARACTER"
    assert _verdict(MediaType.parse, head + LONE * 1018) == "MAX_LENGTH"
    pair = LONE + LONE_LOW  # two code points of a str, as the hub's differences say
    assert _verdict(MediaType.parse, head + pair * 508 + "a" * 1) == "QUOTED_CHARACTER"
    assert _verdict(MediaType.parse, head + pair * 509) == "MAX_LENGTH"
    assert (
        _verdict(MediaTypeParser(max_length=2000).parse, head + LONE * 1018) == "QUOTED_CHARACTER"
    )


def test_the_upper_bound_is_8192_code_points_and_no_more() -> None:
    parser = MediaTypeParser(max_length=8192)
    assert _verdict(parser.parse, _text(8192)) == "read"
    assert _verdict(parser.parse, _text(8193)) == "MAX_LENGTH"
    with pytest.raises(ValueError, match=r"^max_length is above 8192, the upper bound$"):
        MediaTypeParser(max_length=8193)
    # The default is 1,024 and the bound eight times it.
    assert 8192 == 8 * 1024


def test_a_limit_raised_reads_what_the_default_refuses_and_nothing_else_changes() -> None:
    text = _text(5000)
    assert MediaType.try_parse(text) is None
    assert MediaTypeParser(max_length=5000).parse(text).parameters == {"c": "d" * 4994}
    assert MediaTypeParser(max_length=4999).try_parse(text) is None
    assert MediaTypeParser(max_length=5000).try_parse(text + ";") is None


def test_the_least_is_judged_before_the_most_and_before_any_character_is_read() -> None:
    parser = MediaTypeParser(min_length=5)
    assert _verdict(parser.parse, "*") == "MIN_LENGTH"
    assert _verdict(parser.parse, "a/b") == "MIN_LENGTH"
    assert _verdict(parser.parse, LONE) == "MIN_LENGTH"
    assert _verdict(parser.parse, "a/bcd") == "read"
    assert _verdict(parser.parse, "a/bc") == "MIN_LENGTH"
    assert _verdict(MediaTypeParser(min_length=3, max_length=3).parse, "a/") == "MIN_LENGTH"
    assert _verdict(MediaTypeParser(min_length=3, max_length=3).parse, "a/bc") == "MAX_LENGTH"
    # Whatever else is wrong with a text over the limit, it is refused for the limit.
    for text in (
        "a" * 1025,
        "/" * 1025,
        "*/*" * 400,
        "a/b;" + "=" * 1025,
        LONE * 1025,
        "\U000000e9" * 1025,
    ):
        assert _verdict(MediaType.parse, text) == "MAX_LENGTH", text[:3]
    # At the limit it is read, and refused for what is wrong with it.
    assert _verdict(MediaType.parse, "a" * 1024) == "NO_SLASH"


def test_the_least_counts_a_text_beyond_ascii_in_code_points() -> None:
    # A subtype of one character, whatever its octets: the text is of 3 code points.
    for character in ("\U000000e9", "\U000020ac", "\U0001f600", LONE):
        assert _verdict(MediaTypeParser(min_length=4).parse, "a/" + character) == "MIN_LENGTH"
        assert (
            _verdict(MediaTypeParser(min_length=3).parse, "a/" + character) == "SUBTYPE_CHARACTER"
        )
        assert (
            _verdict(MediaTypeParser(min_length=0).parse, "a/" + character) == "SUBTYPE_CHARACTER"
        )


def test_a_text_over_the_limit_is_refused_without_a_look_at_it_or_a_copy() -> None:
    for text in ("a" * 20_000_000, "\U000000e9" * 5_000_000, "\U0001f600" * 5_000_000):
        gc.collect()
        tracemalloc.start()
        try:
            assert MediaType.try_parse(text) is None
            assert _verdict(MediaTypeParser(max_length=8192).parse, text) == "MAX_LENGTH"
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert peak < 20_000, (text[:1], peak)


def test_a_text_within_the_limit_beyond_ascii_is_counted_without_a_copy() -> None:
    text = 'a/b;c="' + "\U000000e9" * 3_000
    gc.collect()
    tracemalloc.start()
    try:
        assert _verdict(MediaTypeParser(max_length=8192).parse, text) == "QUOTED_CHARACTER"
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 20_000, peak


def test_the_limits_agree_with_the_count_of_code_points_over_every_short_text() -> None:
    alphabet = ["a", "\U000000e9", "\U000020ac", "\U0001f600", LONE]
    for size in range(5):
        for chars in itertools.product(alphabet, repeat=size):
            text = "".join(chars)
            for limit in range(1, 8):
                most = _verdict(MediaTypeParser(max_length=limit).parse, text) == "MAX_LENGTH"
                least = _verdict(MediaTypeParser(min_length=limit).parse, text) == "MIN_LENGTH"
                assert most is (len(text) > limit), (text, limit)
                assert least is (len(text) < limit), (text, limit)
    # A part of a larger text is counted for itself.
    larger = "\U0001f600" * 5 + "a" * 3 + "\U0001f600" * 5
    assert _verdict(MediaTypeParser(max_length=3).parse, larger, 5, 8) != "MAX_LENGTH"
    assert _verdict(MediaTypeParser(max_length=2).parse, larger, 5, 8) == "MAX_LENGTH"
    assert _verdict(MediaTypeParser(min_length=3).parse, larger, 5, 8) != "MIN_LENGTH"
    assert _verdict(MediaTypeParser(min_length=4).parse, larger, 5, 8) == "MIN_LENGTH"
    assert _verdict(MediaTypeParser(max_length=13).parse, larger, 4, 9) != "MAX_LENGTH"
    assert _verdict(MediaTypeParser(max_length=4).parse, larger, 4, 9) == "MAX_LENGTH"


MEMORY = {
    "one long value": "a/b;c=" + "d" * 8186,
    "empty parameters": "a/b" + ";" * 8189,
    "a quoted value that is all escapes": 'a/b;c="' + "\\ab" * 2728 + '"',
    "many names, descending": descending(),
    "the dearest text": MEASURE.shaped(MEASURE.DEAREST),
    "names of one character": "a/b" + "".join(f";{c}=1" for c in "zyxwvutsrqponm") + ";" * 8100,
    "spaces about the separators": "a/b" + " ; " * 2729,
    "a fault last": "a/b;c=" + "d" * 8000 + ";e=\x01",
}


@pytest.mark.parametrize("name", MEMORY)
def test_a_read_holds_a_small_multiple_of_the_code_points_of_its_text(name: str) -> None:
    text = MEMORY[name]
    assert len(text) <= 8192
    parser = MediaTypeParser(max_length=8192)
    gc.collect()
    tracemalloc.start()
    try:
        parser.try_parse(text)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    # The worst of them, the dearest text that ``scripts/measure.py`` finds, holds 34 times its
    # octets: a dictionary, a string for the name and one for the value of each, and a second
    # dictionary until the read is done. ``tests/test_costs.py`` holds each figure that the README
    # states.
    assert peak <= 36 * len(text), (name, peak)


def test_a_part_of_a_larger_text_is_counted_by_its_own_length() -> None:
    padding = "x" * 3_000
    part = _text(1024)
    larger = padding + part + padding
    assert _verdict(MediaType.parse, larger, 3_000, 3_000 + 1024) == "read"
    assert _verdict(MediaType.parse, larger, 3_000, 3_000 + 1025) == "MAX_LENGTH"
    assert (
        _verdict(
            MediaTypeParser(min_length=1025, max_length=2000).parse, larger, 3_000, 3_000 + 1024
        )
        == "MIN_LENGTH"
    )
