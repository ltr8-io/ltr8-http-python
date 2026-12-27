"""
The project's conformance suite, the hub's ``conformance/cases/`` at the commit ``SUITE_PIN`` names,
which ``scripts/fetch-suite.sh`` brings into ``.suite/``.

``run_suite`` asks every case of a suite of the library and reports what it asked and what failed.
The test of the real suite and the tests that plant a wrong answer both go through it. A suite that
is not fetched, or is of another commit, fails. ``LTR8_HUB_HTTP`` names a checkout of the hub to
read in place of ``.suite/``, so that a change of the suite is tried before the pin moves, and a
copy with wrong answers planted in it is shown to fail.
"""

import ast
import os
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from ltr8.http import (
    MediaType,
    MediaTypeConstraintError,
    MediaTypeFormat,
    MediaTypeSyntaxError,
    is_media_type_name,
)
from tests import LONE, STANDARD
from tests.suite_reader import (
    Accepted,
    Broken,
    Case,
    Family,
    Format,
    NoParser,
    Refused,
    Shape,
    read_suite,
)

ROOT = Path(__file__).resolve().parent.parent

# The cases of each file at the commit pinned, from the hub's table of the families, so that a
# moved pin shows what it brings.
FAMILIES = {
    "beyond-ascii.json": 169,
    "choice-canonical-text.json": 32,
    "choice-length-limit.json": 97,
    "choice-obs-text.json": 64,
    "first-fault.json": 39,
    "host-patterns.json": 75,
    "media-ranges.json": 24,
    "module-tables.json": 49,
    "names.json": 543,
    "no-utf8.json": 274,
    "options.json": 187,
    "parameters.json": 636,
    "quoted.json": 280,
    "restricted-names.json": 326,
    "rfc-examples.json": 64,
    "sampled.json": 300,
}
TOTAL = 3_159
SKIPPED = 310
# What the hub's README lists under The capabilities, by the number of cases that mark each.
CAPABILITIES = {"octets": 310, "lone_surrogates": 7}
# The port reads a ``str`` alone, and a ``bytes`` text is a ``TypeError``: it lacks ``octets``, and
# skips the cases of octets. A ``str`` holds a lone surrogate, so it asks those.
DECLARED: frozenset[str] = frozenset({"octets"})
# The cases that state an option below 0, which an unsigned integer could not hold. This port holds
# them, and refuses each.
BELOW_ZERO = 2
# The cases of the media type that are accepted and run, each asked the writer.
ACCEPTED = 1_113
FORMATS_OF_THE_SUITE = {"media-type": 2_806, "restricted-name": 353}

# What the hub's README says of the formats.

_LARGEST = 2**53 - 1
_REASONS = {
    "NO_SLASH": False,
    "MEDIA_RANGE": True,
    "TYPE_LENGTH": True,
    "TYPE_CHARACTER": True,
    "SUBTYPE_LENGTH": True,
    "SUBTYPE_CHARACTER": True,
    "TRAILING_WHITESPACE": True,
    "SEPARATOR": True,
    "PARAMETER_NAME": True,
    "UNCLOSED_QUOTE": True,
    "QUOTED_PAIR": True,
    "QUOTED_CHARACTER": True,
    "NO_VALUE": True,
    "DUPLICATE_PARAMETER": True,
}
VALUE_OPTIONS = ("allow_parameters", "types", "suffixes")


def _is_int(value: Any) -> bool:
    return type(value) is int and abs(value) <= _LARGEST


def _is_text(value: Any) -> bool:
    # A text value is a string, or the code points of one that holds a lone surrogate.
    if isinstance(value, str):
        return not any(0xD800 <= ord(c) < 0xE000 for c in value)
    return (
        isinstance(value, list)
        and all(type(c) is int and 0 <= c <= 0x10FFFF for c in value)
        and any(0xD800 <= c < 0xE000 for c in value)
    )


def _is_names(value: Any) -> bool:
    return isinstance(value, list) and all(map(_is_text, value))


def _is_media_type(value: Any) -> bool:
    if not isinstance(value, dict) or not {"type", "subtype", "parameters"} <= value.keys():
        return False
    if value.keys() - {"type", "subtype", "parameters", "suffix"}:
        return False
    parameters = value["parameters"]
    return (
        all(_is_text(value[key]) and isinstance(value[key], str) for key in ("type", "subtype"))
        and ("suffix" not in value or isinstance(value["suffix"], str))
        and isinstance(parameters, dict)
        and all(isinstance(k, str) and isinstance(v, str) for k, v in parameters.items())
    )


_OPTIONS: dict[str, Shape] = {
    "min_length": _is_int,
    "max_length": _is_int,
    "allow_parameters": lambda value: type(value) is bool,
    "types": _is_names,
    "suffixes": _is_names,
}

FORMATS = {
    "media-type": Format(
        _is_media_type,
        _OPTIONS,
        _REASONS,
        frozenset(_OPTIONS),
        frozenset({"max_length"}),
        writes=True,
    ),
    "restricted-name": Format(lambda value: type(value) is bool),
}

# What the library answers, as the suite states it.

Read = Callable[..., Any]


def _text(value: Any) -> str:
    return "".join(map(chr, value)) if isinstance(value, list) else str(value)


def options_of(case: Case, *, without: tuple[str, ...] = ()) -> dict[str, Any]:
    """The options of the case as the library takes them: a name is a ``str``."""
    made: dict[str, Any] = {}
    for name, option in case.options.items():
        if name not in without:
            made[name] = [_text(each) for each in option] if isinstance(option, list) else option
    return made


def _format(case: Case, **changes: Any) -> MediaTypeFormat:
    """The format of the case's options, with those given changed."""
    return MediaTypeFormat(**options_of(case), **changes)


class Answered(Exception):
    """What the caller's refusal answers: what it was handed, held to the case as a refusal is."""

    def __init__(self, answer: tuple[object, ...], handed: tuple[object, ...]) -> None:
        super().__init__(answer)
        self.answer = answer
        self.handed = handed


