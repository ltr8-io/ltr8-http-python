"""
The formats of the suite beyond the media type: the field grammar, from ``tchar`` to
``field-value``, and ``Accept``, from ``list-elements`` to ``accept-weight``, as the hub's README
describes them; and what the library answers of each case of them. ``test_conformance_suite.py``
runs them with the media type's.

Each judge answers a line for each check the library fails, its label first, as the media type's
judge does: ``read``, the read of the whole text; ``range``, the read of the text inside a larger
one, whose characters on either side would change the answer if they were read and before which
stands a character beyond U+FFFF; ``try`` and ``valid``, the read that answers None and the one that
answers whether; ``written``, ``again``, ``given`` and ``write``, the writes.
"""

from collections.abc import Callable, Iterator
from typing import Any

from ltr8.http import (
    Accept,
    AcceptConstraintError,
    AcceptFormat,
    AcceptSyntaxError,
    FieldSyntaxError,
    MediaRange,
    MediaTypeFormat,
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
from tests.suite_reader import Accepted, Broken, Case, Format, Refused, Written

_LARGEST = 2**53 - 1
# A character beyond U+FFFF, which stands first before every range, so that an index counted in
# UTF-16 units or in octets parts from one in code points.
PAIR = "\U0001d400"
FACE = "\U0001f600"


def _is_index(value: Any) -> bool:
    return type(value) is int and 0 <= value <= _LARGEST


def _is_str(value: Any) -> bool:
    if isinstance(value, str):
        return not any(0xD800 <= ord(c) < 0xE000 for c in value)
    return (
        isinstance(value, list)
        and all(type(c) is int and 0 <= c <= 0x10FFFF for c in value)
        and any(0xD800 <= c < 0xE000 for c in value)
    )


def _is_elements(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(each, dict)
        and each.keys() == {"from", "to"}
        and _is_index(each["from"])
        and _is_index(each["to"])
        for each in value
    )


def _is_range(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == {"type", "subtype", "parameters", "weight"}
        and isinstance(value["type"], str)
        and isinstance(value["subtype"], str)
        and isinstance(value["parameters"], dict)
        and all(isinstance(k, str) and isinstance(v, str) for k, v in value["parameters"].items())
        and type(value["weight"]) is int
        and 0 <= value["weight"] <= 1000
    )


def _is_ranges(value: Any) -> bool:
    return isinstance(value, list) and all(map(_is_range, value))


def _is_weighed(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and value.keys() == {"accept", "media_type"}
        and all(isinstance(each, str) for each in value.values())
    )


def _reasons(*names: str) -> dict[str, bool]:
    return dict.fromkeys(names, True)


QUOTED_REASONS = _reasons(
    "NO_OPENING_QUOTE", "UNCLOSED_QUOTE", "QUOTED_PAIR", "QUOTED_CHARACTER", "AFTER_CLOSING_QUOTE"
)
FIELD_REASONS = _reasons(
    "LEADING_WHITESPACE", "TRAILING_WHITESPACE", "CR_LF_OR_NUL", "CONTROL", "BEYOND_ASCII"
)
ACCEPT_REASONS = _reasons(
    "NO_SLASH",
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
    "WEIGHT",
)
_LENGTHS: dict[str, Callable[[Any], bool]] = {
    "min_length": lambda value: type(value) is int and abs(value) <= _LARGEST,
    "max_length": lambda value: type(value) is int and abs(value) <= _LARGEST,
}


def _is_bool(value: Any) -> bool:
    return type(value) is bool


_ACCEPT = Format(
    _is_ranges, _LENGTHS, ACCEPT_REASONS, frozenset(_LENGTHS), frozenset({"max_length"})
)
FORMATS = {
    "tchar": Format(_is_bool),
    "ows-char": Format(_is_bool),
    "token": Format(_is_bool),
    "field-name": Format(_is_bool),
    "token-end": Format(_is_index),
    "token-start": Format(_is_index),
    "ows-end": Format(_is_index),
    "ows-start": Format(_is_index),
    "quoted-string": Format(_is_str, reasons=QUOTED_REASONS),
    "token-or-quoted-string": Format(
        _is_str, reasons={"QUOTED_CHARACTER": False}, reads=False, writes=True
    ),
    "field-value": Format(_is_str, reasons=FIELD_REASONS),
    "list-elements": Format(_is_elements),
    "media-range": Format(
        _is_range, _LENGTHS, ACCEPT_REASONS, frozenset(_LENGTHS), frozenset({"max_length"})
    ),
    "accept": _ACCEPT,
    "accept-text": Format(_is_str),
    "accept-weight": Format(_is_weighed, reads=False, writes=True),
}

# What stands about a range, by what a read past either end would take: a ``tchar`` about a token
# and a run of ``tchar``, a space about a run of whitespace and a field value, a ``"`` about a
# quoted string, a range's character about a range and a field, and a comma and a letter about a
# list.
AROUND: dict[str, tuple[str, str]] = {
    "token": (PAIR + "a", "a"),
    "field-name": (PAIR + "a", "a"),
    "token-end": (PAIR + "a", "a"),
    "token-start": (PAIR + "a", "a"),
    "ows-end": (PAIR + " ", " "),
    "ows-start": (PAIR + " ", " "),
    "quoted-string": (PAIR + '"', '"'),
    "field-value": (PAIR + " ", " "),
    "list-elements": (FACE + "a,", ",a"),
    "media-range": (FACE + "z", "z"),
    "accept": (FACE + "z", "z"),
}

Ask = Callable[[str, int, int], Any]


def _answer(ask: Ask, text: str, start: int, end: int) -> tuple[object, ...]:
    """What a question answers, as a case states it: a value, or a refusal and its index."""
    try:
        answer = ask(text, start, end)
    except (FieldSyntaxError, AcceptSyntaxError) as error:
        return ("refused", error.reason, error.index)
    except AcceptConstraintError as error:
        # A length refusal holds the count beside the bound: the code points of what was read.
        counted = len(text[start:end])
        if error.count != counted:
            return ("raised", f"a count of {error.count}, and not {counted}")
        return ("broken", error.constraint)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    return ("read", _held(answer))


def _held(answer: Any) -> object:
    """An answer as plain data, which an ``==`` compares with what a case states."""
    if isinstance(answer, MediaRange):
        return _range_value(answer)
    if isinstance(answer, Accept):
        return [_range_value(each) for each in answer.ranges]
    if type(answer) not in (bool, int, str, list, type(None)):
        return ("a value of the wrong type", type(answer).__name__)
    return answer


def _range_value(media_range: MediaRange) -> dict[str, Any]:
    return {
        "type": media_range.type,
        "subtype": media_range.subtype,
        "parameters": dict(media_range.parameters),
        "weight": media_range.weight,
    }


def _expected(case: Case, start: int) -> tuple[object, ...]:
    """What the case states, an index or a list's places shifted by ``start``."""
    outcome = case.outcome
    if isinstance(outcome, Refused):
        return ("refused", outcome.reason, None if outcome.index is None else outcome.index + start)
    if isinstance(outcome, Broken):
        return ("broken", outcome.constraint.upper())
    assert isinstance(outcome, Accepted)
    value = outcome.value
    if case.format in ("token-end", "token-start", "ows-end", "ows-start"):
        return ("read", value + start)
    if case.format == "list-elements":
        return ("read", [{"from": e["from"] + start, "to": e["to"] + start} for e in value])
    if isinstance(value, list) and case.format in ("quoted-string", "field-value"):
        return ("read", "".join(map(chr, value)))
    return ("read", value)


def _asked(case: Case, labels: str, ask: Ask, attempt: Ask | None, valid: Ask | None) -> list[str]:
    """A question asked of the case's text whole and as a range, and its quiet forms."""
    assert case.text is not None
    text = case.text
    failures = []
    wanted = _expected(case, 0)
    answer = _answer(ask, text, 0, len(text))
    if answer != wanted:
        failures.append(f"read: {labels}: {answer}, and not {wanted}")
    before, after = AROUND[case.format]
    larger = before + text + after
    start = len(before)
    shifted = _expected(case, start)
    answer = _answer(ask, larger, start, start + len(text))
    if answer != shifted:
        failures.append(f"range: {labels} in a larger text: {answer}, and not {shifted}")
    if attempt is not None:
        tried = _answer(attempt, text, 0, len(text))
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"try: {labels}, the read that answers None: {tried}")
    if valid is not None:
        whether = _answer(valid, text, 0, len(text))
        if whether != ("read", wanted[0] == "read"):
            failures.append(f"valid: {labels}, the read that answers whether: {whether}")
    return failures


