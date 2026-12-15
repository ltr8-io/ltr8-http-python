"""The options of a parser: what they admit, what they refuse, and that a parser does not change."""

import copy
import enum
import pickle
from collections.abc import Iterator
from typing import Any
from unittest.mock import patch

import pytest

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeParser,
    MediaTypeSyntaxError,
)


def _constraint(parser: MediaTypeParser, text: str) -> str | None:
    try:
        parser.parse(text)
    except MediaTypeConstraintError as error:
        return error.constraint
    except MediaTypeSyntaxError as error:
        return error.reason
    return None


def test_a_parser_of_no_option_reads_as_the_plain_read_does() -> None:
    parser = MediaTypeParser()
    assert parser.max_length == 1024
    assert parser.min_length == 0
    assert parser.allow_parameters is True
    assert parser.types is None
    assert parser.suffixes is None
    assert parser.parse("a/b;c=d") == MediaType.parse("a/b;c=d")
    assert repr(parser) == "MediaTypeParser()"


def test_allow_parameters_false_admits_a_media_type_of_no_parameter() -> None:
    parser = MediaTypeParser(allow_parameters=False)
    assert _constraint(parser, "a/b") is None
    assert _constraint(parser, "a/b;") is None
    assert _constraint(parser, "a/b; ;") is None
    assert _constraint(parser, "a/b;c=d") == "ALLOW_PARAMETERS"
    assert _constraint(MediaTypeParser(allow_parameters=True), "a/b;c=d") is None
    # A text that is no media type is refused for that first.
    assert _constraint(parser, "a/b;c") == "PARAMETER_NAME"


def test_types_admit_the_types_named_without_ascii_case() -> None:
    parser = MediaTypeParser(types=["Text", "IMAGE"])
    assert _constraint(parser, "TEXT/plain") is None
    assert _constraint(parser, "image/png") is None
    assert _constraint(parser, "application/json") == "TYPES"
    assert _constraint(parser, "text/*") == "MEDIA_RANGE"
    # The last name of the list is read as the first is.
    assert _constraint(MediaTypeParser(types=["a", "b", "c"]), "c/x") is None
    assert _constraint(MediaTypeParser(types=["a", "b", "c"]), "d/x") == "TYPES"


def test_suffixes_admit_a_subtype_that_is_one_or_ends_in_a_plus_and_one() -> None:
    parser = MediaTypeParser(suffixes=["JSON", "xml"])
    assert _constraint(parser, "application/json") is None
    assert _constraint(parser, "application/ld+json") is None
    assert _constraint(parser, "application/a+b+XML") is None
    assert _constraint(parser, "application/jsonx") == "SUFFIXES"
    assert _constraint(parser, "application/x-json") == "SUFFIXES"
    assert _constraint(parser, "application/json+") == "SUFFIXES"
    assert _constraint(parser, "application/a+json+b") == "SUFFIXES"
    assert _constraint(MediaTypeParser(suffixes=["a", "b", "c"]), "t/x+c") is None
    assert _constraint(MediaTypeParser(suffixes=["a", "b", "c"]), "t/x+d") == "SUFFIXES"


def test_the_options_are_judged_in_order_and_the_first_broken_is_named() -> None:
    parser = MediaTypeParser(allow_parameters=False, types=["text"], suffixes=["json"])
    assert _constraint(parser, "a/b;c=d") == "ALLOW_PARAMETERS"
    assert _constraint(parser, "a/b") == "TYPES"
    assert _constraint(parser, "text/b") == "SUFFIXES"
    assert _constraint(parser, "text/json") is None
    # The length is judged before the text is read: of 2 octets, a text of 5 is refused for it.
    assert _constraint(MediaTypeParser(max_length=2, types=["x"]), "a/b;;") == "MAX_LENGTH"


def test_a_list_is_a_set() -> None:
    twice = MediaTypeParser(types=["text", "TEXT", "text"], suffixes=["json", "json"])
    once = MediaTypeParser(types=["text"], suffixes=["json"])
    for text in ("text/x+json", "image/x+json", "text/x"):
        assert _constraint(twice, text) == _constraint(once, text)


