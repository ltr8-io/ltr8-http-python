"""``Accept``, ``MediaRange`` and ``AcceptFormat`` beyond what the suite states."""

import copy
import pickle
import sys
import threading
from typing import Any

import pytest

from ltr8.http import (
    Accept,
    AcceptConstraintError,
    AcceptFormat,
    AcceptParserError,
    AcceptSyntaxError,
    MediaRange,
    MediaTypeFormat,
    MediaTypeParserError,
)
from tests import LONE

STANDARD = AcceptFormat.STANDARD
MEDIA = MediaTypeFormat.STANDARD


class Refusal(Exception):
    pass


class Recording:
    """A refusal of the caller's, which records what it is handed."""

    def __init__(self) -> None:
        self.handed: list[tuple[str, tuple[Any, ...]]] = []

    def syntax(self, *handed: Any) -> Exception:
        self.handed.append(("syntax", handed))
        return Refusal()

    def length(self, *handed: Any) -> Exception:
        self.handed.append(("length", handed))
        return Refusal()


def test_the_values_are_made_by_a_read_alone_and_do_not_change() -> None:
    for value in (Accept, MediaRange, AcceptFormat):
        with pytest.raises(TypeError, match="cannot be subclassed"):
            type("Other", (value,), {})
    for made in (Accept, MediaRange):
        with pytest.raises(TypeError, match="made by a read"):
            made()
    accept = STANDARD.read("text/*;q=0.5, */*")
    media_range = accept.ranges[0]
    held: Any
    for held in (accept, media_range, STANDARD):
        with pytest.raises(AttributeError):
            held.ranges = ()
        with pytest.raises(AttributeError):
            del held.weight
        assert copy.copy(held) == held
        assert copy.deepcopy(held) == held
        assert pickle.loads(pickle.dumps(held)) == held
        assert hash(pickle.loads(pickle.dumps(held))) == hash(held)
    with pytest.raises(TypeError):
        media_range.parameters["a"] = "b"  # type: ignore[index]


def test_a_range_is_equal_however_it_was_spelled_and_shown_by_its_canonical_text() -> None:
    one = STANDARD.read_media_range('Text/*;Q=0.50;A="b"')
    other = STANDARD.read_media_range("text/*;a=b;q=0.5")
    assert one == other
    assert hash(one) == hash(other)
    assert str(one) == "text/*;a=b;q=0.5"
    assert repr(one) == "<MediaRange 'text/*;a=b;q=0.5'>"
    assert one != STANDARD.read_media_range("text/*;a=b;q=0.51")
    assert one != MEDIA.read("text/plain;a=b")
    assert (one.type, one.subtype, dict(one.parameters), one.weight) == (
        "text",
        "*",
        {"a": "b"},
        500,
    )
    accept = STANDARD.read("a/b,c/d;q=0")
    assert repr(accept) == "<Accept 'a/b, c/d;q=0'>"
    assert accept.ranges == (STANDARD.read_media_range("a/b"), STANDARD.read_media_range("c/d;q=0"))
    assert accept != STANDARD.read("c/d;q=0, a/b")
    assert STANDARD.read("a/b, a/b").ranges == (accept.ranges[0],) * 2
    assert str(STANDARD.read("")) == ""


def test_the_weight_is_the_most_specific_match_and_of_two_alike_the_first() -> None:
    accept = STANDARD.read(
        "*/*;q=0.1, text/*;q=0.2, text/html;q=0.3, text/html;level=1;q=0.4, text/html;level=1;q=0.5"
    )
    assert accept.weight(MEDIA.read("image/png")) == 100
    assert accept.weight(MEDIA.read("text/plain")) == 200
    assert accept.weight(MEDIA.read("text/html")) == 300
    assert accept.weight(MEDIA.read("text/html;level=1")) == 400
    assert accept.weight(MEDIA.read("text/html;level=2")) == 300
    assert STANDARD.read("").weight(MEDIA.read("a/b")) == 0
    assert STANDARD.read("a/b").weight(MEDIA.read("a/c")) == 0
    # A range of more parameters goes before one of fewer, of one kind.
    assert STANDARD.read("a/*;x=1;q=0.2, a/*;q=0.9").weight(MEDIA.read("a/b;x=1")) == 200
    # The kind goes before the parameters.
    assert STANDARD.read("*/*;x=1;y=2;q=0.2, a/b;q=0.9").weight(MEDIA.read("a/b;x=1;y=2")) == 900
    # The value of charset compares without case, and every other exactly.
    assert STANDARD.read("a/b;charset=UTF-8;q=0.7").weight(MEDIA.read("a/b;charset=utf-8")) == 700
    assert STANDARD.read("a/b;x=A;q=0.7").weight(MEDIA.read("a/b;x=a")) == 0
    media_range = accept.ranges[3]
    assert media_range.matches(MEDIA.read("text/html;level=1;x=2"))
    assert not media_range.matches(MEDIA.read("text/html"))
    for wrong in ("text/html", None, accept.ranges[0]):
        with pytest.raises(TypeError):
            accept.weight(wrong)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            media_range.matches(wrong)  # type: ignore[arg-type]


