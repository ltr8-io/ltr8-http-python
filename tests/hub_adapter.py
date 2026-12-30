"""
ltr8-http's adapter to the reader of its hub's suite (``tests/hub/``): the one place the library's
names meet the suite's. ``tests/test_hub_suite.py`` runs the shared tests through it.
"""

import string
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import ltr8.http as package
from ltr8.http import (
    Accept,
    AcceptConstraintError,
    AcceptFormat,
    AcceptSyntaxError,
    FieldSyntaxError,
    MediaRange,
    MediaType,
    MediaTypeConstraintError,
    MediaTypeFormat,
    MediaTypeSyntaxError,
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

# The library's own makers of a value no public read makes: a media type or a range whose
# canonical text is past the greatest ``max_length``, 8,192 code points (``_value_of``).
from ltr8.http._accept import Found
from tests.hub.suite import (
    Adapter,
    Calls,
    Case,
    Counts,
    FormatAdapter,
    Handed,
    Json,
    Listing,
    Options,
    Outcome,
    PortRefusal,
    Read,
    RefusalKind,
    Shape,
    Write,
    WriteText,
    recorded,
)

ROOT = Path(__file__).resolve().parent.parent
PIN = (ROOT / "SUITE_PIN").read_text(encoding="ascii").strip()
_LARGEST = 2**53 - 1
# The greatest ``max_length`` of each format with a length (The limits).
_CEILING = 8192


# ── the shapes of the README ─────────────────────────────────────────────────────────────────


def _int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _index(value: Any) -> bool:
    return _int(value) and value >= 0


def _bool(value: Any) -> bool:
    return type(value) is bool


def _text(value: Any) -> bool:
    return isinstance(value, str)


def _names(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(each, str) for each in value)


def _parameters(value: Any) -> bool:
    return isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    )


def _media_type_value(value: Any) -> bool:
    keys = {"type", "subtype", "parameters"}
    return (
        isinstance(value, dict)
        and value.keys() in (keys, keys | {"suffix"})
        and _text(value["type"])
        and _text(value["subtype"])
        and _parameters(value["parameters"])
        and _text(value.get("suffix", ""))
    )


def _range_value(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == {"type", "subtype", "parameters", "weight"}
        and _text(value["type"])
        and _text(value["subtype"])
        and _parameters(value["parameters"])
        and _int(value["weight"])
        and 0 <= value["weight"] <= 1000
    )


def _accept_value(value: Any) -> bool:
    return isinstance(value, list) and all(_range_value(each) for each in value)


def _elements_value(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(e, dict) and e.keys() == {"from", "to"} and _index(e["from"]) and _index(e["to"])
        for e in value
    )


def _weighed_value(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == {"accept", "media_type"}
        and _text(value["accept"])
        and _text(value["media_type"])
    )


_LENGTHS: dict[str, Shape] = {"min_length": _int, "max_length": _int}
_LENGTH_NAMES = frozenset(_LENGTHS)
_MEDIA_TYPE_OPTIONS: dict[str, Shape] = {
    **_LENGTHS,
    "refuse_parameters": _bool,
    "types": _names,
    "suffixes": _names,
}
_PARAMETER_REASONS = dict.fromkeys(
    (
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
    ),
    True,
)
# ``PARAMETER`` is the media type's alone, of ``refuse_parameters``: a range takes no option.
_MEDIA_TYPE_REASONS = {
    "NO_SLASH": False,
    "MEDIA_RANGE": True,
    **_PARAMETER_REASONS,
    "PARAMETER": True,
}
_ACCEPT_REASONS = {"NO_SLASH": True, **_PARAMETER_REASONS, "WEIGHT": True}
_QUOTED_REASONS = dict.fromkeys(
    (
        "NO_OPENING_QUOTE",
        "UNCLOSED_QUOTE",
        "QUOTED_PAIR",
        "QUOTED_CHARACTER",
        "AFTER_CLOSING_QUOTE",
    ),
    True,
)
_FIELD_REASONS = dict.fromkeys(
    ("LEADING_WHITESPACE", "CR_LF_OR_NUL", "CONTROL", "BEYOND_ASCII", "TRAILING_WHITESPACE"),
    True,
)


def _whether() -> Listing:
    """A format that answers whether a text is of it."""
    return Listing(
        options={}, reasons={}, constraints=frozenset(), value=_bool, answers_whether=True
    )


def _answers(value: Shape, reasons: Mapping[str, bool] | None = None) -> Listing:
    """A format of the field grammar or of the list rule, of no option."""
    return Listing(options={}, reasons=reasons or {}, constraints=frozenset(), value=value)