def test_violation_judges_a_value_by_the_value_options_and_not_the_lengths() -> None:
    value = MediaType.parse("a/b;c=d")
    assert MediaTypeParser(allow_parameters=False).violation(value) == "ALLOW_PARAMETERS"
    assert MediaTypeParser(types=["x"]).violation(value) == "TYPES"
    assert MediaTypeParser(suffixes=["x"]).violation(value) == "SUFFIXES"
    assert MediaTypeParser(types=["a"], suffixes=["b"]).violation(value) is None
    assert MediaTypeParser(min_length=10, max_length=20).violation(value) is None
    with pytest.raises(TypeError, match=r"^a MediaType is wanted, not a str$"):
        MediaTypeParser().violation("a/b")  # type: ignore[arg-type]


def _refused(**options: Any) -> str:
    with pytest.raises((ValueError, TypeError)) as raised:
        MediaTypeParser(**options)
    return f"{type(raised.value).__name__}: {raised.value}"


def test_options_that_admit_nothing_make_no_parser_each_rule_once_with_its_message() -> None:
    assert _refused(types=[]) == "ValueError: types is empty, and admits nothing"
    assert _refused(suffixes=()) == "ValueError: suffixes is empty, and admits nothing"
    assert _refused(min_length=-1) == "ValueError: min_length is below 0"
    assert _refused(max_length=-1) == "ValueError: max_length is below 0"
    assert _refused(max_length=0) == "ValueError: max_length is 0, and admits nothing"
    assert _refused(max_length=8193) == "ValueError: max_length is above 8192, the upper bound"
    assert _refused(min_length=8193) == "ValueError: min_length is above 8192, the upper bound"
    assert (
        _refused(min_length=1025) == "ValueError: min_length is above max_length, set or by default"
    )
    assert _refused(min_length=5, max_length=4) == (
        "ValueError: min_length is above max_length, set or by default"
    )
    assert _refused(types=["text", ""]) == "ValueError: types[1] is not a restricted-name"
    assert _refused(types=["a/b"]) == "ValueError: types[0] is not a restricted-name"
    assert _refused(types=["*"]) == "ValueError: types[0] is not a restricted-name"
    assert _refused(types=["a" * 128]) == "ValueError: types[0] is not a restricted-name"
    assert _refused(types=["\U000000e9"]) == "ValueError: types[0] is not a restricted-name"
    assert (
        _refused(suffixes=["json", "+json"]) == "ValueError: suffixes[1] is not a restricted-name"
    )
    assert _refused(suffixes=["a+b"]) == "ValueError: suffixes[0] holds a '+'"
    assert _refused(suffixes=["a" * 128]) == "ValueError: suffixes[0] is not a restricted-name"
    # What is allowed at the edge.
    assert MediaTypeParser(min_length=0, max_length=1).max_length == 1
    assert MediaTypeParser(min_length=1024).min_length == 1024
    assert MediaTypeParser(min_length=8192, max_length=8192).min_length == 8192
    assert MediaTypeParser(types=["a" * 127]).types == ("a" * 127,)


def test_an_option_that_is_of_a_wrong_type_is_a_type_error() -> None:
    assert _refused(max_length=True) == "TypeError: max_length must be an int, not bool"
    assert _refused(min_length=False) == "TypeError: min_length must be an int, not bool"
    assert _refused(max_length="5") == "TypeError: max_length must be an int, not str"
    assert _refused(min_length=1.0) == "TypeError: min_length must be an int, not float"
    assert _refused(allow_parameters=0) == "TypeError: allow_parameters must be a bool, not int"
    assert _refused(allow_parameters="no") == "TypeError: allow_parameters must be a bool, not str"
    assert _refused(types="text") == (
        "TypeError: types must be an iterable of str, and a str is not read as one"
    )
    assert _refused(suffixes=b"json") == (
        "TypeError: suffixes must be an iterable of str, and a bytes is not read as one"
    )
    assert _refused(types=5) == "TypeError: types must be an iterable of str, not int"
    assert _refused(types=["a", 1]) == "TypeError: types[1] must be a str, not int"
    assert _refused(suffixes=[b"a"]) == "TypeError: suffixes[0] must be a str, not bytes"
    assert _refused(types=[None]) == "TypeError: types[0] must be a str, not NoneType"


def test_every_option_is_by_keyword() -> None:
    with pytest.raises(TypeError):
        MediaTypeParser(1024)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        MediaTypeParser(None, None)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        MediaTypeParser(unknown=1)  # type: ignore[call-arg]


