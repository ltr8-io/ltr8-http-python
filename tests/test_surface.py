"""What the library publishes, so that a name is added or removed only on purpose."""

import copy
import inspect
import pathlib
import pickle
from collections.abc import Mapping
from typing import Any, get_args, get_type_hints

import ltr8
import ltr8.http as library
from ltr8.http import MediaType, MediaTypeFormat

# These are types of values, and have no name of their own to be shown or pickled by.
ALIASES = {"Constraint", "Reason"}
READS = ["is_valid", "read", "read_str", "try_read", "try_read_str"]
VALUE_READS = ["read_value", "try_read_value"]
WRITES = ["is_writable", "is_writable_str", "write", "write_str"]
VALUE_WRITES = ["is_writable_value", "write_value"]
OPTIONS = ["allow_parameters", "max_length", "min_length", "suffixes", "types"]
CONSTANTS = ["DEFAULT_READ_REFUSAL", "DEFAULT_WRITE_REFUSAL", "STANDARD"]
REFUSALS = ["constraint", "length", "syntax"]


def _public(value: object) -> list[str]:
    return [name for name in dir(value) if not name.startswith("_")]


def _fget(prop: Any) -> Any:
    """The getter of a property, which the type of a class attribute does not show."""
    return prop.fget


def test_publishes_these_names() -> None:
    assert library.__all__ == [
        "Constraint",
        "MediaType",
        "MediaTypeConstraintError",
        "MediaTypeFormat",
        "MediaTypeParserError",
        "MediaTypeSyntaxError",
        "Reason",
        "is_media_type_name",
    ]
    # What a caller can reach in the package is these names and nothing else.
    assert sorted(_public(library)) == sorted(library.__all__)


def test_publishes_these_members() -> None:
    assert _public(MediaType) == ["parameter", "parameters", "subtype", "suffix", "type"]
    assert _public(MediaTypeFormat) == sorted(
        [
            *CONSTANTS,
            "ReadRefusal",
            "WriteRefusal",
            *OPTIONS,
            *READS,
            *VALUE_READS,
            *WRITES,
            *VALUE_WRITES,
        ]
    )
    assert _public(MediaTypeFormat.ReadRefusal) == REFUSALS
    assert _public(MediaTypeFormat.WriteRefusal) == REFUSALS
    for refusal in (MediaTypeFormat.DEFAULT_READ_REFUSAL, MediaTypeFormat.DEFAULT_WRITE_REFUSAL):
        assert _public(refusal) == _public(type(refusal)) == REFUSALS, refusal
    assert inspect.get_annotations(library.MediaTypeSyntaxError) == {
        "reason": library.Reason,
        "index": int | None,
    }
    assert inspect.get_annotations(library.MediaTypeConstraintError) == {
        "constraint": library.Constraint,
        "bound": int | None,
        "count": int | None,
    }
    assert _public(library.MediaTypeParserError) == ["add_note", "args", "with_traceback"]
    assert library.MediaTypeSyntaxError.__mro__[1] is library.MediaTypeParserError
    assert library.MediaTypeConstraintError.__mro__[1] is library.MediaTypeParserError
    assert library.MediaTypeParserError.__mro__[1] is ValueError
    assert MediaType.__slots__ == ("_parameters", "_subtype", "_type")
    assert MediaType.__mro__ == (MediaType, object)
    assert MediaTypeFormat.__mro__ == (MediaTypeFormat, object)


