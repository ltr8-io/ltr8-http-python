"""
A subclass of ``str`` is read as the ``str`` it holds, and none of its methods is called by a read,
a write or a check: the text is read through ``str``'s own methods, and its type is asked of
``type``, never of ``isinstance``. A name of ``types`` or ``suffixes`` is made a plain ``str`` by
``str.__str__`` before it is judged, so that no ``__eq__`` or ``__hash__`` of a subclass is called.
Each subclass here records every method of its own that is called, its attributes among them, and
holds a different answer where one would change what is read.
"""

from collections.abc import Callable
from functools import partial
from typing import Any

import pytest

from ltr8.http import (
    Accept,
    AcceptFormat,
    MediaRange,
    MediaType,
    MediaTypeFormat,
    is_field_name,
    is_field_value,
    is_media_type_name,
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

CALLED: list[str] = []

# The methods of ``str`` a reader could reach for: each is made to record its call.
_STR_METHODS = [
    "__getitem__",
    "__len__",
    "__iter__",
    "__contains__",
    "__eq__",
    "__ne__",
    "__lt__",
    "__hash__",
    "__str__",
    "__repr__",
    "__format__",
    "__add__",
    "__mul__",
    "__mod__",
    "encode",
    "isascii",
    "isalnum",
    "find",
    "rfind",
    "index",
    "startswith",
    "endswith",
    "count",
    "split",
    "strip",
    "translate",
    "upper",
    "lower",
    "casefold",
]


def _recorded(name: str, right: Callable[..., Any]) -> Callable[..., Any]:
    def method(self: Any, *args: Any, **kwargs: Any) -> Any:
        CALLED.append(name)
        return right(self, *args, **kwargs)

    return method


def _getattribute(self: Any, name: str) -> Any:
    CALLED.append(f"attribute {name}")
    return object.__getattribute__(self, name)


def _loud() -> Any:
    namespace: dict[str, Any] = {"__slots__": ()}
    namespace |= {name: _recorded(name, getattr(str, name)) for name in _STR_METHODS}
    namespace["__getattribute__"] = _getattribute
    return type("LoudStr", (str,), namespace)


LoudStr = _loud()


def _answer(call: Callable[[], Any]) -> tuple[str, Any]:
    """What a call answers, or the type and the arguments of what it raises."""
    try:
        answer = call()
    except Exception as error:
        return ("raised", (type(error), error.args))
    return ("answered", (type(answer), answer))


def _fields(*fields: Any) -> tuple[Any, ...]:
    # The text handed is the very text the read was given, the caller's own: the rest is compared.
    return fields[1:]


# Formats that refuse for each kind: syntax, each length, and each option on the value, with a
# text each reads and texts each refuses.
_FORMATS: list[tuple[MediaTypeFormat, list[str]]] = [
    (
        MediaTypeFormat(min_length=4, max_length=30, types=["text"]),
        [
            "text/plain;a=b",
            'Text/Plain;Charset="UTF-8";Q="x\\"y"',
            "image/png",
            "a/b",
            "text/" + "x" * 40,
            'text/plain;a="b',
            "noslash",
            "*/*",
            "text/plain ;",
            "text/plain;a=1;A=2",
        ],
    ),
    (
        MediaTypeFormat(allow_parameters=False, suffixes=["json"]),
        ["a/b+json", "a/b+json;c=d", "a/b+xml", 'a/b;c="\\\u00e9"', "\u00e9/b"],
    ),
    (MediaTypeFormat.STANDARD, ["text/plain", "a/b;c=\U0001f600", "a/b\t"]),
]


def _reads(fmt: MediaTypeFormat, text: Any, pos: int, endpos: int) -> list[Callable[[], Any]]:
    """Every read and check of the format, of the text or the range of it."""
    return [
        lambda: fmt.read(text, pos, endpos),
        lambda: fmt.try_read(text, pos, endpos),
        lambda: fmt.read_str(text, pos, endpos),
        lambda: fmt.try_read_str(text, pos, endpos),
        lambda: fmt.read_value(text, _fields, pos, endpos),
        lambda: fmt.try_read_value(text, _fields, pos, endpos),
        lambda: fmt.is_valid(text, pos, endpos),
    ]


_WIDE = MediaTypeFormat(max_length=8192)


def _parts(text: str, pos: int, endpos: int) -> tuple[int, int, int, int]:
    """The parts a write by parts is handed: where a read finds them, or the range's end."""
    found = _WIDE.try_read_value(text, lambda _, *parts: parts, pos, endpos)
    return found if found is not None else (pos, endpos, endpos, endpos)


def _writes(
    fmt: MediaTypeFormat, text: Any, parts: tuple[int, int, int, int]
) -> list[Callable[[], Any]]:
    """Every write and check of a text, whole or by the parts of the range of it."""
    return [
        partial(fmt.write_str, text),
        partial(fmt.is_writable_str, text),
        partial(fmt.write_value, text, *parts),
        partial(fmt.is_writable_value, text, *parts),
        # The parts moved, which a write by parts refuses with a ValueError of its own.
        partial(fmt.write_value, text, parts[0], parts[1], parts[2] + 1, parts[3]),
        partial(fmt.is_writable_value, text, parts[0], parts[1], parts[2], parts[3] + 1),
    ]


@pytest.mark.parametrize("which", range(len(_FORMATS)))
def test_a_str_subclass_is_read_and_written_as_the_str_it_holds(which: int) -> None:
    fmt, texts = _FORMATS[which]
    for text in texts:
        for before, after in (("", ""), ("\U0001f600x", ";z")):
            whole = before + text + after
            pos, endpos = len(before), len(before) + len(text)
            parts = _parts(whole, pos, endpos)
            loud = LoudStr(whole)
            CALLED.clear()
            for plain_call, loud_call in zip(
                _reads(fmt, whole, pos, endpos) + _writes(fmt, whole, parts),
                _reads(fmt, loud, pos, endpos) + _writes(fmt, loud, parts),
                strict=True,
            ):
                assert _answer(loud_call) == _answer(plain_call), (repr(fmt), text)
            assert CALLED == [], (repr(fmt), text, CALLED)
            for answer in (fmt.try_read_str(loud, pos, endpos), fmt.try_read(loud, pos, endpos)):
                if answer is not None:
                    assert type(str(answer)) is str
            assert CALLED == [], (repr(fmt), text, CALLED)
        loud = LoudStr(text)
        CALLED.clear()
        written = _answer(partial(fmt.write_str, text))
        assert _answer(partial(fmt.write_str, loud)) == written
        if written[0] == "answered":
            assert type(fmt.write_str(loud)) is str
        assert CALLED == [], (repr(fmt), text, CALLED)


def test_a_media_type_read_from_a_subclass_holds_plain_strs_and_writes_one() -> None:
    loud = LoudStr('Text/Plain;Charset="UTF-8";A=b;Q="x\\"y"')
    CALLED.clear()
    media_type = MediaTypeFormat.STANDARD.read(loud)
    assert CALLED == []
    for part in (
        media_type.type,
        media_type.subtype,
        *media_type.parameters,
        *media_type.parameters.values(),
    ):
        assert type(part) is str
    written = MediaTypeFormat.STANDARD.write(media_type)
    assert type(written) is str
    assert written == 'text/plain;a=b;charset=utf-8;q="x\\"y"'
    assert MediaTypeFormat.STANDARD.is_writable(media_type)
    assert CALLED == []


def test_a_name_asked_of_a_media_type_or_judged_alone_is_the_str_it_holds() -> None:
    media_type = MediaTypeFormat.STANDARD.read("a/b;Charset=utf-8;q=1")
    CALLED.clear()
    assert media_type.parameter(LoudStr("CHARSET")) == "utf-8"
    assert media_type.parameter(LoudStr("Q")) == "1"
    assert media_type.parameter(LoudStr("other")) is None
    assert media_type.parameter(LoudStr("\u212aey")) is None
    assert media_type.parameter(_Lying("charset")) == "utf-8"
    assert media_type.parameter(_Lying("zz")) is None
    for name in ("a-b", "a/b", "", "a" * 128, "\u00e9"):
        assert is_media_type_name(LoudStr(name)) is is_media_type_name(name)
    assert CALLED == []


class _Lying(str):
    """A name whose ``__eq__`` says it is every name, whose ``__hash__`` is every hash, and whose
    ``__str__`` and ``lower`` name another."""

    __slots__ = ()

    def __eq__(self, other: object) -> bool:
        CALLED.append("__eq__")
        return True

    def __ne__(self, other: object) -> bool:
        CALLED.append("__ne__")
        return False

    def __hash__(self) -> int:
        CALLED.append("__hash__")
        return 0

    def __str__(self) -> str:
        CALLED.append("__str__")
        return "image"

    def lower(self) -> str:
        CALLED.append("lower")
        return "image"


def test_a_name_of_an_option_is_judged_as_the_plain_str_it_holds() -> None:
    CALLED.clear()
    fmt = MediaTypeFormat(types=[_Lying("Text"), _Lying("TEXT")], suffixes=[_Lying("JSON")])
    # Held as the plain ``str``, of one name, so that the format is equal to one made of it.
    assert fmt.types == frozenset({"text"})
    assert fmt.suffixes == frozenset({"json"})
    assert all(type(name) is str for name in (*fmt.types, *fmt.suffixes))
    plain = MediaTypeFormat(types=["text"], suffixes=["json"])
    assert fmt == plain
    assert hash(fmt) == hash(plain)
    assert repr(fmt) == repr(plain)
    assert fmt.is_valid("text/a+json")
    assert not fmt.is_valid("image/a+json")
    assert not fmt.is_valid("text/a+xml")
    # Two lying names that are two names are two, though each says it is the other.
    assert MediaTypeFormat(types=[_Lying("a"), _Lying("b")]).types == frozenset({"a", "b"})
    # A name is judged as the str it holds, and not as its ``__str__`` or ``lower`` answers.
    with pytest.raises(ValueError, match=r"^types\[0\] is not a restricted-name$"):
        MediaTypeFormat(types=[_Lying("a/b")])
    with pytest.raises(ValueError, match=r"^suffixes\[0\] holds a '\+'$"):
        MediaTypeFormat(suffixes=[_Lying("a+b")])
    assert CALLED == []
    # A recording name is judged by ``str``'s own methods, none of its own.
    loud = MediaTypeFormat(types=[LoudStr("Text")], suffixes=[LoudStr("JSON"), LoudStr("xml")])
    assert loud == MediaTypeFormat(types=["text"], suffixes=["json", "xml"])
    with pytest.raises(ValueError, match=r"^suffixes\[1\] holds a '\+'$"):
        MediaTypeFormat(suffixes=[LoudStr("json"), LoudStr("a+b")])
    assert CALLED == []


# Of the field grammar and of ``Accept``: formats that refuse for each length, and texts that each
# reads and refuses, for each question asked of them.
_ACCEPT_FORMATS = [
    AcceptFormat(min_length=4, max_length=40),
    AcceptFormat.STANDARD,
]
_FIELD_TEXTS = [
    "text/*;q=0.5, text/html, */*;q=0.1",
    'a/b;x="1,2" , c/d;Q=1',
    "a/b, ,c/d;q=0",
    "a/b;q=2",
    "a/b;q=0.5;q=1",
    "*/html",
    "a",
    "",
    " a/b",
    "a/b " + "x" * 50,
    '"a\\"b" tail',
    '"unclosed',
    "tok-en !#$ \t",
    "field\x01value",
    "\u00e9/b, \U0001f600",
]


def _fields_asked(text: Any, pos: int, endpos: int) -> list[Callable[[], Any]]:
    """Every question of the field grammar of a text, or the range of it."""
    return [
        partial(function, text, pos, endpos)
        for function in (
            token_end,
            token_start,
            ows_end,
            ows_start,
            is_token,
            is_field_name,
            list_element_start,
            list_element_end,
            parse_quoted_string,
            try_parse_quoted_string,
            is_quoted_string,
            parse_field_value,
            try_parse_field_value,
            is_field_value,
        )
    ]


def _accept_asked(fmt: AcceptFormat, text: Any, pos: int, endpos: int) -> list[Callable[[], Any]]:
    """Every read and check of an ``AcceptFormat``, of the text or the range of it."""
    return [
        partial(read, text, pos, endpos)
        for read in (
            fmt.read,
            fmt.try_read,
            fmt.read_media_range,
            fmt.try_read_media_range,
            fmt.read_str,
            fmt.try_read_str,
            fmt.is_valid,
            fmt.is_valid_media_range,
        )
    ]


@pytest.mark.parametrize("which", range(len(_ACCEPT_FORMATS)))
def test_a_str_subclass_is_read_by_the_field_grammar_and_accept_as_the_str_it_holds(
    which: int,
) -> None:
    fmt = _ACCEPT_FORMATS[which]
    for text in _FIELD_TEXTS:
        for before, after in (("", ""), ("\U0001f600x", ';z, "')):
            whole = before + text + after
            pos, endpos = len(before), len(before) + len(text)
            loud = LoudStr(whole)
            CALLED.clear()
            for plain_call, loud_call in zip(
                _fields_asked(whole, pos, endpos) + _accept_asked(fmt, whole, pos, endpos),
                _fields_asked(loud, pos, endpos) + _accept_asked(fmt, loud, pos, endpos),
                strict=True,
            ):
                assert _answer(loud_call) == _answer(plain_call), (repr(fmt), text)
            assert CALLED == [], (repr(fmt), text, CALLED)
        # A write of the text as given, its check, and the writer of a parameter's value.
        loud = LoudStr(text)
        CALLED.clear()
        for plain_call, loud_call in (
            (partial(fmt.write_str, text), partial(fmt.write_str, loud)),
            (partial(fmt.is_writable_str, text), partial(fmt.is_writable_str, loud)),
            (partial(token_or_quoted_string, text), partial(token_or_quoted_string, loud)),
        ):
            plain_answer = _answer(plain_call)
            assert _answer(loud_call) == plain_answer, (repr(fmt), text)
            if plain_answer[0] == "answered" and plain_answer[1][0] is not bool:
                assert type(loud_call()) is str
        assert CALLED == [], (repr(fmt), text, CALLED)
    # A character asked alone.
    for char in ("a", "!", " ", "\t", "\x00", "\u00e9", "ab", ""):
        CALLED.clear()
        for ask in (is_tchar, is_ows_char):
            assert _answer(partial(ask, LoudStr(char))) == _answer(partial(ask, char))
        assert CALLED == [], (char, CALLED)


def test_a_field_read_from_a_subclass_holds_plain_strs_and_writes_one() -> None:
    loud = LoudStr('Text/HTML;Level=1;Q=0.5, */*;q=0.1, a/b;c="d\\"e"')
    CALLED.clear()
    accept = AcceptFormat.STANDARD.read(loud)
    media_range = AcceptFormat.STANDARD.read_media_range(loud, 0, 23)
    assert CALLED == []
    for each in (*accept.ranges, media_range):
        for part in (each.type, each.subtype, *each.parameters, *each.parameters.values()):
            assert type(part) is str
    assert media_range == accept.ranges[0]
    written = AcceptFormat.STANDARD.write(accept)
    assert type(written) is str
    assert written == 'text/html;level=1;q=0.5, */*;q=0.1, a/b;c="d\\"e"'
    assert type(AcceptFormat.STANDARD.write_media_range(media_range)) is str
    assert type(parse_quoted_string(LoudStr('"a\\"b"'))) is str
    assert type(parse_field_value(LoudStr("a  b"))) is str
    assert type(token_or_quoted_string(LoudStr("token"))) is str
    assert CALLED == []


class _Pretender:
    """No ``str``, whose ``__class__`` says it is one, as ``isinstance`` would ask."""

    @property  # type: ignore[misc]
    def __class__(self) -> type:
        return str


def test_an_object_that_says_it_is_a_str_is_refused_as_no_str() -> None:
    fake: Any = _Pretender()
    assert isinstance(fake, str)
    for call in (
        partial(MediaTypeFormat.STANDARD.read, fake),
        partial(MediaTypeFormat.STANDARD.is_valid, fake),
        partial(MediaTypeFormat.STANDARD.write_str, fake),
        partial(MediaTypeFormat.STANDARD.write_value, fake, 0, 3, 1, 3),
        partial(is_media_type_name, fake),
    ):
        with pytest.raises(TypeError, match=r"^the text must be a str, not _Pretender$"):
            call()
    with pytest.raises(TypeError, match=r"^the name must be a str, not _Pretender$"):
        MediaTypeFormat.STANDARD.read("a/b").parameter(fake)
    with pytest.raises(TypeError, match=r"^types\[0\] must be a str, not _Pretender$"):
        MediaTypeFormat(types=[fake])
    asked: list[Callable[[], Any]] = [
        partial(AcceptFormat.STANDARD.read, fake),
        partial(AcceptFormat.STANDARD.is_valid_media_range, fake),
        partial(AcceptFormat.STANDARD.write_str, fake),
        partial(parse_quoted_string, fake),
        partial(list_element_end, fake),
        partial(token_end, fake),
    ]
    for each in asked:
        with pytest.raises(TypeError, match=r"^the text must be a str, not _Pretender$"):
            each()
    with pytest.raises(TypeError, match=r"^the value must be a str, not _Pretender$"):
        token_or_quoted_string(fake)
    for ask in (is_tchar, is_ows_char):
        with pytest.raises(TypeError, match=r"^char must be a str, not _Pretender$"):
            ask(fake)


def _claiming(kind: type, **methods: Any) -> Any:
    """An object of no ``kind``, whose ``__class__`` says it is one, as ``isinstance`` would ask."""

    def claimed(self: Any) -> type:
        return kind

    return type(f"Claiming{kind.__name__}", (), {"__class__": property(claimed), **methods})()


def test_an_option_that_says_it_is_of_another_type_is_judged_by_its_own() -> None:
    figure = _claiming(int, __index__=lambda self: 5)
    assert isinstance(figure, int)
    for name in ("max_length", "min_length"):
        given: dict[str, Any] = {name: figure}
        with pytest.raises(TypeError, match=rf"^{name} must be an int, not Claimingint$"):
            MediaTypeFormat(**given)
    for name in ("max_length", "min_length"):
        given = {name: figure}
        with pytest.raises(TypeError, match=rf"^{name} must be an int, not Claimingint$"):
            AcceptFormat(**given)
    # An int that says it is a bool is the int it is, and a figure.
    claimed: Any = type("ClaimingBoolInt", (int,), {"__class__": property(lambda self: bool)})(5)
    assert isinstance(claimed, bool)
    for name in ("max_length", "min_length"):
        held: dict[str, Any] = {name: claimed}
        fmt = MediaTypeFormat(**held)
        assert type(getattr(fmt, name)) is int
        assert getattr(fmt, name) == 5
    false = _claiming(bool, __bool__=lambda self: False)
    assert isinstance(false, bool)
    with pytest.raises(TypeError, match=r"^allow_parameters must be a bool, not Claimingbool$"):
        MediaTypeFormat(allow_parameters=false)
    # An iterable that says it is a str is read as the iterable it is, and an object that says it is
    # a list, and is no iterable, is refused as none.
    names = _claiming(str, __iter__=lambda self: iter(["text"]))
    assert isinstance(names, str)
    assert MediaTypeFormat(types=names).types == frozenset({"text"})
    nothing = _claiming(list)
    assert isinstance(nothing, list)
    with pytest.raises(TypeError, match=r"^types must be an iterable of str, not Claiminglist$"):
        MediaTypeFormat(types=nothing)


def test_an_object_that_says_it_is_a_media_type_or_a_format_is_equal_to_neither() -> None:
    media_type = MediaTypeFormat.STANDARD.read("a/b")
    accept = AcceptFormat.STANDARD.read("a/b")
    for value, kind in (
        (media_type, MediaType),
        (MediaTypeFormat.STANDARD, MediaTypeFormat),
        (accept, Accept),
        (accept.ranges[0], MediaRange),
        (AcceptFormat.STANDARD, AcceptFormat),
    ):
        fake = _claiming(kind)
        assert isinstance(fake, kind)
        assert not value == fake  # noqa: SIM201 -- the comparison is the question
        assert value != fake
