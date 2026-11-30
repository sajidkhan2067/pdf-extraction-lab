"""Structural unit tests use model objects, never generated PDF fixtures."""

from decimal import Decimal

import pytest

from pdf_extractor.chunking import parse_number
from pdf_extractor.layout import assemble_sections
from pdf_extractor.models import Block, Cell, Source, Table
from pdf_extractor.parsing import adapt
from pdf_extractor.tables import normalize


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1,234.50", "1234.50"),
        ("(42.10)", "-42.10"),
        ("−5.2", "-5.2"),
        ("0", "0"),
        ("-0.25", "-0.25"),
    ],
)
def test_exact_english_numbers(raw, expected):
    assert parse_number(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", ["1.234,50", "12,34", "<5", "5 mg", "3 0,556.0", "1O0"])
def test_ambiguous_or_unit_values_are_not_coerced(raw):
    with pytest.raises(ValueError):
        parse_number(raw)


def test_missing_is_not_zero():
    assert parse_number("—") is None
    assert parse_number("0") == Decimal("0")


def test_empty_form_region_is_preserved_as_a_review_case():
    table = Table(id="form", page=1, num_rows=0, num_cols=0)
    assert normalize(table)[0].code == "TABLE_REGION_WITHOUT_CELLS"
    assert table.rows == []


def test_invalid_spans_do_not_silently_change_source_cells():
    cell = Cell(id="c", row=0, col=0, row_span=3, raw_text="source")
    table = Table(id="t", page=1, num_rows=1, num_cols=1, cells=[cell])
    assert any(f.code == "INVALID_CELL_SPAN" for f in normalize(table))
    assert cell.row_span == 3 and cell.raw_text == "source"


def test_large_grid_limit_does_not_allocate_or_drop_original_cells():
    table = Table(
        id="t",
        page=1,
        num_rows=1_000_000,
        num_cols=10,
        cells=[Cell(id="c", row=0, col=0, raw_text="retained")],
    )
    assert normalize(table)[0].code == "TABLE_GRID_LIMIT"
    assert table.cells[0].raw_text == "retained"


def test_section_state_survives_many_page_boundaries():
    blocks = [Block(id="h", kind="section_header", raw_text="1.2 Scope", sources=[Source(page=1)])]
    blocks.extend(
        Block(
            id=f"b{p}",
            kind="text",
            raw_text=f"Paragraph on physical page {p}",
            sources=[Source(page=p)],
        )
        for p in range(1, 41)
    )
    sections, _ = assemble_sections(blocks, "Document", set(range(1, 41)))
    assert all(b.section_path[-1] == "1.2 Scope" for b in blocks)
    assert sections[-1].pages == list(range(1, 41))


def test_unprocessed_gap_resets_unknown_section_context():
    blocks = [
        Block(id="h", kind="section_header", raw_text="1 Scope", sources=[Source(page=1)]),
        Block(
            id="b",
            kind="text",
            raw_text="Unknown parent after excluded pages",
            sources=[Source(page=20)],
        ),
    ]
    _, findings = assemble_sections(blocks, "Document", {1, 20})
    assert blocks[-1].section_id == "root"
    assert any(f.code == "SECTION_CONTEXT_GAP" for f in findings)


def test_native_table_with_empty_page_provenance_has_document_references():
    data = {
        "body": {"children": [{"$ref": "#/tables/0"}]},
        "tables": [
            {
                "self_ref": "#/tables/0",
                "label": "table",
                "prov": [],
                "data": {
                    "num_rows": 1,
                    "num_cols": 1,
                    "table_cells": [
                        {
                            "start_row_offset_idx": 0,
                            "start_col_offset_idx": 0,
                            "text": "Native cell",
                        }
                    ],
                },
            }
        ],
        "pages": {},
    }
    blocks, tables = adapt(data, [])
    assert blocks[0].sources[0].page is None
    assert tables[0].cells[0].sources[0].native_ref == "#/tables/0/data/table_cells/0"
    assert tables[0].cells[0].sources[0].coordinate_space == "native_document"


def test_partial_conversion_is_not_returned_as_complete(monkeypatch, tmp_path):
    from pathlib import Path
    from types import SimpleNamespace

    from pdf_extractor import parsing
    from pdf_extractor.models import Options

    partial = SimpleNamespace(
        status=SimpleNamespace(value="partial_success"),
        document=SimpleNamespace(export_to_dict=lambda: {"body": {"children": []}, "pages": {}}),
    )
    monkeypatch.setattr(
        parsing, "converter", lambda *args: SimpleNamespace(convert=lambda path: partial)
    )
    output = tmp_path / "raw_partial.json"
    with pytest.raises(RuntimeError, match="partial_success"):
        parsing.DoclingParser(Options()).parse(Path("not_opened.pdf"), [1], output)
    assert output.exists()


def test_container_graph_does_not_emit_duplicate_source_elements():
    data = {
        "body": {"label": "unspecified", "children": [{"$ref": "#/groups/0"}]},
        "furniture": {"label": "unspecified", "children": [{"$ref": "#/texts/0"}]},
        "groups": [{"label": "list", "children": [{"$ref": "#/texts/0"}, {"$ref": "#/groups/0"}]}],
        "texts": [
            {"self_ref": "#/texts/0", "label": "text", "text": "One source element", "prov": []}
        ],
        "pages": {},
    }
    blocks, _ = adapt(data, [])
    assert len(blocks) == 1
    assert blocks[0].raw_text == "One source element"