LISTINGS: dict[str, Listing] = {
    "media-type": Listing(
        options=_MEDIA_TYPE_OPTIONS,
        reasons=_MEDIA_TYPE_REASONS,
        # ``refuse_parameters`` changes what the grammar reads, and names no constraint.
        constraints=frozenset(_MEDIA_TYPE_OPTIONS) - {"refuse_parameters"},
        value=_media_type_value,
        defaults=frozenset({"max_length"}),
        writes=True,
        writes_value=True,
        text_constraints=_LENGTH_NAMES,
    ),
    "restricted-name": _whether(),
    "tchar": _whether(),
    "ows-char": _whether(),
    "token": _whether(),
    "field-name": _whether(),
    "token-end": _answers(_index),
    "token-start": _answers(_index),
    "ows-end": _answers(_index),
    "ows-start": _answers(_index),
    "quoted-string": _answers(_text, _QUOTED_REASONS),
    "token-or-quoted-string": Listing(
        options={},
        reasons={},
        constraints=frozenset(),
        value=_text,
        writes_value=True,
        reads_text=False,
        writer_reasons=frozenset({"QUOTED_CHARACTER"}),
    ),
    "field-value": _answers(_text, _FIELD_REASONS),
    "list-elements": _answers(_elements_value),
    "media-range": Listing(
        options=_LENGTHS,
        reasons=_ACCEPT_REASONS,
        constraints=_LENGTH_NAMES,
        value=_range_value,
        defaults=frozenset({"max_length"}),
        writes=True,
        writes_value=True,
        text_constraints=_LENGTH_NAMES,
    ),
    "accept": Listing(
        options=_LENGTHS,
        reasons=_ACCEPT_REASONS,
        constraints=_LENGTH_NAMES,
        value=_accept_value,
        defaults=frozenset({"max_length"}),
        writes=True,
        writes_value=True,
        text_constraints=_LENGTH_NAMES,
    ),
    "accept-text": _answers(_text),
    "accept-weight": Listing(
        options={},
        reasons={},
        constraints=frozenset(),
        value=_weighed_value,
        writes_value=True,
        reads_text=False,
    ),
}


# ── the canonical texts, as the README spells them ───────────────────────────────────────────

_TCHAR = frozenset("!#$%&'*+-.^_`|~" + string.ascii_letters + string.digits)


def _parameter_value(value: str) -> str:
    """A parameter's value as a token where it is one, and otherwise quoted, ``"`` and ``\\``
    escaped (`media-type`)."""
    if value and all(c in _TCHAR for c in value):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _media_type_text(fields: Mapping[str, Any]) -> str:
    parameters = fields["parameters"]
    return f"{fields['type']}/{fields['subtype']}" + "".join(
        f";{name}={_parameter_value(parameters[name])}" for name in sorted(parameters)
    )


def _weight_text(weight: int) -> str:
    """A weight in the fewest digits that spell it, after ``;q=``, and nothing for 1,000."""
    if weight == 1000:
        return ""
    if weight == 0:
        return ";q=0"
    return ";q=0." + f"{weight:03d}".rstrip("0")


def _range_text(fields: Mapping[str, Any]) -> str:
    return _media_type_text(fields) + _weight_text(fields["weight"])


def _accept_text(fields: list[Mapping[str, Any]], joiner: str = ", ") -> str:
    return joiner.join(_range_text(each) for each in fields)


# ── the values ───────────────────────────────────────────────────────────────────────────────


def _media_type_fields(value: Any) -> Json:
    if type(value) is not MediaType:
        raise AssertionError(f"a {type(value).__name__}, and not a MediaType")
    fields: dict[str, Any] = {
        "type": value.type,
        "subtype": value.subtype,
        "parameters": dict(value.parameters),
    }
    if value.suffix is not None:
        fields["suffix"] = value.suffix
    return fields


def _range_fields(value: Any) -> Json:
    if type(value) is not MediaRange:
        raise AssertionError(f"a {type(value).__name__}, and not a MediaRange")
    return {
        "type": value.type,
        "subtype": value.subtype,
        "parameters": dict(value.parameters),
        "weight": value.weight,
    }


def _accept_fields(value: Any) -> Json:
    if type(value) is not Accept:
        raise AssertionError(f"a {type(value).__name__}, and not an Accept")
    return [_range_fields(each) for each in value.ranges]


# The formats a value's canonical text is read by: of no bound that text breaks but the
# greatest, 8,192 code points (`A value written`).
_WIDE_MEDIA_TYPE = MediaTypeFormat(max_length=_CEILING)
_WIDE_ACCEPT = AcceptFormat(max_length=_CEILING)


def _held_to(made: Any, fields: Json, of: Callable[[Any], Json]) -> Any:
    if of(made) != fields:
        raise AssertionError(f"the value made is {of(made)!a}, and not {fields!a}")
    return made


def _media_type_of(fields: Json) -> Any:
    """A media type is made by a read alone: of its canonical text, by a format of the greatest
    ``max_length``; and past it by the library's own maker, which no caller has."""
    text = _media_type_text(fields)
    if len(text) <= _CEILING:
        made = _WIDE_MEDIA_TYPE.read(text)
    else:
        parameters = fields["parameters"]
        made = MediaType._of(  # a value no public read makes
            fields["type"], fields["subtype"], {n: parameters[n] for n in sorted(parameters)}
        )
    return _held_to(made, fields, _media_type_fields)


