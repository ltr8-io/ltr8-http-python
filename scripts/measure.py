"""
Prints the time and the memory of a read of the dearest texts at the greatest length, 8,192 octets,
and of a text refused for its fault last. The README's What a read costs states them. No test
holds a clock: this is run by hand, after the last change to the code.

    python scripts/measure.py
"""

import contextlib
import gc
import itertools
import pathlib
import sys
import time
import tracemalloc
from collections.abc import Callable, Iterator
from typing import NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from ltr8.http import (
    MediaTypeConstraintError,
    MediaTypeParser,
    MediaTypeSyntaxError,
)

SIZE = 8192
PARSER = MediaTypeParser(max_length=SIZE)
# Every character that a parameter name may be made of, once its case is folded: 51 of them,
# in descending order of their code points.
NAME_CHARACTERS = sorted(
    "abcdefghijklmnopqrstuvwxyz0123456789!#$%&'*+-.^_`|~", key=ord, reverse=True
)
assert len(NAME_CHARACTERS) == 51


def descending(tail: str = "", repeat: str = "") -> str:
    """
    The most parameters of distinct names that SIZE octets hold, less the tail: names of two
    characters from all 51, in descending order, each ``;``, the name, ``=1``. Where ``repeat``
    is a name, the tail is that name once more.
    """
    tail = tail or (f";{repeat}=1" if repeat else "")
    text = "a/b"
    for first in NAME_CHARACTERS:
        for second in NAME_CHARACTERS:
            piece = f";{first}{second}=1"
            if len(text) + len(piece) + len(tail) > SIZE:
                return text + tail
            text += piece
    raise AssertionError("2,601 names fill more than SIZE octets")


class Shape(NamedTuple):
    """
    A text of many parameters that distinct names make: ``one`` names of one character, then names
    of ``length`` characters, all in descending order, each with a value of ones whose lengths
    ``values`` gives in turn. A value of one character is a string that Python shares, and one of
    more is made for each parameter.
    """

    one: int
    one_values: tuple[int, ...]
    length: int
    values: tuple[int, ...]


# The dearest that ``search`` finds, which it is held to by ``search`` itself, on each Python.
DEAREST = Shape(one=51, one_values=(2,), length=2, values=(2,))
# Where the dictionary of a read grows: 2/3 of 8, 16, 32 ... slots.
GROWTHS = (5, 10, 21, 42, 85, 170, 341, 682, 1365, 2730)


def _names(length: int) -> Iterator[str]:
    for name in itertools.product(NAME_CHARACTERS, repeat=length):
        yield "".join(name)


def pieces(shape: Shape) -> list[str]:
    """Each parameter of the shape, ``;`` and the name and ``=`` and the value."""
    made = []
    total = 0
    for position, name in enumerate(itertools.islice(_names(1), shape.one)):
        width = shape.one_values[position % len(shape.one_values)]
        made.append(f";{name}={'1' * width}")
        total += len(made[-1])
    for position, name in enumerate(_names(shape.length)):
        if total > SIZE:
            break
        made.append(f";{name}={'1' * shape.values[position % len(shape.values)]}")
        total += len(made[-1])
    return made


def shaped(shape: Shape, tail: str = "", count: int | None = None) -> str:
    """The text of the shape that fills SIZE octets less the tail, or holds ``count`` parameters."""
    text = "a/b"
    for taken, piece in enumerate(pieces(shape)):
        if count is None:
            if len(text) + len(piece) + len(tail) > SIZE:
                break
        elif taken == count:
            break
        text += piece
    return text + tail


def _one_character_names() -> str:
    text = "a/b" + "".join(f";{c}=1" for c in NAME_CHARACTERS)
    return text + ";" * (SIZE - len(text))


def search() -> tuple[int, Shape, int | None]:
    """
    The dearest read, by the memory it peaks at, of the shapes that vary the length of a name,
    of a value (one length, or alternating), the names of one character, and the number of
    parameters, on either side of each growth of the dictionary and at the greatest length.
    Returns the peak, the shape, and the count (None for the greatest length).
    """
    value_lengths = [(1,), (2,), (3,), (1, 2), (2, 3), (1, 2, 3), (3, 1)]
    shapes = [
        Shape(one, one_values, length, values)
        for one in (0, 26, 51)
        for one_values in value_lengths
        for length in (1, 2, 3)
        for values in value_lengths
    ]
    texts: list[tuple[int, Shape, int | None]] = []
    for shape in shapes:
        text = shaped(shape)
        texts.append((_peak(PARSER.parse, text), shape, None))
    # The twenty dearest at the greatest length, with the counts on either side of each growth.
    texts.sort(key=lambda found: -found[0])
    best = texts[0]
    for _, shape, _ in texts[:20]:
        held = shaped(shape).count(";")
        for growth in GROWTHS:
            for count in (growth - 1, growth, growth + 1):
                if count < held:
                    peak = _peak(PARSER.parse, shaped(shape, count=count))
                    if peak > best[0]:
                        best = (peak, shape, count)
    return best