class _Answering:
    """A read refusal of the caller's, which answers what it is handed as an exception."""

    def syntax(self, *handed: Any) -> Exception:
        return Answered(("refused", handed[4], handed[5]), handed)

    def length(self, *handed: Any) -> Exception:
        return Answered(("broken", handed[4]), handed)

    def constraint(self, *handed: Any) -> Exception:
        return Answered(("broken", handed[4]), handed)


ANSWERING = _Answering()


def _reads(case: Case) -> Iterator[tuple[str, Read, Read, Read]]:
    """
    Each read the library has for the case's format, made with its options: its name, the read that
    raises, the one that answers None, and the one that answers whether. A case that sets no option
    is asked of the format of no option and of one made with none. Each format is asked through
    every read it has: to a media type, through a value function, and of the text as given, each of
    the last two made to answer a media type so that one judgement holds them all. The format made
    with the caller's refusal is asked too, which answers what it was handed.
    """
    made = [("format", _format(case))]
    if not case.options:
        made.insert(0, ("standard", STANDARD))
    for name, fmt in made:
        yield f"{name}.read", fmt.read, fmt.try_read, fmt.is_valid
        yield f"{name}.read_value", *_through_value(fmt)
        yield f"{name}.read_str", *_through_str(fmt)
    caller = _format(case, read_refusal=ANSWERING)
    yield "caller.read", *_handed(caller)


def _parts(text: str, pos: int, endpos: int, slash: int, subtype_end: int) -> tuple[int, ...]:
    return (pos, endpos, slash, subtype_end)


_SUBTYPE_END = re.compile("[; \t]")


def _through_value(fmt: MediaTypeFormat) -> tuple[Read, Read, Read]:
    """The read through a value function, whose parts are held to where the media type's stand."""

    def made(text: str, pos: int, endpos: int, parts: tuple[int, ...] | None) -> MediaType | None:
        if parts is None:
            return None
        slash = text.find("/", pos, endpos)
        end = _SUBTYPE_END.search(text, slash + 1, endpos)
        if parts != (pos, endpos, slash, endpos if end is None else end.start()):
            raise AssertionError(f"the value function was handed {parts}")
        return WIDE.read(text, pos, endpos)

    def read(text: str, pos: int, endpos: int) -> MediaType | None:
        return made(text, pos, endpos, fmt.read_value(text, _parts, pos, endpos))

    def attempt(text: str, pos: int, endpos: int) -> MediaType | None:
        return made(text, pos, endpos, fmt.try_read_value(text, _parts, pos, endpos))

    return read, attempt, fmt.is_valid


def _through_str(fmt: MediaTypeFormat) -> tuple[Read, Read, Read]:
    """The read of the text as given, which answers the range read, as a ``str``."""

    def given(text: str, pos: int, endpos: int, read: str | None) -> MediaType | None:
        if read is None:
            return None
        if read != text[pos:endpos] or type(read) is not str:
            raise AssertionError(f"read_str answered {read!a}, and not the text as given")
        return fmt.read(text, pos, endpos)

    def read(text: str, pos: int, endpos: int) -> MediaType | None:
        return given(text, pos, endpos, fmt.read_str(text, pos, endpos))

    def attempt(text: str, pos: int, endpos: int) -> MediaType | None:
        return given(text, pos, endpos, fmt.try_read_str(text, pos, endpos))

    return read, attempt, fmt.is_valid


def _handed(fmt: MediaTypeFormat) -> tuple[Read, Read, Read]:
    """The read of a format of the caller's refusal, which is handed the very text and the range."""

    def read(text: str, pos: int, endpos: int) -> MediaType:
        try:
            return fmt.read(text, pos, endpos)
        except Answered as answered:
            handed = answered.handed
            if handed[0] is not text or handed[1:4] != (pos, endpos, fmt):
                raise AssertionError(f"the read refusal was handed {handed[1:4]}") from None
            if answered.__context__ is not None:
                raise AssertionError("the refusal was raised in an except block") from None
            raise

    return read, fmt.try_read, fmt.is_valid


# Reads a written text again, whatever the length the case read it under.
WIDE = MediaTypeFormat(max_length=8192)

# A case is asked of its text alone, and of its text in a larger one whose characters on either side
# would change the answer if they were read, and whose length in UTF-8 is not its length.
_BEFORE = '\U000000e9/*;a="'
_AFTER = f'";b=\U0001f600{LONE}/'

# How many cases were asked the writer, for the test that counts them.
WRITTEN: Counter[str] = Counter()


def _value_of(media_type: MediaType) -> dict[str, Any]:
    value: dict[str, Any] = {
        "type": media_type.type,
        "subtype": media_type.subtype,
        "parameters": dict(media_type.parameters),
    }
    if media_type.suffix is not None:
        value["suffix"] = media_type.suffix
    return value


def judge(case: Case) -> list[str]:
    """What the library answers that the case does not state, a line for each entry point."""
    if isinstance(case.outcome, NoParser):
        try:
            _format(case)
        except ValueError:
            return []
        except Exception as error:  # whatever else is raised fails the case, and not the run
            return [f"options: the options raise {error!r}, and not a ValueError"]
        return ["options: the options make a format"]
    if case.format == "restricted-name":
        return _judge_name(case)
    if case.text is None:
        raise AssertionError(f"{case.id} has no text")
    text = case.text
    failures: list[str] = []
    wanted = _expected(case, 0)
    for name, read, attempt, valid in _reads(case):
        answer = _answer(read, text, 0, len(text))
        if answer != wanted:
            failures.append(f"read: {name}: {answer}, and not {wanted}")
        larger = _BEFORE + text + _AFTER
        start = len(_BEFORE)
        expected = _expected(case, start)
        answer = _answer(read, larger, start, start + len(text))
        if answer != expected:
            failures.append(f"range: {name} in a larger text: {answer}, and not {expected}")
        tried = _answer(attempt, text, 0, len(text), raising=False)
        if tried != (wanted if wanted[0] == "read" else ("read", None)):
            failures.append(f"try: {name}, the read that answers None: {tried}")
        if valid(text, 0, len(text)) is not (wanted[0] == "read"):
            failures.append(f"valid: is_valid of {name}: {wanted[0] != 'read'}")
    failures += _judge_value(case)
    if isinstance(case.outcome, Accepted):
        failures += _judge_accepted(case, case.outcome)
    else:
        failures += _judge_refused_write(case, text, wanted)
    return failures