def test_the_options_are_bounds_held_as_plain_ints() -> None:
    assert (STANDARD.max_length, STANDARD.min_length) == (1024, 0)
    fmt = AcceptFormat(max_length=8192, min_length=3)
    assert (fmt.max_length, fmt.min_length) == (8192, 3)
    assert repr(fmt) == "AcceptFormat(max_length=8192, min_length=3)"
    assert repr(STANDARD) == "AcceptFormat()"
    assert fmt == AcceptFormat(min_length=3, max_length=8192)
    assert fmt != STANDARD
    assert AcceptFormat() == STANDARD
    assert hash(AcceptFormat()) == hash(STANDARD)
    for wrong, error in (
        ({"max_length": 0}, ValueError),
        ({"max_length": 8193}, ValueError),
        ({"min_length": -1}, ValueError),
        ({"min_length": 1025}, ValueError),
        ({"max_length": 4, "min_length": 5}, ValueError),
        ({"max_length": True}, TypeError),
        ({"max_length": 1.0}, TypeError),
        ({"read_refusal": object()}, TypeError),
        ({"write_refusal": object()}, TypeError),
    ):
        with pytest.raises(error):
            AcceptFormat(**wrong)
    with pytest.raises(TypeError):
        AcceptFormat(1024)  # type: ignore[call-arg]


def test_each_bound_given_is_shown_pickled_and_copied_from_the_least_that_is_one() -> None:
    # A bound at its default is no option, and every other is one: ``min_length`` 1, the least
    # that is given, and ``max_length`` 1, the least there is, among them.
    bounds: list[tuple[dict[str, Any], str]] = [
        ({"min_length": 1}, "AcceptFormat(min_length=1)"),
        ({"min_length": 2}, "AcceptFormat(min_length=2)"),
        ({"min_length": 1024}, "AcceptFormat(min_length=1024)"),
        ({"max_length": 1}, "AcceptFormat(max_length=1)"),
        ({"max_length": 1023}, "AcceptFormat(max_length=1023)"),
        ({"max_length": 1, "min_length": 1}, "AcceptFormat(max_length=1, min_length=1)"),
        ({"min_length": 0, "max_length": 1024}, "AcceptFormat()"),
    ]
    for options, shown in bounds:
        fmt = AcceptFormat(**options)
        assert repr(fmt) == shown
        for again in (pickle.loads(pickle.dumps(fmt)), copy.copy(fmt), copy.deepcopy(fmt)):
            assert again == fmt
            assert hash(again) == hash(fmt)
            assert (again.min_length, again.max_length) == (fmt.min_length, fmt.max_length)
            assert repr(again) == shown
    # The format of ``min_length`` 1 refuses the empty field after a pickle, as before it.
    least = pickle.loads(pickle.dumps(AcceptFormat(min_length=1)))
    assert least.is_valid("") is False
    assert STANDARD.is_valid("") is True


