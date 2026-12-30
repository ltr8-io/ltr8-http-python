# ltr8-http-python

`ltr8-http` reads the media type of an HTTP field, as [RFC
9110](https://www.rfc-editor.org/rfc/rfc9110) section 8.3.1 writes it, with the names of [RFC
6838](https://www.rfc-editor.org/rfc/rfc6838) section 4.2 and the structured syntax suffixes of
[RFC 6839](https://www.rfc-editor.org/rfc/rfc6839). It reads a text strictly, says why and where it
refuses one, and writes a media type as one canonical text. It reads the value of an `Accept` field
too, RFC 9110 section 12.5.1, to its media ranges and their weights, and holds the grammar of a
field, RFC 9110 section 5, as functions apart from any media type.

The standard library has no type that holds a media type, a media range or an `Accept` field
exactly, so each value is a small immutable type of this library's own: `MediaType`, `MediaRange`
and `Accept`. The text is a `str`. No read takes `bytes`.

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
from ltr8.http import MediaTypeFormat

STANDARD = MediaTypeFormat.STANDARD
media_type = STANDARD.read('Text/HTML; Charset="UTF-8"; Format=flowed')
media_type.type  # 'text'
media_type.subtype  # 'html'
dict(media_type.parameters)  # {'charset': 'utf-8', 'format': 'flowed'}
media_type.parameter("FORMAT")  # 'flowed'
STANDARD.write(media_type)  # 'text/html;charset=utf-8;format=flowed'
str(media_type)  # 'text/html;charset=utf-8;format=flowed'
STANDARD.read("image/svg+xml").suffix  # 'xml'
STANDARD.read("text/plain") == STANDARD.read("TEXT/Plain;")  # True
```

A text that is refused raises a `ValueError` that says why and where. The message holds no
character of the text:

```python
from ltr8.http import MediaTypeSyntaxError

try:
    STANDARD.read("text/plain;a=1;A=2")
except MediaTypeSyntaxError as error:
    error.reason  # 'DUPLICATE_PARAMETER'
    error.index  # 15
    str(error)  # 'the parameter at index 15 repeats the name of an earlier one'
```

Beside each read is one whose name begins `try_`, which answers `None` where it refuses, and
`is_valid`, which answers whether. Neither raises for a text, nor calls a refusal:

```python
STANDARD.try_read("text/*")  # None
STANDARD.is_valid("text/plain;")  # True
```

A format takes options. They are all by keyword, and each is unset where it is `None`. Two formats
made of the same options, once resolved, are equal, and equal formats answer every text alike. The
properties answer the options as they are held: the lengths and `refuse_parameters` at their
values where they were unset, and the names of `types` and `suffixes` in lower case, a `frozenset`.
`refuse_parameters=True` admits only a media type of no parameter, and refuses one with a parameter
as its syntax, for `PARAMETER` at the parameter's first character: an empty parameter, as of
`text/plain;`, is none. A write is held to the options as a read is:

```python
from ltr8.http import MediaTypeConstraintError

json_only = MediaTypeFormat(types=["application"], suffixes=["json"], refuse_parameters=True)
json_only.is_valid("application/vnd.api+json")  # True
json_only.is_valid("application/json;")  # True
json_only.is_valid("application/json;charset=utf-8")  # False
try:
    json_only.read("application/json; charset=utf-8")
except MediaTypeSyntaxError as error:
    error.reason  # 'PARAMETER'
    error.index  # 18
try:
    json_only.read("text/json")
except MediaTypeConstraintError as error:
    error.constraint  # 'TYPES'
json_only.is_writable(STANDARD.read("application/xml"))  # False
```

A part of a larger text is read where it stands, with `pos` and `endpos` as the standard library's
`re` takes them. An index counts from the start of the whole text, and nothing is copied:

```python
field = "Content-Type: text/plain;a=;b=c"
STANDARD.is_valid(field, 14)  # False
STANDARD.read(field, 14, 24)  # <MediaType 'text/plain'>
```

A read can make a value of the caller's own, by a function handed where the parts stand once the
whole text is judged: the text, the range, the `/` and the end of the subtype. `write_value` takes
the same parts back. A refusal of the caller's own is given to the format, and answers the
exception that a refused read or write raises. It is handed the very text the read was given, its
range, the format, and why:

```python
def parts(text, pos, endpos, slash, subtype_end):
    return text[pos:slash], text[slash + 1 : subtype_end]


STANDARD.read_value("Text/Plain;a=b", parts)  # ('Text', 'Plain')
STANDARD.write_value("Text/Plain;a=b", 0, 14, 4, 10)  # 'Text/Plain;a=b'


class Refusal:
    def syntax(self, text, pos, endpos, fmt, reason, index):
        return ValueError(f"no media type: {reason} at {index}")

    def length(self, text, pos, endpos, fmt, constraint, count, bound):
        return ValueError(f"{count} code points, over {bound}")

    def constraint(self, text, pos, endpos, fmt, constraint, slash, subtype_end):
        return ValueError(f"{text[pos:slash]} is refused for {constraint}")


mine = MediaTypeFormat(types=["text"], read_refusal=Refusal())
try:
    mine.read("image/png")
except ValueError as error:
    str(error)  # 'image is refused for TYPES'
```

An `Accept` field is read by an `AcceptFormat`, whose only options are the bounds on the length.
`Accept.weight` gives the weight the field gives a media type, in thousandths, by the most specific
range that matches it:

```python
from ltr8.http import AcceptFormat

accept = AcceptFormat.STANDARD.read("text/*;q=0.5, text/html, */*;q=0.1")
accept.weight(STANDARD.read("text/html"))  # 1000
accept.weight(STANDARD.read("text/plain"))  # 500
accept.weight(STANDARD.read("image/png"))  # 100
str(accept)  # 'text/*;q=0.5, text/html, */*;q=0.1'
accept.ranges[0].weight  # 500
AcceptFormat.STANDARD.read_media_range("Text/*; Q=0.50")  # <MediaRange 'text/*;q=0.5'>
```

The text is the field's combined value. A request may carry `Accept` on several field lines, and
its value is the lines' values in order, joined by commas (RFC 9110 sections 5.2 and 5.3). A caller
with several lines joins them with `", "` and reads the one text: the first line alone holds only
part of what the request prefers. The value of one line is the combined value of a field of one
line.

The grammar of a field is a set of functions of a text, each with `pos` and `endpos`: a `tchar` and
a `token`, a field's whitespace, the runs of each, the list rule, a `quoted-string`, the writer of a
parameter's value, and a `field-value`. A caller walks a list's elements in place:

```python
from ltr8.http import list_element_end, list_element_start, parse_quoted_string

field = 'a;x="1,2" , b'
start = list_element_start(field)
elements = []
while start < len(field):
    end = list_element_end(field, start)
    elements.append(field[start:end])
    start = list_element_start(field, end)
elements  # ['a;x="1,2"', 'b']
parse_quoted_string('"a \\"b\\""')  # 'a "b"'
```

## The public surface

Everything is in `ltr8.http`. The text is a `str`. A text, a value and a refusal's arguments are
positional only, and each option is by keyword.

| Task | Name |
|---|---|
| The value: immutable, hashable, made by a read and by nothing else | `MediaType`: `type`, `subtype`, `parameters`, `suffix`, `parameter(name)`, and `str()`, its canonical text |
| A format, made from options | `MediaTypeFormat(*, max_length=None, min_length=None, refuse_parameters=None, types=None, suffixes=None, read_refusal=None, write_refusal=None)` |
| The format of no option | `MediaTypeFormat.STANDARD` |
| What holds in a format | `fmt.max_length`, `fmt.min_length`, `fmt.refuse_parameters`, `fmt.types`, `fmt.suffixes` |
| Read a media type, and raise a refusal | `fmt.read(text, /, pos=0, endpos=sys.maxsize)` |
| Read the text as it is given, judged | `fmt.read_str(text, /, pos=0, endpos=sys.maxsize)`, a `str` |
| Read a value of the caller's, from where the parts stand | `fmt.read_value(text, value, /, pos=0, endpos=sys.maxsize)`, `value(text, pos, endpos, slash, subtype_end)` |
| Each read, with `None` in place of a refusal | `fmt.try_read`, `try_read_str`, `try_read_value` |
| Whether a text is read | `fmt.is_valid(text, /, pos=0, endpos=sys.maxsize)` |
| Write a media type, a text as given, or the parts a value function is handed | `fmt.write(media_type, /)`, `write_str(text, /)`, `write_value(text, pos, endpos, slash, subtype_end, /)`, each a `str` |
| Whether each write writes | `fmt.is_writable`, `is_writable_str`, `is_writable_value` |
| A refusal of the caller's own | `MediaTypeFormat.ReadRefusal`, `MediaTypeFormat.WriteRefusal`, the methods each needs |
| The library's refusals | `MediaTypeFormat.DEFAULT_READ_REFUSAL`, `DEFAULT_WRITE_REFUSAL` |
| Whether a text is RFC 6838's `restricted-name`, as a type, a subtype or a suffix is | `is_media_type_name(text, /)` |
| The text is no media type, or has a parameter under `refuse_parameters` | `MediaTypeSyntaxError`: `reason`, a `Reason`, and `index` |
| The length of the text, or the media type, breaks an option on it | `MediaTypeConstraintError`: `constraint`, a `Constraint`; `bound`, the figure a length was held to, and `count`, the code points held to it, each `None` but for a length |
| Either of them | `MediaTypeParserError`, a `ValueError`, of the name 1.0.0 gave it |
| The types of the strings they carry, for a caller to annotate | `Reason`, `Constraint`. A minor version may add a reason or a constraint; a caller that matches every one keeps a default arm |
| The value of an `Accept` field, made by a read and by nothing else | `Accept`: `ranges`, a `tuple` of `MediaRange` in the field's order, `weight(media_type)`, and `str()`, its canonical text |
| A media range, an element of one | `MediaRange`: `type`, `subtype`, either `*`, `parameters`, without `q`, `weight`, in thousandths, `matches(media_type)`, and `str()` |
| A format of `Accept` | `AcceptFormat(*, max_length=None, min_length=None, read_refusal=None, write_refusal=None)`, and `AcceptFormat.STANDARD` |
| Read a field, a range alone, or the text as given | `fmt.read`, `fmt.read_media_range`, `fmt.read_str`, each `(text, /, pos=0, endpos=sys.maxsize)`, and `try_read`, `try_read_media_range`, `try_read_str`, `is_valid`, `is_valid_media_range` |
| Write a field, a range, or a text as given | `fmt.write(accept, /)`, `write_media_range(media_range, /)`, `write_str(text, /)`, and `is_writable`, `is_writable_media_range`, `is_writable_str` |
| A refusal of the caller's own, and the library's | `AcceptFormat.ReadRefusal`, `AcceptFormat.WriteRefusal`, each of `syntax` and `length`; `AcceptFormat.DEFAULT_READ_REFUSAL`, `DEFAULT_WRITE_REFUSAL` |
| The text is no field or no range, or of a length refused | `AcceptSyntaxError`: `reason`, an `AcceptReason`, and `index`; `AcceptConstraintError`: `constraint`, an `AcceptConstraint`, `bound` and `count`; either an `AcceptParserError`, a `ValueError` and no `MediaTypeParserError` |
| Whether a character is a `tchar` or a field's whitespace | `is_tchar(char, /)`, `is_ows_char(char, /)`, each of one character |
| Whether a text is a `token` or a field name | `is_token`, `is_field_name`, each `(text, /, pos=0, endpos=sys.maxsize)` |
| Where a run of `tchar` or of whitespace ends or begins | `token_end`, `token_start`, `ows_end`, `ows_start`, an index |
| Where an element of a list begins and ends | `list_element_start`, `list_element_end`, an index |
| Read a `quoted-string` or a `field-value` | `parse_quoted_string`, `parse_field_value`, and `try_parse_quoted_string`, `try_parse_field_value`, `is_quoted_string`, `is_field_value` |
| Write a parameter's value, a token or quoted | `token_or_quoted_string(value, /)` |
| The grammar refuses a text or a value | `FieldSyntaxError`: `reason`, a `FieldReason`, and `index`, a `ValueError` and no `MediaTypeParserError` |

A format is immutable, hashable, equal to another of the same options and the same refusals, and it
pickles where its refusals do. Make one, keep it, and share it between threads.

A refusal of the caller's is any object with the methods, called by position, each answering the
exception to raise; a format refuses one that lacks a method with a `TypeError` when it is made.
`ReadRefusal.syntax(text, pos, endpos, fmt, reason, index)`,
`ReadRefusal.length(text, pos, endpos, fmt, constraint, count, bound)` and
`ReadRefusal.constraint(text, pos, endpos, fmt, constraint, slash, subtype_end)` are handed the very
`str` the read was given and its range, held to the text. `WriteRefusal.syntax(text, fmt, reason,
index)` and `WriteRefusal.constraint(text, fmt, constraint, slash, subtype_end)` are handed text and
never a `MediaType`: the caller's `str` of `write_str`, the range of `write_value`, or the canonical
text of a `MediaType` that `refuse_parameters` or an option on the value refuses, made only for the
refusal; each index counts from the start of the text handed, and of a `MediaType` refused for
`PARAMETER` it is the first parameter of the canonical text, where the read of that text refuses
it. `WriteRefusal.length(fmt, constraint, count, bound)` is handed no text.
The library's own refusal of a range of `write_value` is that of the read of the range: the reason,
and the index counted from the start of the caller's whole text.

A media type that a format reads, it writes, for every option but the bound on the length: the
canonical text may be shorter than `min_length` though the text read was within it, and
`is_writable` answers `False` of it. It is never longer than the text read.
`read_str` and `write_str` go both ways always.

An `AcceptFormat` writes a value by its canonical text, judged by its length alone, counted and
not made: the ranges joined by `, `, each a media type's canonical text, `*` where it stands, and
`;q=` and the weight in the fewest digits where it is not 1. The canonical text of a field may be
longer than the text read, by a space after each comma, so a field a format reads may be one it does
not write; `is_writable` says. An element of a field is read as `read_media_range` reads a range
alone, and every index counts from the start of the field. A field of no element, the empty text
among them, is an `Accept` of no range, and every media type's weight in it is 0.

### The calls of 1.0.0, and those that take their place

| 1.0.0 | Now |
|---|---|
| `MediaType.parse(text, ...)` | `MediaTypeFormat.STANDARD.read(text, ...)` |
| `MediaType.try_parse`, `MediaType.is_valid` | `fmt.try_read`, `fmt.is_valid` |
| `MediaTypeParser(...)` | `MediaTypeFormat(...)`, of the same options but `allow_parameters` |
| `allow_parameters=False`, refused for the constraint `ALLOW_PARAMETERS` | `refuse_parameters=True`, refused as syntax, a `MediaTypeSyntaxError` whose `reason` is `PARAMETER` |
| `parser.parse`, `try_parse`, `is_valid` | `fmt.read`, `try_read`, `is_valid` |
| `parser.types`, `parser.suffixes`, a sorted `tuple` | `fmt.types`, `fmt.suffixes`, a `frozenset` |
| `parser.violation(media_type)` | `fmt.is_writable(media_type)`, and the `constraint` of the refused `write`, which judges the length of the canonical text first, or its `reason`, `PARAMETER`, under `refuse_parameters` |
| `str(media_type)` | `str(media_type)`, or `fmt.write(media_type)`, held to the format's options |
| `message, constraint, bound = error.args`, of a `MediaTypeConstraintError` | `message, constraint, bound, count = error.args`, or `error.constraint`, `error.bound` and `error.count`: `args` holds four items, the count last |

## Conformance

The tests read the project's conformance suite at the hub commit that `SUITE_PIN` names: 18,459
cases of 38 files, of the media type, the field grammar and `Accept`, written to version 3 of the
case format. The port reads a `str` and no `bytes`, so it lacks the capability `octets` and skips
the 471 cases of octets. It runs the other 17,988: it holds a lone surrogate, so it runs the 385
cases of one; its writer of a parameter's value refuses for `QUOTED_CHARACTER`, so it runs the 164
cases of that; and its writes take their options, refuse with the reason or the constraint as data
and carry a length's count, so it runs the 380 cases of `write_options`, the 421 of
`write_reasons` and the 188 of `count`. Each case is asked of the format made of its options, of
`STANDARD` where it sets none, and of one made with the reader's own refusals: of each read, of the
read that answers `None` and the one that answers whether, of the read of a value, of a range of a
larger text, of each write and its check, of the text as given, of the value read and of its
parts. A refusal is compared exactly, its reason or constraint, its index, its count and its
bound, and holds nothing of the text. A wrong answer planted in a copy of the cases, or in the
library, is shown to fail the reader.

## The limits

A text is held to a length before any character of it is read, in code points, whatever the
octets of each: a character of ASCII, a lone surrogate and a character beyond U+FFFF each count one.
The figures are the library's own, and not the standard's: no RFC states a length for a media type.

| What is read | Default maximum | Upper bound |
|---|---:|---:|
| A media type | 1,024 | 8,192 |
| An `Accept` field, or a media range read alone | 1,024 | 8,192 |

A `MediaTypeFormat` raises the maximum with `max_length`, to the upper bound and no further. The
default admits the usual text, and a larger one is a caller's explicit choice. A text beyond the
upper bound is for a parser of one's own, and the library does not read one. `min_length` is the
least, 0 where it is not set. A text of a length the options refuse is refused for that, whatever
else is wrong with it, with a `MediaTypeConstraintError` that names the option. Its message says
`code points` and gives the limit, and a text that is malformed raises a `MediaTypeSyntaxError`
instead:

```python
try:
    STANDARD.read("a/b;c=" + "d" * 1019)
except MediaTypeConstraintError as error:
    error.constraint  # 'MAX_LENGTH'
    error.bound  # 1024
    error.count  # 1025
```

A length refusal holds the count beside the bound, in code points: of the text or the range read,
and of a write, of the text it would have written.

The length is of the text as it is written, whitespace and quoting with it. `a/` and U+00E9 are of 3
code points, and a part of a larger text is held to its own length. A write is held to the same
bounds: the canonical text of a media type is counted, and not made, before it is written. The
options are refused, with a
`ValueError`, where `max_length` is 0, below 0 or above 8,192, where `min_length` is below 0 or
above the maximum, set or by default, where `types` or `suffixes` is empty or names what is no
`restricted-name`, and where a name of `suffixes` holds a `+`. A `bool` is no length: it is a
`TypeError`. An `AcceptFormat` holds its text to the same figures by the same two options, and
refuses them for the same faults, with an `AcceptConstraintError`. The field grammar has no length:
each function reads its text once, and the reader of a field bounds the field.

## What a read costs

Measured by `scripts/measure.py`, on one machine that was not idle, so each time is good to about
a fifth: the best of five runs of the call alone, its answer, its reason, its index and its octets
checked before the clock starts. The memory is the most that `tracemalloc` saw allocated beyond the
text given. Python 3.11 is 3.11.1, and the 3.15 is 3.15.3. No test of the library holds a clock,
and `tests/test_costs.py` holds each figure of memory to its row, within 5% or 0.3 KB, on the
Python it runs on.

| One read | Octets | Time, 3.11 | Time, 3.15 | Memory, 3.11 | Memory, 3.12 to 3.15 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A short media type, `text/html; charset=utf-8` | 24 | 3.9 us | 3.6 us | 1.9 KB | 1.9 KB |
| One long value | 8,192 | 15 us | 11 us | 10.1 KB | 10.1 KB |
| 8,189 empty parameters, `;` repeated | 8,192 | 2.7 ms | 2.8 ms | 1.8 KB | 1.7 KB |
| Names of one character and then `;` repeated | 8,192 | 2.8 ms | 2.8 ms | 8.0 KB | 7.6 KB |
| `a/b` and ` ; ` repeated | 8,190 | 0.94 ms | 0.92 ms | 1.8 KB | 1.7 KB |
| A quoted value of `\ab` repeated, all escapes | 8,192 | 1.1 ms | 1.1 ms | 168 KB | 146 KB |
| 1,637 parameters, names of two characters, descending | 8,188 | 1.7 ms | 1.6 ms | 228 KB | 215 KB |
| 204 names of 34 characters that differ only at their end | 7,551 | 0.22 ms | 0.22 ms | 36 KB | 34.5 KB |
| 1,373 parameters, 51 names of one character and then of two, values of two | 8,190 | 1.4 ms | 1.4 ms | 282 KB | 260 KB |
| A text of 100 million characters, refused for its length | 100,000,000 | 1.2 us | 0.9 us | 1.6 KB | 1.7 KB |

| The dearest refusals | Octets | Time, 3.11 | Time, 3.15 | Memory, 3.11 | Memory, 3.12 to 3.15 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A quoted value never closed | 8,192 | 14 us | 8.8 us | 1.7 KB | 1.8 KB |
| A quoted value, a character that it may not hold last | 8,192 | 14 us | 8.9 us | 1.7 KB | 1.8 KB |
| The same after 1,636 parameters | 8,189 | 1.6 ms | 1.6 ms | 148 KB | 137 KB |
| A name repeated last, after 1,636 parameters | 8,188 | 1.6 ms | 1.6 ms | 148 KB | 137 KB |
| 1,373 parameters, 51 names of one character and then of two, values of two, then a character that a quoted value may not hold | 8,190 | 1.4 ms | 1.3 ms | 218 KB | 196 KB |
| 1,373 parameters, 51 names of one character and then of two, values of two, then the first name again | 8,189 | 1.4 ms | 1.3 ms | 218 KB | 196 KB |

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

- **The worst time is a text of empty parameters**, 0.34 us for each octet: the loop over the
  parameters takes a step for each, and each step reads a run in C. The time is linear in the
  length, and nothing a caller gives makes it more: at the greatest length it is 3 ms. A refusal
  costs what the read of the text before its fault does, and so is no dearer than a read.
- **The worst memory is 34 times the octets** on Python 3.11 and 32 times on 3.12 and later, for
  the dearest text that the search finds (above): each parameter is an entry of a dictionary, a
  string for its name and one for its value, and the read holds a second dictionary, of the names
  in order, until it is done. What a media type of them keeps is 193 KB on 3.11 and 171 KB on 3.15,
  24 and 21 times its octets. A quoted value that is all escapes holds 21 times its octets on 3.11
  and 18 times on 3.12 and later, and a long value 1.2 times.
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
- **A media range is refused as a media type.** `text/*` and `*/*` are `Accept`'s patterns over
  media types, and `*` is no character of a `restricted-name`, so the reason is `MEDIA_RANGE`.
  `AcceptFormat.read_media_range` reads one.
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
- **A refusal's index counts code points** from the start of the text passed, or of a write of a
  value, of the text the write would have written. The reason `NO_SLASH` names no position, and
  its index is `None`: -1 would be an index in Python, where `text[-1]` is the last character.
  Each other reason has an `int`.
- **A `MediaTypeConstraintError` holds neither the text nor the media type.** It names the option.
  A caller who wants the media type that an option refused reads the text with a format that has
  no option on the media type, and asks `fmt.is_writable(media_type)`, or gives a
  refusal of its own, which is handed the text and where its parts stand.
- **A parameter under `refuse_parameters` is the text's syntax**, refused for `PARAMETER` at its
  first character, after a `;` and the spaces and tabs that follow it, before any fault of its own
  and in the order the other reasons are met: `text/html;a` is refused for `PARAMETER` at 10, and
  not for `PARAMETER_NAME` at 11. It names no constraint. A write of a media type with a parameter
  under it is refused for the same reason, after its length and before `types` and `suffixes`, at
  the first parameter of its canonical text, as the read of that text refuses it.
- **The options on the media type are judged after the text is read**, in the order `types`,
  `suffixes`, and a text that is no media type is refused for that first. A list is a set: a name
  twice admits what it would once. `suffixes=["json"]` admits the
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