def test_the_reads_take_the_text_by_place_and_the_range_by_either() -> None:
    standard = MediaTypeFormat.STANDARD
    for name in READS:
        parameters = inspect.signature(getattr(standard, name)).parameters
        assert list(parameters) == ["text", "pos", "endpos"], name
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].default == 0
        assert parameters["endpos"].default == 2**63 - 1
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        assert parameters["endpos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    for name in VALUE_READS:
        parameters = inspect.signature(getattr(standard, name)).parameters
        assert list(parameters) == ["text", "value", "pos", "endpos"], name
        assert [parameters[p].kind for p in ("text", "value")] == [
            inspect.Parameter.POSITIONAL_ONLY
        ] * 2
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    for name in VALUE_WRITES:
        parameters = inspect.signature(getattr(standard, name)).parameters
        assert list(parameters) == ["text", "pos", "endpos", "slash", "subtype_end"], name
        assert {p.kind for p in parameters.values()} == {inspect.Parameter.POSITIONAL_ONLY}
    for function in (
        library.is_media_type_name,
        MediaType.parameter,
        *(getattr(MediaTypeFormat, name) for name in WRITES),
    ):
        arguments = [p for p in inspect.signature(function).parameters.values() if p.name != "self"]
        assert [p.kind for p in arguments] == [inspect.Parameter.POSITIONAL_ONLY], function
    options = inspect.signature(MediaTypeFormat).parameters
    assert list(options) == [
        "max_length",
        "min_length",
        "allow_parameters",
        "types",
        "suffixes",
        "read_refusal",
        "write_refusal",
    ]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in options.values())
    assert all(p.default is None for p in options.values())
    # A refusal's methods are called by position.
    for protocol in (MediaTypeFormat.ReadRefusal, MediaTypeFormat.WriteRefusal):
        for name in REFUSALS:
            arguments = list(inspect.signature(getattr(protocol, name)).parameters.values())
            assert {p.kind for p in arguments[1:]} == {inspect.Parameter.POSITIONAL_ONLY}


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.http", name
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value), name
    for member in ("type", "subtype", "parameters", "suffix", "parameter"):
        assert inspect.getdoc(getattr(MediaType, member)), member
    for member in (*READS, *VALUE_READS, *WRITES, *VALUE_WRITES, *OPTIONS):
        assert inspect.getdoc(getattr(MediaTypeFormat, member)), member
    for protocol in (MediaTypeFormat.ReadRefusal, MediaTypeFormat.WriteRefusal):
        assert inspect.getdoc(protocol)
        for member in _public(protocol):
            assert inspect.getdoc(getattr(protocol, member)), member
    # The library's refusals are shown and pickled by the names a caller reaches them by.
    for name in CONSTANTS:
        value = getattr(MediaTypeFormat, name)
        assert pickle.loads(pickle.dumps(value)) == value
    assert repr(MediaTypeFormat.DEFAULT_READ_REFUSAL) == "MediaTypeFormat.DEFAULT_READ_REFUSAL"
    assert repr(MediaTypeFormat.DEFAULT_WRITE_REFUSAL) == "MediaTypeFormat.DEFAULT_WRITE_REFUSAL"
    for name in ("DEFAULT_READ_REFUSAL", "DEFAULT_WRITE_REFUSAL"):
        value = getattr(MediaTypeFormat, name)
        assert pickle.loads(pickle.dumps(value)) is value


def _public_classes() -> list[type]:
    """Every class of the surface, and every class nested in one as a public attribute."""
    found: list[type] = []
    waiting = [getattr(library, name) for name in sorted(library.__all__)]
    while waiting:
        member = waiting.pop()
        if not inspect.isclass(member) or member in found:
            continue
        found.append(member)
        waiting += [
            value
            for attribute, value in vars(member).items()
            if not attribute.startswith("_") and inspect.isclass(value)
        ]
    return found


def test_every_public_class_names_the_package_and_is_found_by_its_name() -> None:
    classes = _public_classes()
    nested = {cls.__qualname__ for cls in classes if "." in cls.__qualname__}
    assert nested == {"MediaTypeFormat.ReadRefusal", "MediaTypeFormat.WriteRefusal"}
    for cls in classes:
        assert cls.__module__ == "ltr8.http", cls.__qualname__
        # The pair finds the class, so that a pickle by reference and a copy give it back.
        found: object = library
        for part in cls.__qualname__.split("."):
            found = getattr(found, part)
        assert found is cls, cls.__qualname__
        assert pickle.loads(pickle.dumps(cls)) is cls
        assert copy.copy(cls) is cls
        assert copy.deepcopy(cls) is cls
    signature = str(inspect.signature(MediaTypeFormat))
    assert "._" not in signature
    assert "read_refusal: ltr8.http.MediaTypeFormat.ReadRefusal | None" in signature
    assert "write_refusal: ltr8.http.MediaTypeFormat.WriteRefusal | None" in signature
    for protocol in (MediaTypeFormat.ReadRefusal, MediaTypeFormat.WriteRefusal):
        get_type_hints(protocol)
        for method in REFUSALS:
            assert "return" in get_type_hints(getattr(protocol, method))