def test_a_refusal_is_handed_the_very_text_the_range_and_the_format() -> None:
    recording = Recording()
    fmt = AcceptFormat(max_length=20, read_refusal=recording)
    text = "\U0001f600 a/b, c "
    with pytest.raises(Refusal):
        fmt.read(text, 2, 9)
    with pytest.raises(Refusal):
        fmt.read_media_range(text, 2, 6)
    with pytest.raises(Refusal):
        fmt.read_str("x" * 21)
    (kind, handed), (_, ranged), (long, counted) = recording.handed
    assert kind == "syntax"
    assert handed[0] is text
    assert handed[1:] == (2, 9, fmt, "NO_SLASH", 7)
    assert ranged[0] is text
    assert ranged[1:] == (2, 6, fmt, "SUBTYPE_CHARACTER", 5)
    assert long == "length"
    assert counted[1:] == (0, 21, fmt, "MAX_LENGTH", 21, 20)
    # A quiet read calls no refusal.
    assert fmt.try_read(text, 2, 9) is None
    assert fmt.try_read_media_range(text, 2, 6) is None
    assert fmt.try_read_str("x" * 21) is None
    assert not fmt.is_valid(text)
    assert not fmt.is_valid_media_range(text)
    assert len(recording.handed) == 3
    for read in (fmt.try_read, fmt.is_valid, fmt.try_read_str, fmt.try_read_media_range):
        with pytest.raises(TypeError):
            read(b"a/b")  # type: ignore[arg-type]


def test_a_write_is_judged_by_the_length_of_the_canonical_text() -> None:
    recording = Recording()
    read = AcceptFormat(max_length=11)
    accept = read.read("a/b,c/d")
    assert len(str(accept)) == 8
    # The canonical text puts a space after each comma, and so may be longer than the text read.
    longer = read.read("a/b,c/d,e/f")
    assert str(longer) == "a/b, c/d, e/f"
    fmt = AcceptFormat(max_length=11, write_refusal=recording)
    assert not fmt.is_writable(longer)
    with pytest.raises(Refusal):
        fmt.write(longer)
    assert recording.handed[-1] == ("length", (fmt, "MAX_LENGTH", 13, 11))
    with pytest.raises(AcceptConstraintError) as caught:
        AcceptFormat(max_length=11).write(longer)
    assert (caught.value.constraint, caught.value.bound) == ("MAX_LENGTH", 11)
    # And shorter: the weight is written in the fewest digits, and whitespace not at all.
    spelled = STANDARD.read_media_range("a/b ; q=0.500")
    least = AcceptFormat(min_length=13, write_refusal=recording)
    assert str(spelled) == "a/b;q=0.5"
    assert not least.is_writable_media_range(spelled)
    with pytest.raises(Refusal):
        least.write_media_range(spelled)
    assert recording.handed[-1] == ("length", (least, "MIN_LENGTH", 9, 13))
    assert STANDARD.write(accept) == "a/b, c/d"
    assert STANDARD.write_media_range(spelled) == "a/b;q=0.5"
    assert STANDARD.write(STANDARD.read("")) == ""
    for write in (STANDARD.write, STANDARD.write_media_range, STANDARD.is_writable):
        with pytest.raises(TypeError):
            write("a/b")  # type: ignore[arg-type]


def test_a_field_written_past_its_bound_is_written_at_the_greatest_and_reads_back() -> None:
    # The suite's spelling out of bounds: a field of bare commas within the default maximum, whose
    # canonical text is past it, is refused by the format that read it, and a format of the
    # greatest maximum writes it and reads it back to the same ranges.
    field = ",".join(["a/b"] * 256)
    assert len(field) == 1023
    accept = STANDARD.read(field)
    assert not STANDARD.is_writable(accept)
    with pytest.raises(AcceptConstraintError) as refused:
        STANDARD.write(accept)
    assert refused.value.args[1:] == ("MAX_LENGTH", 1024, 1278)
    greatest = AcceptFormat(max_length=8192)
    written = greatest.write(accept)
    assert written == ", ".join(["a/b"] * 256)
    assert greatest.read(written) == accept
    # Where the canonical text is past the greatest maximum, no format writes it.
    widest = ",".join(["a/b"] * 2048)
    assert len(widest) == 8191
    many = greatest.read(widest)
    assert not greatest.is_writable(many)
    with pytest.raises(AcceptConstraintError) as past:
        greatest.write(many)
    assert past.value.args[1:] == ("MAX_LENGTH", 8192, 10238)


def test_a_text_is_written_as_given_where_it_is_read() -> None:
    recording = Recording()
    fmt = AcceptFormat(write_refusal=recording)
    assert fmt.write_str("a/b ,c/*") == "a/b ,c/*"
    assert fmt.is_writable_str("a/b ,c/*")
    text = "a/b, c/d;q=2"
    with pytest.raises(Refusal):
        fmt.write_str(text)
    kind, handed = recording.handed[-1]
    assert kind == "syntax"
    assert handed[0] is text
    assert handed[1:] == (fmt, "WEIGHT", 11)
    assert not fmt.is_writable_str(text)


