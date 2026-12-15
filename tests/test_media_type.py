"""The value: what it holds, that it does not change, and that it keeps nothing of a larger text."""

import copy
import gc
import pickle
import sys
import tracemalloc
import weakref
from collections.abc import Callable
from types import MappingProxyType
from typing import Any

import pytest

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeError,
    MediaTypeParser,
    MediaTypeSyntaxError,
    is_media_type_name,
)
from tests import LONE


def test_a_media_type_holds_its_parts() -> None:
    media_type = MediaType.parse('Text/HTML; Charset="UTF-8"; Format=Flowed;q="a \\"b\\" \\\\"')
    assert media_type.type == "text"
    assert media_type.subtype == "html"
    assert dict(media_type.parameters) == {"charset": "utf-8", "format": "Flowed", "q": 'a "b" \\'}
    assert list(media_type.parameters) == ["charset", "format", "q"]
    assert media_type.suffix is None
    assert str(media_type) == 'text/html;charset=utf-8;format=Flowed;q="a \\"b\\" \\\\"'
    assert repr(media_type) == f"MediaType.parse({str(media_type)!r})"


def test_the_parameters_are_in_ascending_order_of_their_names_by_code_points() -> None:
    media_type = MediaType.parse("a/b;z=1;Y=2;x=3;_=4;B=5;0=6;~=7;a-b=8;a=9")
    assert list(media_type.parameters) == ["0", "_", "a", "a-b", "b", "x", "y", "z", "~"]
    assert list(media_type.parameters) == sorted(media_type.parameters)
    descending = MediaType.parse("a/b;" + ";".join(f"n{c}=1" for c in "zyxwvu"))
    assert list(descending.parameters) == [f"n{c}" for c in "uvwxyz"]


def test_a_value_is_a_token_as_written_and_charset_alone_is_folded() -> None:
    media_type = MediaType.parse('a/b;Charset=UTF-8;other="UTF-8";third=UTF-8')
    assert media_type.parameters == {"charset": "utf-8", "other": "UTF-8", "third": "UTF-8"}
    # A quoted value that holds an escape keeps what the escape stands for.
    assert MediaType.parse('a/b;c="\\a\\"\\\\"').parameters == {"c": 'a"\\'}
    assert MediaType.parse('a/b;c=""').parameters == {"c": ""}
    assert str(MediaType.parse('a/b;c=""')) == 'a/b;c=""'


def test_the_suffix_is_after_the_last_plus_and_empty_where_the_subtype_ends_in_one() -> None:
    assert MediaType.parse("image/svg+xml").suffix == "xml"
    assert MediaType.parse("a/b+c+JSON").suffix == "json"
    assert MediaType.parse("a/b+").suffix == ""
    assert MediaType.parse("a/b").suffix is None
    assert MediaType.parse("a/b.c").suffix is None


def test_a_parameter_is_asked_by_its_name_in_any_ascii_case() -> None:
    media_type = MediaType.parse("a/b;Key=v;charset=UTF-8")
    assert media_type.parameter("key") == "v"
    assert media_type.parameter("KEY") == "v"
    assert media_type.parameter("CharSet") == "utf-8"
    assert media_type.parameter("other") is None
    assert media_type.parameter("") is None
    # U+212A, the Kelvin sign, is lower case k to ``str.lower`` and no ASCII letter.
    assert "\U0000212a".lower() == "k"
    assert media_type.parameter("\U0000212aey") is None
    assert media_type.parameter("\U000000e9") is None
    with pytest.raises(TypeError):
        media_type.parameter(b"key")  # type: ignore[arg-type]


def test_nothing_makes_a_media_type_but_a_read() -> None:
    construct: Any = MediaType
    for arguments, keywords in (
        ((), {}),
        (("text/plain",), {}),
        (("text", "plain", {}), {}),
        ((), {"type": "text"}),
    ):
        with pytest.raises(TypeError, match=r"^a MediaType is made by a read: MediaType\.parse"):
            construct(*arguments, **keywords)
    with pytest.raises(TypeError, match=r"^a MediaType is made by a read: MediaType\.parse"):
        MediaType.__new__(MediaType, 1, 2, x=3)


