# Changelog

What each version of `ltr8-http` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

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