def _judge_name(case: Case) -> list[str]:
    assert case.text is not None
    assert isinstance(case.outcome, Accepted)
    answer = is_media_type_name(case.text)
    if answer is not case.outcome.value:
        return [f"name: is_media_type_name is {answer!r}, and not {case.outcome.value!r}"]
    return []


class _Handing:
    """A write refusal of the caller's, which answers what it is handed as an exception."""

    def syntax(self, *handed: Any) -> Exception:
        return Answered(("refused", handed[2], handed[3]), handed)

    def length(self, *handed: Any) -> Exception:
        return Answered(("broken", handed[1]), handed)

    def constraint(self, *handed: Any) -> Exception:
        return Answered(("broken", handed[2]), handed)


HANDING = _Handing()


def _judge_value(case: Case) -> list[str]:
    """
    The write of the media type read without the options on the value, by the case's format: it
    refuses for what the case names, or writes. The library's refusal and the caller's are asked.
    """
    assert case.text is not None
    if isinstance(case.outcome, Refused) or (
        isinstance(case.outcome, Broken) and case.outcome.constraint not in VALUE_OPTIONS
    ):
        # A length is of a text, and a text that is no media type has no value to write.
        return []
    # The value is read with each option that is on it left out, and the length kept.
    reader = MediaTypeFormat(**options_of(case, without=VALUE_OPTIONS))
    value = reader.try_read(case.text)
    if value is None:
        return ["unwritten: the text is not read without the options on the value"]
    fmt = _format(case)
    wanted = case.outcome.constraint.upper() if isinstance(case.outcome, Broken) else None
    try:
        fmt.write(value)
        broken = None
    except MediaTypeConstraintError as error:
        broken = error.constraint
    failures = [] if broken == wanted else [f"unwritten: {broken!r}, and not {wanted!r}"]
    if fmt.is_writable(value) is not (wanted is None):
        failures.append(f"unwritten: is_writable answers {wanted is None}")
    if wanted is not None:
        handing = _format(case, write_refusal=HANDING)
        try:
            handing.write(value)
            failures.append("unwritten: the caller's refusal wrote a media type the case refuses")
        except Answered as answered:
            if answered.handed[:2] != (str(value), handing) or answered.answer[1] != wanted:
                failures.append(f"unwritten: the caller's refusal was handed {answered.handed}")
    return failures


def _judge_accepted(case: Case, accepted: Accepted) -> list[str]:
    WRITTEN[case.id] += 1
    assert case.text is not None
    text = case.text
    fmt = _format(case)
    media_type = fmt.try_read(text)
    if media_type is None:
        return ["written: the text is not read"]
    failures = []
    written = str(media_type)
    if written != accepted.written:
        failures.append(f"written: {written!a}, and not {accepted.written!a}")
    try:
        by_format: object = fmt.write(media_type)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        by_format = error
    if by_format != accepted.written:
        failures.append(f"written: write: {by_format!a}, and not {accepted.written!a}")
    if not fmt.is_writable(media_type):
        failures.append("written: is_writable answers False of the media type read")
    failures += _judge_written_length(case, media_type, accepted.written or "")
    # The text written is read again, under the greatest maximum, and is the same.
    reread = WIDE.try_read(accepted.written or "")
    if reread != media_type:
        failures.append(f"again: the written text is read as {reread!r}")
    elif hash(reread) != hash(media_type):
        failures.append("again: the written text is read to a value of another hash")
    if list(media_type.parameters) != sorted(media_type.parameters):
        failures.append("order: the parameters are not in ascending order of their names")
    # The text as read is written as it is given, whole and by the parts a value function is handed.
    try:
        given: object = fmt.write_str(text)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        given = error
    if given != text or not fmt.is_writable_str(text):
        failures.append(f"given: write_str: {given!a}, and not the text")
    larger = _BEFORE + text + _AFTER
    start = len(_BEFORE)
    parts = fmt.read_value(larger, _parts, start, start + len(text))
    try:
        by_parts: object = fmt.write_value(larger, *parts)
    except Exception as error:  # whatever else is raised fails the case, and not the run
        by_parts = error
    if by_parts != text or not fmt.is_writable_value(larger, *parts):
        failures.append(f"parts: write_value: {by_parts!a}, and not the text")
    return failures


# The greatest maximum a format takes.
_UPPER = 8192


def _judge_written_length(case: Case, media_type: MediaType, written: str) -> list[str]:
    """
    The write of the media type under a bound one past the length of the case's written text, on
    either side: it is refused for that length, with the written text's code points its count and
    the bound its bound, exactly, by the library's refusal and to the caller's.
    """
    size = len(written)
    kept = options_of(case, without=("min_length", "max_length"))
    bounds: list[tuple[str, dict[str, Any]]] = []
    if size > 1:
        bounds.append(("MAX_LENGTH", {"max_length": size - 1}))
    if size < _UPPER:
        bounds.append(("MIN_LENGTH", {"min_length": size + 1, "max_length": _UPPER}))
    failures = []
    for constraint, lengths in bounds:
        bound = lengths["max_length" if constraint == "MAX_LENGTH" else "min_length"]
        wanted = (constraint, bound, size)
        fmt = MediaTypeFormat(**kept, **lengths)
        try:
            fmt.write(media_type)
            answer: object = "written"
        except MediaTypeConstraintError as error:
            answer = (error.constraint, error.bound, error.count)
        if answer != wanted:
            failures.append(f"written: write under {lengths}: {answer}, and not {wanted}")
        if fmt.is_writable(media_type):
            failures.append(f"written: is_writable under {lengths} answers True")
        handing = MediaTypeFormat(**kept, **lengths, write_refusal=HANDING)
        try:
            handing.write(media_type)
            handed: object = "written"
        except Answered as answered:
            handed = answered.handed
        if handed != (handing, constraint, size, bound):
            failures.append(f"written: the caller's refusal under {lengths} was handed {handed}")
    return failures