def test_a_media_type_does_not_change() -> None:
    media_type = MediaType.parse("a/b;c=d")
    for name in ("type", "subtype", "parameters", "suffix", "_type", "_parameters", "extra"):
        with pytest.raises(AttributeError, match=r"^a MediaType does not change$"):
            setattr(media_type, name, "x")
        with pytest.raises(AttributeError, match=r"^a MediaType does not change$"):
            delattr(media_type, name)
    assert not hasattr(media_type, "__dict__")
    with pytest.raises(TypeError):
        media_type.parameters["c"] = "x"  # type: ignore[index]
    with pytest.raises(TypeError):
        del media_type.parameters["c"]  # type: ignore[attr-defined]
    assert not hasattr(media_type.parameters, "update")
    assert isinstance(media_type.parameters, MappingProxyType)
    assert media_type == MediaType.parse("a/b;c=d")
    # What a caller makes of the mapping is the caller's own.
    taken = dict(media_type.parameters)
    taken["e"] = "f"
    assert dict(media_type.parameters) == {"c": "d"}


def test_two_media_types_that_differ_only_in_their_text_are_equal_and_hash_alike() -> None:
    texts = [
        "text/plain;charset=utf-8;a=b",
        'TEXT/Plain;CHARSET="UTF-8";A="b"',
        "text/plain ; charset=UTF-8 ;; a=b ;",
        'text/plain;a="\\b";Charset=utf-8',
    ]
    values = [MediaType.parse(text) for text in texts]
    assert len({*values}) == 1
    assert len({hash(value) for value in values}) == 1
    assert len({str(value) for value in values}) == 1
    for value in values:
        assert value == values[0]
    # A value's case counts but for charset's, and so does a name or a parameter.
    assert MediaType.parse("a/b;c=D") != MediaType.parse("a/b;c=d")
    assert MediaType.parse("a/b;c=d") != MediaType.parse("a/b;c=d;e=f")
    assert MediaType.parse("a/b") != MediaType.parse("a/c")
    assert MediaType.parse("a/b") != MediaType.parse("c/b")
    assert MediaType.parse("a/b;c=d") != MediaType.parse("a/b;d=c")
    assert MediaType.parse("a/b") != "a/b"
    assert (MediaType.parse("a/b") == "a/b") is False
    assert hash(MediaType.parse("a/b")) != hash(MediaType.parse("a/b;c=d"))


def test_it_is_a_key_and_a_member_of_a_set() -> None:
    held = {MediaType.parse("Text/Plain"): 1}
    assert held[MediaType.parse("text/plain;")] == 1


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_pickles_and_copies_whole(protocol: int) -> None:
    for text in (
        "a/b",
        'Text/Plain;Charset="UTF-8";x="a \\"b\\"";y=;z=1'.replace("y=;", ""),
        "a/b+",
    ):
        media_type = MediaType.parse(text)
        for other in (
            pickle.loads(pickle.dumps(media_type, protocol)),
            copy.copy(media_type),
            copy.deepcopy(media_type),
        ):
            assert type(other) is MediaType
            assert other == media_type
            assert hash(other) == hash(media_type)
            assert str(other) == str(media_type)
            assert other.suffix == media_type.suffix
            assert list(other.parameters) == list(media_type.parameters)


def test_a_media_type_read_under_the_greatest_maximum_is_pickled_and_read_back() -> None:
    text = "a/b;" + ";".join(f'n{n:04d}="{"v" * 30}"' for n in range(200))
    assert 6_000 < len(text) <= 8192
    media_type = MediaTypeParser(max_length=8192).parse(text)
    assert pickle.loads(pickle.dumps(media_type)) == media_type
    assert copy.deepcopy(media_type) == media_type


