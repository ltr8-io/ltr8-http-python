# Changelog

What each version of `ltr8-http` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## 1.1.0 - YYYY-MM-DD

### Added

- `MediaTypeFormat`, which reads a media type and writes one under one set of options, the
  options of 1.0.0's parser by keyword, `refuse_parameters` in place of `allow_parameters`:
  `max_length`, `min_length`, `refuse_parameters`, `types` and `suffixes`.
  `MediaTypeFormat.STANDARD` is the format of no option. A format is immutable,
  hashable, pickled, and shared between threads.
- The reads `read`, `read_str`, which answers the text as given, and `read_value`, which
  hands a function of the caller's the text, the range, the `/` and the end of the subtype; each
  with a `try_` read beside it, and `is_valid`. Each takes `pos` and `endpos` as 1.0.0's did.
- The writes `write`, the canonical text that 1.0.0's `str` wrote, now held to the
  format's options; `write_str`, the text as given; and `write_value`, the text of the parts a
  value function is handed. Each refuses where the format's read would, and each has an
  `is_writable_` check beside it. The library's refusal of a range of `write_value` gives the
  reason and the index the read of the range gives, counted from the start of the whole text; a
  caller's `write_refusal` is handed the range's text, with its index from that text's start.
- Refusals of the caller's own: `read_refusal` and `write_refusal`, objects of the protocols
  `MediaTypeFormat.ReadRefusal` and `MediaTypeFormat.WriteRefusal`, each method answering the
  exception to raise. A read refusal is handed the very text, the range read, the format and why; a
  write refusal is handed text and never a `MediaType`, and of a length no text.
  `DEFAULT_READ_REFUSAL` and `DEFAULT_WRITE_REFUSAL` are the library's, which raise the errors of
  1.0.0 with their messages. The two protocols are of the module `ltr8.http`, as every public class
  is, so that a signature, a `repr` and a pickle name `ltr8.http.MediaTypeFormat.ReadRefusal`.
- The reason `PARAMETER`, of `refuse_parameters`: under it a media type with a parameter is refused
  as its syntax, a `MediaTypeSyntaxError`, at the parameter's first character, after a `;` and the
  spaces and tabs that follow it, before any fault of the parameter's own. An empty parameter is
  none, so `text/plain;` and `text/plain; ;` are read. A fault in the type or the subtype, and a
  length, are refused first. A write of a media type with a parameter under it is refused for the
  same reason, after the length and before `types` and `suffixes`, at the index the read of its
  canonical text gives, the first parameter's, and a caller's `write_refusal` is handed that text
  and that index. A write of a text, whole or by parts, is refused at the index its read gives. A
  caller that matches every reason keeps a default arm.
- `MediaTypeConstraintError.count`: a length refusal holds the count beside the bound, the code
  points of the text or range read, or of the text a write would have written. It is `None` on
  every other constraint, and the message is as it was. It is the fourth of `args`, the break
  under Changed.
- The grammar of a field, RFC 9110 section 5, as functions apart from any media type:
  `is_tchar`, `is_ows_char`, `is_token`, `is_field_name`, `token_end`, `token_start`, `ows_end`,
  `ows_start`, the list rule `list_element_start` and `list_element_end`, `parse_quoted_string`,
  `token_or_quoted_string`, the writer of a parameter's value, and `parse_field_value`, each read
  with a `try_` form and an `is_` form. A refusal is a `FieldSyntaxError`, a `ValueError`, with a
  `reason`, a `FieldReason`, and an `index`.
- `Accept`, the value of an `Accept` field, RFC 9110 section 12.5.1: its `MediaRange` values in
  order, each a type, a subtype, either of which may be `*`, parameters and a weight in
  thousandths; `Accept.weight(media_type)`, the weight of the most specific range that matches;
  and `MediaRange.matches(media_type)`.
- `AcceptFormat`, which reads a field with `read`, a range alone with `read_media_range` and the
  text as given with `read_str`, each with a `try_` form, and `is_valid` and
  `is_valid_media_range`; and writes a field, a range or a text as given, with an `is_writable`
  check beside each. Its options are `max_length`, 1,024 by default and 8,192 at most, and
  `min_length`; its refusals are the caller's or the library's, an `AcceptSyntaxError` or an
  `AcceptConstraintError`, each an `AcceptParserError`, a `ValueError`. A length refusal holds
  the count beside the bound, in code points, as a media type's does. A caller's own refusals are
  objects of `AcceptFormat.ReadRefusal` and `AcceptFormat.WriteRefusal`, of the module `ltr8.http`.

### Changed

- Breaking: `MediaType.parse`, `MediaType.try_parse` and `MediaType.is_valid` are gone. Read with
  `MediaTypeFormat.STANDARD.read`, `try_read` and `is_valid`, which answer
  every text as they did.
- Breaking: `MediaTypeParser` is gone, and `MediaTypeFormat` takes its options, but
  `allow_parameters`. Its `parse` and `try_parse` are `read` and `try_read`.
- Breaking: the option `allow_parameters`, `True` where unset, is gone, with no alias, and so is its
  property. In its place is `refuse_parameters`, `False` where unset, with a property of the same
  name, and a format made without it reads every text as one made of no option did. A caller that
  gave `allow_parameters=False` gives `refuse_parameters=True`, and one that gave
  `allow_parameters=True` gives nothing. `MediaTypeFormat(allow_parameters=...)` is a `TypeError`.
- Breaking: the constraint `ALLOW_PARAMETERS` is gone from `Constraint`, with its message. A media
  type with a parameter under `refuse_parameters` is refused as syntax: a `MediaTypeSyntaxError`
  whose `reason` is `PARAMETER` and whose `index` is where the parameter begins, and not a
  `MediaTypeConstraintError`. A caller that caught the constraint error and matched
  `ALLOW_PARAMETERS` catches `MediaTypeSyntaxError` and matches `PARAMETER`, or catches
  `MediaTypeParserError`, the base of both. A caller's `read_refusal` and `write_refusal` are handed
  it through `syntax`, not `constraint`. A text that is no media type is refused for its own fault
  where that comes first, as `text/*;a=b` for `MEDIA_RANGE`, and a parameter's own fault is not
  reached: `text/html;a` is refused for `PARAMETER` at 10, where `allow_parameters=False` refused
  it for `PARAMETER_NAME` at 11.
- Breaking: `MediaTypeParser.violation` is gone, as the Java's is. A caller asks
  `is_writable`, or writes the media type and reads the `constraint` of the refusal, or its
  `reason` under `refuse_parameters`, or gives a write refusal of its own, which is handed the
  constraint or the reason and the canonical text. A write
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