def _made_range(fields: Mapping[str, Any]) -> MediaRange:
    parameters = fields["parameters"]
    found = Found(
        fields["type"],
        fields["subtype"],
        {n: parameters[n] for n in sorted(parameters)},
        fields["weight"],
    )
    return MediaRange._made(found)  # a value no public read makes


def _range_of(fields: Json) -> Any:
    text = _range_text(fields)
    made = _WIDE_ACCEPT.read_media_range(text) if len(text) <= _CEILING else _made_range(fields)
    return _held_to(made, fields, _range_fields)


def _accept_of(fields: Json) -> Any:
    """An ``Accept`` is read of its canonical text, or of its ranges joined by bare commas where
    that is within the greatest ``max_length``; and past both made by the library's own maker."""
    for joiner in (", ", ","):
        text = _accept_text(fields, joiner)
        if len(text) <= _CEILING:
            return _held_to(_WIDE_ACCEPT.read(text), fields, _accept_fields)
    made = Accept._of(_made_range(each) for each in fields)  # as above
    return _held_to(made, fields, _accept_fields)


def _weighed_of(fields: Json) -> Any:
    """The field and the media type an ``accept-weight`` case weighs, each read with no option."""
    return (
        AcceptFormat.STANDARD.read(fields["accept"]),
        MediaTypeFormat.STANDARD.read(fields["media_type"]),
    )


# ── the reads ────────────────────────────────────────────────────────────────────────────────

_ANSWERED = object()


def _value_function(calls: Calls) -> tuple[Any, ...]:
    def value(*parts: Any) -> object:
        calls.append(parts)
        return _ANSWERED

    return (value,)


def _through_parts(result: Any, calls: Calls) -> Json:
    """What a media type's value function was handed: its type and subtype as the case states
    them, and the range and the places of the ``/`` and the subtype's end, each an index."""
    if result is not _ANSWERED or len(calls) != 1:
        raise AssertionError(f"the value function was called {len(calls)} times")
    given, pos, endpos, slash, subtype_end = calls[0]
    # By ``str``'s own method: the text may be a subclass whose methods lie.
    text = str.__str__(given)
    return {
        "type": text[pos:slash].lower(),
        "subtype": text[slash + 1 : subtype_end].lower(),
        "pos": pos,
        "endpos": endpos,
        "slash": slash,
        "subtype_end": subtype_end,
    }


def _parts_stated(accepted: Json, text: str) -> Json:
    """The parts of the case's text a read hands the value function, by the README's rule: the
    first ``/`` ends the type, and the subtype runs from it to the first ``;``, space, tab or the
    end (`media-type`)."""
    slash = text.index("/")
    subtype_end = next((i for i in range(slash + 1, len(text)) if text[i] in "; \t"), len(text))
    return {
        "type": accepted["type"],
        "subtype": accepted["subtype"],
        "pos": 0,
        "endpos": len(text),
        "slash": slash,
        "subtype_end": subtype_end,
    }


_PARTS_INDEXES = ("pos", "endpos", "slash", "subtype_end")


def _through_str(result: Any, calls: Calls) -> Json:
    if type(result) is not str:
        raise AssertionError(f"the read answered a {type(result).__name__}, and not a str")
    return result


def _as_given(accepted: Json, text: str) -> Json:
    return text


def _through_index(result: Any, calls: Calls) -> Json:
    if type(result) is not int:
        raise AssertionError(f"the read answered a {type(result).__name__}, and not an int")
    return {"at": result}


def _index_stated(accepted: Json, text: str) -> Json:
    return {"at": accepted}


def _through_canonical(result: Any, calls: Calls) -> Json:
    """The canonical text of a field read, which ``accept-text`` states: its ``str``, which
    ``more`` holds to the write of it."""
    if type(result) is not Accept:
        raise AssertionError(f"a {type(result).__name__}, and not an Accept")
    return str(result)


# The value function is handed the text given, the range read, the slash and the subtype's end.
_HANDED = Handed(5, (0, 1, 2))


def _media_type_reads() -> tuple[Read, ...]:
    return (
        Read("read", "raising"),
        Read("try_read", "quiet"),
        Read("is_valid", "whether"),
        Read(
            "read_value",
            "raising",
            _value_function,
            answer=_through_parts,
            expected=_parts_stated,
            indexes=_PARTS_INDEXES,
            handed=_HANDED,
        ),
        Read(
            "try_read_value",
            "quiet",
            _value_function,
            answer=_through_parts,
            expected=_parts_stated,
            indexes=_PARTS_INDEXES,
            handed=_HANDED,
        ),
        Read("read_str", "raising", answer=_through_str, expected=_as_given),
        Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
    )


def _accept_reads(answer: Callable[[Any, Calls], Json] | None = None) -> tuple[Read, ...]:
    return (
        Read("read", "raising", answer=answer),
        Read("try_read", "quiet", answer=answer),
        Read("is_valid", "whether"),
        Read("read_str", "raising", answer=_through_str, expected=_as_given),
        Read("try_read_str", "quiet", answer=_through_str, expected=_as_given),
    )


