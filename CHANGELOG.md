# Changelog

What each version of `ltr8-http` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

### Added

- `MediaTypeFormat`, which reads a media type and writes one under one set of options, the
  options of 1.0.0's parser by keyword: `max_length`, `min_length`, `allow_parameters`, `types` and
  `suffixes`. `MediaTypeFormat.STANDARD` is the format of no option. A format is immutable,
  hashable, pickled, and shared between threads.
- The reads `read`, `read_str`, which answers the text as given, and `read_value`, which
  hands a function of the caller's the text, the range, the `/` and the end of the subtype; each
  with a `try_` read beside it, and `is_valid`. Each takes `pos` and `endpos` as 1.0.0's did.
- The writes `write`, the canonical text that 1.0.0's `str` wrote, now held to the
  format's options; `write_str`, the text as given; and `write_value`, the text of the parts a
  value function is handed. Each refuses where the format's read would, and each has an
  `is_writable_` check beside it.
- Refusals of the caller's own: `read_refusal` and `write_refusal`, objects of the protocols
  `MediaTypeFormat.ReadRefusal` and `MediaTypeFormat.WriteRefusal`, each method answering the
  exception to raise. A read refusal is handed the very text, the range read, the format and why; a
  write refusal is handed text and never a `MediaType`, and of a length no text.
  `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL` are the library's, which raise the errors of
  1.0.0 with their messages. The two protocols are of the module `ltr8.http`, as every public class
  is, so that a signature, a `repr` and a pickle name `ltr8.http.MediaTypeFormat.ReadRefusal`.
- `MediaTypeConstraintError.count`: a length refusal holds the count beside the bound, the code
  points of the text or range read, or of the text a write would have written. It is `None` on
  every other constraint, and the message is as it was. It is the fourth of `args`, the break
  under Changed.

### Changed

- Breaking: `MediaType.parse`, `MediaType.try_parse` and `MediaType.is_valid` are gone. Read with
  `MediaTypeFormat.STANDARD.read`, `try_read` and `is_valid`, which answer
  every text as they did.
- Breaking: `MediaTypeParser` is gone, and `MediaTypeFormat` takes its options. Its `parse` and
  `try_parse` are `read` and `try_read`.
- Breaking: `MediaTypeParser.violation` is gone, as the Java's is. A caller asks
  `is_writable`, or writes the media type and reads the `constraint` of the refusal, or
  gives a write refusal of its own, which is handed the constraint and the canonical text. A write
  judges the length of the canonical text first, which `violation` did not.
- Breaking: `types` and `suffixes` answer a `frozenset` of the names in lower case, and not a
  sorted `tuple`. A format's `repr` shows them as a `frozenset`, its names in order.
- Breaking: `repr` of a `MediaType` is `<MediaType 'text/plain'>`, since `MediaType.parse` is no
  longer there to be shown.
- Breaking: the `args` of `MediaTypeConstraintError` hold four items, `(message, constraint,
  bound, count)`, where 1.0.0's held three, `(message, constraint, bound)`. A caller that unpacked
  them, as `message, constraint, bound = error.args`, now raises `ValueError`; it unpacks four, or
  reads `error.constraint`, `error.bound` and `error.count`. A call of the constructor as 1.0.0
  made it, with three arguments, still makes one, its `count` then `None`.
- `MediaTypeParserError` keeps its name, and is the base of the library's refusals of a format.

## 1.0.0 - 2026-12-17

### Added

- The first release: `MediaType`, the media type of RFC 9110 section 8.3.1 with the names of RFC
  6838 section 4.2 and the structured syntax suffixes of RFC 6839, read by `MediaType.parse`,
  `try_parse` and `is_valid`, and written as one canonical text by `str`. `is_media_type_name`
  judges a name alone.
- `MediaTypeParser`, with the options `min_length`, `max_length`, `allow_parameters`, `types` and
  `suffixes`, each by keyword, and `violation`, which judges a media type by them. A text's length
  counts its code points, a lone surrogate one: 1,024 at most unless `max_length` is set, and 8,192
  at most.
- The refusals: `MediaTypeParserError`, a `ValueError`, which is a `MediaTypeSyntaxError`, with a
  reason and an index, or a `MediaTypeConstraintError`, with the constraint and, for a length, its
  `bound`. A later version may add a kind, so a caller keeps a default arm. A refusal holds nothing
  of the text, and is safe to log.
- It depends on ltr8-unicode-units, `>=1.0,<2`, which counts the code points and has no
  dependency of its own. It passes the project's conformance suite, and skips the cases of
  `octets`, which a `str` cannot hold.
