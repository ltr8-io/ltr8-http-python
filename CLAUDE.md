# ltr8-http — the media type of RFC 9110, RFC 6838 and RFC 6839, the field grammar and Accept

A Python library, `ltr8.http`. Its one runtime dependency is ltr8-unicode-units, 1.0 and below 2.
Every module but `__init__.py` is private:

| File | What it holds |
|---|---|
| `_read.py` | The read: the range that `pos` and `endpos` give, the judgement of the length, the order the contract judges in, the loop over the parameters, and the fault of a text, a plain tuple |
| `_format.py` | `MediaTypeFormat`: its options, its reads and writes, its refusal protocols and the library's refusals |
| `_media_type.py` | `MediaType`, its canonical text, and `is_media_type_name` |
| `_fields.py` | RFC 9110 section 5's grammar of a field, as functions: `tchar`, `token`, whitespace, the runs of each, the list rule, `quoted-string`, the writer of a parameter's value, `field-value` |
| `_accept.py` | `MediaRange` and `Accept`, the weight of RFC 9110 section 12.4.2, and the read of a range and of a field, which answers a fault and raises nothing |
| `_accept_format.py` | `AcceptFormat`: its bounds, its reads and writes, its refusal protocols and the library's refusals |
| `_errors.py` | The refusals, their messages, and the types of their values |

**The value is the library's own `MediaType`, which holds the type, the subtype and the parameters
as plain strings.** Python has no type that holds a media type exactly: `email.headerregistry`
reads more than RFC 9110 does and gives no reason (`tests/test_host.py` runs each claim). The text
is a `str`, and no read takes `bytes`. The port reads the grammar itself and uses the host for
nothing that judges a character: no pattern has a group, a look, a possessive run or a class of
the host's, and `str.lower` is applied only to a name already found to be ASCII.

`README.md` is the account a consumer reads. Outstanding work is the hub's issues, and this
repository keeps no list of its own.