DEAREST_LABEL = "1,373 parameters, 51 names of one character and then of two, values of two"


class Row(NamedTuple):
    """A text, what the parser answers to it and how many octets it has, as the README states."""

    label: str
    text: str
    result: str
    octets: int


def _row(label: str, text: str, result: str = "read") -> Row:
    return Row(label, text, result, len(text) if text.isascii() else len(text.encode()))


def rows() -> list[Row]:
    """The texts of the README's two tables, by the label of the row."""
    short = "text/html; charset=utf-8"
    return [
        _row("A short media type, `text/html; charset=utf-8`", short),
        _row("One long value", "a/b;c=" + "d" * (SIZE - 6)),
        _row("8,189 empty parameters, `;` repeated", "a/b" + ";" * (SIZE - 3)),
        _row("Names of one character and then `;` repeated", _one_character_names()),
        _row("`a/b` and ` ; ` repeated", "a/b" + " ; " * ((SIZE - 3) // 3)),
        _row(
            "A quoted value of `\\ab` repeated, all escapes",
            'a/b;c="' + "\\ab" * ((SIZE - 8) // 3) + '"',
        ),
        _row("1,637 parameters, names of two characters, descending", descending()),
        _row(DEAREST_LABEL, shaped(DEAREST)),
        _row(
            "204 names of 34 characters that differ only at their end",
            "a/b" + "".join(f";{'n' * 30}{n:04d}=1" for n in range(SIZE // 40)),
        ),
        _row(
            "A quoted value never closed",
            'a/b;c="' + "d" * (SIZE - 7),
            "UNCLOSED_QUOTE at 6",
        ),
        _row(
            "A quoted value, a character that it may not hold last",
            'a/b;c="' + "d" * (SIZE - 9) + '\x01"',
            f"QUOTED_CHARACTER at {SIZE - 2}",
        ),
        _row(
            "The same after 1,636 parameters",
            descending(tail=';z="\x01"'),
            "QUOTED_CHARACTER at 8187",
        ),
        _row(
            "A name repeated last, after 1,636 parameters",
            descending(repeat="~~"),
            "DUPLICATE_PARAMETER at 8184",
        ),
        _row(
            DEAREST_LABEL + ", then a character that a quoted value may not hold",
            shaped(DEAREST, tail=';z="\x01"'),
            "QUOTED_CHARACTER at 8188",
        ),
        _row(
            DEAREST_LABEL + ", then the first name again",
            shaped(DEAREST, tail=";a=11"),
            "DUPLICATE_PARAMETER at 8185",
        ),
        _row(
            "A text of 100 million characters, refused for its length",
            "a" * 100_000_000,
            "MAX_LENGTH",
        ),
    ]


def _time(read: Callable[[str], object], text: str) -> float:
    turns = 200
    best = float("inf")
    for _ in range(5):
        start = time.perf_counter()
        for _ in range(turns):
            with contextlib.suppress(MediaTypeSyntaxError, MediaTypeConstraintError):
                read(text)
        best = min(best, (time.perf_counter() - start) / turns)
    return best


def _peak(read: Callable[[str], object], text: str) -> int:
    gc.collect()
    tracemalloc.start()
    with contextlib.suppress(MediaTypeSyntaxError, MediaTypeConstraintError):
        read(text)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def _result(text: str) -> str:
    try:
        PARSER.parse(text)
    except MediaTypeSyntaxError as error:
        return f"{error.reason} at {error.index}"
    except MediaTypeConstraintError as error:
        return error.constraint
    return "read"


def main() -> None:
    print(sys.version.split()[0])
    print(f"{'text':56} {'octets':>6} {'result':28} {'time':>9} {'peak':>8} {'x octets':>8}")
    # The text that the README calls the dearest is the dearest that the search finds.
    found = search()
    assert (found[1], found[2]) == (DEAREST, None), found
    for row in rows():
        # What the README says of each text is checked before it is timed.
        assert len(row.text) == row.octets, row.label
        result = _result(row.text)
        assert result == row.result, (row.label, result)
        micros = _time(PARSER.try_parse, row.text) * 1e6
        peak = _peak(PARSER.parse, row.text)
        print(
            f"{row.label[:56]:56} {row.octets:6} {result:28} {micros:7.1f} us {peak:8} "
            f"{peak / row.octets:8.1f}"
        )


if __name__ == "__main__":
    main()
