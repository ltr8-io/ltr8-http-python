"""
The README's examples, run as they are written, and the figures it states of the limits and of the
suite. In an example, an expression with a comment after it has the value whose ``repr`` the
comment is.
"""

import ast
import re
import sys
from pathlib import Path
from typing import Any

import pytest

import ltr8.http as library
from ltr8.http import MediaType, MediaTypeParser

README = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
# The prose as one line, which is wrapped.
PROSE = " ".join(README.split())
# A block within a list is indented, and so is its fence.
_BLOCK = re.compile(r"^( *)```python\n(.*?)^\1```$", re.MULTILINE | re.DOTALL)
_STATED = re.compile(r"  # (.*)$")


class _Stated(ast.NodeTransformer):
    """Passes each expression that has a comment to ``check``, with the comment."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self.count = 0

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        assert node.end_lineno is not None
        comment = _STATED.search(self._lines[node.end_lineno - 1])
        if comment is None:
            return node
        self.count += 1
        arguments = [node.value, ast.Constant(comment[1])]
        return ast.Expr(ast.Call(ast.Name("check", ast.Load()), arguments, []))


def test_the_examples_answer_as_written() -> None:
    def check(value: object, stated: str) -> None:
        assert repr(value) == stated

    # One after another, as a reader meets them, so a later one uses the names of an earlier.
    names: dict[str, Any] = {"check": check}
    blocks = _BLOCK.findall(README)
    assert len(blocks) == README.count("```python") == 6
    stated = 0
    for indent, block in blocks:
        source = "".join(line.removeprefix(indent) for line in block.splitlines(keepends=True))
        transformer = _Stated(source.splitlines())
        tree = ast.fix_missing_locations(transformer.visit(ast.parse(source)))
        exec(compile(tree, "README.md", "exec"), names)
        # A comment after anything but an expression would not be checked.
        assert transformer.count == len(re.findall(_STATED.pattern, source, re.MULTILINE))
        stated += transformer.count
    assert stated == 19


def test_names_every_public_name() -> None:
    for name in library.__all__:
        assert f"`{name}" in README, name


def test_states_the_limits_and_the_conformance_counts() -> None:
    assert "| A media type | 1,024 | 8,192 |" in PROSE
    assert "3,159 cases of 16 files" in PROSE
    assert "skips the 310 cases of octets that are no UTF-8" in PROSE
    assert "it runs the 7 cases of one" in PROSE
    assert "It runs 2,849 and skips 310" in PROSE
    # The figures are those the library holds.
    assert MediaTypeParser(max_length=8192).max_length == 8192
    with pytest.raises(ValueError, match="above 8192"):
        MediaTypeParser(max_length=8193)
    with pytest.raises(ValueError, match="is 0, and admits nothing"):
        MediaTypeParser(max_length=0)
    assert MediaType.parse("a/b;c=" + "d" * 1018)
    assert len("a/\U000000e9".encode()) == 4
    assert "`a/` and U+00E9 are of 4 octets" in PROSE
    assert "a lone surrogate, which UTF-8 does not encode, counts 3" in PROSE
    assert MediaTypeParser(min_length=7).try_parse("a/" + chr(0xD800)) is None
    assert MediaTypeParser(min_length=5).try_parse("a/" + chr(0xD800)) is None  # refused, not short
    assert MediaTypeParser(min_length=1024).min_length == 1024


def test_states_the_reasons_the_refusals_and_what_the_library_judges_by() -> None:
    assert "`NO_SLASH` names no position, and its index is -1" in PROSE
    assert "`MEDIA_RANGE`" in PROSE
    assert "Python 3.11 or later" in PROSE
    assert sys.version_info >= (3, 11)
    assert "it is a `TypeError`" in PROSE
    with pytest.raises(TypeError):
        MediaTypeParser(max_length=True)
    # The claims of the rules a newcomer meets.
    assert MediaType.is_valid("text/plain;")
    assert MediaType.is_valid("text/plain;;a=b")
    assert not MediaType.is_valid("text/plain ")
    assert not MediaType.is_valid("text/a:b")
    assert MediaType.parse("a/b;title*=x").parameters == {"title*": "x"}
    assert not MediaType.is_valid("a/b;a=1;A=2")
    assert not MediaType.is_valid("text/*")
    assert not MediaType.is_valid("*/*")
    assert MediaType.parse("a/b+").suffix == ""
    assert MediaTypeParser(suffixes=["json"]).is_valid("application/json")
    assert MediaTypeParser(suffixes=["json"]).is_valid("a/b+json")
    assert MediaType.parse('a/b;c="\\\\"').parameters == {"c": "\\"}
    assert str(MediaType.parse('a/b;c="x y"')) == 'a/b;c="x y"'


def test_states_each_figure_of_the_costs_it_names() -> None:
    assert "A part of a larger text is not copied" in PROSE
    assert "**The worst memory is 29 times the octets**" in PROSE
    # 1,296 parameters of two characters make a text of 6,483 octets.
    names = "zyxwvutsrqponmlkjihgfedcba9876543210"
    text = "a/b" + "".join(f";{a}{b}=1" for a in names for b in names)
    assert len(text) == 6_483
    assert len(MediaTypeParser(max_length=8192).parse(text).parameters) == 1_296
    assert "`;` repeated" in PROSE
    assert len("a/b" + ";" * 8189) == 8192