def _judge_refused_write(case: Case, text: str, wanted: tuple[object, ...]) -> list[str]:
    """A text the case refuses is refused by the write of it as given, as its read refuses it."""
    fmt = _format(case)
    failures = []
    answer = _answer(fmt.write_str, text)
    if answer != wanted:
        failures.append(f"write: write_str: {answer}, and not {wanted}")
    if fmt.is_writable_str(text):
        failures.append("write: is_writable_str answers True")
    handing = _format(case, write_refusal=HANDING)
    try:
        handing.write_str(text)
        failures.append("write: the caller's refusal wrote a text the case refuses")
    except Answered as answered:
        handed = answered.handed
        if answered.answer != wanted:
            failures.append(f"write: the caller's refusal answered {answered.answer}")
        if wanted[1] in {"MIN_LENGTH", "MAX_LENGTH"}:
            bound = fmt.min_length if wanted[1] == "MIN_LENGTH" else fmt.max_length
            if handed != (handing, wanted[1], len(text), bound):
                failures.append(f"write: the caller's refusal of a length was handed {handed}")
        elif handed[0] is not text or handed[1] is not handing:
            failures.append("write: the caller's refusal was not handed the text and the format")
    return failures


def _expected(case: Case, start: int) -> tuple[object, ...]:
    match case.outcome:
        case Refused(reason, index):
            return ("refused", reason, None if index is None else index + start)
        case Broken(constraint):
            # The suite names the option as the port takes it, and the port names it as a reason is.
            return ("broken", constraint.upper())
        case Accepted(value):
            return ("read", _frozen(value))
    raise AssertionError(f"{case.id} states no answer to a read")


def _frozen(value: Mapping[str, Any]) -> tuple[object, ...]:
    return (
        value["type"],
        value["subtype"],
        tuple(value["parameters"].items()),
        value.get("suffix"),
    )


def _answer(  # noqa: PLR0911 -- an answer for each kind of thing a read can give
    read: Read, text: str, *span: int, raising: bool = True
) -> tuple[object, ...]:
    try:
        answer = read(text, *span)
    except MediaTypeSyntaxError as error:
        return ("refused", error.reason, error.index)
    except MediaTypeConstraintError as error:
        # A length refusal holds the count beside the bound: the code points of what was read.
        if error.constraint in ("MIN_LENGTH", "MAX_LENGTH"):
            counted = len(text[slice(*span)]) if span else len(text)
            if error.count != counted:
                return ("raised", f"a count of {error.count}, and not {counted}")
        elif error.count is not None:
            return ("raised", f"a count of {error.count} on {error.constraint}")
        return ("broken", error.constraint)
    except Answered as answered:
        return answered.answer
    except Exception as error:  # whatever else is raised fails the case, and not the run
        return ("raised", repr(error))
    if answer is None and not raising:
        return ("read", None)
    if isinstance(answer, bool):
        return ("read", None) if not answer else ("valid",)
    if type(answer) is str:
        return ("written",)
    if type(answer) is not MediaType:
        return ("raised", f"{type(answer).__name__} is no MediaType")
    return ("read", _frozen(_value_of(answer)))


# The suite, run once.


@dataclass
class Report:
    """What ``run_suite`` asked of a suite, and what it found."""

    files: int = 0
    cases: int = 0
    run: int = 0
    skipped: Counter[str] = field(default_factory=Counter)
    # The failures of each case that failed, by its id, and the faults of the suite.
    failed: dict[str, list[str]] = field(default_factory=dict)
    faults: list[str] = field(default_factory=list)
    by_file: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> int:
        return self.run - len(self.failed)


def run_suite(suite: Mapping[str, Family], declared: frozenset[str] = DECLARED) -> Report:
    """Asks every case of the suite that is not skipped, and reports. It raises nothing."""
    report = Report()
    for name, family in suite.items():
        report.faults += [f"{name or 'suite'}: {fault}" for fault in family.faults]
        if name:
            report.files += 1
            report.by_file[name] = len(family.cases)
        for case in family.cases:
            report.cases += 1
            marks = case.capabilities & declared
            if marks:
                report.skipped.update(marks)
                continue
            report.run += 1
            failures = _judge_case(case)
            if failures:
                report.failed[case.id] = failures
    return report


def _judge_case(case: Case) -> list[str]:
    try:
        return judge(case)
    except Exception as error:  # a case that raises fails, and the others are asked
        return [f"raised {error!r}"]


def load_suite(root: Path) -> dict[str, Family]:
    """The suite of the checkout at ``root``: fetched, and fetched at the commit it pins."""
    other = os.environ.get("LTR8_HUB_HTTP")
    if other is not None:
        return read_suite(Path(other) / "conformance" / "cases", FORMATS)
    fetched = root / ".suite" / "PIN"
    pin = (root / "SUITE_PIN").read_text(encoding="ascii")
    if not fetched.is_file() or fetched.read_text(encoding="ascii") != pin:
        missing = "the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
        return {"": Family(faults=[missing])}
    return read_suite(root / ".suite" / "cases", FORMATS)


@cache
def _suite() -> dict[str, Family]:
    return load_suite(ROOT)


def _cases() -> list[Case]:
    return [case for family in _suite().values() for case in family.cases]


@cache
def _report() -> Report:
    return run_suite(_suite())


@pytest.mark.parametrize("file", [*FAMILIES, ""], ids=lambda file: file or "suite")
def test_answers_every_case(file: str) -> None:
    family = _suite().get(file)
    assert family is not None, f"{file} is not in the suite"
    prefix = f"{file or 'suite'}: "
    failures = [fault for fault in _report().faults if fault.startswith(prefix)]
    for case in family.cases:
        if case.id in _report().failed:
            failures += [f"{case.id}: {failure}" for failure in _report().failed[case.id]]
    if failures:
        pytest.fail(f"{file}\n" + "\n".join(failures[:50]), pytrace=False)


