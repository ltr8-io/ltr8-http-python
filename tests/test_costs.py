"""
What a read costs, as the README states it: each text of its tables is the one that
``scripts/measure.py`` builds, and the memory of its read is held to the figure of its row. No test
holds a clock, so the times are the README's own.
"""

import gc
import importlib.util
import re
import sys
import tracemalloc
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from ltr8.http import MediaTypeParser
from tests.test_readme import PROSE, README

ROOT = Path(__file__).resolve().parent.parent


def load_measure() -> ModuleType:
    """The script that prints the figures, loaded as the module it is."""
    spec = importlib.util.spec_from_file_location("ltr8_http_measure", ROOT / "scripts/measure.py")
    if spec is None or spec.loader is None:
        raise AssertionError("scripts/measure.py cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MEASURE = load_measure()
ROWS: list[Any] = MEASURE.rows()
# Python 3.11's dictionaries and strings are larger than 3.12's, which are alike to 3.15's.
COLUMN = 4 if sys.version_info < (3, 12) else 5


def _table() -> dict[str, list[str]]:
    table = {}
    for line in README.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 6:
            table[cells[0]] = cells[1:]
    return table


def _kilobytes(cell: str) -> float:
    found = re.fullmatch(r"([0-9.]+) KB", cell)
    assert found is not None, cell
    return float(found[1])


def test_every_text_of_the_script_is_a_row_of_the_readme_and_the_other_way() -> None:
    table = _table()
    labels = {row.label for row in ROWS}
    assert labels <= set(table), labels - set(table)
    assert set(table) - labels <= {"One read", "The dearest refusals", "---"}


@pytest.mark.parametrize("row", ROWS, ids=[row.label for row in ROWS])
def test_a_read_holds_what_its_row_states(row: Any) -> None:
    label, text, result, octets = row
    cells = _table()[label]
    assert int(cells[0].replace(",", "")) == octets == len(text)
    parser = MediaTypeParser(max_length=8192)
    peak = MEASURE._peak(parser.parse, text)
    stated = _kilobytes(cells[COLUMN - 1]) * 1000
    # A figure is stated to three digits or to a tenth of a kilobyte, and is good within 5%.
    assert abs(peak - stated) <= max(0.05 * stated, 300), (label, peak, stated)
    assert MEASURE._result(text) == result


def test_the_prose_states_the_multiples_that_the_table_has() -> None:
    worst = next(row for row in ROWS if row.label == MEASURE.DEAREST_LABEL)
    escapes = next(row for row in ROWS if "all escapes" in row.label)
    parser = MediaTypeParser(max_length=8192)
    ratio = MEASURE._peak(parser.parse, worst.text) / worst.octets
    stated = re.search(
        r"\*\*The worst memory is (\d+) times the octets\*\* on Python 3\.11 and (\d+) times", PROSE
    )
    assert stated is not None
    assert abs(ratio - int(stated[1 if sys.version_info < (3, 12) else 2])) < 0.6, ratio
    ratio = MEASURE._peak(parser.parse, escapes.text) / escapes.octets
    stated = re.search(r"all escapes holds (\d+) times its octets on 3\.11 and (\d+) times", PROSE)
    assert stated is not None
    assert abs(ratio - int(stated[1 if sys.version_info < (3, 12) else 2])) < 0.6, ratio
    assert "a long value 1.3 times" in PROSE
    long_value = next(row for row in ROWS if row.label == "One long value")
    assert round(MEASURE._peak(parser.parse, long_value.text) / long_value.octets, 1) == 1.3


def test_nothing_that_the_search_tries_peaks_higher_than_the_dearest_text() -> None:
    peak, shape, count = MEASURE.search()
    assert (shape, count) == (MEASURE.DEAREST, None)
    text = MEASURE.shaped(MEASURE.DEAREST)
    assert len(text) == 8_190
    assert text.count(";") == 1_373
    assert MEASURE._peak(MediaTypeParser(max_length=8192).parse, text) == peak


def test_what_a_media_type_of_the_dearest_text_keeps_is_what_the_readme_states() -> None:
    text = MEASURE.shaped(MEASURE.DEAREST)
    parser = MediaTypeParser(max_length=8192)
    gc.collect()
    tracemalloc.start()
    try:
        kept = parser.parse(text)
        held, _ = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(kept.parameters) == 1_373
    stated = re.search(r"keeps is (\d+) KB on 3\.11 and (\d+) KB on 3\.15", PROSE)
    assert stated is not None
    figure = int(stated[1 if sys.version_info < (3, 12) else 2]) * 1000
    assert abs(held - figure) <= 0.05 * figure, (held, figure)