def test_every_type_hint_resolves() -> None:
    # What reads hints, to make a converter or a schema of a class, fails on one it cannot find.
    for name in library.__all__:
        value: Any = getattr(library, name)
        if inspect.isclass(value):
            get_type_hints(value, include_extras=True)
            for member in vars(value).values():
                if isinstance(member, property):
                    assert member.fget is not None
                    get_type_hints(member.fget)
                elif isinstance(member, classmethod | staticmethod):
                    get_type_hints(member.__func__)
                elif inspect.isfunction(member):
                    get_type_hints(member)
        elif name not in ALIASES:
            get_type_hints(value)
    assert get_type_hints(library.MediaTypeSyntaxError)["reason"] == library.Reason
    assert get_type_hints(library.MediaTypeSyntaxError)["index"] == int | None
    assert get_type_hints(library.MediaTypeConstraintError)["constraint"] == library.Constraint
    assert get_type_hints(library.is_media_type_name)["return"] is bool
    assert get_type_hints(MediaType.parameter)["return"] == str | None
    assert get_type_hints(_fget(MediaType.parameters))["return"] == Mapping[str, str]
    assert get_type_hints(_fget(MediaType.suffix))["return"] == str | None
    assert get_type_hints(_fget(MediaType.type))["return"] is str
    assert get_type_hints(MediaTypeFormat.read)["return"] is MediaType
    assert get_type_hints(MediaTypeFormat.try_read)["return"] == MediaType | None
    assert get_type_hints(MediaTypeFormat.read_str)["return"] is str
    assert get_type_hints(MediaTypeFormat.write)["return"] is str
    assert get_type_hints(MediaTypeFormat.write)["media_type"] is MediaType
    assert get_type_hints(MediaTypeFormat.write_value)["return"] is str
    assert get_type_hints(MediaTypeFormat.is_writable)["return"] is bool
    assert get_type_hints(MediaTypeFormat.__init__)["max_length"] == int | None
    assert get_type_hints(MediaTypeFormat.__init__)["allow_parameters"] == bool | None
    assert get_type_hints(_fget(MediaTypeFormat.types))["return"] == frozenset[str] | None
    assert get_type_hints(_fget(MediaTypeFormat.max_length))["return"] is int
    assert get_type_hints(_fget(MediaTypeFormat.allow_parameters))["return"] is bool
    for protocol in (MediaTypeFormat.ReadRefusal, MediaTypeFormat.WriteRefusal):
        for member in _public(protocol):
            hints = get_type_hints(getattr(protocol, member))
            assert hints["return"] is Exception
            assert hints["fmt"] is MediaTypeFormat
    assert get_type_hints(MediaTypeFormat.ReadRefusal.syntax)["index"] == int | None
    assert get_type_hints(MediaTypeFormat.ReadRefusal.length)["bound"] is int


def test_names_the_values_a_caller_may_meet() -> None:
    assert get_args(library.Reason) == (
        "NO_SLASH",
        "MEDIA_RANGE",
        "TYPE_LENGTH",
        "TYPE_CHARACTER",
        "SUBTYPE_LENGTH",
        "SUBTYPE_CHARACTER",
        "TRAILING_WHITESPACE",
        "SEPARATOR",
        "PARAMETER_NAME",
        "UNCLOSED_QUOTE",
        "QUOTED_PAIR",
        "QUOTED_CHARACTER",
        "NO_VALUE",
        "DUPLICATE_PARAMETER",
    )
    assert get_args(library.Constraint) == (
        "MIN_LENGTH",
        "MAX_LENGTH",
        "ALLOW_PARAMETERS",
        "TYPES",
        "SUFFIXES",
    )


def test_the_value_is_the_librarys_own_and_holds_no_host_type_of_a_media_type() -> None:
    # The standard library has no type that holds a media type exactly: a ``str`` is no pair, and
    # ``email.headerregistry`` reads more than the RFC does (``test_host.py``).
    assert MediaType.__bases__ == (object,)
    assert not issubclass(MediaType, str | tuple | bytes | Mapping)


def test_is_published_in_a_namespace_package() -> None:
    # Another distribution publishes its own module under ltr8, which a regular package would
    # shadow.
    assert getattr(ltr8, "__file__", None) is None
    assert ltr8.__spec__ is not None
    assert ltr8.__spec__.submodule_search_locations is not None


def test_no_module_postpones_its_annotations() -> None:
    # A hint that is a name is looked for in the package, which does not hold it.
    for path in pathlib.Path(library.__file__).parent.glob("*.py"):
        assert "from __future__ import annotations" not in path.read_text(encoding="utf-8"), path


def test_the_package_holds_these_private_modules_and_no_other() -> None:
    names = sorted(path.name for path in pathlib.Path(library.__file__).parent.iterdir())
    names = [name for name in names if name != "__pycache__"]
    assert names == [
        "__init__.py",
        "_errors.py",
        "_format.py",
        "_media_type.py",
        "_read.py",
        "py.typed",
    ]
