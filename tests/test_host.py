"""
What the host reads loosely, each claim of the README run, and that the library does not use it.
``email.headerregistry`` is the standard library's reader of a ``Content-Type``; ``re``, ``str`` and
``int`` are what a hand-written reader reaches for.
"""

import re
from email.headerregistry import HeaderRegistry
from re import _parser as parser  # type: ignore[attr-defined]  # what ``re`` compiles with
from typing import Any

import pytest

import ltr8.http._media_type as media_type_module
import ltr8.http._read as read_module
from ltr8.http import MediaType, MediaTypeSyntaxError, is_media_type_name

_REGISTRY = HeaderRegistry()


def _host(text: str) -> tuple[str, dict[str, str], int]:
    header: Any = _REGISTRY("Content-Type", text)
    return header.content_type, dict(header.params), len(header.defects)


def _reason(text: str) -> tuple[str, int]:
    with pytest.raises(MediaTypeSyntaxError) as raised:
        MediaType.parse(text)
    return raised.value.reason, raised.value.index


def test_the_hosts_header_reader_takes_what_the_library_refuses() -> None:
    # A character beyond ASCII in a name.
    assert _host("text/\U000000e9;a=b")[0] == "text/\U000000e9"
    assert _reason("text/\U000000e9;a=b") == ("SUBTYPE_CHARACTER", 5)
    # A media range.
    assert _host("*/*")[0] == "*/*"
    assert _reason("*/*") == ("MEDIA_RANGE", 0)
    # Whitespace about the slash is dropped.
    assert _host("text /plain")[0] == "text/plain"
    assert _reason("text /plain") == ("TYPE_CHARACTER", 4)
    # No slash is read as text/plain, and with a defect noted that a caller may not look for.
    assert _host("texthtml")[0] == "text/plain"
    assert _reason("texthtml") == ("NO_SLASH", -1)
    # A name over 127 characters.
    long_name = "a" * 128
    assert _host(f"text/{long_name}")[0] == f"text/{long_name}"
    assert _reason(f"text/{long_name}") == ("SUBTYPE_LENGTH", 5)
    # A name twice is not a refusal, and is no error to ``params``.
    assert "a" in _host("text/html;a=b;a=c")[1]
    assert _reason("text/html;a=b;a=c") == ("DUPLICATE_PARAMETER", 14)
    # Whitespace at the end.
    assert _host("text/plain ")[0] == "text/plain"
    assert _reason("text/plain ") == ("TRAILING_WHITESPACE", 10)


def test_the_hosts_header_reader_refuses_or_notes_what_the_library_reads() -> None:
    # An empty parameter is a media type of RFC 9110, and the host notes a defect.
    assert _host("text/html;;a=b")[2] >= 1
    assert MediaType.parse("text/html;;a=b").parameters == {"a": "b"}
    # The host does not fold the value of charset.
    assert _host("text/html;charset=UTF-8")[1] == {"charset": "UTF-8"}
    assert MediaType.parse("text/html;charset=UTF-8").parameters == {"charset": "utf-8"}
    # The host reads the whole name of RFC 2231 apart; the library reads a token.
    assert MediaType.parse("a/b;title*=x").parameters == {"title*": "x"}
    # And it writes no one spelling, nor says why or where.
    assert not hasattr(_REGISTRY("Content-Type", "a/b"), "reason")


def test_no_pattern_of_the_library_has_a_group_a_look_or_a_possessive_run_or_leaves_ascii() -> None:
    patterns = [
        (name, value)
        for module in (read_module, media_type_module)
        for name, value in vars(module).items()
        if isinstance(value, re.Pattern)
    ]
    assert len(patterns) >= 9
    for name, value in patterns:
        assert value.flags & re.IGNORECASE == 0, name
        assert value.flags & re.ASCII == 0, name
        assert value.flags & re.MULTILINE == 0, name
        assert _unsafe(value.pattern) == [], (name, value.pattern)


def _unsafe(pattern: str) -> list[str]:
    """
    What a pattern holds that is outside a run of single characters: a group, an atomic or
    possessive group, a look, a branch, a class of the host's such as ``\\d``, ``\\s`` or ``\\w``,
    an anchor ``$``, or a repeat of anything but one character. A group that fails part-way in a
    repeat is what CPython 3.11.0 to 3.11.4 mishandles, and none is made.
    """
    found: list[str] = []

    def walk(items: Any) -> None:
        for operation, argument in items:
            name = str(operation)
            if name in ("LITERAL", "NOT_LITERAL"):
                continue
            if name == "IN":
                found.extend(
                    f"{kind} {value}"
                    for kind, value in argument
                    if str(kind) not in ("LITERAL", "RANGE", "NEGATE")
                )
            elif name in ("MAX_REPEAT", "MIN_REPEAT"):
                _, _, body = argument
                if len(body) != 1 or str(body[0][0]) not in ("IN", "LITERAL"):
                    found.append(f"a repeat of {body}")
                walk(body)
            else:
                found.append(name)

    walk(parser.parse(pattern))
    return found


