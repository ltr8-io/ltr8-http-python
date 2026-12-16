"""What the library publishes, so that a name is added or removed only on purpose."""

import inspect
import pathlib
import pickle
from collections.abc import Mapping
from typing import Any, get_args, get_type_hints

import ltr8
import ltr8.http as library
from ltr8.http import MediaType, MediaTypeParser

# These are types of values, and have no name of their own to be shown or pickled by.
ALIASES = {"Constraint", "Reason"}
READS = ["is_valid", "parse", "try_parse"]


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
        "MediaTypeParser",
        "MediaTypeParserError",
        "MediaTypeSyntaxError",
        "Reason",
        "is_media_type_name",
    ]
    # What a caller can reach in the package is these names and nothing else.
    assert sorted(_public(library)) == sorted(library.__all__)


def test_publishes_these_members() -> None:
    assert _public(MediaType) == sorted(
        ["parameter", "parameters", "subtype", "suffix", "type", *READS]
    )
    assert _public(MediaTypeParser) == sorted(
        [
            "allow_parameters",
            "max_length",
            "min_length",
            "suffixes",
            "types",
            "violation",
            *READS,
        ]
    )
    assert inspect.get_annotations(library.MediaTypeSyntaxError) == {
        "reason": library.Reason,
        "index": int | None,
    }
    assert inspect.get_annotations(library.MediaTypeConstraintError) == {
        "constraint": library.Constraint,
        "bound": int | None,
    }
    assert _public(library.MediaTypeParserError) == ["add_note", "args", "with_traceback"]
    assert library.MediaTypeSyntaxError.__mro__[1] is library.MediaTypeParserError
    assert library.MediaTypeConstraintError.__mro__[1] is library.MediaTypeParserError
    assert library.MediaTypeParserError.__mro__[1] is ValueError
    assert MediaType.__slots__ == ("_parameters", "_subtype", "_type")
    assert MediaType.__mro__ == (MediaType, object)
    assert MediaTypeParser.__mro__ == (MediaTypeParser, object)


def test_the_reads_take_the_text_by_place_and_the_range_by_either() -> None:
    for name in READS:
        parameters = inspect.signature(getattr(MediaType, name)).parameters
        assert list(parameters) == ["text", "pos", "endpos"], name
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
        assert parameters["pos"].default == 0
        assert parameters["endpos"].default == 2**63 - 1
        assert parameters["pos"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        parameters = inspect.signature(getattr(MediaTypeParser(), name)).parameters
        assert list(parameters) == ["text", "pos", "endpos"], name
        assert parameters["text"].kind is inspect.Parameter.POSITIONAL_ONLY
    for function in (library.is_media_type_name, MediaType.parameter, MediaTypeParser.violation):
        arguments = [p for p in inspect.signature(function).parameters.values() if p.name != "self"]
        assert [p.kind for p in arguments] == [inspect.Parameter.POSITIONAL_ONLY], function
    options = inspect.signature(MediaTypeParser).parameters
    assert list(options) == ["max_length", "min_length", "allow_parameters", "types", "suffixes"]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in options.values())
    assert all(p.default is None for p in options.values())


def test_is_named_where_a_caller_imports_it() -> None:
    for name in library.__all__:
        value: Any = getattr(library, name)
        if name not in ALIASES:
            assert value.__module__ == "ltr8.http", name
            assert pickle.loads(pickle.dumps(value)) is value
            assert inspect.getdoc(value), name
    for member in (*READS, "parameter"):
        assert inspect.getdoc(getattr(MediaType, member)), member
    for member in (*READS, "violation"):
        assert inspect.getdoc(getattr(MediaTypeParser, member)), member
    for member in ("type", "subtype", "parameters", "suffix"):
        assert inspect.getdoc(getattr(MediaType, member)), member
    for member in ("max_length", "min_length", "allow_parameters", "types", "suffixes"):
        assert inspect.getdoc(getattr(MediaTypeParser, member)), member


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
    assert get_type_hints(MediaTypeParser.parse)["return"] is MediaType
    assert get_type_hints(MediaTypeParser.try_parse)["return"] == MediaType | None
    assert get_type_hints(MediaTypeParser.violation)["return"] == library.Constraint | None
    assert get_type_hints(MediaTypeParser.__init__)["max_length"] == int | None
    assert get_type_hints(_fget(MediaTypeParser.types))["return"] == tuple[str, ...] | None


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
        "_media_type.py",
        "_read.py",
        "py.typed",
    ]