def _range_reads() -> tuple[Read, ...]:
    return (
        Read("read_media_range", "raising"),
        Read("try_read_media_range", "quiet"),
        Read("is_valid_media_range", "whether"),
    )


# ── the writes ───────────────────────────────────────────────────────────────────────────────

# About the range of a write by parts: what a write past either end would count and judge, a
# parameter on each side, and a character beyond U+FFFF before it, where indexes in code points
# and in UTF-16 units part.
_BEFORE = "\U0001f600x/y;a=b;"
_AFTER = ";c=d"


def _held(fields: Json, value: Any) -> tuple[Any, ...] | None:
    return (value,)


def _by_parts(fields: Json, value: Any) -> tuple[Any, ...] | None:
    """A write by parts of the media type's canonical text, a range of a larger text: the range,
    and where the ``/`` stands and the subtype ends in the larger text."""
    text = str(value)
    slash = text.index("/")
    subtype_end = text.find(";")
    subtype_end = len(text) if subtype_end < 0 else subtype_end
    start = len(_BEFORE)
    return (
        _BEFORE + text + _AFTER,
        start,
        start + len(text),
        start + slash,
        start + subtype_end,
    )


_MEDIA_TYPE_WRITES = (
    Write("write", _held, "is_writable"),
    Write("write_value", _by_parts, "is_writable_value"),
)


# ── the formats ──────────────────────────────────────────────────────────────────────────────


def _media_type_maker(factory: Any) -> Callable[[Options | None, Any], Any]:
    def make(options: Options | None, callers: Any) -> Any:
        given: dict[str, Any] = dict(options or {})
        if callers is not None:
            given |= {"read_refusal": callers.read, "write_refusal": callers.write}
        return factory(**given)

    return make


def _handed(side: str, method: str, handed: Mapping[str, Any]) -> PortRefusal:
    """What the library handed the reader's caller refusal, as the reader holds a refusal."""
    if method == "syntax":
        return PortRefusal("syntax", handed["reason"], index=handed["index"])
    if method == "length":
        return PortRefusal(
            "constraint", handed["constraint"], count=handed["count"], bound=handed["bound"]
        )
    if method == "constraint":
        return PortRefusal("constraint", handed["constraint"])
    raise AssertionError(f"no refusal of the library is handed to {method}")


_OPTIONS_UNASKED = {
    "max_length": "an option, held through the format the case's options make",
    "min_length": "an option, as max_length",
}
_CONSTANTS_UNASKED = {
    "STANDARD": "asked as the format of no option, beside the one made of none",
    "DEFAULT_READ_REFUSAL": "the refusal a format made of no refusal raises, which is asked",
    "DEFAULT_WRITE_REFUSAL": "the same, of a write",
    "ReadRefusal": "the protocol of the reader's caller refusal of a read",
    "WriteRefusal": "the protocol of the reader's caller refusal of a write",
}
_MEDIA_TYPE_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": MediaTypeSyntaxError,
    "constraint": MediaTypeConstraintError,
}
_ACCEPT_CLASSES: dict[RefusalKind, type[BaseException]] = {
    "syntax": AcceptSyntaxError,
    "constraint": AcceptConstraintError,
}


def _no_figures(setting: Json, side: str, caller: bool) -> Mapping[str, Any]:
    return {}


def _max_length(fmt: Any) -> int | None:
    return int(fmt.max_length)


def _media_type() -> FormatAdapter:
    return FormatAdapter(
        listing=LISTINGS["media-type"],
        factory="MediaTypeFormat",
        make=_media_type_maker(MediaTypeFormat),
        refusal_class=_MEDIA_TYPE_CLASSES,
        reads=_media_type_reads(),
        writes=_MEDIA_TYPE_WRITES,
        write_text=WriteText("write_str", "is_writable_str"),
        standard=("STANDARD", MediaTypeFormat.STANDARD),
        protocols=(MediaTypeFormat.ReadRefusal, MediaTypeFormat.WriteRefusal),
        handed=_handed,
        value=_media_type_of,
        fields=_media_type_fields,
        value_read="read",
        reads_octets=False,
        spelling=lambda case, fields: _media_type_text(fields),
        held_length=_max_length,
        hidden_parts=_whole_input,
        # A refusal for a list of names carries no figure: no bound, no count.
        option_figures={"types": _no_figures, "suffixes": _no_figures},
        unasked={
            **_OPTIONS_UNASKED,
            "refuse_parameters": "an option, as max_length",
            "types": "an option, as max_length",
            "suffixes": "an option, as max_length",
            **_CONSTANTS_UNASKED,
        },
    )