def _elements(text: str, start: int, end: int) -> list[dict[str, int]]:
    """The places of a list's elements, by the walk the library's two functions make."""
    found = []
    first = list_element_start(text, start, end)
    while first < end:
        last = list_element_end(text, first, end)
        if last <= first:
            raise AssertionError(f"an element ends at {last}, at or before its start {first}")
        found.append({"from": first, "to": last})
        first = list_element_start(text, last, end)
    return found


def judge(case: Case) -> list[str]:  # noqa: PLR0911 -- a judgement for each format
    """What the library answers that the case does not state, a line for each check."""
    match case.format:
        case "tchar" | "ows-char":
            return _judge_character(case)
        case "token" | "field-name":
            asked = is_token if case.format == "token" else is_field_name
            return _asked(case, case.format.replace("-", "_"), asked, None, None)
        case "token-end" | "token-start" | "ows-end" | "ows-start":
            runs = {
                "token-end": token_end,
                "token-start": token_start,
                "ows-end": ows_end,
                "ows-start": ows_start,
            }
            return _asked(case, case.format, runs[case.format], None, None)
        case "quoted-string":
            return _asked(
                case,
                "parse_quoted_string",
                parse_quoted_string,
                try_parse_quoted_string,
                is_quoted_string,
            )
        case "field-value":
            return _asked(
                case,
                "parse_field_value",
                parse_field_value,
                try_parse_field_value,
                is_field_value,
            )
        case "token-or-quoted-string":
            return _judge_written(case)
        case "list-elements":
            return _asked(case, "list_element_start and list_element_end", _elements, None, None)
        case "media-range":
            return _judge_range(case)
        case "accept":
            return _judge_accept(case)
        case "accept-text":
            return _judge_text(case)
        case "accept-weight":
            return _judge_weight(case)
    return [f"format: {case.format} is no format of these"]


