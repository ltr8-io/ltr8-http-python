"""The options of a format: what they admit, what they refuse, and that a format does not change."""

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
    MediaTypeFormat,
    MediaTypeSyntaxError,
)
from tests import STANDARD


def _constraint(fmt: MediaTypeFormat, text: str) -> str | None:
    try:
        fmt.read(text)
    except MediaTypeConstraintError as error:
        return error.constraint
    except MediaTypeSyntaxError as error:
        return error.reason
    return None


def test_the_format_of_no_option_is_the_standard_one() -> None:
    fmt = MediaTypeFormat()
    assert fmt.max_length == 1024
    assert fmt.min_length == 0
    assert fmt.refuse_parameters is False
    assert fmt.types is None
    assert fmt.suffixes is None
    assert fmt == STANDARD
    assert hash(fmt) == hash(STANDARD)
    assert repr(fmt) == "MediaTypeFormat()"


def _syntax(fmt: MediaTypeFormat, text: str) -> tuple[str, int | None] | None:
    """The reason and index a read refuses the text for, or None where it reads it."""
    try:
        fmt.read(text)
    except MediaTypeSyntaxError as error:
        return error.reason, error.index
    return None


def test_refuse_parameters_admits_a_media_type_of_no_parameter() -> None:
    fmt = MediaTypeFormat(refuse_parameters=True)
    # An empty parameter is none.
    for text in ("a/b", "a/b;", "a/b; ", "a/b; ;", "a/b;;", "a/b ;\t;"):
        assert _syntax(fmt, text) is None
        assert fmt.read(text) == STANDARD.read("a/b")
    for unset in (MediaTypeFormat(), MediaTypeFormat(refuse_parameters=False)):
        assert unset.read("a/b; c=d").parameters == {"c": "d"}


def test_refuse_parameters_refuses_a_parameter_as_syntax_at_its_first_character() -> None:
    fmt = MediaTypeFormat(refuse_parameters=True)
    # After the ``;`` and the spaces and tabs that follow it, and not at the ``;``.
    assert _syntax(fmt, "a/b;c=d") == ("PARAMETER", 4)
    assert _syntax(fmt, "a/b; c=d") == ("PARAMETER", 5)
    assert _syntax(fmt, "a/b;\tc=d") == ("PARAMETER", 5)
    assert _syntax(fmt, "a/b ;c=d") == ("PARAMETER", 5)
    assert _syntax(fmt, "a/b \t; \t c=d") == ("PARAMETER", 9)
    assert _syntax(fmt, "text/html;a") == ("PARAMETER", 10)
    # Empty parameters before the first are none.
    assert _syntax(fmt, "a/b;;c=d") == ("PARAMETER", 5)
    assert _syntax(fmt, "a/b; ;c=d") == ("PARAMETER", 6)
    # Before any fault of the parameter's own, whatever character begins it.
    assert _syntax(fmt, "a/b;=") == ("PARAMETER", 4)
    assert _syntax(fmt, 'a/b;"x"') == ("PARAMETER", 4)
    assert _syntax(fmt, "a/b;c=d ") == ("PARAMETER", 4)
    assert _syntax(fmt, "a/b; c") == ("PARAMETER", 5)
    assert _syntax(fmt, "a/b;c=d;c=e") == ("PARAMETER", 4)
    assert _syntax(fmt, 'a/b;c="') == ("PARAMETER", 4)
    assert _syntax(fmt, "a/b;\U000000e9") == ("PARAMETER", 4)
    assert _syntax(fmt, "a/b;\x00") == ("PARAMETER", 4)
    # Without the option, the parameter's own fault.
    assert _syntax(STANDARD, "a/b;=") == ("PARAMETER_NAME", 4)
    assert _syntax(STANDARD, "a/b; c") == ("PARAMETER_NAME", 6)
    assert _syntax(STANDARD, "a/b;c=d ") == ("TRAILING_WHITESPACE", 7)
    # A fault before the parameters comes first.
    assert _syntax(fmt, "a/b c=d") == ("SEPARATOR", 4)
    assert _syntax(fmt, "a/b ") == ("TRAILING_WHITESPACE", 3)
    assert _syntax(fmt, "text/*;a=b") == ("MEDIA_RANGE", 5)
    assert _syntax(fmt, "a/b\U000000e9;c=d") == ("SUBTYPE_CHARACTER", 3)
    assert _syntax(fmt, "/b;c=d") == ("TYPE_LENGTH", 0)
    assert _syntax(fmt, "ab;c=d") == ("NO_SLASH", None)
    # And the length before every character.
    assert _constraint(MediaTypeFormat(refuse_parameters=True, max_length=6), "a/b;c=d") == (
        "MAX_LENGTH"
    )
    # A refusal for it is no constraint, and the option names none.
    with pytest.raises(MediaTypeSyntaxError, match=r"^a parameter begins at index 4, and"):
        fmt.read("a/b;c=d")