_OF_ACCEPT = {
    "read": "a read of a field, asked of accept and accept-text",
    "try_read": "the same",
    "is_valid": "the same",
    "read_str": "the same",
    "try_read_str": "the same",
    "write": "a write of a field, asked of accept, and of accept-text through more",
    "is_writable": "the check of a write of a field, asked of accept",
    "write_str": "the write of a field's text, asked of accept and accept-text",
    "is_writable_str": "its check, asked of accept and accept-text",
}
_OF_RANGE = {
    "read_media_range": "a read of one element, asked of media-range",
    "try_read_media_range": "the same",
    "is_valid_media_range": "the same",
    "write_media_range": "a write of a range, asked of media-range",
    "is_writable_media_range": "its check, asked of media-range",
}


def _accept_format(kind: str) -> FormatAdapter:
    unasked: dict[str, str] = {**_OPTIONS_UNASKED, **_CONSTANTS_UNASKED}
    if kind == "media-range":
        unasked |= _OF_ACCEPT
        reads = _range_reads()
        writes: tuple[Write, ...] = (Write("write_media_range", _held, "is_writable_media_range"),)
        write_text = None
    elif kind == "accept":
        unasked |= _OF_RANGE
        reads = _accept_reads()
        writes = (Write("write", _held, "is_writable"),)
        write_text = WriteText("write_str", "is_writable_str")
    else:
        unasked |= _OF_RANGE | {k: v for k, v in _OF_ACCEPT.items() if not k.endswith("read")}
        asked = {e.name for e in _accept_reads()} | {"write_str", "is_writable_str"}
        unasked = {k: v for k, v in unasked.items() if k not in asked}
        reads = _accept_reads(_through_canonical)
        writes = ()
        # The write of a text, as given, is asked of the parser the case is asked of, as of accept.
        write_text = WriteText("write_str", "is_writable_str")
    return FormatAdapter(
        listing=LISTINGS[kind],
        factory="AcceptFormat",
        make=_media_type_maker(AcceptFormat),
        refusal_class=_ACCEPT_CLASSES,
        reads=reads,
        writes=writes,
        write_text=write_text,
        standard=("STANDARD", AcceptFormat.STANDARD),
        protocols=(AcceptFormat.ReadRefusal, AcceptFormat.WriteRefusal),
        handed=_handed,
        value=_range_of if kind == "media-range" else _accept_of if kind == "accept" else None,
        fields=_range_fields if kind == "media-range" else _accept_fields,
        value_read="read_media_range" if kind == "media-range" else "read",
        reads_octets=False,
        spelling=(
            (lambda case, fields: _range_text(fields))
            if kind == "media-range"
            else (lambda case, fields: _accept_text(fields))
            if kind == "accept"
            else None
        ),
        held_length=_max_length,
        hidden_parts=_whole_input,
        more=_accept_written if kind == "accept-text" else None,
        more_required=(lambda case: ["AcceptFormat.write"]) if kind == "accept-text" else None,
        unasked=unasked,
    )


def _accept_written(case: Case) -> list[str]:
    """``accept-text``: the write of the field read, by the format of no option, writes the text
    the case states (`accept-text`)."""
    read = AcceptFormat.STANDARD.read(case.input or "")
    written = recorded(AcceptFormat.STANDARD.write, read)
    if written != case.accepted:
        return [f"AcceptFormat.write wrote {written!a}, and not {case.accepted!a}"]
    return []


def _functions(**members: Callable[..., Any]) -> Callable[[Options | None, Any], Any]:
    """A format of the field grammar: an object of the adapter's whose members are the package's
    functions, each by its own name."""

    def make(options: Options | None, callers: Any) -> Any:
        return SimpleNamespace(**members)

    return make


def _walk(text: str, pos: int = 0, endpos: int = 2**63 - 1) -> list[dict[str, int]]:
    """The elements of a list, by the walk ``list_element_start``'s documentation gives: from each
    element's start, found by it, to its end, found by ``list_element_end``."""
    end = min(endpos, str.__len__(text))
    found = []
    first = list_element_start(text, pos, endpos)
    while first < end:
        last = list_element_end(text, first, endpos)
        found.append({"from": first, "to": last})
        first = list_element_start(text, last, endpos)
    return found


def _through_elements(result: Any, calls: Calls) -> Json:
    if type(result) is not list:
        raise AssertionError(f"the walk answered a {type(result).__name__}")
    return result


# About a range, the reader's own characters but where a format's cases hold every code point to
# U+00FF, as ``tchar``'s and ``ows-char``'s do.
_AROUND_LATIN_1 = ("\u2042\U0001f40d", "\u203b\U0001f980")


def _whole_input(case: Case) -> list[str]:
    """No refusal of the library holds any part of the text it was given, of any length."""
    return [case.input] if case.input else []


_FIELD_CLASSES: dict[RefusalKind, type[BaseException]] = {"syntax": FieldSyntaxError}