def test_an_option_is_made_a_plain_int_before_it_is_compared() -> None:
    class Level(enum.IntEnum):
        FIVE = 5

    class Odd(int):
        def __le__(self, other: object) -> bool:
            return True

        def __gt__(self, other: object) -> bool:
            return False

        def __lt__(self, other: object) -> bool:
            return False

        def __ge__(self, other: object) -> bool:
            return True

    parser = MediaTypeParser(max_length=Level.FIVE)
    assert type(parser.max_length) is int
    assert repr(parser) == "MediaTypeParser(max_length=5)"
    assert pickle.loads(pickle.dumps(parser)) == parser
    assert b"Level" not in pickle.dumps(parser)
    # An int whose comparisons lie does not get past the bound.
    with pytest.raises(ValueError, match="above 8192"):
        MediaTypeParser(max_length=Odd(9000))
    with pytest.raises(ValueError, match="below 0"):
        MediaTypeParser(min_length=Odd(-3))


def test_a_parser_holds_plain_values_and_not_the_callers_objects() -> None:
    class Name(str):
        __slots__ = ()

    names = [Name("text"), "image"]
    parser = MediaTypeParser(types=names)
    names.append("zz")
    names[0] = "other"
    assert parser.types == ("image", "text")
    assert parser.types is not None
    assert all(type(name) is str for name in parser.types)
    assert _constraint(parser, "text/x") is None
    assert _constraint(parser, "zz/x") == "TYPES"
    assert _constraint(parser, "other/x") == "TYPES"
    assert repr(parser) == "MediaTypeParser(types=('image', 'text'))"

    # Any iterable but a str, and once.
    def generated() -> Iterator[str]:
        yield "text"
        yield "json"

    assert MediaTypeParser(types=generated()).types == ("json", "text")
    assert MediaTypeParser(suffixes={"json"}).suffixes == ("json",)
    assert MediaTypeParser(types=("a", "A")).types == ("a",)


def test_two_parsers_of_the_same_options_are_equal_hash_alike_and_copy_whole() -> None:
    made = [
        MediaTypeParser(
            max_length=50, min_length=2, allow_parameters=False, types=["a"], suffixes=["b"]
        ),
        MediaTypeParser(
            suffixes=["b"], types=["a"], allow_parameters=False, min_length=2, max_length=50
        ),
    ]
    assert made[0] == made[1]
    assert hash(made[0]) == hash(made[1])
    for other in (
        pickle.loads(pickle.dumps(made[0])),
        copy.copy(made[0]),
        copy.deepcopy(made[0]),
    ):
        assert other == made[0]
        assert hash(other) == hash(made[0])
        assert repr(other) == repr(made[0])
    # Each option counts, and one given what unset is is no option.
    base = MediaTypeParser()
    for same in ({"max_length": 1024}, {"min_length": 0}, {"allow_parameters": True}):
        assert MediaTypeParser(**same) == base
        assert hash(MediaTypeParser(**same)) == hash(base)
        assert repr(MediaTypeParser(**same)) == "MediaTypeParser()"
    for other_options in (
        {"max_length": 1023},
        {"min_length": 1},
        {"allow_parameters": False},
        {"types": ["a"]},
        {"suffixes": ["a"]},
    ):
        assert MediaTypeParser(**other_options) != base
    assert MediaTypeParser(types=["a"]) != MediaTypeParser(suffixes=["a"])
    assert MediaTypeParser(types=["a"]) != MediaTypeParser(types=["b"])
    # Parsers made of the same options, once resolved, are equal, with one hash, one repr and one
    # pickle.
    same_names = [
        MediaTypeParser(types=["a", "b"]),
        MediaTypeParser(types=["b", "a"]),
        MediaTypeParser(types=["B", "A", "a", "b"]),
        MediaTypeParser(types={"b", "a"}),
        MediaTypeParser(types=frozenset({"a", "B"})),
        MediaTypeParser(types=iter(["b", "a", "a"])),
    ]
    for other in same_names:
        assert other == same_names[0]
        assert hash(other) == hash(same_names[0])
        assert repr(other) == repr(same_names[0]) == "MediaTypeParser(types=('a', 'b'))"
        assert pickle.dumps(other) == pickle.dumps(same_names[0])
    assert MediaTypeParser(suffixes=["A"]) == MediaTypeParser(suffixes=["a", "a"])
    assert MediaTypeParser(max_length=50, min_length=2).max_length == 50
    assert MediaTypeParser(max_length=5) != MediaTypeParser(min_length=5)
    assert MediaTypeParser() != "parser"


