"""
Prints the time and the memory of a read of the dearest texts at the greatest length, 8,192 octets,
and of a text refused for its fault last. The README's What a read costs states them. No test
holds a clock: this is run by hand, after the last change to the code.

    python scripts/measure.py
"""

import contextlib
import gc
import pathlib
import sys
import time
import tracemalloc
from collections.abc import Callable

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeParser,
    MediaTypeSyntaxError,
)

SIZE = 8192
PARSER = MediaTypeParser(max_length=SIZE)


def _padded(head: str, piece: str, tail: str = "") -> str:
    """A text of exactly SIZE characters: the head, the piece repeated, and the tail."""
    count = (SIZE - len(head) - len(tail)) // len(piece)
    text = head + piece * count + tail
    return text + "d" * (SIZE - len(text)) if tail == "" and head.endswith("=") else text


def _descending() -> str:
    """The most parameters that the greatest length holds: names of two characters, descending."""
    alphabet = "zyxwvutsrqponmlkjihgfedcba9876543210"
    text = "a/b"
    for first in alphabet:
        for second in alphabet:
            piece = f";{first}{second}=1"
            if len(text) + len(piece) > SIZE:
                return text
            text += piece
    return text


def _one_character_names() -> str:
    alphabet = "zyxwvutsrqponmlkjihgfedcba9876543210!#$%&'*+-.^_`|~"
    text = "a/b" + "".join(f";{c}=1" for c in alphabet)
    return text + ";" * (SIZE - len(text))


def _texts() -> dict[str, str]:
    escapes = 'a/b;c="' + "\\\\" * ((SIZE - 8) // 2) + '"'
    return {
        "one long value": "a/b;c=" + "d" * (SIZE - 6),
        "many parameters, names descending": _descending(),
        "names of one character, then empty parameters": _one_character_names(),
        "a quoted value that is all escapes": escapes,
        "empty parameters": "a/b" + ";" * (SIZE - 3),
        "spaces about the separators": "a/b" + " ; " * ((SIZE - 3) // 3),
        "names that differ only at their end": "a/b"
        + "".join(f";{'n' * 30}{n:04d}=1" for n in range(SIZE // 40)),
        "a quoted value never closed": 'a/b;c="' + "d" * (SIZE - 7),
        "a quoted value, a fault last": 'a/b;c="' + "d" * (SIZE - 9) + '\x01"',
        "many parameters, a fault last": _descending() + ';z="\x01"',
        "a repeated name, last": "a/b;"
        + ";".join(f"n{n:03d}=1" for n in range(600))[: SIZE - 20]
        + ";n000=1",
    }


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
    print(f"{'text':52} {'octets':>6} {'result':22} {'time':>9} {'peak':>8}")
    for name, text in _texts().items():
        result = _result(text)
        octets = len(text.encode())
        micros = _time(PARSER.try_parse, text) * 1e6
        peak = _peak(PARSER.parse, text)
        print(f"{name:52} {octets:6} {result:22} {micros:7.0f} us {peak:8}")
    huge = "a" * 100_000_000
    result = _result(huge)
    print(
        f"{'a text of 100 million characters':52} {len(huge):6} {result:22} "
        f"{_time(PARSER.try_parse, huge) * 1e6:7.1f} us {_peak(PARSER.parse, huge):8}"
    )
    short = "text/html; charset=utf-8"
    print(
        f"{'a short media type':52} {len(short):6} {'read':22} "
        f"{_time(MediaType.parse, short) * 1e6:7.1f} us {_peak(MediaType.parse, short):8}"
    )


if __name__ == "__main__":
    main()
