"""Protect comparison integrity: spans and absent associations cannot be guessed."""

import pytest

from benchmarks.open_source.normalize import expand_cells, html_tables
from benchmarks.open_source.score import row_check


def test_explicit_rowspan_preserves_parent_for_each_subrow():
    html = """<table><tr><td rowspan="2">6.5mm</td><td>Short</td><td>35mm-120mm</td></tr>
    <tr><td>Long</td><td>70mm-120mm</td></tr></table>"""
    assert html_tables(html) == [
        [
            ["6.5mm", "Short", "35mm-120mm"],
            ["6.5mm", "Long", "70mm-120mm"],
        ]
    ]


def test_blank_parent_is_not_silently_filled():
    html = """<table><tr><td>6.5mm</td><td>Short</td></tr>
    <tr><td></td><td>Long</td></tr></table>"""
    assert html_tables(html)[0][1] == ["", "Long"]


def test_merged_header_expands_columns_without_shifting_data():
    html = """<table><tr><th rowspan="2">Component</th><th colspan="3">Volume</th></tr>
    <tr><th>N1</th><th>N2</th><th>RNase P</th></tr>
    <tr><td>Total</td><td>24.0</td><td>24.0</td><td>48.0</td></tr></table>"""
    assert html_tables(html)[0] == [
        ["Component", "Volume", "Volume", "Volume"],
        ["Component", "N1", "N2", "RNase P"],
        ["Total", "24.0", "24.0", "48.0"],
    ]


def test_overlapping_cells_are_rejected():
    with pytest.raises(ValueError, match="Overlapping"):
        expand_cells(
            [
                {"row": 0, "col": 0, "raw_text": "24.0", "col_span": 2},
                {"row": 0, "col": 1, "raw_text": "48.0"},
            ]
        )


@pytest.mark.parametrize(
    "observed",
    [
        ["Total", "24.0", "24.0", "", "48.0"],  # Invented extra column.
        ["Total", "24.0", "24.0", "24.0"],  # Wrong value despite correct shape.
        ["Total 24.0 24.0 48.0"],  # Text presence lacks cell associations.
        ["Total", "24", "24", "48"],  # Lost source decimal precision.
    ],
)
def test_wrong_numeric_structure_does_not_pass(observed):
    document = {"tables": [{"page": 21, "grid": [observed]}]}
    check = {"page": 21, "row": ["Total", "24.0", "24.0", "48.0"]}
    assert row_check(document, check)[0] is False


def test_missing_value_marker_is_not_equivalent_to_blank():
    document = {"tables": [{"page": 1, "grid": [["N1", "2.4", ""]]}]}
    check = {"page": 1, "row": ["N1", "2.4", "\u2014"]}
    assert row_check(document, check)[0] is False


def test_bracket_spacing_does_not_create_a_false_extraction_failure():
    document = {"tables": [{"page": 21, "grid": [["PCR premix (see Table 4 )", "21.6"]]}]}
    check = {"page": 21, "row": ["PCR premix (see Table 4)", "21.6"]}
    assert row_check(document, check)[0] is True