def test_asks_every_case_there_is() -> None:
    report = _report()
    assert report.faults == []
    assert report.failed == {}
    assert report.by_file == FAMILIES
    assert report.files == len(FAMILIES) == 16
    assert report.cases == TOTAL == sum(FAMILIES.values())
    cases = _cases()
    assert Counter(case.format for case in cases) == FORMATS_OF_THE_SUITE
    marked = Counter(mark for case in cases for mark in case.capabilities)
    assert marked == CAPABILITIES
    assert marked.keys() >= DECLARED
    # The cases that mark a capability the port lacks are skipped, and no others.
    assert frozenset({"octets"}) == DECLARED
    assert report.skipped == Counter({"octets": SKIPPED})
    assert sum(report.skipped.values()) == SKIPPED
    assert report.run == TOTAL - SKIPPED == 2_849
    assert report.passed == report.run
    assert all("octets" in case.capabilities for case in cases if case.capabilities & DECLARED)
    # The two cases of an option below 0 are run, and each is refused, as cases and not skips.
    below = [
        case
        for case in cases
        if any(type(number) is int and number < 0 for number in case.options.values())
        and isinstance(case.outcome, NoParser)
    ]
    assert len(below) == BELOW_ZERO
    assert {case.id for case in below} == {
        "choice-length-limit.refused.1",
        "choice-length-limit.refused.2",
    }
    assert all(not case.capabilities & DECLARED for case in below)
    # The cases of a lone surrogate are run.
    run = [case for case in cases if not case.capabilities & DECLARED]
    assert sum("lone_surrogates" in case.capabilities for case in run) == 7