def _field_formats() -> dict[str, FormatAdapter]:
    out: dict[str, FormatAdapter] = {}
    answering: tuple[tuple[str, str, Callable[..., bool], bool], ...] = (
        ("restricted-name", "is_media_type_name", is_media_type_name, False),
        ("tchar", "is_tchar", is_tchar, False),
        ("ows-char", "is_ows_char", is_ows_char, False),
        ("token", "is_token", is_token, True),
        ("field-name", "is_field_name", is_field_name, True),
    )
    for kind, name, function, ranged in answering:
        out[kind] = FormatAdapter(
            listing=LISTINGS[kind],
            factory=name,
            make=_functions(**{name: function}),
            refusal_class={},
            reads=(Read(name, "whether", ranged=ranged),),
            reads_octets=False,
            hidden_parts=_whole_input,
        )
        if kind in ("tchar", "ows-char"):
            out[kind] = replace(out[kind], around=_AROUND_LATIN_1)
    runs: tuple[tuple[str, str, Callable[..., int]], ...] = (
        ("token-end", "token_end", token_end),
        ("token-start", "token_start", token_start),
        ("ows-end", "ows_end", ows_end),
        ("ows-start", "ows_start", ows_start),
    )
    for kind, name, run_of in runs:
        out[kind] = FormatAdapter(
            listing=LISTINGS[kind],
            factory=name,
            make=_functions(**{name: run_of}),
            refusal_class={},
            reads=(
                Read(
                    name,
                    "raising",
                    answer=_through_index,
                    expected=_index_stated,
                    indexes=("at",),
                ),
            ),
            reads_octets=False,
            hidden_parts=_whole_input,
        )
    for kind, (parse, attempt, whether) in (
        ("quoted-string", (parse_quoted_string, try_parse_quoted_string, is_quoted_string)),
        ("field-value", (parse_field_value, try_parse_field_value, is_field_value)),
    ):
        out[kind] = FormatAdapter(
            listing=LISTINGS[kind],
            factory=parse.__name__,
            make=_functions(
                **{f.__name__: f for f in (parse, attempt, whether)},
            ),
            refusal_class=_FIELD_CLASSES,
            reads=(
                Read(parse.__name__, "raising", answer=_through_str),
                Read(attempt.__name__, "quiet", answer=_through_str),
                Read(whether.__name__, "whether"),
            ),
            reads_octets=False,
            hidden_parts=_whole_input,
        )
    out["list-elements"] = FormatAdapter(
        listing=LISTINGS["list-elements"],
        factory="list_element_start",
        make=_functions(list_element_start=_walk),
        refusal_class={},
        reads=(
            Read(
                "list_element_start",
                "raising",
                answer=_through_elements,
                indexes=("[].from", "[].to"),
            ),
        ),
        reads_octets=False,
        hidden_parts=_whole_input,
    )
    out["token-or-quoted-string"] = FormatAdapter(
        listing=LISTINGS["token-or-quoted-string"],
        factory="token_or_quoted_string",
        make=_functions(token_or_quoted_string=token_or_quoted_string),
        refusal_class={"unwritable": FieldSyntaxError},
        reads=(),
        writes=(Write("token_or_quoted_string", lambda fields, held: (fields,)),),
        reads_octets=False,
        more_value=_quoted_read_back,
        more_required=_quoted_asked,
    )
    out["accept-weight"] = FormatAdapter(
        listing=LISTINGS["accept-weight"],
        factory="Accept",
        make=_functions(weight=_weight),
        refusal_class={},
        reads=(),
        writes=(Write("weight", lambda fields, held: held),),
        value=_weighed_of,
        reads_octets=False,
    )
    return out


def _weight(accept: Any, media_type: Any) -> str:
    """The weight a field gives a media type, as the case states it: decimal digits."""
    return str(accept.weight(media_type))


def _quoted_read_back(case: Case, value: Any, answered: Mapping[str, Outcome]) -> list[str]:
    """A value written quoted is read back by ``quoted-string`` to itself
    (`token-or-quoted-string`)."""
    if case.written is None or not case.written.startswith('"'):
        return []
    back = recorded(parse_quoted_string, case.written)
    return [] if back == value else [f"{case.written!a} is read back as {back!a}"]


def _quoted_asked(case: Case) -> list[str]:
    return ["parse_quoted_string"] if (case.written or "").startswith('"') else []


def _refusal(thrown: BaseException) -> PortRefusal | None:
    """The library's refusal as the reader holds it."""
    if type(thrown) in (MediaTypeSyntaxError, AcceptSyntaxError, FieldSyntaxError):
        return PortRefusal("syntax", thrown.reason, index=thrown.index)  # type: ignore[attr-defined]
    if type(thrown) in (MediaTypeConstraintError, AcceptConstraintError):
        return PortRefusal(
            "constraint",
            thrown.constraint,  # type: ignore[attr-defined]
            count=thrown.count,  # type: ignore[attr-defined]
            bound=thrown.bound,  # type: ignore[attr-defined]
        )
    return None


