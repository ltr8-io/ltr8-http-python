"""The library against ``reference.py``, a second reading that shares no code with it."""

import itertools
import random

import pytest

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeParser,
    MediaTypeSyntaxError,
    is_media_type_name,
)
from tests import LONE
from tests.reference import Read, Refusal, canonical, is_name, media_type

ALPHABET = ["a", "/", ";", "=", '"', "\\", " ", "\t", "*", "+", "\U000000e9", "\x7f"]


def _library(text: str, least: int = 0, most: int = 1024) -> Read | Refusal | str:
    try:
        found = MediaTypeParser(min_length=least, max_length=most).parse(text)
    except MediaTypeSyntaxError as error:
        return Refusal(error.reason, error.index)
    except MediaTypeConstraintError as error:
        return error.constraint
    return Read(found.type, found.subtype, tuple(found.parameters.items()))


def _agree(text: str, least: int = 0, most: int = 1024) -> None:
    wanted = media_type(text, least, most)
    assert _library(text, least, most) == wanted, repr(text)
    if isinstance(wanted, Read):
        written = canonical(wanted)
        read = MediaTypeParser(max_length=most).parse(text)
        assert str(read) == written, repr(text)
        again = MediaTypeParser(max_length=most).parse(written)
        assert again == read
        assert hash(again) == hash(read)
        assert len(written) <= len(text)


def test_agrees_over_every_text_of_a_small_alphabet() -> None:
    for size in range(7):
        for chars in itertools.product(ALPHABET, repeat=size):
            _agree("".join(chars))


def test_agrees_over_every_text_that_has_a_type_and_a_subtype_in_front() -> None:
    for size in range(6):
        for chars in itertools.product(
            [";", "=", '"', "\\", " ", "a", "\x01", "\U000000e9"], repeat=size
        ):
            _agree("a/b" + "".join(chars))


def test_agrees_over_random_texts_with_options() -> None:
    generator = random.Random(20261215)
    pieces = [
        "text",
        "/",
        "plain",
        ";",
        "; ",
        " ",
        "charset=",
        "UTF-8",
        "a=b",
        'q="x y"',
        '"\\""',
        "A=1",
        "=",
        "+json",
        "*",
        "\t",
        "%",
        "\U000000e9",
        "\U0001f600",
        LONE,
    ]
    for _ in range(20_000):
        text = "".join(generator.choice(pieces) for _ in range(generator.randint(1, 12)))
        _agree(text)
        least = generator.randint(0, 20)
        _agree(text, least, generator.randint(max(least, 1), 40))


def test_agrees_over_what_names_are() -> None:
    generator = random.Random(1215)
    for _ in range(5_000):
        size = generator.choice([0, 1, 2, 126, 127, 128, 129])
        text = "".join(generator.choice("aZ09!#$&-^_.+/*;\U000000e9") for _ in range(size))
        assert is_media_type_name(text) is is_name(text), repr(text)
    for size in (0, 1, 126, 127, 128):
        assert is_media_type_name("a" * size) is is_name("a" * size)


def test_agrees_with_a_text_of_many_parameters_in_descending_order() -> None:
    text = "a/b" + "".join(f";{name}=1" for name in ("zz", "yy", "xx", "b2", "b1", "a9", "a1"))
    _agree(text)
    names = [f"p{n:03d}" for n in range(300, 0, -1)]
    _agree("a/b;" + ";".join(f'{name}="v"' for name in names), 0, 8192)
    with pytest.raises(MediaTypeConstraintError):
        MediaType.parse("a/b;" + ";".join(f"{name}=v" for name in names))