def test_a_parser_is_immutable() -> None:
    parser = MediaTypeParser(types=["a"])
    for name in ("max_length", "types", "_most", "_types", "extra"):
        with pytest.raises(AttributeError, match=r"^a MediaTypeParser does not change$"):
            setattr(parser, name, 1)
        with pytest.raises(AttributeError, match=r"^a MediaTypeParser does not change$"):
            delattr(parser, name)
    assert not hasattr(parser, "__dict__")


def test_a_parser_is_shared_between_reads_that_do_not_disturb_one_another() -> None:
    parser = MediaTypeParser(types=["a"], max_length=100)
    results = [parser.try_parse(text) for text in ("a/b", "c/d", "a/b;x=1", "a/b;x", "a/b")]
    assert [r is not None for r in results] == [True, False, True, False, True]
    assert results[0] == results[4]


def test_no_method_of_a_str_subclass_in_an_option_is_run() -> None:
    def fail(*arguments: object) -> Any:
        raise AssertionError("a method of the subclass was run")

    methods = dict.fromkeys(
        ("__contains__", "__eq__", "__hash__", "lower", "__getitem__", "__iter__"), fail
    )
    loud = type("Loud", (str,), methods)
    # A "+" is found in the plain str, and a name that is no restricted-name is refused as one.
    with pytest.raises(ValueError, match=r"^suffixes\[0\] holds a '\+'$"):
        MediaTypeParser(suffixes=[loud("a+b")])
    with pytest.raises(ValueError, match=r"^types\[0\] is not a restricted-name$"):
        MediaTypeParser(types=[loud("a/b")])
    parser = MediaTypeParser(types=[loud("Text")], suffixes=[loud("JSON")])
    assert parser.types == ("text",)
    assert parser.suffixes == ("json",)
    assert type(parser.types[0]) is str
    assert parser.is_valid("text/a+json")


def test_neither_class_can_be_subclassed_at_runtime() -> None:
    # ``@final`` binds a type checker alone: a subclass of either would override what ``violation``
    # and ``==`` read, or make a media type with a ``__new__`` that no read made.
    with pytest.raises(TypeError, match=r"^a MediaType cannot be subclassed$"):
        type("Sub", (MediaType,), {})
    with pytest.raises(TypeError, match=r"^a MediaTypeParser cannot be subclassed$"):
        type("Sub", (MediaTypeParser,), {})
    with pytest.raises(TypeError, match="cannot be subclassed"):
        type("Sub", (MediaType,), {"type": "x", "__new__": object.__new__})


def test_violation_reads_the_fields_and_not_the_properties() -> None:
    parser = MediaTypeParser(allow_parameters=False, types=["text"], suffixes=["json"])
    media_type = MediaType.parse("text/a+json;b=c")
    assert parser.violation(media_type) == "ALLOW_PARAMETERS"
    with patch.object(MediaType, "parameters", property(lambda self: {})):
        assert parser.violation(media_type) == "ALLOW_PARAMETERS"
    with patch.object(MediaType, "type", property(lambda self: "image")):
        assert MediaTypeParser(types=["image"]).violation(media_type) == "TYPES"
    with patch.object(MediaType, "subtype", property(lambda self: "x+xml")):
        assert MediaTypeParser(suffixes=["xml"]).violation(media_type) == "SUFFIXES"


def test_many_names_are_held_in_ascending_order_whatever_order_they_came_in() -> None:
    # A set's order depends on the hashes of its strings, which differ from run to run: with this
    # many names, an answer in that order is out of order in every run.
    names = [
        f"{prefix}{number}"
        for prefix in ("Zed", "alpha", "Mid", "x-y", "b+c")
        for number in range(40)
    ]
    wanted = tuple(sorted({name.lower() for name in names}))
    assert len(wanted) == 200
    suffixes = [name.replace("+", "-") for name in names]
    wanted_suffixes = tuple(sorted({name.lower() for name in suffixes}))
    for ordered in (names, names[::-1], sorted(names), set(names), frozenset(names)):
        assert MediaTypeParser(types=ordered).types == wanted
    for ordered_suffixes in (suffixes, suffixes[::-1], set(suffixes), frozenset(suffixes)):
        parser = MediaTypeParser(suffixes=ordered_suffixes)
        assert parser.suffixes == wanted_suffixes
        assert pickle.loads(pickle.dumps(parser)).suffixes == wanted_suffixes
    assert repr(MediaTypeParser(types=set(names))) == f"MediaTypeParser(types={wanted!r})"
    assert hash(MediaTypeParser(types=set(names))) == hash(MediaTypeParser(types=names[::-1]))
