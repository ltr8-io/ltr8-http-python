# Changelog

What each version of `ltr8-http` changed. The versions are the project's, the same in every port.

## Unreleased

### Added

- The first implementation: `MediaType`, the media type of RFC 9110 section 8.3.1 with the names of
  RFC 6838 section 4.2 and the suffixes of RFC 6839, with the read of a text, the canonical text,
  `is_media_type_name`, `MediaTypeParser` with the options `min_length`, `max_length`,
  `allow_parameters`, `types` and `suffixes` and the judgement `violation`, and the refusals
  `MediaTypeSyntaxError` and `MediaTypeConstraintError`. It passes the project's conformance suite
  and skips the cases of `octets`, which a `str` cannot hold. (ltr8-io/ltr8-http#17)