def _judge_character(case: Case) -> list[str]:
    assert case.text is not None
    assert isinstance(case.outcome, Accepted)
    asked = is_tchar if case.format == "tchar" else is_ows_char
    try:
        answer: object = asked(case.text)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        answer = error
    if answer is not case.outcome.value:
        return [f"read: {case.format}: {answer!r}, and not {case.outcome.value!r}"]
    return []


def _judge_written(case: Case) -> list[str]:
    value = case.value if isinstance(case.value, str) else "".join(map(chr, case.value))
    try:
        answer: tuple[object, ...] = ("written", token_or_quoted_string(value))
    except FieldSyntaxError as error:
        answer = ("refused", error.reason)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        answer = ("raised", repr(error))
    match case.outcome:
        case Written(text):
            wanted: tuple[object, ...] = ("written", text)
        case Refused(reason, _):
            wanted = ("refused", reason)
        case _:
            return ["written: the case states no answer to a write"]
    if answer != wanted:
        return [f"written: token_or_quoted_string: {answer}, and not {wanted}"]
    written = answer[1] if answer[0] == "written" else None
    if isinstance(written, str) and written.startswith('"'):
        back = try_parse_quoted_string(written)
        if back != value:
            return [f"again: the quoted value is read back as {back!a}"]
    return []


def _accept_format(case: Case, **changes: Any) -> AcceptFormat:
    options = {**case.options, **changes}
    return AcceptFormat(**options)


class Answered(Exception):
    """What the caller's refusal answers, and what it was handed."""

    def __init__(self, answer: tuple[object, ...], handed: tuple[object, ...]) -> None:
        super().__init__(answer)
        self.answer = answer
        self.handed = handed


class _Answering:
    def syntax(self, *handed: Any) -> Exception:
        return Answered(("refused", handed[4], handed[5]), handed)

    def length(self, *handed: Any) -> Exception:
        return Answered(("broken", handed[4]), handed)


class _Handing:
    def syntax(self, *handed: Any) -> Exception:
        return Answered(("refused", handed[2], handed[3]), handed)

    def length(self, *handed: Any) -> Exception:
        return Answered(("broken", handed[1]), handed)


ANSWERING = _Answering()
HANDING = _Handing()
# Reads a written text again, whatever the length the case read it under.
WIDE = AcceptFormat(max_length=8192)


def _caught(ask: Ask) -> Ask:
    """A question of a format of the caller's refusal, whose answer is what the refusal was
    handed, held to the very text and the range."""

    def asked(text: str, start: int, end: int) -> Any:
        try:
            return ask(text, start, end)
        except Answered as answered:
            handed = answered.handed
            if handed[0] is not text or handed[1:3] != (start, end):
                raise AssertionError(f"the read refusal was handed {handed[1:4]}") from None
            if answered.__context__ is not None:
                raise AssertionError("the refusal was raised in an except block") from None
            answer = answered.answer
        if answer[0] == "refused":
            raise AcceptSyntaxError("", answer[1], answer[2])  # type: ignore[arg-type]
        # What the caller's refusal of a length was handed: the count, and then the bound.
        raise AcceptConstraintError("", answer[1], handed[6], handed[5])  # type: ignore[arg-type]

    return asked