def test_a_pickle_makes_no_media_type_that_a_read_does_not() -> None:
    forged = pickle.dumps(MediaType.parse("a/b")).replace(b"a/b", b"a/*")
    with pytest.raises(ValueError, match=r"^the '\*' at index 2 makes a media range"):
        pickle.loads(forged)


def _loud() -> type[str]:
    """A ``str`` that overrides every method that it can, each to fail where it is run."""

    def fail(*arguments: object, **keywords: object) -> Any:
        raise AssertionError("a method of the subclass was run")

    methods = {
        name: fail
        for name in dir(str)
        if callable(getattr(str, name))
        and name not in {"__class__", "__new__", "__init_subclass__", "__subclasshook__"}
        and name not in {"__getattribute__", "__setattr__", "__delattr__", "__init__"}
        and name not in {"__reduce__", "__reduce_ex__", "__sizeof__", "__getnewargs__"}
        and name not in {"__dir__", "__format__", "__hash__", "__eq__", "__ne__"}
    }
    return type("Loud", (str,), methods)


def test_the_values_are_plain_strs_whatever_the_text_was() -> None:
    loud = _loud()
    text = loud('Text/Plain;Charset="UTF-8";A=b;Q="x\\"y"')
    for read in (MediaType.parse, MediaType.try_parse, MediaTypeParser().parse):
        media_type = read(text)
        assert media_type is not None
        for part in (
            media_type.type,
            media_type.subtype,
            *media_type.parameters,
            *media_type.parameters.values(),
        ):
            assert type(part) is str
        assert str(media_type) == 'text/plain;a=b;charset=utf-8;q="x\\"y"'
    assert MediaType.is_valid(text) is True
    assert MediaType.is_valid(text, 0, 5) is False
    assert MediaType.parse(loud("xxa/b"), 2).type == "a"
    assert MediaType.parse(loud("a/b;c=d;"), 0, 4).parameters == {}
    assert MediaTypeParser(max_length=40).is_valid(loud("a/b;c=d"))
    assert MediaTypeParser(min_length=40).is_valid(loud("a/b;c=d")) is False
    assert is_media_type_name(loud("a-b")) is True
    assert is_media_type_name(loud("a/b")) is False
    # A refusal of it is as the refusal of the str is, and its message holds none of its own.
    for refused in ("a", "*/*", "a/b c", 'a/b;c="d', "a/b;c=1;C=2", "\U000000e9/b"):
        with pytest.raises(MediaTypeSyntaxError) as raised:
            MediaType.parse(loud(refused))
        with pytest.raises(MediaTypeSyntaxError) as plain:
            MediaType.parse(refused)
        assert raised.value.args == plain.value.args
    assert MediaTypeParser(types=[loud("text")]).is_valid("text/x")


def test_a_media_type_keeps_nothing_of_a_larger_text() -> None:
    padding = "x" * 5_000_000
    larger = padding + "text/plain;a=b" + padding
    tracemalloc.start()
    try:
        media_type = MediaType.parse(larger, len(padding), len(padding) + len("text/plain;a=b"))
        gc.collect()
        current, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert media_type == MediaType.parse("text/plain;a=b")
    # What stands about the part is neither copied nor held: it is some hundreds of octets.
    assert current < 2_000
    assert len(pickle.dumps(media_type)) < 200
    del larger


def test_a_text_that_is_not_a_str_is_a_type_error() -> None:
    for text in (b"a/b", bytearray(b"a/b"), None, 1, ["a/b"], memoryview(b"a/b")):
        with pytest.raises(TypeError):
            MediaType.parse(text)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            MediaType.try_parse(text)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            MediaType.is_valid(text)  # type: ignore[arg-type]
    assert MediaType.is_valid(LONE + "/a") is False


def test_the_empty_media_type_is_a_media_type_and_has_a_truth() -> None:
    assert bool(MediaType.parse("a/b")) is True
    with pytest.raises(TypeError):
        len(MediaType.parse("a/b"))  # type: ignore[arg-type]
    assert sys.getsizeof(MediaType.parse("a/b")) < 100