def test_types_admit_the_types_named_without_ascii_case() -> None:
    fmt = MediaTypeFormat(types=["Text", "IMAGE"])
    assert _constraint(fmt, "TEXT/plain") is None
    assert _constraint(fmt, "image/png") is None
    assert _constraint(fmt, "application/json") == "TYPES"
    assert _constraint(fmt, "text/*") == "MEDIA_RANGE"
    # The last name of the list is read as the first is.
    assert _constraint(MediaTypeFormat(types=["a", "b", "c"]), "c/x") is None
    assert _constraint(MediaTypeFormat(types=["a", "b", "c"]), "d/x") == "TYPES"


def test_suffixes_admit_a_subtype_that_is_one_or_ends_in_a_plus_and_one() -> None:
    fmt = MediaTypeFormat(suffixes=["JSON", "xml"])
    assert _constraint(fmt, "application/json") is None
    assert _constraint(fmt, "application/ld+json") is None
    assert _constraint(fmt, "application/a+b+XML") is None
    assert _constraint(fmt, "application/jsonx") == "SUFFIXES"
    assert _constraint(fmt, "application/x-json") == "SUFFIXES"
    assert _constraint(fmt, "application/json+") == "SUFFIXES"
    assert _constraint(fmt, "application/a+json+b") == "SUFFIXES"
    assert _constraint(MediaTypeFormat(suffixes=["a", "b", "c"]), "t/x+c") is None
    assert _constraint(MediaTypeFormat(suffixes=["a", "b", "c"]), "t/x+d") == "SUFFIXES"


def test_the_options_are_judged_in_order_and_the_first_broken_is_named() -> None:
    fmt = MediaTypeFormat(refuse_parameters=True, types=["text"], suffixes=["json"])
    # A parameter under refuse_parameters is the text's syntax, judged before the options.
    assert _constraint(fmt, "a/b;c=d") == "PARAMETER"
    assert _constraint(fmt, "a/b;") == "TYPES"
    assert _constraint(fmt, "a/b") == "TYPES"
    assert _constraint(fmt, "text/b") == "SUFFIXES"
    assert _constraint(fmt, "text/json") is None
    # The length is judged before the text is read: of 2 octets, a text of 5 is refused for it.
    assert _constraint(MediaTypeFormat(max_length=2, types=["x"]), "a/b;;") == "MAX_LENGTH"


def test_a_list_is_a_set() -> None:
    twice = MediaTypeFormat(types=["text", "TEXT", "text"], suffixes=["json", "json"])
    once = MediaTypeFormat(types=["text"], suffixes=["json"])
    for text in ("text/x+json", "image/x+json", "text/x"):
        assert _constraint(twice, text) == _constraint(once, text)


def _unwritten(fmt: MediaTypeFormat, value: MediaType) -> str | None:
    """The constraint or the reason that a write of the value names, or None where it is
    written."""
    try:
        fmt.write(value)
    except MediaTypeConstraintError as error:
        assert not fmt.is_writable(value)
        return error.constraint
    except MediaTypeSyntaxError as error:
        assert not fmt.is_writable(value)
        return error.reason
    assert fmt.is_writable(value)
    return None


