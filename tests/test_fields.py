"""The field grammar beyond what the suite states: its types, its ranges and the writer's index."""

import pickle
import re

import pytest

from ltr8.http import (
    FieldSyntaxError,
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
from tests import LONE

RANGED = [
    is_field_name,
    is_field_value,
    is_quoted_string,
    is_token,
    list_element_end,
    list_element_start,
    ows_end,
    ows_start,
    parse_field_value,
    parse_quoted_string,
    token_end,
    token_start,
    try_parse_field_value,
    try_parse_quoted_string,
]


def test_a_character_is_one_str_of_one_character() -> None:
    for asked in (is_tchar, is_ows_char):
        for wrong in (b"a", 97, None):
            with pytest.raises(TypeError):
                asked(wrong)  # type: ignore[arg-type]
        for wrong_length in ("", "ab", "\U0001f600a"):
            with pytest.raises(ValueError, match="one character"):
                asked(wrong_length)
    assert is_tchar("~")
    assert not is_tchar("\uff21")
    assert not is_tchar(LONE)
    assert is_ows_char("\t")
    assert not is_ows_char("\u00a0")
    assert not is_ows_char("\n")


def test_each_question_of_a_text_takes_a_str_and_a_range_held_to_it() -> None:
    for asked in RANGED:
        with pytest.raises(TypeError):
            asked(b"a")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            asked("a", 0.0)  # type: ignore[arg-type]
    text = "a b"
    assert token_end(text, -5) == 1
    assert token_end(text, 2, 99) == 3
    assert token_start(text, 0, 99) == 2
    assert token_start(text, 2, 1) == 2
    assert ows_end(text, 1) == 2
    assert ows_start(text, 0, 2) == 1
    assert is_token(text, 2)
    assert not is_token(text, 2, 2)
    assert parse_field_value(text, 9) == ""
    assert list_element_start(text, 3, 0) == 3


def test_an_index_counts_code_points_from_the_start_of_the_text() -> None:
    text = "\U0001f600\U0001f600 x"
    assert ows_end(text, 2) == 3
    assert token_start(text, 0, 4) == 3
    with pytest.raises(FieldSyntaxError) as caught:
        parse_field_value(text, 2)
    assert (caught.value.reason, caught.value.index) == ("LEADING_WHITESPACE", 2)


def test_a_read_answers_a_plain_str_and_nothing_of_a_subclass() -> None:
    class Text(str):
        __slots__ = ()

    for read in (parse_field_value, try_parse_field_value):
        answer = read(Text("ab"))
        assert type(answer) is str
        assert answer == "ab"
    for read in (parse_quoted_string, try_parse_quoted_string):
        answer = read(Text('"ab"'))
        assert type(answer) is str
        assert answer == "ab"
    assert type(token_or_quoted_string(Text("ab"))) is str


def test_a_quiet_read_answers_none_and_raises_nothing_for_a_text() -> None:
    assert try_parse_quoted_string('"a') is None
    assert try_parse_field_value(" a") is None
    assert not is_quoted_string("a")
    assert not is_field_value("a\r\n")
    with pytest.raises(TypeError):
        try_parse_quoted_string(None)  # type: ignore[arg-type]


def test_the_writer_names_the_first_character_no_quoted_string_holds() -> None:
    for value, index in (
        ("a\x00", 1),
        ("\x7f", 0),
        ("ab\u00e9\x01", 2),
        ("\U0001f600\x01", 0),
        ("a b" + LONE, 3),
        ("a\tb\x1f", 3),
    ):
        with pytest.raises(FieldSyntaxError) as caught:
            token_or_quoted_string(value)
        assert (caught.value.reason, caught.value.index) == ("QUOTED_CHARACTER", index), value
    with pytest.raises(TypeError):
        token_or_quoted_string(None)  # type: ignore[arg-type]
    assert token_or_quoted_string("") == '""'
    assert token_or_quoted_string('a"\\b') == '"a\\"\\\\b"'
    assert token_or_quoted_string("a\tb") == '"a\tb"'


def test_a_refusal_holds_nothing_of_the_text_and_pickles() -> None:
    secret = "s3cr3t"
    for read, text in (
        (parse_quoted_string, f'"{secret}\x01"'),
        (parse_quoted_string, f'"{secret}"x'),
        (parse_field_value, f"{secret}\u00e9"),
        (token_or_quoted_string, f"{secret}\x00"),
    ):
        with pytest.raises(FieldSyntaxError) as caught:
            read(text)
        error = caught.value
        assert secret not in str(error)
        assert secret not in repr(error.args)
        assert re.fullmatch(r"[ -~]*", str(error))
        again = pickle.loads(pickle.dumps(error))
        assert (type(again), again.reason, again.index, str(again)) == (
            FieldSyntaxError,
            error.reason,
            error.index,
            str(error),
        )
        assert isinstance(error, ValueError)


def test_a_list_is_walked_in_place_and_a_quoted_comma_separates_nothing() -> None:
    text = 'a;x=",", ,\tb , "c\\"," ,'
    found = []
    start = list_element_start(text)
    while start < len(text):
        end = list_element_end(text, start)
        found.append(text[start:end])
        start = list_element_start(text, end)
    assert found == ['a;x=","', "b", '"c\\","']
    # A quoted string never closed, one that ends in a ``\`` among them, runs to the end.
    assert list_element_end('a"b, c') == 6
    assert list_element_end('a"\\') == 3
    assert list_element_start("   ") == 0
    assert list_element_start(" ,a") == 2


def _elements(text: str, pos: int, endpos: int) -> list[tuple[int, int]]:
    found = []
    start = list_element_start(text, pos, endpos)
    while start < endpos:
        end = list_element_end(text, start, endpos)
        assert pos <= start < end <= endpos, (start, end)
        found.append((start, end))
        start = list_element_start(text, end, endpos)
    return found


def test_a_list_in_a_range_is_walked_as_alone_each_place_from_the_larger_text_s_start() -> None:
    # The suite's reader asks the list rule of a whole text alone: an answer that is an array of
    # places is no field it maps from a range. Beside the range stand a comma and an element, which
    # a walk past either end would take, and a character beyond U+FFFF before it.
    before, after = "\U0001f600a,", ",a"
    for text in ('a;x=",", ,\tb , "c\\"," ,', " a", "a ", ",", ", ,", "a,,b", 'a"b, c', "   "):
        alone = _elements(text, 0, len(text))
        pos = len(before)
        within = _elements(before + text + after, pos, pos + len(text))
        assert within == [(start + pos, end + pos) for start, end in alone], text
