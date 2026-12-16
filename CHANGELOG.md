# Changelog

What each version of `ltr8-http` changed. Its `MAJOR.MINOR` is the project's, the same in every
port; its patch is this port's own.

## Unreleased

### Changed

- **The base of every refusal is `MediaTypeParserError`**, a `ValueError`, named after the parser
  that raises it, and no longer `MediaTypeError`. It is a `MediaTypeSyntaxError` or a
  `MediaTypeConstraintError`, and no other; a later version may add a kind, so a caller keeps a
  default arm. The conformance suite is pinned to hub commit `babf17f`
  ([ltr8-io/ltr8-http#42](https://github.com/ltr8-io/ltr8-http/issues/42)).
- **A `MediaTypeConstraintError` carries `bound`.** For `MIN_LENGTH` and `MAX_LENGTH` it is the
  figure the text's length was held to, in code points, an `int`; for every other constraint it is
  `None`. It is the bound and nothing of the text.
- **A text's length is counted in code points.** `min_length` and `max_length` counted the octets of
  the text's UTF-8, a lone surrogate three; they count its code points, a lone surrogate one. The
  figures stay: 1,024 by default and 8,192 at most. A text of characters beyond ASCII that was
  refused for its length is now refused for its form, since no part of a media type is beyond
  ASCII. The message of a `MediaTypeConstraintError` for a length says `code points` where it said
  `octets of UTF-8`. (ltr8-io/ltr8-http#28)
- **The library depends on ltr8-unicode-units**, `>=1.0,<2`, which answers the limits and has no
  dependency of its own. The module of its own that counted octets is gone. (ltr8-io/ltr8-http#28)
- The hub's suite is pinned at its commit that counts a limit in code points. (ltr8-io/ltr8-http#28)

### Added

- The first implementation: `MediaType`, the media type of RFC 9110 section 8.3.1 with the names of
  RFC 6838 section 4.2 and the suffixes of RFC 6839, with the read of a text, the canonical text,
  `is_media_type_name`, `MediaTypeParser` with the options `min_length`, `max_length`,
  `allow_parameters`, `types` and `suffixes` and the judgement `violation`, and the refusals
  `MediaTypeSyntaxError` and `MediaTypeConstraintError`. It passes the project's conformance suite
  and skips the cases of `octets`, which a `str` cannot hold. (ltr8-io/ltr8-http#17)
