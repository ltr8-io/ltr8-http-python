"""
A second reading of the contract, written from ``conformance/cases/README.md`` and the ABNF of RFC
9110 sections 5.6 and 8.3.1 and RFC 6838 section 4.2, and sharing no code with the library: no
pattern, one character at a time, by the code points of the text. ``test_differential.py`` holds the
library to it. It is slow and plain on purpose.
"""

from typing import NamedTuple

TCHAR = frozenset("!#$%&'*+-.^_`|~") | {chr(c) for c in range(0x30, 0x3A)}
TCHAR |= {chr(c) for c in range(0x41, 0x5B)} | {chr(c) for c in range(0x61, 0x7B)}
ALNUM = {chr(c) for c in range(0x30, 0x3A)} | {chr(c) for c in range(0x41, 0x5B)}
ALNUM |= {chr(c) for c in range(0x61, 0x7B)}
NAME_REST = ALNUM | set("!#$&-^_.+")


class Refusal(NamedTuple):
    reason: str
    place: int | None


class Read(NamedTuple):
    type: str
    subtype: str
    parameters: tuple[tuple[str, str], ...]


def _fold(text: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in text)


def octets(text: str) -> int:
    """The octets of UTF-8, a lone surrogate counting three as a character of U+0800 up does."""
    total = 0
    for char in text:
        code = ord(char)
        total += 1 if code < 0x80 else 2 if code < 0x800 else 3 if code < 0x10000 else 4
    return total


def media_type(  # noqa: PLR0911, PLR0912, PLR0915 -- one flat pass, plain on purpose
    text: str, least: int = 0, most: int = 1024
) -> Read | Refusal | str:
    """The reading, a ``Refusal``, or the name of the length option the text breaks."""
    size = octets(text)
    if size < least:
        return "MIN_LENGTH"
    if size > most:
        return "MAX_LENGTH"
    chars = list(text)
    n = len(chars)
    if "/" not in chars:
        return Refusal("NO_SLASH", None)
    slash = chars.index("/")
    sub_end = slash + 1
    while sub_end < n and chars[sub_end] not in (";", " ", "\t"):
        sub_end += 1
    if chars[:slash] == ["*"]:
        return Refusal("MEDIA_RANGE", 0)
    if chars[slash + 1 : sub_end] == ["*"]:
        return Refusal("MEDIA_RANGE", slash + 1)
    for first, last, which in ((0, slash, "TYPE"), (slash + 1, sub_end, "SUBTYPE")):
        if last - first < 1 or last - first > 127:
            return Refusal(which + "_LENGTH", first)
        for at in range(first, last):
            allowed = ALNUM if at == first else NAME_REST
            if chars[at] not in allowed:
                return Refusal(which + "_CHARACTER", at)
    seen: dict[str, str] = {}
    at = sub_end
    while True:
        begin = at
        while at < n and chars[at] in (" ", "\t"):
            at += 1
        if at == n:
            return (
                Refusal("TRAILING_WHITESPACE", begin)
                if at > begin
                else _done(chars, seen, slash, sub_end)
            )
        if chars[at] != ";":
            return Refusal("SEPARATOR", at)
        at += 1
        while at < n and chars[at] in (" ", "\t"):
            at += 1
        if at == n:
            return _done(chars, seen, slash, sub_end)
        if chars[at] == ";":
            continue
        name_at = at
        while at < n and chars[at] in TCHAR:
            at += 1
        if at in (name_at, n) or chars[at] != "=":
            return Refusal("PARAMETER_NAME", at)
        name = _fold("".join(chars[name_at:at]))
        at += 1
        if at == n:
            return Refusal("NO_VALUE", at)
        if chars[at] == '"':
            opened = at
            at += 1
            value = []
            while True:
                if at == n:
                    return Refusal("UNCLOSED_QUOTE", opened)
                c = chars[at]
                if c == '"':
                    at += 1
                    break
                if c == "\\":
                    if at + 1 == n or not (
                        chars[at + 1] in ("\t", " ") or 0x21 <= ord(chars[at + 1]) <= 0x7E
                    ):
                        return Refusal("QUOTED_PAIR", at)
                    value.append(chars[at + 1])
                    at += 2
                    continue
                if not (c in ("\t", " ") or 0x21 <= ord(c) <= 0x7E):
                    return Refusal("QUOTED_CHARACTER", at)
                value.append(c)
                at += 1
            text_value = "".join(value)
        else:
            value_at = at
            while at < n and chars[at] in TCHAR:
                at += 1
            if at == value_at:
                return Refusal("NO_VALUE", at)
            text_value = "".join(chars[value_at:at])
        if name in seen:
            return Refusal("DUPLICATE_PARAMETER", name_at)
        seen[name] = _fold(text_value) if name == "charset" else text_value


def _done(chars: list[str], seen: dict[str, str], slash: int, sub_end: int) -> Read:
    return Read(
        _fold("".join(chars[:slash])),
        _fold("".join(chars[slash + 1 : sub_end])),
        tuple(sorted(seen.items(), key=lambda pair: [ord(c) for c in pair[0]])),
    )


def canonical(read: Read) -> str:
    out = f"{read.type}/{read.subtype}"
    for name, value in read.parameters:
        plain = value != "" and all(c in TCHAR for c in value)
        written = (
            value if plain else '"' + "".join("\\" + c if c in '"\\' else c for c in value) + '"'
        )
        out += f";{name}={written}"
    return out


def is_name(text: str) -> bool:
    chars = list(text)
    return 1 <= len(chars) <= 127 and chars[0] in ALNUM and all(c in NAME_REST for c in chars[1:])