def test_the_librarys_refusals_hold_nothing_of_the_text() -> None:
    secret = "s3cr3t"
    for text in (f"a/{secret}, b", f"{secret}/a;q=2", f"a/b;{secret}", "x" * 1025, f"{secret}"):
        with pytest.raises(AcceptParserError) as caught:
            STANDARD.read(text)
        error = caught.value
        assert secret not in str(error)
        assert secret not in repr(error.args)
        assert isinstance(error, ValueError)
        assert not isinstance(error, MediaTypeParserError)
        again = pickle.loads(pickle.dumps(error))
        assert (type(again), again.args) == (type(error), error.args)
    with pytest.raises(AcceptSyntaxError) as syntax:
        STANDARD.read_media_range(LONE)
    assert (syntax.value.reason, syntax.value.index) == ("NO_SLASH", 0)
    with pytest.raises(AcceptConstraintError) as length:
        AcceptFormat(min_length=4).read("a/b")
    assert (length.value.constraint, length.value.bound) == ("MIN_LENGTH", 4)


def test_a_range_is_held_to_the_text_and_counts_from_its_start() -> None:
    text = "\U0001f600a/b, c/d;q=0.7z"
    assert STANDARD.read(text, 1, 15) == STANDARD.read("a/b, c/d;q=0.7")
    assert STANDARD.read_str(text, 1, 15) == "a/b, c/d;q=0.7"
    assert STANDARD.read_media_range("a/bz", -4, 3) == STANDARD.read_media_range("a/b")
    assert STANDARD.read("a/b", 2, 1) == STANDARD.read("")
    assert STANDARD.read("a/b", 9) == STANDARD.read("")
    assert STANDARD.read_media_range("a/b;q=1", 0, sys.maxsize).weight == 1000
    with pytest.raises(AcceptSyntaxError) as caught:
        STANDARD.read(text, 1)
    assert (caught.value.reason, caught.value.index) == ("WEIGHT", 15)


def test_a_format_is_shared_between_threads() -> None:
    texts = [f"a/b{n};q=0.{n % 10}, */*;q=0" for n in range(200)]
    wanted = [STANDARD.read(text) for text in texts]
    answers: list[list[Accept]] = [[] for _ in range(4)]

    def work(into: list[Accept]) -> None:
        into.extend(STANDARD.read(text) for text in texts)

    threads = [threading.Thread(target=work, args=(into,)) for into in answers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert all(into == wanted for into in answers)


def test_a_length_refusal_holds_the_count_in_code_points_read_and_write_alike() -> None:
    # U+1F600 is one code point, two UTF-16 units and four octets: the count is of code points.
    face = "\U0001f600"
    fmt = AcceptFormat(max_length=6)
    for read in (fmt.read, fmt.read_media_range, fmt.read_str):
        with pytest.raises(AcceptConstraintError) as whole:
            read(face * 7)
        assert (whole.value.constraint, whole.value.bound, whole.value.count) == (
            "MAX_LENGTH",
            6,
            7,
        )
        # Of a range, the range's code points and not the text's.
        with pytest.raises(AcceptConstraintError) as ranged:
            read(face * 3 + "a/b, c/d" + face, 3, 11)
        assert (ranged.value.bound, ranged.value.count) == (6, 8)
    with pytest.raises(AcceptConstraintError) as given:
        fmt.write_str(face * 7)
    assert (given.value.bound, given.value.count) == (6, 7)
    least = AcceptFormat(min_length=2)
    with pytest.raises(AcceptConstraintError) as short:
        least.read(face)
    assert (short.value.constraint, short.value.bound, short.value.count) == ("MIN_LENGTH", 2, 1)
    # A write counts the text it would have written, the canonical one.
    accept = STANDARD.read("a/b,c/d")
    with pytest.raises(AcceptConstraintError) as written:
        AcceptFormat(max_length=7).write(accept)
    assert (written.value.bound, written.value.count) == (7, 8)
    media_range = STANDARD.read_media_range("a/b ; q=0.500")
    with pytest.raises(AcceptConstraintError) as ranged_write:
        AcceptFormat(min_length=10).write_media_range(media_range)
    assert (ranged_write.value.constraint, ranged_write.value.count) == ("MIN_LENGTH", 9)
    assert ranged_write.value.args[1:] == ("MIN_LENGTH", 10, 9)