def test_a_write_judges_a_value_by_the_length_of_its_canonical_text_and_then_the_options() -> None:
    value = STANDARD.read("a/b;c=d")
    assert _unwritten(MediaTypeFormat(refuse_parameters=True), value) == "PARAMETER"
    assert _unwritten(MediaTypeFormat(refuse_parameters=False), value) is None
    assert _unwritten(MediaTypeFormat(refuse_parameters=True), STANDARD.read("a/b;")) is None
    assert _unwritten(MediaTypeFormat(types=["x"]), value) == "TYPES"
    assert _unwritten(MediaTypeFormat(suffixes=["x"]), value) == "SUFFIXES"
    assert _unwritten(MediaTypeFormat(types=["a"], suffixes=["b"]), value) is None
    # Its canonical text is of 7 code points, which these bounds hold and refuse.
    assert _unwritten(MediaTypeFormat(min_length=7, max_length=7), value) is None
    assert _unwritten(MediaTypeFormat(min_length=8, max_length=20), value) == "MIN_LENGTH"
    assert _unwritten(MediaTypeFormat(max_length=6), value) == "MAX_LENGTH"
    assert _unwritten(MediaTypeFormat(max_length=6, types=["x"]), value) == "MAX_LENGTH"
    # The length, then a parameter under refuse_parameters, then the options on the value.
    assert _unwritten(MediaTypeFormat(max_length=6, refuse_parameters=True), value) == "MAX_LENGTH"
    assert _unwritten(MediaTypeFormat(min_length=8, refuse_parameters=True), value) == "MIN_LENGTH"
    both = MediaTypeFormat(refuse_parameters=True, types=["x"], suffixes=["y"])
    assert _unwritten(both, value) == "PARAMETER"
    assert _unwritten(both, STANDARD.read("a/b")) == "TYPES"
    assert _unwritten(MediaTypeFormat(refuse_parameters=True, suffixes=["y"]), value) == (
        "PARAMETER"
    )
    for write in (MediaTypeFormat().write, MediaTypeFormat().is_writable):
        with pytest.raises(TypeError, match=r"^a MediaType is wanted, not a str$"):
            write("a/b")  # type: ignore[arg-type]


def _refused(**options: Any) -> str:
    with pytest.raises((ValueError, TypeError)) as raised:
        MediaTypeFormat(**options)
    return f"{type(raised.value).__name__}: {raised.value}"


def test_options_that_admit_nothing_make_no_format_each_rule_once_with_its_message() -> None:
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
    assert MediaTypeFormat(min_length=0, max_length=1).max_length == 1
    assert MediaTypeFormat(min_length=1024).min_length == 1024
    assert MediaTypeFormat(min_length=8192, max_length=8192).min_length == 8192
    assert MediaTypeFormat(types=["a" * 127]).types == frozenset({"a" * 127})


def test_an_option_that_is_of_a_wrong_type_is_a_type_error() -> None:
    assert _refused(max_length=True) == "TypeError: max_length must be an int, not bool"
    assert _refused(min_length=False) == "TypeError: min_length must be an int, not bool"
    assert _refused(max_length="5") == "TypeError: max_length must be an int, not str"
    assert _refused(min_length=1.0) == "TypeError: min_length must be an int, not float"
    assert _refused(refuse_parameters=1) == "TypeError: refuse_parameters must be a bool, not int"
    assert _refused(refuse_parameters="yes") == (
        "TypeError: refuse_parameters must be a bool, not str"
    )
    # The option of 1.0.0 is gone, with no alias.
    with pytest.raises(TypeError, match=r"unexpected keyword argument 'allow_parameters'"):
        MediaTypeFormat(allow_parameters=False)  # type: ignore[call-arg]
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
        MediaTypeFormat(1024)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        MediaTypeFormat(None, None)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        MediaTypeFormat(unknown=1)  # type: ignore[call-arg]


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

    fmt = MediaTypeFormat(max_length=Level.FIVE)
    assert type(fmt.max_length) is int
    assert repr(fmt) == "MediaTypeFormat(max_length=5)"
    assert pickle.loads(pickle.dumps(fmt)) == fmt
    assert b"Level" not in pickle.dumps(fmt)
    # An int whose comparisons lie does not get past the bound.
    with pytest.raises(ValueError, match="above 8192"):
        MediaTypeFormat(max_length=Odd(9000))
    with pytest.raises(ValueError, match="below 0"):
        MediaTypeFormat(min_length=Odd(-3))