def test_the_guard_finds_each_form_that_the_fault_of_cpython_3_11_4_is_in() -> None:
    for bad in (
        r"(?:[a-z]++|%[0-9]{2})*+",
        r"(?:_[0-9]++)*+",
        r"(?>a+)",
        r"(a)",
        r"(?=a)a",
        r"a$",
        r"\d",
        r"\s",
        r"\w",
        r"[\d]",
        r"(?:ab)*",
        r"a++",
        r"a*+",
    ):
        assert _unsafe(bad) != [], bad
    for good in (r"[A-Za-z0-9!#$&\-^_.+]*", r"[A-Za-z0-9][a-z]{0,126}", r"\\(.)", r"[ \t]*"):
        assert _unsafe(good) == [] or good == r"\\(.)", good


def test_a_character_is_judged_against_ascii_and_never_by_the_hosts_classes() -> None:
    arabic_digit = "\U00000661"
    assert re.match(r"\d", arabic_digit)
    assert arabic_digit.isdigit()
    assert arabic_digit.isalnum()
    assert _reason(f"{arabic_digit}/b") == ("TYPE_CHARACTER", 0)
    assert _reason(f"a/{arabic_digit}") == ("SUBTYPE_CHARACTER", 2)
    assert _reason(f"a/b;{arabic_digit}=1") == ("PARAMETER_NAME", 4)
    assert _reason(f"a/b;c={arabic_digit}") == ("NO_VALUE", 6)
    assert _reason(f"a/b;c=1{arabic_digit}") == ("SEPARATOR", 7)
    assert _reason(f"a/b1{arabic_digit}") == ("SUBTYPE_CHARACTER", 4)
    assert not is_media_type_name(arabic_digit)
    assert not is_media_type_name("a" + arabic_digit)
    # Letters of other scripts, and a letter that folds to ASCII's.
    assert "\U0000212a".lower() == "k"
    assert re.match("k", "\U0000212a", re.IGNORECASE)
    assert "\U0000017f".upper() == "S"
    assert re.match("s", "\U0000017f", re.IGNORECASE)
    for letter in ("\U0000212a", "\U0000017f", "\U00000130", "\U00000131", "\U000000e9"):
        assert not is_media_type_name(letter)
        assert not is_media_type_name("a" + letter)
        assert _reason(f"{letter}/b")[0] == "TYPE_CHARACTER"
        assert _reason(f"a/b;c=d{letter}")[0] == "SEPARATOR"
    # A parameter of the Kelvin sign is not ``k``.
    assert MediaType.parse("a/b;k=1").parameter("\U0000212a") is None
    assert "\U0000212a".lower() in MediaType.parse("a/b;k=1").parameters


def test_a_line_end_after_a_name_is_no_end_of_the_text() -> None:
    assert re.match(r"[a-z]+$", "a\n") is not None
    assert re.match(r"[a-z]+\Z", "a\n") is None
    assert not is_media_type_name("a\n")
    assert _reason("a/b\n") == ("SUBTYPE_CHARACTER", 3)
    assert _reason("a/b;c=d\n") == ("SEPARATOR", 7)
    assert _reason("a/b;c=d;\n") == ("PARAMETER_NAME", 8)
    assert _reason('a/b;c="d"\n') == ("SEPARATOR", 9)
    assert _reason("a/b;c=d\r\n") == ("SEPARATOR", 7)


def test_the_hosts_whitespace_is_not_the_grammars() -> None:
    for space in ("\x0b", "\x0c", "\x1c", "\x85", "\U000000a0", "\U00002003", "\U00003000"):
        assert space.isspace()
        assert space.strip() == ""
        assert _reason(f"{space}a/b")[0] == "TYPE_CHARACTER"
        assert _reason(f"a/b{space}") == ("SUBTYPE_CHARACTER", 3)
        assert _reason(f"a/b;{space}c=d") == ("PARAMETER_NAME", 4)
        assert _reason(f"a/b;c=d{space}")[0] == "SEPARATOR"
        assert _reason(f"a/b;{space}")[0] == "PARAMETER_NAME"
        assert _reason(f'a/b;c="{space}"')[0] == "QUOTED_CHARACTER"
    # A space and a tab are, and only they.
    assert MediaType.parse("a/b \t; \t c=d \t;\t").parameters == {"c": "d"}
    assert _reason("a/b\x1f")[0] == "SUBTYPE_CHARACTER"


def test_a_number_of_the_text_is_never_made() -> None:
    # ``int`` takes the digits of every script and any run of them, and ``str.lower`` more than
    # ASCII's letters; the library makes no ``int`` of a text and folds a validated ASCII name.
    assert int("\U00000661\U00000662") == 12
    with pytest.raises(MediaTypeSyntaxError):
        MediaType.parse("a/b;c=1\U00000661")
    assert MediaType.parse("a/b;C=9").parameters == {"c": "9"}
    assert MediaType.parse("A/B").type == "a"