def _formats(case: Case) -> Iterator[tuple[str, AcceptFormat]]:
    if not case.options:
        yield "standard", AcceptFormat.STANDARD
    yield "format", _accept_format(case)


def _judge_range(case: Case) -> list[str]:
    failures = []
    for name, fmt in _formats(case):
        failures += _asked(
            case,
            f"{name}.read_media_range",
            fmt.read_media_range,
            fmt.try_read_media_range,
            fmt.is_valid_media_range,
        )
    caller = _accept_format(case, read_refusal=ANSWERING)
    failures += _asked(
        case, "caller.read_media_range", _caught(caller.read_media_range), None, None
    )
    if isinstance(case.outcome, Accepted):
        failures += _judge_range_written(case)
    return failures


# The greatest maximum a format takes.
_UPPER = 8192


def judge_written_length(value: Accept | MediaRange, written: str) -> list[str]:
    """
    The write of a field or a range under a bound one past the length of ``written``, the text it
    writes, on either side: it is refused for that length, with that text's code points its count
    and the bound its bound, exactly, by the library's refusal and to the caller's.
    """
    size = len(written)
    bounds: list[tuple[str, dict[str, Any], int]] = []
    if size > 1:
        bounds.append(("MAX_LENGTH", {"max_length": size - 1}, size - 1))
    if size < _UPPER:
        bounds.append(("MIN_LENGTH", {"min_length": size + 1, "max_length": _UPPER}, size + 1))
    failures = []
    for constraint, lengths, bound in bounds:
        fmt = AcceptFormat(**lengths)
        handing = AcceptFormat(**lengths, write_refusal=HANDING)
        writes: tuple[Callable[[Any], Any], ...]
        if isinstance(value, Accept):
            label = "write"
            writes = (fmt.write, fmt.is_writable, handing.write)
        else:
            label = "write_media_range"
            writes = (fmt.write_media_range, fmt.is_writable_media_range, handing.write_media_range)
        write, writable, handed_write = writes
        try:
            write(value)
            answer: object = "written"
        except AcceptConstraintError as error:
            answer = (error.constraint, error.bound, error.count)
        if answer != (constraint, bound, size):
            wanted = (constraint, bound, size)
            failures.append(f"written: {label} under {lengths}: {answer}, and not {wanted}")
        if writable(value):
            failures.append(f"written: is_writable of {label} under {lengths} answers True")
        try:
            handed_write(value)
            handed: object = "written"
        except Answered as answered:
            handed = answered.handed
        if handed != (handing, constraint, size, bound):
            failures.append(f"written: the caller's {label} under {lengths} was handed {handed}")
    return failures


def _judge_range_written(case: Case) -> list[str]:
    assert case.text is not None
    fmt = _accept_format(case)
    media_range = fmt.try_read_media_range(case.text)
    if media_range is None:
        return ["written: the text is not read"]
    text = str(media_range)
    failures = []
    writable = fmt.min_length <= len(text) <= fmt.max_length
    try:
        written: object = fmt.write_media_range(media_range)
    except AcceptConstraintError as error:
        written = error.constraint if error.count == len(text) else ("count", error.count)
    if written != (text if writable else "MIN_LENGTH"):
        failures.append(f"written: write_media_range: {written!a}")
    if fmt.is_writable_media_range(media_range) is not writable:
        failures.append(f"written: is_writable_media_range is not {writable}")
    failures += judge_written_length(media_range, text)
    again = WIDE.try_read_media_range(text)
    if again != media_range or hash(again) != hash(media_range):
        failures.append(f"again: the written text is read as {again!r}")
    return failures


def _str_of(fmt: AcceptFormat) -> tuple[Ask, Ask]:
    """The read of the text as given, made to answer the field, so that one judgement holds it."""

    def given(text: str, start: int, end: int, read: str | None) -> Accept | None:
        if read is None:
            return None
        if read != text[start:end] or type(read) is not str:
            raise AssertionError(f"read_str answered {read!a}, and not the text as given")
        return fmt.read(text, start, end)

    return (
        lambda text, start, end: given(text, start, end, fmt.read_str(text, start, end)),
        lambda text, start, end: given(text, start, end, fmt.try_read_str(text, start, end)),
    )


def _judge_accept(case: Case) -> list[str]:
    assert case.text is not None
    failures = []
    for name, fmt in _formats(case):
        failures += _asked(case, f"{name}.read", fmt.read, fmt.try_read, fmt.is_valid)
        read, attempt = _str_of(fmt)
        failures += _asked(case, f"{name}.read_str", read, attempt, fmt.is_valid)
    caller = _accept_format(case, read_refusal=ANSWERING)
    failures += _asked(case, "caller.read", _caught(caller.read), None, None)
    if isinstance(case.outcome, Accepted):
        failures += _judge_accept_written(case, case.text)
    else:
        failures += _judge_refused_write(case, case.text)
    return failures