def test_no_test_skips_and_one_that_does_fails(pytester: pytest.Pytester) -> None:
    # A check that the suite was fetched, made a skip, would pass where the suite is not there. The
    # conftest of the tests turns a skip into a failure, and this is seen in a run of its own.
    pytester.makeconftest((Path(__file__).parent / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(
        """
        import pytest

        def test_skips():
            pytest.skip("not fetched")

        @pytest.mark.skip
        def test_is_marked():
            pass

        def test_passes():
            pass
        """
    )
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(passed=1, failed=1, errors=1)
    assert "no test of this library is" in result.stdout.str()
    # And nothing in these tests asks for a skip.
    for path in sorted(Path(__file__).parent.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        asked = {
            node.attr if isinstance(node, ast.Attribute) else node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Attribute | ast.Name)
        }
        assert not asked & {"skip", "skipif", "importorskip", "xfail"}, path.name


def test_asks_the_writer_of_every_accepted_case_of_text() -> None:
    cases = [case for case in _cases() if not case.capabilities & DECLARED]
    WRITTEN.clear()
    accepted = [
        case for case in cases if isinstance(case.outcome, Accepted) and case.format == "media-type"
    ]
    for case in accepted:
        assert isinstance(case.outcome, Accepted)
        assert _judge_accepted(case, case.outcome) == [], case.id
    assert len(WRITTEN) == len(accepted) == ACCEPTED


def test_the_pin_is_one_commit_and_the_suite_is_that_commit() -> None:
    pin = (ROOT / "SUITE_PIN").read_text(encoding="ascii")
    assert re.fullmatch("[0-9a-f]{40}\n", pin)
    if "LTR8_HUB_HTTP" not in os.environ:
        assert (ROOT / ".suite" / "PIN").read_text(encoding="ascii") == pin


def test_a_suite_that_is_not_fetched_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LTR8_HUB_HTTP", raising=False)
    pin = "0" * 40 + "\n"
    (tmp_path / "SUITE_PIN").write_text(pin, encoding="ascii")
    nothing = load_suite(tmp_path)
    report = run_suite(nothing)
    assert report.faults == [
        "suite: the suite is not fetched at the commit of SUITE_PIN: run scripts/fetch-suite.sh"
    ]
    assert report.cases == 0
    # A suite of another commit is no better than none, though its files are there.
    (tmp_path / ".suite").mkdir()
    (tmp_path / ".suite" / "PIN").write_text("1" * 40 + "\n", encoding="ascii")
    assert load_suite(tmp_path).keys() == {""}
    # A suite of no file asks nothing and has no fault of its own: what refuses it is the counts of
    # the real suite, which ``test_asks_every_case_there_is`` holds.
    assert run_suite({}).faults == []
    assert run_suite({}).cases == 0


# Wrong answers planted in the cases that the real suite holds, and asked through ``run_suite``.


def _planted(case: Case) -> Report:
    """The suite with one case changed, run as the real one is."""
    suite = {
        name: replace(family, cases=[case if c.id == case.id else c for c in family.cases])
        for name, family in _suite().items()
    }
    return run_suite(suite)


def _first_and_last(select: Callable[[Case], bool]) -> list[Case]:
    chosen = [case for case in _cases() if not case.capabilities & DECLARED and select(case)]
    assert chosen, "no case is of the kind"
    return [chosen[0], chosen[-1]]


# The checks of ``judge`` that a wrong answer fails, by what the wrong case is. A planted case
# fails exactly the checks it should, and no more or fewer: one that is gone is seen at once.
READ = frozenset({"read", "range"})
FLIPPED = READ | {"try", "valid"}
# A text the case refuses is refused by the write of it as given, as the read refuses it.
REFUSED = READ | {"write"}
Checks = frozenset[str] | tuple[frozenset[str], ...]


def _fails(case: Case, wrong: Case, checks: Checks) -> None:
    """The wrong case alone fails, in exactly the checks named, and the true one passes."""
    assert _report().failed.get(case.id) is None
    report = _planted(wrong)
    assert list(report.failed) == [case.id], (case.id, report.failed)
    failed = frozenset(line.split(":")[0] for line in report.failed[case.id])
    allowed = checks if isinstance(checks, tuple) else (checks,)
    assert failed in allowed, (case.id, sorted(failed), report.failed[case.id])


def _is(
    kind: type, fmt: str = "media-type", *, options: bool | None = None
) -> Callable[[Case], bool]:
    def select(case: Case) -> bool:
        return (
            isinstance(case.outcome, kind)
            and case.format == fmt
            and (options is None or bool(case.options) is options)
        )

    return select


def _accepted(case: Case) -> dict[str, Any]:
    assert isinstance(case.outcome, Accepted)
    stated: dict[str, Any] = case.outcome.value
    return stated


def _with(case: Case, **changes: Any) -> Case:
    """The case with its accepted value changed, and its other members as they were."""
    assert isinstance(case.outcome, Accepted)
    return replace(case, outcome=Accepted(_accepted(case) | changes, case.outcome.written))


def _without_suffix(case: Case) -> Case:
    assert isinstance(case.outcome, Accepted)
    value = {k: v for k, v in _accepted(case).items() if k != "suffix"}
    return replace(case, outcome=Accepted(value, case.outcome.written))


def _refused_for(reason: str) -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Refused) and case.outcome.reason == reason


def _broken_for(constraint: str) -> Callable[[Case], bool]:
    return lambda case: isinstance(case.outcome, Broken) and case.outcome.constraint == constraint


def test_finds_a_wrong_reason_and_a_wrong_index() -> None:
    reasons = list(_REASONS)
    seen = set()
    for case in _first_and_last(_is(Refused)):
        assert isinstance(case.outcome, Refused)
        other = reasons[(reasons.index(case.outcome.reason) + 1) % len(reasons)]
        _fails(case, replace(case, outcome=Refused(other, case.outcome.index)), REFUSED)
        index = case.outcome.index
        _fails(case, replace(case, outcome=Refused(case.outcome.reason, (index or 0) + 1)), REFUSED)
        if index:
            _fails(case, replace(case, outcome=Refused(case.outcome.reason, index - 1)), REFUSED)
        seen.add(case.outcome.reason)
    # Each reason, the first and the last case of it, with an index, and without for the one.
    for reason in reasons:
        for case in _first_and_last(_refused_for(reason)):
            assert isinstance(case.outcome, Refused)
            assert (case.outcome.index is None) is (reason == "NO_SLASH")
            index = case.outcome.index
            _fails(case, replace(case, outcome=Refused(reason, (index or 0) + 1)), REFUSED)
            other = reasons[(reasons.index(reason) + 1) % len(reasons)]
            _fails(case, replace(case, outcome=Refused(other, index)), REFUSED)


def test_finds_a_refusal_that_is_a_read_and_a_read_that_is_a_refusal() -> None:
    for case in _first_and_last(_is(Refused, options=False)):
        value = {"type": "a", "subtype": "b", "parameters": {}}
        wrong = replace(case, outcome=Accepted(value, "a/b"))
        _fails(case, wrong, FLIPPED | {"unwritten", "written"})
    for case in _first_and_last(_is(Accepted)):
        _fails(case, replace(case, outcome=Refused("NO_SLASH", None)), FLIPPED | {"write"})


def test_finds_each_member_of_a_value_wrong() -> None:
    plain = _first_and_last(_is(Accepted))
    many = _first_and_last(lambda c: _is(Accepted)(c) and len(_accepted(c)["parameters"]) >= 2)
    suffixed = _first_and_last(lambda c: _is(Accepted)(c) and "suffix" in _accepted(c))
    bare = _first_and_last(lambda c: _is(Accepted)(c) and "suffix" not in _accepted(c))
    for case in [*plain, *many]:
        stated = _accepted(case)
        parameters = list(stated["parameters"].items())
        wrong: list[dict[str, Any]] = [
            {"type": stated["type"] + "x"},
            {"subtype": stated["subtype"] + "x"},
            {"parameters": {**stated["parameters"], "zz": "1"}},
        ]
        if parameters:
            first, last = parameters[0], parameters[-1]
            wrong += [
                {"parameters": dict(parameters[1:])},
                {"parameters": dict(parameters[:-1])},
                {"parameters": {**stated["parameters"], first[0]: first[1] + "x"}},
                {"parameters": {**stated["parameters"], last[0]: last[1] + "x"}},
                {"parameters": {**dict(parameters[:-1]), last[0] + "x": last[1]}},
            ]
        if len(parameters) >= 2:
            wrong += [{"parameters": dict(reversed(parameters))}]
        for changes in wrong:
            _fails(case, _with(case, **changes), READ | {"try"})
    for case in suffixed:
        stated = _accepted(case)
        _fails(case, _with(case, suffix=stated["suffix"] + "x"), READ | {"try"})
        if stated["suffix"]:
            _fails(case, _with(case, suffix=""), READ | {"try"})
        _fails(case, _without_suffix(case), READ | {"try"})
    for case in bare:
        _fails(case, _with(case, suffix="json"), READ | {"try"})
        _fails(case, _with(case, suffix=""), READ | {"try"})
    # A suffix that is empty is not absent: the subtype ends in ``+``.
    empty = [c for c in _cases() if _is(Accepted)(c) and _accepted(c).get("suffix") == ""]
    assert empty
    for case in empty[:1] + empty[-1:]:
        _fails(case, _without_suffix(case), READ | {"try"})


def test_finds_a_wrong_written_text() -> None:
    for case in _first_and_last(_is(Accepted)):
        assert isinstance(case.outcome, Accepted)
        for written in ((case.outcome.written or "") + "a", "", "/", "x/y;"):
            if written == case.outcome.written:
                continue
            wrong = replace(case, outcome=Accepted(case.outcome.value, written))
            _fails(case, wrong, frozenset({"again", "written"}))
    # A spelling that the library reads as the same value is another text, and is found by it alone.
    for case in _first_and_last(_is(Accepted, options=False)):
        assert isinstance(case.outcome, Accepted)
        written = (case.outcome.written or "").upper()
        if written != case.outcome.written:
            wrong = replace(case, outcome=Accepted(case.outcome.value, written))
            _fails(case, wrong, (frozenset({"written"}), frozenset({"again", "written"})))


def test_finds_a_wrong_constraint() -> None:
    names = list(_OPTIONS_BY_NAME)
    for case in _first_and_last(_is(Broken)):
        assert isinstance(case.outcome, Broken)
        other = names[(names.index(case.outcome.constraint) + 1) % len(names)]
        _fails(case, replace(case, outcome=Broken(other)), (REFUSED, REFUSED | {"unwritten"}))
        _fails(
            case,
            replace(case, outcome=Accepted({"type": "a", "subtype": "b", "parameters": {}}, "a/b")),
            FLIPPED | {"unwritten", "written"},
        )
    for constraint in names:
        for case in _first_and_last(_broken_for(constraint)):
            other = names[(names.index(constraint) + 1) % len(names)]
            _fails(case, replace(case, outcome=Broken(other)), (REFUSED, REFUSED | {"unwritten"}))
    # A read that is a refusal of the options, in place of one that is read.
    for case in _first_and_last(_is(Accepted, options=True)):
        # A length is of the text, and no value is judged for it.
        _fails(case, replace(case, outcome=Broken("max_length")), FLIPPED | {"write"})


_OPTIONS_BY_NAME = dict.fromkeys(("min_length", "max_length", *VALUE_OPTIONS))


def test_finds_a_wrong_answer_about_a_name() -> None:
    for case in _first_and_last(_is(Accepted, "restricted-name")):
        assert isinstance(case.outcome, Accepted)
        _fails(
            case, replace(case, outcome=Accepted(not case.outcome.value, None)), frozenset({"name"})
        )
    for wanted in (True, False):
        for case in _first_and_last(_name_is(wanted)):
            _fails(case, replace(case, outcome=Accepted(not wanted, None)), frozenset({"name"}))


def _name_is(wanted: bool) -> Callable[[Case], bool]:
    return lambda case: (
        _is(Accepted, "restricted-name")(case)
        and isinstance(case.outcome, Accepted)
        and case.outcome.value is wanted
    )


def _makes_a_format(options: dict[str, Any]) -> bool:
    try:
        MediaTypeFormat(**options_of(replace(_cases()[0], options=options)))
    except ValueError:
        return False
    return True


def _other_options(name: str, options: dict[str, Any]) -> list[dict[str, Any]]:
    """The options with one of them changed, removed or added, each a plant."""
    held = {k: v for k, v in options.items() if k != name}
    if name == "min_length":
        values: list[Any] = [0, 1, 5, 40, 1024, 8192]
    elif name == "max_length":
        values = [1, 2, 8, 20, 100, 1024, 8192]
    elif name == "allow_parameters":
        values = [False, True]
    else:
        current = options.get(name, [])
        values = [["zz"], ["text"], ["json"], [*current, "zz"]]
        if len(current) >= 2:
            values += [current[:-1], current[1:], [*current[:-1], "zz"], [*current[:-1], "x"]]
    return [held, *({**held, name: value} for value in values)]


def test_finds_a_wrong_option() -> None:
    # The options a case states are what the format is made of: others make another answer. A plant
    # is taken where the library, asked as the case asks, answers otherwise than the case.
    for name in _OPTIONS_BY_NAME:
        for kind in (Accepted, Broken, Refused, NoParser):
            plants = []
            for case in _cases():
                if case.capabilities & DECLARED or not _is(kind, options=True)(case):
                    continue
                if name not in case.options and kind is not Accepted:
                    continue
                for chosen in _other_options(name, dict(case.options)):
                    planted = replace(case, options=chosen)
                    if chosen == case.options:
                        continue
                    if isinstance(case.outcome, NoParser) is not (not _makes_a_format(chosen)):
                        pass
                    if (
                        chosen
                        and (isinstance(case.outcome, NoParser) or _makes_a_format(chosen))
                        and judge(planted)
                    ):
                        plants.append((case, planted))
                        break
            if kind is Refused and name in ("min_length", *VALUE_OPTIONS):
                # A text refused for its syntax is refused whatever the options are.
                continue
            if kind is NoParser and not any(
                name in c.options for c in _cases() if isinstance(c.outcome, NoParser)
            ):
                # No case of options that admit nothing states this option.
                assert name == "allow_parameters"
                continue
            assert plants, (name, kind)
            for case, planted in [plants[0], plants[-1]]:
                failed = _prefixes(judge(planted))
                _fails(case, planted, failed)
                # Whatever it fails is the read, the options or the writes they judge.
                assert failed <= FLIPPED | {"unwritten", "write", "written", "again", "options"}


def _prefixes(failures: list[str]) -> frozenset[str]:
    return frozenset(line.split(":")[0] for line in failures)


def _lists_two(name: str) -> Callable[[Case], bool]:
    return lambda case: _is(Accepted, options=True)(case) and len(case.options.get(name, [])) >= 2


def test_finds_each_option_of_a_list_wrong_at_its_last_name() -> None:
    for name in ("types", "suffixes"):
        for case in _first_and_last(_lists_two(name)):
            names = list(case.options[name])
            planted = replace(case, options={**case.options, name: [*names[:-1], "zz"]})
            if judge(planted):
                _fails(case, planted, _prefixes(judge(planted)))
        # The last of a list decides: where it is the one that admits, changing it refuses.
        decided = []
        for case in _cases():
            if case.capabilities & DECLARED or not _is(Accepted, options=True)(case):
                continue
            names = list(case.options.get(name, []))
            if len(names) >= 2:
                planted = replace(case, options={**case.options, name: [*names[:-1], "zz"]})
                if judge(planted):
                    decided.append((case, planted))
        assert decided, name
        for case, planted in [decided[0], decided[-1]]:
            _fails(case, planted, _prefixes(judge(planted)))


def test_finds_options_that_admit_something_and_a_format_that_is_made_of_none() -> None:
    for case in _first_and_last(_is(NoParser)):
        _fails(case, replace(case, options={"max_length": 12}), frozenset({"options"}))
        _fails(case, replace(case, options={"min_length": 0}), frozenset({"options"}))
        _fails(case, replace(case, options={"types": ["text"]}), frozenset({"options"}))
    # Each rule of the options that admit nothing, and an option below 0.
    below = [
        case for case in _cases() if any(type(n) is int and n < 0 for n in case.options.values())
    ]
    assert len(below) == BELOW_ZERO
    for case in below:
        _fails(case, replace(case, options={"max_length": 1}), frozenset({"options"}))
    for key in ("types", "suffixes"):
        empties = [
            c for c in _cases() if isinstance(c.outcome, NoParser) and c.options.get(key) == []
        ]
        assert empties, key
        _fails(empties[0], replace(empties[0], options={key: ["x"]}), frozenset({"options"}))


def test_finds_a_library_that_is_wrong_in_the_checks_that_no_planted_case_reaches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # What a media type answers of its parts is wrong in the library and not in a case, so it is
    # asked of a library that is wrong, through the function that runs the suite.
    cases = _first_and_last(
        lambda c: _is(Accepted)(c) and len(_accepted(c)["parameters"]) >= 1 and not c.options
    )
    assert cases[0].id != cases[1].id
    wrong: dict[str, tuple[Any, frozenset[str]]] = {
        "__str__": (lambda self: "", frozenset({"written"})),
        "__eq__": (lambda self, other: False, frozenset({"again"})),
    }
    for case in cases:
        assert isinstance(case.outcome, Accepted)
        assert _judge_accepted(case, case.outcome) == []
        for name, (value, expected) in wrong.items():
            with monkeypatch.context() as patch:
                patch.setattr(MediaType, name, value)
                failed = _prefixes(_judge_accepted(case, case.outcome))
            assert failed >= expected, (case.id, name, failed)
    writes: dict[str, tuple[Any, frozenset[str]]] = {
        "write": (lambda self, media_type: "", frozenset({"written"})),
        "is_writable": (lambda self, media_type: False, frozenset({"written"})),
        "write_str": (lambda self, text: "", frozenset({"given"})),
        "is_writable_str": (lambda self, text: False, frozenset({"given"})),
        "write_value": (lambda self, *parts: "", frozenset({"parts"})),
        "is_writable_value": (lambda self, *parts: False, frozenset({"parts"})),
    }
    for case in cases:
        assert isinstance(case.outcome, Accepted)
        for name, (value, expected) in writes.items():
            with monkeypatch.context() as patch:
                patch.setattr(MediaTypeFormat, name, value)
                failed = _prefixes(_judge_accepted(case, case.outcome))
            assert failed == expected, (case.id, name, failed)
    with monkeypatch.context() as patch:
        patch.setattr(MediaTypeFormat, "is_writable", lambda self, value: False)
        assert _prefixes(_judge_value(cases[0])) == {"unwritten"}


_WRONG_COUNTS: dict[str, Callable[[int], int]] = {
    "a count one more": lambda count: count + 1,
    "a count one less": lambda count: count - 1,
}


def _plant_count(monkeypatch: pytest.MonkeyPatch, side: str, change: Callable[[int], int]) -> None:
    """The library's own refusal of a length, of a read or of a write, handed the count that
    ``change`` makes of the right one: a wrong answer planted in the library, which the runner must
    see."""
    refusal = type(getattr(MediaTypeFormat, f"DEFAULT_{side}_REFUSAL"))
    right = refusal.length

    def length(self: Any, *handed: Any) -> Exception:
        *before, count, bound = handed
        return right(self, *before, change(count), bound)  # type: ignore[no-any-return]

    monkeypatch.setattr(refusal, "length", length)


@pytest.mark.parametrize("wrong", _WRONG_COUNTS)
def test_finds_a_wrong_count_of_a_length_read_and_written(
    wrong: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each true case passes before the plant, and the report is made before it.
    report = _report()
    refused = [
        case for name in ("min_length", "max_length") for case in _first_and_last(_broken_for(name))
    ]
    accepted = _first_and_last(_is(Accepted))
    assert all(report.failed.get(case.id) is None for case in refused + accepted)
    with monkeypatch.context() as planted:
        _plant_count(planted, "READ", _WRONG_COUNTS[wrong])
        for case in refused:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == READ, (wrong, case.id, failed)
        # A write is not judged by the read's refusal.
        for case in accepted:
            assert run_suite({"planted.json": Family(cases=[case])}).failed == {}
    with monkeypatch.context() as planted:
        _plant_count(planted, "WRITE", _WRONG_COUNTS[wrong])
        # A text refused for its length is refused so by its write as given, with the same count.
        for case in refused:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == {"write"}, (wrong, case.id, failed)
            assert all("write_str" in line for line in failed[case.id]), (wrong, case.id)
        # The media type read is refused for a length of its written text, with that text's count.
        for case in accepted:
            failed = run_suite({"planted.json": Family(cases=[case])}).failed
            assert _prefixes(failed.get(case.id, [])) == {"written"}, (wrong, case.id, failed)
            assert all("write under" in line for line in failed[case.id]), (wrong, case.id)


def test_a_wrong_answer_in_a_copy_of_the_whole_suite_fails_each_file() -> None:
    suite = _suite()
    for name in FAMILIES:
        run = [c for c in suite[name].cases if not c.capabilities & DECLARED]
        if not run:
            # Every case of the file is of octets, which this port lacks.
            assert name == "no-utf8.json"
            continue
        case = run[-1]
        wrong = _wrong(case)
        changed = {
            file: replace(family, cases=[wrong if c.id == case.id else c for c in family.cases])
            for file, family in suite.items()
        }
        assert list(run_suite(changed).failed) == [case.id], name


def _wrong(case: Case) -> Case:
    match case.outcome:
        case Refused(reason, index):
            return replace(case, outcome=Refused(reason, 0 if index is None else index + 1))
        case Broken(constraint):
            return replace(
                case, outcome=Broken("min_length" if constraint == "max_length" else "max_length")
            )
        case NoParser():
            return replace(case, options={})
        case Accepted(value, written):
            if case.format == "restricted-name":
                return replace(case, outcome=Accepted(not value, written))
            return replace(case, outcome=Accepted(value | {"type": value["type"] + "x"}, written))
    raise AssertionError("an outcome")
