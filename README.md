# ltr8-http-python

`ltr8-http` reads the media type of an HTTP field, as [RFC
9110](https://www.rfc-editor.org/rfc/rfc9110) section 8.3.1 writes it, with the names of [RFC
6838](https://www.rfc-editor.org/rfc/rfc6838) section 4.2 and the structured syntax suffixes of
[RFC 6839](https://www.rfc-editor.org/rfc/rfc6839). It reads a text strictly, says why and where it
refuses one, and writes a media type as one canonical text. It reads no other field: a quality
value, a list of media ranges and the rest of an `Accept` field are not here.

The standard library has no type that holds a media type exactly, so the value is a small immutable
type of this library's own, `MediaType`. The text is a `str`. No read takes `bytes`.

It is the Python port of the ltr8-http project, whose hub is
[ltr8-io/ltr8-http](https://github.com/ltr8-io/ltr8-http). Every port reads and refuses alike, by
the project's conformance suite. The documentation of the ltr8 libraries is published at
https://ltr8.io.

## Requirements

- Python 3.11 or later.
- No dependencies: the library imports nothing outside the standard library.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

Nothing is released yet, so there is no package to install. It is imported as `ltr8.http`, and
`ltr8` is a namespace package that other ltr8 libraries share. Import its names from `ltr8.http`,
as `from ltr8.http import MediaType`: `from ltr8 import http` names a module of the same name as the
standard library's.

## A first look

```python
from ltr8.http import MediaType

media_type = MediaType.parse('Text/HTML; Charset="UTF-8"; Format=flowed')
media_type.type  # 'text'
media_type.subtype  # 'html'
dict(media_type.parameters)  # {'charset': 'utf-8', 'format': 'flowed'}
media_type.parameter("FORMAT")  # 'flowed'
str(media_type)  # 'text/html;charset=utf-8;format=flowed'
MediaType.parse("image/svg+xml").suffix  # 'xml'
MediaType.parse("text/plain") == MediaType.parse("TEXT/Plain;")  # True
```

A text that is refused raises a `ValueError` that says why and where. The message holds no
character of the text:

```python
from ltr8.http import MediaTypeSyntaxError

try:
    MediaType.parse("text/plain;a=1;A=2")
except MediaTypeSyntaxError as error:
    error.reason  # 'DUPLICATE_PARAMETER'
    error.index  # 15
    str(error)  # 'the parameter at index 15 repeats the name of an earlier one'
```

Beside each read is one whose name begins `try_`, which answers `None` where it refuses, and one
that answers whether:

```python
MediaType.try_parse("text/*")  # None
MediaType.is_valid("text/plain;")  # True
```

A parser takes options. They are all by keyword, and each is unset where it is `None`:

```python
from ltr8.http import MediaTypeConstraintError, MediaTypeParser

parser = MediaTypeParser(types=["application"], suffixes=["json"], allow_parameters=False)
parser.is_valid("application/vnd.api+json")  # True
parser.is_valid("application/json;charset=utf-8")  # False
try:
    parser.parse("text/json")
except MediaTypeConstraintError as error:
    error.constraint  # 'TYPES'
parser.violation(MediaType.parse("application/xml"))  # 'SUFFIXES'
```

A part of a larger text is read where it stands, with `pos` and `endpos` as the standard library's
`re` takes them. An index counts from the start of the whole text, and nothing is copied:

```python
field = "Content-Type: text/plain;a=;b=c"
MediaType.is_valid(field, 14)  # False
MediaType.parse(field, 14, 24)  # MediaType.parse('text/plain')
```

## The public surface

| Name | What it is |
|---|---|
| `MediaType` | The value: immutable, hashable, made by a read and by nothing else. `type`, `subtype`, `parameters`, `suffix`, `parameter(name)`, `str()` |
| `MediaType.parse`, `try_parse`, `is_valid` | The reads, with the default maximum length. `try_parse` answers `None` where `parse` raises, and `is_valid` whether |
| `MediaTypeParser` | A read made with options: `max_length`, `min_length`, `allow_parameters`, `types`, `suffixes`. `parse`, `try_parse` and `is_valid` as the value's, and `violation(media_type)` |
| `is_media_type_name` | Whether a text is RFC 6838's `restricted-name`, as a type, a subtype or a suffix is |
| `MediaTypeError` | A `ValueError`, and the base of the two refusals of a text |
| `MediaTypeSyntaxError` | The text is no media type: `reason`, a `Reason`, and `index` |
| `MediaTypeConstraintError` | The length of the text or the media type read breaks an option: `constraint`, a `Constraint` |
| `Reason`, `Constraint` | The types of the strings they carry, for a caller to annotate |

The text of every read, and the one argument of `parameter`, `violation` and `is_media_type_name`,
is by place alone, so that its name is no promise. Every option is by keyword.

## Conformance

The tests read the project's conformance suite at the hub commit that `SUITE_PIN` names:
3,159 cases of 16 files. The port reads a `str` and no `bytes`, so it lacks the capability `octets`
and skips the 310 cases of octets that are no UTF-8; it holds a lone surrogate, so it runs the 7
cases of one. It runs 2,849 and skips 310. Each case is asked of the plain read, of a parser made
with its options or with none, of the read that answers `None`, of the one that answers whether, of
a range of a larger text, of the judgement of the value by the options, and of the writer. A wrong
answer planted in a copy of the cases is shown to fail the reader, in each member that a case can
state.

## The limits

A text is held to a length before any character of it is read, in octets of its UTF-8: a lone
surrogate, which UTF-8 does not encode, counts 3.

| What is read | Default maximum | Upper bound |
|---|---:|---:|
| A media type | 1,024 | 8,192 |

A `MediaTypeParser` raises the maximum with `max_length`, to the upper bound and no further. The
default admits the usual text, and a larger one is a caller's explicit choice. A text beyond the
upper bound is for a parser of one's own. `min_length` is the least, 0 where it is not set. A text
of a length the options refuse is refused for that, whatever else is wrong with it, with a
`MediaTypeConstraintError` that names the option:

```python
try:
    MediaType.parse("a/b;c=" + "d" * 1019)
except MediaTypeConstraintError as error:
    error.constraint  # 'MAX_LENGTH'
```

The length is of the text as it is written, whitespace and quoting with it. `a/` and U+00E9 are of 4
octets, and a part of a larger text is held to its own length. The options are refused, with a
`ValueError`, where `max_length` is 0 or above 8,192, where `min_length` is below 0 or above the
maximum, set or by default, and where `types` or `suffixes` is empty or names what is no
`restricted-name`. A `bool` is no length: it is a `TypeError`.

## What a read costs

Measured by `scripts/measure.py`, on one machine that was not idle, so each figure is good to about
a fifth: the best of five runs of the call alone, its answer, its reason and its index checked
before the clock starts. The memory is the most that `tracemalloc` saw allocated beyond the text
given. Python 3.11 is 3.11.18. No test of the library holds a clock.

| One read, 8,192 octets unless it says | Python 3.11 | Python 3.15 | Memory (3.11) |
| --- | ---: | ---: | ---: |
| A short media type, `text/html; charset=utf-8` | 2.8 us | 2.7 us | 1.8 KB |
| One long value | 11 us | 10 us | 10 KB |
| 8,189 empty parameters, `;` repeated | 2.9 ms | 2.7 ms | 1.8 KB |
| Names of one character and then `;` repeated | 2.8 ms | 2.7 ms | 9 KB |
| `a/b` and ` ; ` repeated | 0.97 ms | 0.94 ms | 1.8 KB |
| A quoted value of `\\` repeated, all escapes | 1.5 ms | 1.6 ms | 38 KB |
| 1,296 parameters, names of two characters, descending (6,483 octets) | 1.3 ms | 1.3 ms | 189 KB |
| 204 names of 34 characters that differ only at their end (7,551 octets) | 0.22 ms | 0.22 ms | 41 KB |
| A text of 100 million characters, refused for its length | 1.0 us | 0.9 us | 1.9 KB |

| The dearest refusal of each kind | Python 3.11 | Python 3.15 | Memory (3.11) |
| --- | ---: | ---: | ---: |
| A quoted value never closed | 10 us | 9 us | 2.5 KB |
| A quoted value, a character that it may not hold last | 10 us | 9 us | 2.5 KB |
| The same after 1,296 parameters (6,489 octets) | 1.3 ms | 1.3 ms | 95 KB |
| A name repeated after about 600 parameters, last (4,210 octets) | 0.58 ms | 0.60 ms | 47 KB |

- **The worst time is a text of empty parameters**, 0.35 us for each octet: the loop over the
  parameters takes a step for each, and each step reads a run in C. The time is linear in the
  length, and nothing a caller gives makes it more: at the greatest length it is 3 ms. A refusal
  costs what the read of the text before its fault does, and so is no dearer than a read.
- **The worst memory is 29 times the octets**, for the most parameters that the greatest length can
  hold with distinct names: each is an entry of a dictionary, of a sorted list and a string. A
  quoted value that is all escapes holds 4.6 times its octets, and a long value 1.2 times.
- **A repeated name is found by a dictionary of the names folded**, so that it costs no more than
  the length of the text, whatever order the names are in.
- **A text over the limit is not looked at.** A refusal for the length of a text of 100 million
  characters takes a microsecond and holds no copy of it. `str.isascii` is answered at once, and a
  text beyond ASCII is encoded once, within the limit, to be counted.
- **A part of a larger text is not copied.** What stands around it is neither read nor held. A
  media type read from it holds no more than its own parts, a few hundred octets for a short one.

## Rules a newcomer meets

- **The grammar is RFC 9110's, and the names RFC 6838's.** The type and the subtype are a
  `restricted-name`, 1 to 127 characters, and not a `token`: `text/a:b` is refused. The parameters
  are RFC 9110's `*( OWS ";" OWS [ parameter ] )`, so `text/plain;` and `text/plain;;a=b` are media
  types, and whitespace that ends the text, after no `;`, is refused.
- **A parameter's name is a `token`**, of any length, as RFC 9110 has it. RFC 6838 section 4.3 gives
  it the grammar of a `restricted-name`, which has no `*` for the names of RFC 2231 and RFC 8187:
  `title*` is a name here.
- **A parameter named twice is refused**, its names compared without ASCII case: RFC 6838 section
  4.3 says it is an error, and RFC 9110 is silent.
- **A media range is refused.** `text/*` and `*/*` are `Accept`'s patterns over media types, and
  `*` is no character of a `restricted-name`, so the reason is `MEDIA_RANGE`.
- **A quoted string holds no character beyond ASCII**, quoted or escaped. RFC 9110 admits `obs-text`
  there, the octets 0x80 to 0xFF, and a `str` cannot tell a field held one character an octet from
  one decoded as UTF-8. The library takes the refusal for both, as the project's suite states.
- **The value is read, not kept as written.** The type, the subtype and the names are in lower case,
  by ASCII's letters alone; a value is as written, a quoted string without its quotes and with each
  `\` escape read to the character it stands for, and the value of `charset` alone is in lower case
  (RFC 9110 section 8.3.2). The parameters are in ascending order of their names.
- **Two media types are equal where their type, subtype and parameters are.** `Text/Plain` and
  `text/plain`, and `a=b` and `a="b"`, are one value, with one hash and one canonical text.
- **The canonical text** is the type, `/`, the subtype, then each parameter in order, `;`, its name,
  `=` and its value as a token where it is a non-empty run of token characters and otherwise as a
  quoted string, with no whitespace. Which spelling is canonical is this library's choice, and the
  project's: RFC 9110 chooses none. It is never longer than the text read.
- **The suffix** is the text after the last `+` of the subtype, which is empty where the subtype
  ends in `+`, and `None` where it holds none.
- **A refusal has an index that is an `int`**, counting code points from the start of the text
  passed. The reason `NO_SLASH` names no position, and its index is -1, so that a caller who prints
  or compares an index tests no `None`.
- **A `MediaTypeConstraintError` holds neither the text nor the media type.** It names the option.
  A caller who wants the media type that an option refused reads the text with a parser that has
  no option on the media type, and asks `parser.violation(media_type)` which option it breaks.
- **The options on the media type are judged after the text is read**, in the order
  `allow_parameters`, `types`, `suffixes`, and a text that is no media type is refused for that
  first. A list is a set: a name twice admits what it would once. `suffixes=["json"]` admits the
  subtype `json` and any that ends in `+json`.
- **A `str` subclass is read as the `str` it is.** Its own methods are not run, and the value holds
  plain strings.
- **A text that is not a `str`** is a `TypeError`, also from a read whose name begins `try_`. A
  `bytes` is not read.

## Why the standard library's answers differ

`email.headerregistry`, which reads a `Content-Type`, takes what RFC 9110 and RFC 6838 refuse and
refuses or notes as faulty what they admit. Each claim is run by `tests/test_host.py`, on every
Python of the build:

- It takes a character beyond ASCII in a name, a media range (`*/*`), a name of more than 127
  characters, a name repeated and whitespace at the end, and it reads `text /plain` as `text/plain`
  and a text with no `/` as `text/plain`.
- It notes a defect on an empty parameter, `text/html;;a=b`, which RFC 9110 admits.
- It leaves the value of `charset` as written, and gives no reason or index for a refusal.

A hand-written reader reaches for `\d`, `str.isalnum`, `re.IGNORECASE`, `str.lower`, `str.strip()`
and `$`. Each takes more than the RFCs do: U+0661 is a digit, the Kelvin sign U+212A lowers to
`k`, `\xa0` and `\x0b` are whitespace, and `$` matches before a line feed that ends the text. The
library judges a character against ASCII's ranges, and its patterns hold no class of the host's, no
group and no possessive run, which `tests/test_host.py` checks of each. `str.lower` is applied only
to a name already found to be ASCII.

CPython 3.11.0 to 3.11.4 has a fault in `re`: a possessive or atomic group whose body fails
part-way does not go back. No pattern of this library has such a group, and CI runs Python 3.11.0.

## Building

```
python -m pip install --group dev    # pip 25.1 or later
ruff check
ruff format --check
mypy
scripts/fetch-suite.sh               # fetches the project's conformance suite into .suite/
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment and imports it
python scripts/measure.py            # the figures of What a read costs
```

The tests include the conformance suite, and fail where it is not fetched. They also run the
examples of this page, and read texts of tens of millions of characters to show that a text over a
limit is refused without a look at it.

## Issues and contributions

This library is the Python port of the ltr8-http project, whose hub is
[ltr8-io/ltr8-http](https://github.com/ltr8-io/ltr8-http). The same version number means the same
behaviour in each port. The project's documentation is published at https://ltr8.io.

A problem with this library is reported at the hub's
[issues](https://github.com/ltr8-io/ltr8-http/issues). Pull requests are not accepted here: the
ports must stay in conformance, so a change is made by the project across every port at once, from
an issue at the hub, which a pull request to one port cannot do. The hub's
[CONTRIBUTING.md](https://github.com/ltr8-io/ltr8-http/blob/main/CONTRIBUTING.md) gives the policy
in full.

## Origin

This port was written from the hub's documents, its conformance suite, and the RFC Editor's text of
RFC 9110 sections 5.6.2 to 5.6.6 and 8.3, RFC 6838 sections 4.2 and 4.3, and RFC 6839 sections 1
to 3.1 and the start of 4.1, and from no other port's code. The errata that the RFC Editor lists
for RFC 9110 that touch these sections are 7419 (section 8.3.2 names `Accept-Charset` and not
`Accept-Encoding`) and 7138 (a worked example of `Accept` in section 12.5.1); neither changes an
answer. RFC 6838 has none, and RFC 6839 has one, 4367, rejected, of the encoding considerations of
`+json`. Like every
port of the project, it knows nothing of TSON and is useful without it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](LICENSE).