def test_a_loud_text_beyond_ascii_is_counted_without_a_method_of_its_own() -> None:
    # Over 256 characters beyond ASCII, so that the count of octets is reached: ``isascii`` of the
    # subclass would be run there, and the subclass fails where a method of its own is run.
    loud = _loud()
    wide = loud("\U000000e9" * 300 + "/b")
    assert len(str.encode(wide)) == 602
    with pytest.raises(MediaTypeSyntaxError) as syntax:
        MediaType.parse(wide)
    assert (syntax.value.reason, syntax.value.index) == ("TYPE_LENGTH", 0)
    with pytest.raises(MediaTypeConstraintError) as longest:
        MediaTypeParser(max_length=500).parse(wide)
    assert longest.value.constraint == "MAX_LENGTH"
    with pytest.raises(MediaTypeConstraintError) as shortest:
        MediaTypeParser(min_length=700).parse(wide)
    assert shortest.value.constraint == "MIN_LENGTH"
    assert MediaTypeParser(min_length=602, max_length=602).try_parse(wide) is None
    assert MediaTypeParser(min_length=603).try_parse(wide) is None
    assert MediaTypeParser(max_length=601).try_parse(wide) is None
    assert MediaType.is_valid(loud("a/" + "\U00000e01" * 300)) is False
    # A lone surrogate counts three.
    assert MediaTypeParser(max_length=900).is_valid(loud(chr(0xD800) * 300 + "/b")) is False
    with pytest.raises(MediaTypeConstraintError):
        MediaTypeParser(max_length=900).parse(loud(chr(0xD800) * 301))


def test_a_parameter_is_found_by_each_upper_case_letter_of_ascii() -> None:
    for code in range(ord("A"), ord("Z") + 1):
        upper = chr(code)
        lower = chr(code + 32)
        for written in (upper, lower, upper + lower, lower + upper):
            media_type = MediaType.parse(f"a/b;{written}=v")
            assert media_type.parameter(written) == "v"
            assert media_type.parameter(written.lower()) == "v"
            assert media_type.parameter(written.upper()) == "v"
            assert list(media_type.parameters) == [written.lower()]


def _alive_after(make: Callable[[Any], object]) -> bool:
    """Whether the text that ``make`` was run on is still held, once nothing of ours holds it."""

    class Text(str):
        __slots__ = ("__weakref__",)

    text = Text("a/b;c=d")
    watch = weakref.ref(text)
    gc.disable()
    try:
        make(text)
        del text
        return watch() is not None
    finally:
        gc.enable()


def _refused(call: Callable[[], object]) -> None:
    try:
        call()
    except MediaTypeError:
        return
    raise AssertionError("a refusal was wanted")


def test_nothing_keeps_the_text_that_was_read_or_refused() -> None:
    parser = MediaTypeParser(max_length=5, types=["image"])
    holds: list[Callable[[Any], object]] = [
        MediaType.parse,
        MediaType.try_parse,
        MediaType.is_valid,
        MediaTypeParser().parse,
        parser.try_parse,
        lambda t: _refused(lambda: MediaType.parse(str.__add__(t, "\x01"))),
        lambda t: _refused(lambda: MediaType.parse(t, 1, 5)),
        lambda t: _refused(lambda: MediaType.parse(t[:1])),
        lambda t: _refused(lambda: parser.parse(t)),
        lambda t: _refused(lambda: MediaTypeParser(types=["image"]).parse(t)),
    ]
    for make in holds:
        assert not _alive_after(make)
    # The same with a refusal that is the text itself, as a ``str`` subclass.
    assert not _alive_after(lambda t: _refused(lambda: MediaType.parse(t, 0, 2)))
    assert not _alive_after(lambda t: _refused(lambda: MediaTypeParser(min_length=50).parse(t)))