ADAPTER = Adapter(
    hub="ltr8-http",
    pin=PIN,
    root=ROOT,
    formats={
        "media-type": _media_type(),
        **_field_formats(),
        "media-range": _accept_format("media-range"),
        "accept": _accept_format("accept"),
        "accept-text": _accept_format("accept-text"),
    },
    counts=Counts(
        run=17988,
        skipped={"octets": 471},
        asked={
            "AcceptFormat": 16,
            "AcceptFormat with the reader's refusals": 16,
            "AcceptFormat.write": 41,
            "MediaTypeFormat": 43,
            "MediaTypeFormat with the reader's refusals": 43,
            "by Accept": 262,
            "by AcceptFormat": 191_435,
            "by AcceptFormat with the reader's refusals": 191_435,
            "by MediaTypeFormat": 100_703,
            "by MediaTypeFormat with the reader's refusals": 100_703,
            "by STANDARD": 277_792,
            "by is_field_name": 3_179,
            "by is_media_type_name": 684,
            "by is_ows_char": 764,
            "by is_tchar": 764,
            "by is_token": 3_179,
            "by list_element_start": 6_154,
            "by ows_end": 1_354,
            "by ows_start": 1_354,
            "by parse_field_value": 15_447,
            "by parse_quoted_string": 18_897,
            "by token_end": 1_354,
            "by token_or_quoted_string": 385,
            "by token_start": 1_354,
            "is_field_name(a range of a str in its own characters)": 635,
            "is_field_name(a range of a str)": 636,
            "is_field_name(a range of a str beside lone surrogates)": 636,
            "is_field_name(str)": 636,
            "is_field_name(a str whose methods lie)": 636,
            "is_field_value(a range of a str in its own characters)": 1_029,
            "is_field_value(a range of a str)": 1_030,
            "is_field_value(a range of a str beside lone surrogates)": 1_030,
            "is_field_value(str)": 1_030,
            "is_field_value(a str whose methods lie)": 1_030,
            "is_media_type_name(str)": 342,
            "is_media_type_name(a str whose methods lie)": 342,
            "is_ows_char(str)": 382,
            "is_ows_char(a str whose methods lie)": 382,
            "is_quoted_string(a range of a str in its own characters)": 1_259,
            "is_quoted_string(a range of a str)": 1_260,
            "is_quoted_string(a range of a str beside lone surrogates)": 1_260,
            "is_quoted_string(str)": 1_260,
            "is_quoted_string(a str whose methods lie)": 1_260,
            "is_tchar(str)": 382,
            "is_tchar(a str whose methods lie)": 382,
            "is_token(a range of a str in its own characters)": 635,
            "is_token(a range of a str)": 636,
            "is_token(a range of a str beside lone surrogates)": 636,
            "is_token(str)": 636,
            "is_token(a str whose methods lie)": 636,
            "is_valid(a range of a str in its own characters)": 26_716,
            "is_valid(a range of a str)": 26_733,
            "is_valid(a range of a str beside lone surrogates)": 26_733,
            "is_valid(str)": 26_733,
            "is_valid(a str whose methods lie)": 26_733,
            "is_valid_media_range(a range of a str in its own characters)": 2_504,
            "is_valid_media_range(a range of a str)": 2_509,
            "is_valid_media_range(a range of a str beside lone surrogates)": 2_509,
            "is_valid_media_range(str)": 2_509,
            "is_valid_media_range(a str whose methods lie)": 2_509,
            "is_writable": 9_182,
            "is_writable again": 220,
            "is_writable_media_range": 908,
            "is_writable_str": 26_733,
            "is_writable_value": 3_968,
            "is_writable_value again": 220,
            "list_element_start(a range of a str in its own characters)": 1_230,
            "list_element_start(a range of a str)": 1_231,
            "list_element_start(a range of a str beside lone surrogates)": 1_231,
            "list_element_start(str)": 1_231,
            "list_element_start(a str whose methods lie)": 1_231,
            "ows_end(a range of a str in its own characters)": 270,
            "ows_end(a range of a str)": 271,
            "ows_end(a range of a str beside lone surrogates)": 271,
            "ows_end(str)": 271,
            "ows_end(a str whose methods lie)": 271,
            "ows_start(a range of a str in its own characters)": 270,
            "ows_start(a range of a str)": 271,
            "ows_start(a range of a str beside lone surrogates)": 271,
            "ows_start(str)": 271,
            "ows_start(a str whose methods lie)": 271,
            "parse_field_value(a range of a str in its own characters)": 1_029,
            "parse_field_value(a range of a str)": 1_030,
            "parse_field_value(a range of a str beside lone surrogates)": 1_030,
            "parse_field_value(str)": 1_030,
            "parse_field_value(a str whose methods lie)": 1_030,
            "parse_quoted_string": 62,
            "parse_quoted_string(a range of a str in its own characters)": 1_259,
            "parse_quoted_string(a range of a str)": 1_260,
            "parse_quoted_string(a range of a str beside lone surrogates)": 1_260,
            "parse_quoted_string(str)": 1_260,
            "parse_quoted_string(a str whose methods lie)": 1_260,
            "read again": 110,
            "read back": 3_093,
            "read(a range of a str in its own characters)": 26_716,
            "read(a range of a str)": 26_733,
            "read(a range of a str beside lone surrogates)": 26_733,
            "read(str)": 26_733,
            "read(a str whose methods lie)": 26_733,
            "read_media_range(a range of a str in its own characters)": 2_504,
            "read_media_range(a range of a str)": 2_509,
            "read_media_range(a range of a str beside lone surrogates)": 2_509,
            "read_media_range(str)": 2_509,
            "read_media_range(a str whose methods lie)": 2_509,
            "read_str(a range of a str in its own characters)": 26_716,
            "read_str(a range of a str)": 26_733,
            "read_str(a range of a str beside lone surrogates)": 26_733,
            "read_str(str)": 26_733,
            "read_str(a str whose methods lie)": 26_733,
            "read_value(a range of a str in its own characters)": 7_365,
            "read_value(a range of a str)": 7_377,
            "read_value(a range of a str beside lone surrogates)": 7_377,
            "read_value(str)": 7_377,
            "read_value(a str whose methods lie)": 7_377,
            "token_end(a range of a str in its own characters)": 270,
            "token_end(a range of a str)": 271,
            "token_end(a range of a str beside lone surrogates)": 271,
            "token_end(str)": 271,
            "token_end(a str whose methods lie)": 271,
            "token_or_quoted_string": 385,
            "token_start(a range of a str in its own characters)": 270,
            "token_start(a range of a str)": 271,
            "token_start(a range of a str beside lone surrogates)": 271,
            "token_start(str)": 271,
            "token_start(a str whose methods lie)": 271,
            "try_parse_field_value(a range of a str in its own characters)": 1_029,
            "try_parse_field_value(a range of a str)": 1_030,
            "try_parse_field_value(a range of a str beside lone surrogates)": 1_030,
            "try_parse_field_value(str)": 1_030,
            "try_parse_field_value(a str whose methods lie)": 1_030,
            "try_parse_quoted_string(a range of a str in its own characters)": 1_259,
            "try_parse_quoted_string(a range of a str)": 1_260,
            "try_parse_quoted_string(a range of a str beside lone surrogates)": 1_260,
            "try_parse_quoted_string(str)": 1_260,
            "try_parse_quoted_string(a str whose methods lie)": 1_260,
            "try_read(a range of a str in its own characters)": 26_716,
            "try_read(a range of a str)": 26_733,
            "try_read(a range of a str beside lone surrogates)": 26_733,
            "try_read(str)": 26_733,
            "try_read(a str whose methods lie)": 26_733,
            "try_read_media_range(a range of a str in its own characters)": 2_504,
            "try_read_media_range(a range of a str)": 2_509,
            "try_read_media_range(a range of a str beside lone surrogates)": 2_509,
            "try_read_media_range(str)": 2_509,
            "try_read_media_range(a str whose methods lie)": 2_509,
            "try_read_str(a range of a str in its own characters)": 26_716,
            "try_read_str(a range of a str)": 26_733,
            "try_read_str(a range of a str beside lone surrogates)": 26_733,
            "try_read_str(str)": 26_733,
            "try_read_str(a str whose methods lie)": 26_733,
            "try_read_value(a range of a str in its own characters)": 7_365,
            "try_read_value(a range of a str)": 7_377,
            "try_read_value(a range of a str beside lone surrogates)": 7_377,
            "try_read_value(str)": 7_377,
            "try_read_value(a str whose methods lie)": 7_377,
            "weight": 262,
            "write": 9_182,
            "write again": 220,
            "write_media_range": 908,
            "write_str": 26_733,
            "write_value": 3_968,
            "write_value again": 220,
        },
    ),
    package=package,
    set_aside={
        "AcceptConstraint": "a type of the names an Accept's constraint refusal holds",
        "AcceptReason": "a type of the names an Accept's syntax refusal holds",
        "Constraint": "a type of the names a media type's constraint refusal holds",
        "FieldReason": "a type of the names the field grammar's refusal holds",
        "Reason": "a type of the names a media type's syntax refusal holds",
        "AcceptParserError": "the base of an Accept's refusals",
        "MediaTypeParserError": "the base of a media type's refusals",
        "MediaType": "a value the reader makes of a case's fields and holds a read to",
        "MediaRange": "the same",
        "list_element_end": "asked inside the walk of list-elements, tallied as list_element_start",
    },
    refusal_classes={
        "syntax": (MediaTypeSyntaxError, AcceptSyntaxError, FieldSyntaxError),
        "constraint": (MediaTypeConstraintError, AcceptConstraintError),
        "unwritable": (FieldSyntaxError,),
    },
    refusal=_refusal,
    refusal_fields={
        "reason": "name",
        "constraint": "name",
        "index": "figure",
        "count": "figure",
        "bound": "bound",
    },
    declared={"octets": "every read takes a str, and none takes octets"},
    sections={
        "The formats": {"AcceptFormat.write": 41, "parse_quoted_string": 62},
        "The reasons": "the reasons, read and held to the listing",
        "The options": "its table of the options, read and held to the listing",
        "The choices": "the choices within families, asked through their cases",
        "The tools": "the hub's tools, of which the shared tests run the plants",
    },
)