def test_a_format_holds_plain_values_and_not_the_callers_objects() -> None:
    class Name(str):
        __slots__ = ()

    names = [Name("text"), "image"]
    fmt = MediaTypeFormat(types=names)
    names.append("zz")
    names[0] = "other"
    assert fmt.types == frozenset({"image", "text"})
    assert type(fmt.types) is frozenset
    assert all(type(name) is str for name in fmt.types)
    assert _constraint(fmt, "text/x") is None
    assert _constraint(fmt, "zz/x") == "TYPES"
    assert _constraint(fmt, "other/x") == "TYPES"
    assert repr(fmt) == "MediaTypeFormat(types=frozenset({'image', 'text'}))"

    # Any iterable but a str, and once.
    def generated() -> Iterator[str]:
        yield "text"
        yield "json"

    assert MediaTypeFormat(types=generated()).types == frozenset({"json", "text"})
    assert MediaTypeFormat(suffixes={"json"}).suffixes == frozenset({"json"})
    assert MediaTypeFormat(types=("a", "A")).types == frozenset({"a"})


def test_two_formats_of_the_same_options_are_equal_hash_alike_and_copy_whole() -> None:
    made = [
        MediaTypeFormat(
            max_length=50, min_length=2, refuse_parameters=True, types=["a"], suffixes=["b"]
        ),
        MediaTypeFormat(
            suffixes=["b"], types=["a"], refuse_parameters=True, min_length=2, max_length=50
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
    base = MediaTypeFormat()
    for same in ({"max_length": 1024}, {"min_length": 0}, {"refuse_parameters": False}):
        assert MediaTypeFormat(**same) == base
        assert hash(MediaTypeFormat(**same)) == hash(base)
        assert repr(MediaTypeFormat(**same)) == "MediaTypeFormat()"
    for other_options in (
        {"max_length": 1023},
        {"min_length": 1},
        {"refuse_parameters": True},
        {"types": ["a"]},
        {"suffixes": ["a"]},
    ):
        assert MediaTypeFormat(**other_options) != base
    refusing = MediaTypeFormat(refuse_parameters=True)
    assert repr(refusing) == "MediaTypeFormat(refuse_parameters=True)"
    assert MediaTypeFormat(types=["a"]) != MediaTypeFormat(suffixes=["a"])
    assert MediaTypeFormat(types=["a"]) != MediaTypeFormat(types=["b"])
    # Formats made of the same options, once resolved, are equal, with one hash, one repr and one
    # pickle.
    same_names = [
        MediaTypeFormat(types=["a", "b"]),
        MediaTypeFormat(types=["b", "a"]),
        MediaTypeFormat(types=["B", "A", "a", "b"]),
        MediaTypeFormat(types={"b", "a"}),
        MediaTypeFormat(types=frozenset({"a", "B"})),
        MediaTypeFormat(types=iter(["b", "a", "a"])),
    ]
    for other in same_names:
        assert other == same_names[0]
        assert hash(other) == hash(same_names[0])
        assert repr(other) == repr(same_names[0]) == "MediaTypeFormat(types=frozenset({'a', 'b'}))"
        assert pickle.dumps(other) == pickle.dumps(same_names[0])
    assert MediaTypeFormat(suffixes=["A"]) == MediaTypeFormat(suffixes=["a", "a"])
    assert MediaTypeFormat(max_length=50, min_length=2).max_length == 50
    assert MediaTypeFormat(max_length=5) != MediaTypeFormat(min_length=5)
    assert MediaTypeFormat() != "format"
    # The accessors make the format again.
    names = ("max_length", "min_length", "refuse_parameters", "types", "suffixes")
    for fmt in (*made, base, *same_names):
        assert MediaTypeFormat(**{name: getattr(fmt, name) for name in names}) == fmt


def test_a_format_is_immutable() -> None:
    fmt = MediaTypeFormat(types=["a"])
    for name in ("max_length", "types", "_most", "_types", "extra"):
        with pytest.raises(AttributeError, match=r"^a MediaTypeFormat does not change$"):
            setattr(fmt, name, 1)
        with pytest.raises(AttributeError, match=r"^a MediaTypeFormat does not change$"):
            delattr(fmt, name)
    assert not hasattr(fmt, "__dict__")


def test_a_format_is_shared_between_reads_that_do_not_disturb_one_another() -> None:
    fmt = MediaTypeFormat(types=["a"], max_length=100)
    results = [fmt.try_read(text) for text in ("a/b", "c/d", "a/b;x=1", "a/b;x", "a/b")]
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
        MediaTypeFormat(suffixes=[loud("a+b")])
    with pytest.raises(ValueError, match=r"^types\[0\] is not a restricted-name$"):
        MediaTypeFormat(types=[loud("a/b")])
    fmt = MediaTypeFormat(types=[loud("Text")], suffixes=[loud("JSON")])
    assert fmt.types == frozenset({"text"})
    assert fmt.suffixes == frozenset({"json"})
    assert all(type(name) is str for name in (*fmt.types, *fmt.suffixes))
    assert fmt.is_valid("text/a+json")


def test_neither_class_can_be_subclassed_at_runtime() -> None:
    # ``@final`` binds a type checker alone: a subclass of either would override what a write judges
    # and ``==`` reads, or make a media type with a ``__new__`` that no read made.
    with pytest.raises(TypeError, match=r"^a MediaType cannot be subclassed$"):
        type("Sub", (MediaType,), {})
    with pytest.raises(TypeError, match=r"^a MediaTypeFormat cannot be subclassed$"):
        type("Sub", (MediaTypeFormat,), {})
    with pytest.raises(TypeError, match="cannot be subclassed"):
        type("Sub", (MediaType,), {"type": "x", "__new__": object.__new__})


def test_a_write_reads_the_fields_and_not_the_properties() -> None:
    fmt = MediaTypeFormat(refuse_parameters=True, types=["text"], suffixes=["json"])
    media_type = STANDARD.read("text/a+json;b=c")
    assert _unwritten(fmt, media_type) == "PARAMETER"
    with patch.object(MediaType, "parameters", property(lambda self: {})):
        assert _unwritten(fmt, media_type) == "PARAMETER"
    with patch.object(MediaType, "type", property(lambda self: "image")):
        assert _unwritten(MediaTypeFormat(types=["image"]), media_type) == "TYPES"
    with patch.object(MediaType, "subtype", property(lambda self: "x+xml")):
        assert _unwritten(MediaTypeFormat(suffixes=["xml"]), media_type) == "SUFFIXES"


def test_many_names_are_shown_and_pickled_in_ascending_order_whatever_order_they_came_in() -> None:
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
    shown = repr(MediaTypeFormat(types=wanted))
    assert shown == "MediaTypeFormat(types=frozenset({" + ", ".join(map(repr, wanted)) + "}))"
    pickled = pickle.dumps(MediaTypeFormat(types=wanted))
    for ordered in (names, names[::-1], sorted(names), set(names), frozenset(names)):
        assert MediaTypeFormat(types=ordered).types == frozenset(wanted)
        assert repr(MediaTypeFormat(types=ordered)) == shown
        assert pickle.dumps(MediaTypeFormat(types=ordered)) == pickled
    for ordered_suffixes in (suffixes, suffixes[::-1], set(suffixes), frozenset(suffixes)):
        fmt = MediaTypeFormat(suffixes=ordered_suffixes)
        assert fmt.suffixes == frozenset(wanted_suffixes)
        assert pickle.loads(pickle.dumps(fmt)).suffixes == frozenset(wanted_suffixes)
    assert hash(MediaTypeFormat(types=set(names))) == hash(MediaTypeFormat(types=names[::-1]))