This repository is the Python port of the ltr8-http project, one library in several languages,
managed from its hub, `../ltr8-http` ([ltr8-io/ltr8-http](https://github.com/ltr8-io/ltr8-http)),
whose `CLAUDE.md` describes the flow across repositories. The hub holds what every port shares:

- the issues, for every port: this repository takes none;
- `conformance/cases/`, the conformance suite, whose `README.md` is the contract of what every port
  answers. The tests here read it at the hub commit `SUITE_PIN` names;
- `docs/surface.md`, each public name in each language;
- `docs/differences.md`, the differences between ports that are deliberate, and the capabilities a
  port lacks. This port lacks `octets`, and 471 cases are skipped;
- `docs/releasing.md`, the rules every release keeps.

Three of the project's rules bear on every change here:

- **No port is the reference.** RFC 9110, RFC 6838 and RFC 6839 are, and the hub's contract. What
  another port answers settles nothing.
- **A change starts from an issue at the hub**, which a commit and a pull request name as
  `Refs ltr8-io/ltr8-http#N` and never close. Issues are off in this repository, and third parties
  cannot open pull requests here (`CONTRIBUTING.md`).
- **The ports agree on `MAJOR.MINOR`, and the patch is this port's own.** A minor or major
  version is released in every port together, on the owner's word, and this port with nothing to
  change still releases the number. A patch is this port's alone: a fix to a defect against the
  suite, to the cost or to the build, or packaging Python alone needs. It changes no surface and
  no answer the suite asks for, and moves no other port's number. A prerelease is this port's own
  and claims no alignment.

## Provenance

Written from the hub's documents, its conformance suite, and the RFC Editor's text of RFC 9110
sections 5.6.2 to 5.6.6 and 8.3, RFC 6838 sections 4.2 and 4.3, and RFC 6839 sections 1 to 3.1 and
the start of 4.1, and from no other port's code. The errata that the RFC Editor lists for RFC 9110
that touch these sections are 7419 and 7138, and neither changes an answer; RFC 6838 has none, and
RFC 6839's one, 4367, is of the encoding considerations of `+json`. The tests that are not the
suite's are this port's own, and so is the second reading that `tests/reference.py` is, which
`tests/test_differential.py` holds the library to.

## Build

**This list is the CI job, in order** (`.github/workflows/ci.yml`).

```bash
python -m pip install --upgrade pip  # a dependency group needs pip 25.1 or later
python -m pip install --group dev
ruff check
ruff format --check
mypy                                 # --strict, over src and tests
scripts/fetch-suite.sh               # the conformance suite, into .suite/, at SUITE_PIN
pytest
python -m build
twine check --strict dist/*
scripts/smoke.sh                     # installs the wheel into a fresh environment, imports it
```

CI runs the job on Python 3.11.0, the oldest `pyproject.toml` admits, on `ubuntu-24.04`, which
`actions/setup-python` offers 3.11.0 to 3.11.14 and `ubuntu-26.04` nothing older than 3.11.15; and
on the newest released line, 3.15, on `ubuntu-26.04`. The names of the two jobs, `Python 3.11` and
`Python 3.15`, are what `main`'s protection asks for. CPython 3.11.0 to 3.11.4 has a fault in
`re`: **nothing in the body of a possessive or atomic group may fail at or after a repeat**, and a
look-ahead that holds a repeat fails in the same way. So `%[0-9A-F][0-9A-F]` is right in such a
group and `%[0-9A-F]{2}` is not, and `(?:_[0-9][0-9]*+)*+` is right and `(?:_[0-9]++)*+` is not.
This library has no such group, which `tests/test_host.py` holds of every pattern, and the whole
suite is also run by hand on 3.11.4 before a change to a pattern.

- The tests run against `src/`, with nothing installed. `scripts/smoke.sh` takes the one wheel in
  `dist/`, so `dist/` holds only what the build just left there.
- `scripts/fetch-suite.sh` takes the suite from the sibling checkout `../ltr8-http` where that
  holds the commit, and otherwise from GitHub, with no token. A suite that is not fetched, or is of
  another commit, fails the tests and is never skipped.
- `LTR8_HUB_HTTP` names another directory of the hub's suite to read the cases of. A git checkout of
  the hub is held by its own commit: its `HEAD` must be `SUITE_PIN`, nothing under its
  `conformance/` may differ from that commit, each file compared with the commit's blob so that no
  index flag or ignore hides a change, and a `PIN` in it is not read. Any other directory is held by
  its `PIN`, as `.suite/` is. To try a change to the suite before the pin moves, commit it in a
  clone of the hub, set `SUITE_PIN` to that commit in the working tree alone, uncommitted, and name
  the clone. With it, the hub's `ltr8cases.py plant` shows that the reader finds a fault: give
  `--out` a directory `conformance/cases` within one that holds a `PIN` of the pin, and name that
  directory.
- `python scripts/measure.py` prints the time and the memory of a read and of the dearest refusal
  at the greatest length, which the README's What a read costs states. No test holds a clock.

## Shipping a change

Every change reaches `main` through a pull request, prose included.

1. The change serves an issue at the hub, unless it is of prose alone. It is made on a branch from
   an up-to-date `main`.
2. A fix starts from its test, seen to fail without it.
3. The whole of Build passes on Python 3.11 and on 3.15, each in an environment of its own.
4. `README.md` and the Invariants below are true of the branch, and `CHANGELOG.md` has what a user
   sees, under `## Unreleased`.
5. Each commit and the pull request name the issue as `Refs ltr8-io/ltr8-http#N`, never with a
   closing keyword.
6. A CI result is believed only once its run is matched to the head commit by its SHA
   (`gh run list --commit <sha>`).
7. A pull request of code is read by someone who did not write it. The manager merges it, with a
   merge commit, and deletes its branch.

## Releasing

A version published on PyPI is permanent, and no version is set anywhere until the owner has agreed
it. `pyproject.toml` holds the next development version, `1.0.1.dev0`, and no classifier
`Private :: Do Not Upload`, which has PyPI refuse a package. `pyproject.toml` names the author the owner chose.

1. Before the first tag, the owner makes the environment `pypi` in this repository, with themselves
   as required reviewer and the tags `v*` alone admitted, and a pending trusted publisher on PyPI:
   owner `ltr8-io`, repository `ltr8-http-python`, workflow `release.yml`, environment `pypi`.
   Without the environment the workflow would wait for nobody.
2. A pull request, the release change, sets `version`, in PEP 440's spelling, and heads the
   changelog's `## Unreleased` section with the version and the day, `## <version> - <day>`.
   `SUITE_PIN` is already the hub commit tagged `vMAJOR.MINOR.0`.
3. CI is green for the release change's merge commit on `main`, matched by its SHA, and that
   commit, and no other, is tagged `v<version>`, on the owner's word.
4. The tag runs `.github/workflows/release.yml`. It refuses a tag that is not the version or is not
   on `main`, runs the CI job's steps once, on the newest Python 3.11, keeps the sdist and the wheel
   as the run's `dist` artifact, and waits at the environment for the owner. The owner looks at
   what was built and approves the deployment, which publishes. Nothing else publishes it.
5. Where the day PyPI gives the version differs from the changelog's, a pull request corrects the
   changelog. A pull request sets `version` to the next development version.

## Conventions

- Python 3.11, and one runtime dependency, `ltr8-unicode-units>=1.0,<2`: the family's rule allows
  the ltr8 libraries and nothing else. The dev tools are the `dev` dependency group, each pinned
  exactly, with the dependency at 1.0.0 so that the tests, which run from `src/`, find it.
- `ltr8` is a namespace package, with no `src/ltr8/__init__.py`.
- **A comment says why, never what.** Present tense, current contract. The public surface is the one
  place a docstring says what.
- A behaviour is pinned by a test that asserts results exactly. A message is compared whole.
- No control character, bidirectional control or lone surrogate in source or tests, nor a character
  beyond ASCII: an escape, written `\U000000e9` and not the character. A lone surrogate is
  `chr(0xD800)`.
- An internal contradiction is an explicit `raise AssertionError(...)`, never an `assert` statement
  in `src/`, which `python -O` strips.
- A refusal is raised where it is made, by `raise _syntax(...)`, and never held by a name of the
  frame that raises it: the error, its traceback and the frame would be a cycle that waits for the
  collector. It is raised outside any `except` block, so that no `__context__` holds the text.
- No pattern has a group, a look, a branch, a possessive or atomic run or a class of the host's
  (`\d`, `\s`, `\w`, `$`, `re.IGNORECASE`): each is a class of ASCII ranges, run along the text
  with `match`, `search` or `fullmatch` over `(text, pos, endpos)`, never over a copy.
- 100 columns, prose and code, tables and URLs excepted. `ruff format` wraps no comment.
- **No test reads a clock.** A rule that a read looks no further is held by what it looks at, or by
  the memory it holds.

## Invariants

Each is easy to break silently; the test that holds it is named, and was seen to fail with the rule
broken, but for one: the length's order, the least first, cannot be seen to fail, since a
`min_length` above the `max_length` makes no format, so that no text is refused for both.

- **Every case of the suite is asked**: 18,459 at the pin, of version 3 of the case format, of
  which 17,988 are run and 471, the cases of `octets` (the port lacks that capability), are
  skipped: the 385 of a lone surrogate, the 164 of `QUOTED_CHARACTER`, the 380 of
  `write_options`, the 421 of `write_reasons` and the 188 of `count` among those run. The suite's
  reader is `tests/hub/`, the same bytes in every Python port, copied from ltr8-datetime-python,
  and `tests/hub_adapter.py` is this port's adapter of it, the one file that names the library.
  The count of each file and each capability is asserted, and the capabilities, the README's
  tables, its own sections and the spellings out of bounds are held to the adapter's listing both
  ways (`test_hub_suite.py::test_the_suite_passes`). Each case is asked of every read of the format
  made of its options, of `STANDARD` where it sets none and of one made with the reader's caller
  refusals, of a `str` and of a range of one in a larger text, of every write and every check, and
  each figure of the run is the adapter's exactly, and held to a count of the case files
  (`::test_the_figures_are_counted_from_the_cases`). A case is never changed to fit the port. A
  refusal is compared exactly, its kind, its reason or constraint, its index, its count and its
  bound, of a read and of a write, and holds nothing of the caller's text or its surroundings in a
  range. A string of fewer than three code points is not looked for whole, and 588 refused cases
  have a text of one or two; each format that reads a text names its whole input as a part
  (`hidden_parts`), which is held where the text read again with its letters and digits moved
  gives the same refusal, and the reads where it gives another are counted under `NOT HELD:`.
- **What the adapter states and no reader holds** is listed first in the run's notes, under
  `NOT HELD:`: the four sections of the README stated as asking a port nothing, The reasons, The
  options, The choices and The tools; each format's naming of its whole input as a part no refusal
  holds, and the reads in which moving it changed the refusal, so that nothing was held; and the
  two formats of no such part, `token-or-quoted-string` and `accept-weight`, which read no text;
  and `is_ows_char`, `is_media_type_name` and `is_tchar`, each stated `ranged=False`, so that no
  range of a text is asked of it. No write declines a value. Six values of the suite, of 8,193 code
  points, are made by the library's own makers, since no public read makes them:
  `choice-length-limit.write-upper-bound.3` and `.4` by `MediaType._of`,
  `choice-accept-length.write-upper-bound.11` and `.12` by `MediaRange._made`, and
  `choice-accept-length.write-upper-bound.4` and `.5` by `Accept._of`. A seventh,
  `choice-accept-length.write-upper-bound.6`, is read from its ranges joined by bare commas, a text
  of 8,192. Every other value is read from its canonical text, by a format whose `max_length` is
  8,192.
- **The list rule is asked of a range too.** Its answer is an array of places, and the reader
  maps the `from` and `to` of each (`indexes=("[].from", "[].to")`), so each of the 1,231 cases of
  `list-elements` is asked of a range of a larger text in each of its forms;
  `tests/test_fields.py` walks a list in a range as well
  (`::test_a_list_in_a_range_is_walked_as_alone_each_place_from_the_larger_text_s_start`).
- **A suite that is not fetched, or is of another commit, fails** and never skips
  (`::test_a_checkout_at_another_commit_or_none_is_a_fault` and
  `::test_the_environment_names_a_checkout_held_to_the_pin`). Each plant the hub's tool makes, and
  each table of the README planted, fails the reader alone by the hold it names
  (`::test_each_plant_of_the_hub_fails_by_its_hold`,
  `::test_each_table_of_the_readme_is_held_both_ways`), but one: the tool's plant of a
  `max_length` of 7 on `choice-accept-length.write-default.1`, a value written in 1,024 code
  points, which the port refuses, so that the case fails beside the fault named. So does
  an answer planted in the library: each entry point answered wrong, or left out, fails the first
  case that asks it (`::test_each_entry_planted_wrong_fails`, `::test_each_entry_left_out_fails`).
- **The suite's reader passes over nothing it does not know**: `tests/hub/test_reader.py` runs it
  over a made-up library and hub (`tests/hub/made_up.py`), each of whose plants fails by the hold
  that catches it. The reader knows nothing of media types, so that another port can take it.
- **No test is skipped**: a skip would pass where the suite is not fetched (`tests/conftest.py`,
  `tests/hub/test_reader.py::test_no_test_is_skipped`).
- **The library agrees with a second reading** that shares no code with it, hand-coded from the
  contract, one character at a time, over every text of a small alphabet to six characters, over
  every one after `a/b`, over random texts with options, over names, and over a text of many
  parameters in descending order (`test_differential.py`).
- **The length is the code points of the text as written, judged before any character is
  read**, the least first, which no test can see fail (`test_limits.py::
  test_the_least_is_judged_before_the_most_and_before_any_character_is_read`,
  `::test_a_text_is_counted_in_code_points_whatever_the_octets_of_its_characters`). A lone surrogate
  counts one, and a part of a larger text has its own length
  (`::test_a_part_of_a_larger_text_is_counted_by_its_own_length`).
- **The default is 1,024 and the upper bound 8,192**, each read and refused one code point
  beyond (`test_limits.py::test_the_default_admits_1024_code_points_and_refuses_one_more`,
  `::test_the_upper_bound_is_8192_code_points_and_no_more`). Options that admit nothing make no
  format, each rule once, with its message
  (`test_options.py::
  test_options_that_admit_nothing_make_no_format_each_rule_once_with_its_message`).
- **A text over the limit is refused without a look at it or a copy of it**, whatever its size
  (`test_limits.py::test_a_text_over_the_limit_is_refused_without_a_look_at_it_or_a_copy`), and a
  text within the limit that is beyond ASCII is counted with no copy
  (`::test_a_text_within_the_limit_beyond_ascii_is_counted_without_a_copy`). The limits agree with
  the count of code points over every short text
  (`::test_the_limits_agree_with_the_count_of_code_points_over_every_short_text`).
- **A read holds at most 34 times its octets**, 32 on Python 3.12 and later, for the dearest text
  that `scripts/measure.py` finds by search: 1,373 parameters in 8,190 octets, the 51 names of one
  character with values of two characters, then names of two in descending order with values of
  two. The names are of all 51 characters that a name may have once its case is folded. The most
  parameters of distinct names, 1,637, hold 28 times, and a value of one character is shared where
  one of two is made. A refusal after the last parameter holds 27 times, and a quoted value that is
  all escapes 21. Each
  figure of the README's tables is held within 5% or 0.3 KB by its row, and `scripts/measure.py`
  asserts the result and the octets of each text it prints
  (`test_costs.py`, each test, and
  `test_limits.py::test_a_read_holds_a_small_multiple_of_the_code_points_of_its_text`). A repeated
  name is found by a dictionary of the names folded, so that the time is linear
  (`test_differential.py::test_agrees_with_a_text_of_many_parameters_in_descending_order`).
- **The reasons and indexes are the contract's**, an index in code points from the start of the text
  passed, with a character beyond U+FFFF before it
  (`test_refusals.py::test_the_reason_the_index_and_the_message_are_these`,
  `test_ranges.py::test_an_index_counts_from_the_start_of_the_text_in_code_points`). `index` is
  `None` in two cases, `NO_SLASH` and `PARAMETER` of a write of a `MediaType`, and an `int` for
  every other refusal.
- **No pattern has a group, a look, a possessive run or a class of the host's, and none names a
  character beyond `~`, the last printable of ASCII** (`test_host.py::
  test_no_pattern_of_the_library_has_a_group_a_look_or_a_possessive_run_or_leaves_ascii`),
  and the guard finds each form that the fault of CPython 3.11.0 to 3.11.4 is in
  (`::test_the_guard_finds_each_form_that_the_fault_of_cpython_3_11_4_is_in`). A character is judged
  against ASCII's and never by the host's classes
  (`::test_a_character_is_judged_against_ascii_and_never_by_the_hosts_classes`,
  `::test_a_line_end_after_a_name_is_no_end_of_the_text`,
  `::test_the_hosts_whitespace_is_not_the_grammars`).
- **What the host reads loosely is stated, and each claim is run**
  (`test_host.py::test_the_hosts_header_reader_takes_what_the_library_refuses` and
  `::test_the_hosts_header_reader_refuses_or_notes_what_the_library_reads`).
- **A refusal holds nothing of the text**: the message is exactly the one stated, for every reason
  and constraint, and quotes nothing; no attribute holds it; `__context__` and `__cause__` are None
  (`test_refusals.py::test_the_reason_the_index_and_the_message_are_these`,
  `::test_no_attribute_holds_the_text_and_the_context_and_cause_are_empty`,
  `::test_a_constraint_is_named_and_the_message_is_as_stated`). A refusal by an option holds no
  media type. A refusal pickles and copies whole (`::test_pickles_and_copies_whole`), leaves no
  cycle (`::test_a_refusal_leaves_no_cycle_for_the_collector`), says the same where
  `sys.set_int_max_str_digits` is low, and the error types are those the surface names
  (`::test_the_error_types`).
- **A media type is immutable, hashable, equal where its parts are, and made by a read alone**: two
  that differ only in their text are equal with one hash and one canonical text, and it pickles
  and copies whole (`test_media_type.py::test_a_media_type_does_not_change`,
  `::test_two_media_types_that_differ_only_in_their_text_are_equal_and_hash_alike`,
  `::test_nothing_makes_a_media_type_but_a_read`, `::test_pickles_and_copies_whole`,
  `::test_a_pickle_makes_no_media_type_that_a_read_does_not`). It keeps nothing of a larger text
  (`::test_a_media_type_keeps_nothing_of_a_larger_text`).
- **A name is folded by ASCII's letters alone**: `parameter(name)` finds a parameter by any ASCII
  case, and the Kelvin sign is no `k`
  (`test_media_type.py::test_a_parameter_is_asked_by_its_name_in_any_ascii_case`). Only `charset`'s
  value is folded (`::test_a_value_is_a_token_as_written_and_charset_alone_is_folded`). The
  parameters are in ascending order by code points
  (`::test_the_parameters_are_in_ascending_order_of_their_names_by_code_points`).
- **A text is a `str`**, and `bytes` is a `TypeError`, also from a read whose name begins `try_`
  (`test_media_type.py::test_a_text_that_is_not_a_str_is_a_type_error`). The text is positional only
  and a position is an integer (`test_surface.py::
  test_the_reads_take_the_text_by_place_and_the_range_by_either`,
  `test_ranges.py::test_a_position_that_is_no_int_is_a_type_error`).
- **A `str` subclass is read as the `str` it is**: a subclass that overrides every method fails
  where one is run, and the values hold plain strings
  (`test_media_type.py::test_the_values_are_plain_strs_whatever_the_text_was`,
  `test_refusals.py::test_the_refusal_of_a_str_subclass_shows_nothing_of_its_own`).
- **`pos` and `endpos` are held to the text as `re` holds them**, and what stands around a part
  changes no answer and is not copied (`test_ranges.py`, in each of its tests).
- **An option is a whole number, and a `bool` is none**, made a plain `int` before it is compared
  (`test_options.py::test_an_option_is_made_a_plain_int_before_it_is_compared`,
  `::test_an_option_that_is_of_a_wrong_type_is_a_type_error`). A format holds plain values and not
  the caller's objects, is equal to another of the same options, hashes alike, pickles whole and is
  immutable (`::test_a_format_holds_plain_values_and_not_the_callers_objects`,
  `::test_two_formats_of_the_same_options_are_equal_hash_alike_and_copy_whole`,
  `::test_a_format_is_immutable`). Every option is by keyword
  (`::test_every_option_is_by_keyword`).
- **Two formats made of the same options, once resolved, are equal**, and equal formats answer
  every text alike, with one hash, one `repr` and one pickle, whatever order, case, repeats or
  iterable the names came in, and an option given what unset is is no option. Many names are shown
  and pickled in ascending order, which a set's order would break (`test_options.py::
  test_two_formats_of_the_same_options_are_equal_hash_alike_and_copy_whole`,
  `::test_many_names_are_shown_and_pickled_in_ascending_order_whatever_order_they_came_in`).
  An `AcceptFormat` shows, pickles and copies each bound that is not its default, `min_length` 1
  and `max_length` 1 among them
  (`test_accept.py::test_each_bound_given_is_shown_pickled_and_copied_from_the_least_that_is_one`).
- **No method of a `str` subclass is called by a read, a write or a check**, nor any attribute of
  it asked: a subclass that records each call of its own is read and written as the plain `str`,
  whole and in a range, accepted and refused for each reason, length and option
  (`test_subclasses.py::test_a_str_subclass_is_read_and_written_as_the_str_it_holds`), and so by
  each question of the field grammar and each read of an `AcceptFormat`
  (`::test_a_str_subclass_is_read_by_the_field_grammar_and_accept_as_the_str_it_holds`). A name of
  an option is made a plain `str` by `str.__str__`, so that a subclass whose `__eq__` and
  `__hash__` lie is held as the name it holds
  (`::test_a_name_of_an_option_is_judged_as_the_plain_str_it_holds`). A type is asked of `type`,
  and never of `isinstance`, which asks an object's `__class__`
  (`::test_an_object_that_says_it_is_a_str_is_refused_as_no_str`).
- **No method of a `str` subclass is run by an option or a read**: a name of `suffixes` is judged
  for a `+` as the plain `str` it is (`test_options.py::
  test_no_method_of_a_str_subclass_in_an_option_is_run`), a text's code points are counted
  without the subclass's `__len__`
  (`test_media_type.py::test_a_loud_text_beyond_ascii_is_counted_without_a_method_of_its_own`), and
  `parameter()` folds every capital of ASCII, `A` to `Z`
  (`::test_a_parameter_is_found_by_each_upper_case_letter_of_ascii`).
- **Neither class can be subclassed**, and a write reads the private fields
  (`test_options.py::test_neither_class_can_be_subclassed_at_runtime` and
  `::test_a_write_reads_the_fields_and_not_the_properties`).
- **Nothing keeps the text read or a refusal of it**, by a weak reference to a `str` subclass,
  with the collector off
  (`test_media_type.py::test_nothing_keeps_the_text_that_was_read_or_refused`).
- **A parameter under `refuse_parameters` is the text's syntax**, `PARAMETER` at its first
  character, after the `;` and the spaces and tabs that follow it, before any fault of its own; an
  empty parameter is none, and a fault before the parameters and the length come first
  (`test_options.py::test_refuse_parameters_refuses_a_parameter_as_syntax_at_its_first_character`,
  `::test_refuse_parameters_admits_a_media_type_of_no_parameter`). A write of a media type with a
  parameter under it is refused for `PARAMETER` through the write refusal's `syntax`, with an
  `index` of `None`, as the contract's write of a value names none; a write of a text, whole or by
  parts, keeps the read's index
  (`test_format.py::test_refuse_parameters_refuses_as_syntax_and_a_value_written_names_no_index`).
- **The options on the media type are judged after the text, in the order `types`, `suffixes`**,
  and a list is a set. A write of a media type judges the length of its canonical text, counted and
  not made, then a parameter under `refuse_parameters`, and then the options on the value
  (`test_options.py::test_the_options_are_judged_in_order_and_the_first_broken_is_named`,
  `::test_a_list_is_a_set`,
  `::test_a_write_judges_a_value_by_the_length_of_its_canonical_text_and_then_the_options`).
- **A refusal of the caller's is handed the very text, the range held to it, the format and why**,
  and is called only where a read or a write refuses: a quiet read, the check and each
  `is_writable_*` make no exception and call no refusal; a write refusal is handed text and never a
  `MediaType`, and of a length no text
  (`test_format.py::test_a_read_refusal_is_handed_the_very_text_the_range_the_format_and_why`,
  `::test_a_quiet_read_and_the_check_call_no_refusal_and_make_no_exception`,
  `::test_a_write_refusal_is_handed_text_and_never_the_media_type`).
- **What a format reads, it writes**, and its canonical text reads back to it; it is refused only
  where it is shorter than `min_length`, and is never longer than the text read
  (`test_format.py::test_what_a_format_reads_it_writes_and_reads_back_but_for_the_least_length`,
  `::test_a_refused_write_answers_nothing_and_a_written_text_reads_back`). Parts that no read hands
  a value function are a `ValueError` of their own, after the length
  (`::test_parts_that_no_read_hands_are_a_value_error_after_the_length`).
- **A caller binds each type by shape alone**: one read of a text and one write for `MediaType`
  and for `str` (`test_format.py::test_a_caller_binds_each_type_by_shape`).
- **Every type hint of a public class and function resolves**
  (`test_surface.py::test_every_type_hint_resolves`). No module has
  `from __future__ import annotations` (`::test_no_module_postpones_its_annotations`).
- **The wheel holds nothing outside `ltr8/http/`** (`scripts/smoke.sh`), and `ltr8` is a namespace
  package (`test_surface.py::test_is_published_in_a_namespace_package`).
- **The public surface is exactly what `test_surface.py` lists.** The least is public: a name can be
  added after 1.0.0 and not removed (`test_surface.py::test_publishes_these_names` and
  `::test_publishes_these_members`).
- **The README's examples answer as they are written, and its figures of the limits and of the suite
  are held** (`test_readme.py`).

## Its design in Python

These are this port's own choices, in Python's idiom.

- The value is `MediaType`, of the type, the subtype and the parameters, with a read-only mapping
  of the parameters in name order made when it is read. `MediaType(...)` is a `TypeError`. A pickle
  holds the canonical text and reads it again.
- A `bytes` text is a `TypeError`, so the port reads no octets: it lacks the capability `octets`,
  310 cases are skipped, and the 7 of a lone surrogate are run. An index, `pos` and `endpos` count
  code points. The length of a text is its code points, a lone surrogate one, as ltr8-unicode-units
  counts a `str`'s range, so that every port refuses the same texts. A text is never encoded to be
  counted.
- The reads and writes are a format's, `MediaTypeFormat`, as the other ports' are; its
  constructor is the builder, and `MediaTypeFormat.STANDARD` is the format of no option. A read
  answers a fault as a plain tuple, and only the raising read makes it the exception its refusal
  answers, raised outside any `except` block.
- An option is unset where it is `None`, and a 0 is a number. A format holds its options resolved:
  each length and `refuse_parameters` at its value where unset, and each list folded, without a
  repeat, a `frozenset`. Equality, hash, `repr`, pickle and the properties follow that, `repr` and
  pickle with the names in order, so two formats made of the same options, once resolved, are
  equal (`test_options.py::
  test_two_formats_of_the_same_options_are_equal_hash_alike_and_copy_whole`).
- Neither class can be subclassed, at run time: `__init_subclass__` raises `TypeError`, since
  `@final` binds a type checker alone and a subclass could change what a write and `==` read. A
  write reads the private fields.
- The reasons and constraints are strings, `Reason` and `Constraint`, the suite's, and a constraint
  is its option's name in upper case. **`index` is `int | None`, and `None` in two cases**, which
  name no position: `NO_SLASH`, and `PARAMETER` of a write of a `MediaType`, which writes no text
  the caller gave. -1 would be an index in Python, where `text[-1]` is the last character.
- **A refusal by an option holds no media type** and no text: a media type holds the text's
  parameters, so it is as unsafe to log as the text. A caller reads the text with no
  option on the media type and asks `fmt.is_writable(media_type)`, or gives a refusal
  of its own, which is handed the text and where the parts stand.
- `try_read` answers None for every refusal, and only for a refusal: a wrong type still
  raises. `is_valid` answers what `try_read(...) is not None` would, and makes no value.
- The loop over the parameters is Python's, one step for each, and each step reads a run in C. A
  repeated name is found in a dictionary. The parameters are sorted once.
- A value is a token as written and a quoted string without its quotes; the escapes of a quoted
  value are read by cutting the stretches between the backslashes, with no group.
- The port has no read of octets as a text, and no read that answers why a text is refused without
  raising it, for the surface asks neither of Python.
