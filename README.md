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
- One dependency, [ltr8-unicode-units](https://github.com/ltr8-io/ltr8-unicode-units-python), 1.0
  and below 2, which counts a text's code points against a limit. It has none of its own.
- Typed: the package carries `py.typed`, and its own types pass `mypy --strict`.

Install it with `pip install ltr8-http`. It is imported as `ltr8.http`, and `ltr8` is a namespace
package that other ltr8 libraries share. Import its names from `ltr8.http`, as `from ltr8.http
import MediaType`: `from ltr8 import http` names a module of the same name as the standard
library's.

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

A parser takes options. They are all by keyword, and each is unset where it is `None`. Two parsers
made of the same options, once resolved, are equal, and equal parsers answer every text alike. The
properties answer the options as they are held: the lengths and `allow_parameters` at their values
where they were unset, and the names of `types` and `suffixes` in lower case, without a repeat, in
ascending order:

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
| `MediaTypeParserError` | A `ValueError`, and the base of the two refusals of a text |
| `MediaTypeSyntaxError` | The text is no media type: `reason`, a `Reason`, and `index` |
| `MediaTypeConstraintError` | The length of the text or the media type read breaks an option: `constraint`, a `Constraint`, and `bound`, the figure a length was held to, or `None` |
| `Reason`, `Constraint` | The types of the strings they carry, for a caller to annotate. A minor version may add a reason or a constraint; a caller that matches every one keeps a default arm |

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

A text is held to a length before any character of it is read, in code points, whatever the
octets of each: a character of ASCII, a lone surrogate and a character beyond U+FFFF each count one.
The figures are the library's own, and not the standard's: no RFC states a length for a media type.

| What is read | Default maximum | Upper bound |
|---|---:|---:|
| A media type | 1,024 | 8,192 |

A `MediaTypeParser` raises the maximum with `max_length`, to the upper bound and no further. The
default admits the usual text, and a larger one is a caller's explicit choice. A text beyond the
upper bound is for a parser of one's own, and the library does not read one. `min_length` is the
least, 0 where it is not set. A text of a length the options refuse is refused for that, whatever
else is wrong with it, with a `MediaTypeConstraintError` that names the option. Its message says
`code points` and gives the limit, and a text that is malformed raises a `MediaTypeSyntaxError`
instead:

```python
try:
    MediaType.parse("a/b;c=" + "d" * 1019)
except MediaTypeConstraintError as error:
    error.constraint  # 'MAX_LENGTH'
```

The length is of the text as it is written, whitespace and quoting with it. `a/` and U+00E9 are of 3
code points, and a part of a larger text is held to its own length. The options are refused, with a
`ValueError`, where `max_length` is 0, below 0 or above 8,192, where `min_length` is below 0 or
above the maximum, set or by default, where `types` or `suffixes` is empty or names what is no
`restricted-name`, and where a name of `suffixes` holds a `+`. A `bool` is no length: it is a
`TypeError`.

## What a read costs

Measured by `scripts/measure.py`, on one machine that was not idle, so each time is good to about
a fifth: the best of five runs of the call alone, its answer, its reason, its index and its octets
checked before the clock starts. The memory is the most that `tracemalloc` saw allocated beyond the
text given. Python 3.11 is 3.11.18, and the 3.15 is 3.15.3. No test of the library holds a clock,
and `tests/test_costs.py` holds each figure of memory to its row, within 5% or 0.3 KB, on the
Python it runs on.

| One read | Octets | Time, 3.11 | Time, 3.15 | Memory, 3.11 | Memory, 3.12 to 3.15 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A short media type, `text/html; charset=utf-8` | 24 | 3.4 us | 3.0 us | 2.2 KB | 2.1 KB |
| One long value | 8,192 | 12 us | 10 us | 10.4 KB | 10.3 KB |
| 8,189 empty parameters, `;` repeated | 8,192 | 2.9 ms | 2.7 ms | 2.0 KB | 1.9 KB |
| Names of one character and then `;` repeated | 8,192 | 2.9 ms | 2.7 ms | 8.1 KB | 7.5 KB |
| `a/b` and ` ; ` repeated | 8,190 | 0.99 ms | 0.92 ms | 2.0 KB | 1.9 KB |
| A quoted value of `\ab` repeated, all escapes | 8,192 | 1.2 ms | 1.1 ms | 169 KB | 147 KB |
| 1,637 parameters, names of two characters, descending | 8,188 | 1.7 ms | 1.7 ms | 228 KB | 215 KB |
| 204 names of 34 characters that differ only at their end | 7,551 | 0.22 ms | 0.23 ms | 36 KB | 34.5 KB |
| 1,373 parameters, 51 names of one character and then of two, values of two | 8,190 | 1.4 ms | 1.5 ms | 282 KB | 260 KB |
| A text of 100 million characters, refused for its length | 100,000,000 | 1.0 us | 1.1 us | 2.1 KB | 2.3 KB |

| The dearest refusals | Octets | Time, 3.11 | Time, 3.15 | Memory, 3.11 | Memory, 3.12 to 3.15 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A quoted value never closed | 8,192 | 10 us | 10 us | 2.8 KB | 3.0 KB |
| A quoted value, a character that it may not hold last | 8,192 | 11 us | 10 us | 2.8 KB | 3.0 KB |
| The same after 1,636 parameters | 8,189 | 1.7 ms | 1.6 ms | 149 KB | 138 KB |
| A name repeated last, after 1,636 parameters | 8,188 | 1.6 ms | 1.6 ms | 149 KB | 138 KB |
| 1,373 parameters, 51 names of one character and then of two, values of two, then a character that a quoted value may not hold | 8,190 | 1.4 ms | 1.4 ms | 218 KB | 196 KB |
| 1,373 parameters, 51 names of one character and then of two, values of two, then the first name again | 8,189 | 1.4 ms | 1.4 ms | 218 KB | 196 KB |

The 1,637 parameters are the most that distinct names hold: the 51 characters that a name may be
made of once its case is folded (the letters, the digits and ``!#$%&'*+-.^_`|~``) make 2,601 names
of two characters, and `;ab=1` is five octets. They are not the dearest text. A value of one
character is a string that Python shares, and one of two is made for each parameter; and past 1,365
entries the dictionary of a read grows from 2,048 slots to 4,096. The dearest text has the 51 names
of one character with values of two (`;a=11;b=11`), then names of two characters in descending order
with values of two (`;~~=11;~|=11`), 1,373 parameters in 8,190 octets. `scripts/measure.py` searches
for it, over names of one to three characters, values of one to three characters of one length or
alternating, the names of one character, and the counts on either side of each growth of the
dictionary, and asserts that nothing it tries peaks higher. The refusals have a fault after the
last parameter, or the first name again, and so hold what the read of the text before it holds.
A refusal holds nothing of the text.

- **The worst time is a text of empty parameters**, 0.35 us for each octet: the loop over the
  parameters takes a step for each, and each step reads a run in C. The time is linear in the
  length, and nothing a caller gives makes it more: at the greatest length it is 3 ms. A refusal
  costs what the read of the text before its fault does, and so is no dearer than a read.
- **The worst memory is 34 times the octets** on Python 3.11 and 32 times on 3.12 and later, for
  the dearest text that the search finds (above): each parameter is an entry of a dictionary, a
  string for its name and one for its value, and the read holds a second dictionary, of the names
  in order, until it is done. What a media type of them keeps is 193 KB on 3.11 and 171 KB on 3.15,
  24 and 21 times its octets. A quoted value that is all escapes holds 21 times its octets on 3.11
  and 18 times on 3.12 and later, and a long value 1.3 times.
- **A repeated name is found by a dictionary of the names folded**, so that it costs no more than
  the length of the text, whatever order the names are in.
- **A text over the limit is not looked at.** A refusal for the length of a text of 100 million
  characters takes a microsecond and holds no copy of it. A text is counted in code points, which a
  `str` has no need to encode or to copy to tell.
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
- **A refusal's index counts code points** from the start of the text passed. The reason
  `NO_SLASH` names no position, and its index is `None`: -1 would be an index in Python, where
  `text[-1]` is the last character. Each other reason has an `int`.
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
  characters and whitespace at the end, and it reads `text /plain` as `text/plain`.
- It reads a text with no `/` as `text/plain`, and notes a defect that a caller may not look for.
- A name repeated gives no refusal. Of the same case it keeps the first value and notes a defect;
  of two cases (`a=b;A=c`) it keeps the last and notes none.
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
[ltr8-io/ltr8-http](https://github.com/ltr8-io/ltr8-http). Every port at the same `MAJOR.MINOR` has
the same surface and gives the same answers; the patch is each port's own. The project's
documentation is published at https://ltr8.io.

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
`+json`. Like every port of the project, it knows nothing of TSON and is useful without it.

## Licence

Copyright (c) 2026, [Litterat Pty Ltd](https://litterat.io).

Apache License 2.0; see [LICENSE](https://github.com/ltr8-io/ltr8-http-python/blob/main/LICENSE).