def _judge_accept_written(case: Case, text: str) -> list[str]:
    fmt = _accept_format(case)
    accept = fmt.try_read(text)
    if accept is None:
        return ["written: the text is not read"]
    canonical = str(accept)
    failures = []
    bound = (
        "MIN_LENGTH"
        if len(canonical) < fmt.min_length
        else "MAX_LENGTH"
        if len(canonical) > fmt.max_length
        else None
    )
    try:
        written: object = fmt.write(accept)
    except AcceptConstraintError as error:
        written = error.constraint if error.count == len(canonical) else ("count", error.count)
    if written != (canonical if bound is None else bound):
        failures.append(f"written: write: {written!a}")
    if fmt.is_writable(accept) is not (bound is None):
        failures.append(f"written: is_writable is not {bound is None}")
    failures += judge_written_length(accept, canonical)
    if bound is not None:
        handing = _accept_format(case, write_refusal=HANDING)
        try:
            handing.write(accept)
            failures.append("written: the caller's refusal wrote a field the format refuses")
        except Answered as answered:
            wanted = (handing, bound, len(canonical), handing.min_length)
            if bound == "MAX_LENGTH":
                wanted = (handing, bound, len(canonical), handing.max_length)
            if answered.handed != wanted:
                failures.append(f"written: the caller's refusal was handed {answered.handed}")
    again = WIDE.try_read(canonical)
    if again != accept or hash(again) != hash(accept):
        failures.append(f"again: the written text is read as {again!r}")
    try:
        given: object = fmt.write_str(text)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        given = error
    if given != text or not fmt.is_writable_str(text):
        failures.append(f"given: write_str: {given!a}, and not the text")
    return failures


def _judge_refused_write(case: Case, text: str) -> list[str]:
    """A text the case refuses is refused by the write of it as given, as its read refuses it."""
    fmt = _accept_format(case)
    wanted = _expected(case, 0)
    failures = []
    answer = _answer(lambda t, s, e: fmt.write_str(t), text, 0, len(text))
    if answer != wanted:
        failures.append(f"write: write_str: {answer}, and not {wanted}")
    if fmt.is_writable_str(text):
        failures.append("write: is_writable_str answers True")
    handing = _accept_format(case, write_refusal=HANDING)
    try:
        handing.write_str(text)
        failures.append("write: the caller's refusal wrote a text the case refuses")
    except Answered as answered:
        handed = answered.handed
        if answered.answer != wanted:
            failures.append(f"write: the caller's refusal answered {answered.answer}")
        if wanted[0] == "broken":
            bound = fmt.min_length if wanted[1] == "MIN_LENGTH" else fmt.max_length
            if handed != (handing, wanted[1], len(text), bound):
                failures.append(f"write: the caller's refusal of a length was handed {handed}")
        elif handed[0] is not text or handed[1] is not handing:
            failures.append("write: the caller's refusal was not handed the text and the format")
    return failures


def _judge_text(case: Case) -> list[str]:
    assert case.text is not None
    assert isinstance(case.outcome, Accepted)
    accept = AcceptFormat.STANDARD.try_read(case.text)
    if accept is None:
        return ["read: the field is not read"]
    failures = []
    if str(accept) != case.outcome.value:
        failures.append(f"written: {str(accept)!a}, and not {case.outcome.value!a}")
    try:
        written: object = WIDE.write(accept)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        written = error
    if written != case.outcome.value:
        failures.append(f"written: write: {written!a}, and not {case.outcome.value!a}")
    # The case's canonical text is the one the write counts.
    failures += judge_written_length(accept, case.outcome.value)
    if WIDE.try_read(str(accept)) != accept:
        failures.append("again: the canonical text is read to other ranges")
    return failures


def _judge_weight(case: Case) -> list[str]:
    assert isinstance(case.value, dict)
    assert isinstance(case.outcome, Written)
    accept = AcceptFormat.STANDARD.try_read(case.value["accept"])
    media_type = MediaTypeFormat.STANDARD.try_read(case.value["media_type"])
    if accept is None or media_type is None:
        return ["written: the field or the media type is not read"]
    weight = accept.weight(media_type)
    if type(weight) is not int or str(weight) != case.outcome.text:
        return [f"written: weight: {weight!r}, and not {case.outcome.text}"]
    return []
