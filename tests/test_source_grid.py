"""Actual PMCF evidence plus negative controls for value-preserving grid repair."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pdfplumber
import pytest

from pdf_extractor import (
    forms,
    grid_alignment,
    layout,
    native,
    painted_rules,
    retrieval,
    source_grid,
    tables,
)
from pdf_extractor.models import Block, Cell, LogicalTable, Page, Result, Source, Table
from pdf_extractor.parsing import adapt

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def public_pmcf():
    path = ROOT / "corpus/grid_public/pmcf_report.pdf"
    if not path.is_file():
        pytest.skip("Acquire the pinned original PMCF report PDF first")
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "3ea53b2ed18ff2f160c8501b3cb738ccd9876d233080a7b98de001e8bf2f3f21"
    )
    return path


def original(engine):
    fixture = json.loads((ROOT / f"tests/fixtures/forms/pmcf_{engine}_page5.json").read_text())
    blocks, fragments = adapt(fixture["docling"], [5])
    pages = [Page.model_validate(fixture["page"])]
    forms.project(blocks, fragments, pages)
    return fixture, blocks, fragments, pages


@pytest.mark.parametrize("engine", ["docling", "granite"])
def test_real_pmcf_grid_repairs_preserve_complete_rows_raw_evidence_and_page_five(
    public_pmcf, tmp_path, engine
):
    fixture, blocks, fragments, pages = original(engine)
    before = [[c.model_dump(mode="json") for c in t.cells] for t in fragments]
    findings = source_grid.reconcile(public_pmcf, fragments, pages)
    assert not any(f.severity == "error" for f in findings)
    assert [(t.num_rows, t.num_cols) for t in fragments[1:]] == [(14, 1), (5, 1)]
    assert len([f for f in findings if f.code == "TABLE_VECTOR_GRID_RECONCILED"]) == 2
    for i, table in enumerate(fragments[1:], 1):
        assert [c.model_dump(mode="json") for c in table.parser_cells] == before[i]
        assert grid_alignment.align(table.parser_cells, table.cells) is not None
        assert table.geometry_evidence["render"]["supported"]
        assert all(s.page == 5 for c in table.cells for s in c.sources)
        assert table.geometry_evidence["cell_lineage"]
    result = Result(
        document_id="original",
        filename="pmcf.pdf",
        title="PMCF report",
        sha256=fixture["source"]["sha256"],
        options={},
        blocks=blocks,
        table_fragments=fragments,
        pages=pages,
    )
    raw = tmp_path / "native.json"
    raw.write_text(json.dumps(fixture["docling"]))
    native.retain(result, raw, [5], tmp_path)
    result.blocks, _ = layout.order_blocks(blocks, pages)
    result.sections, _ = layout.assemble_sections(result.blocks, result.title, {5})
    result.tables, _ = tables.assemble(fragments, result.blocks, pages)
    records = retrieval.build(result)
    row = next(
        r
        for r in records
        if r["record_type"] == "table_row" and "Product or trade name:" in r["text"]
    )
    assert row["physical_pages"] == [5]
    assert row["section_path"][-1] == "Section B. Medical Device description and specification"
    assert row["payload"]["raw_values"] == ["Product or trade name:"]
    assert row["payload"]["form_value_status"] == "not_established"
    assert row["payload"]["geometry_sources"]
    assert all(
        c["physical_page"] == 5 and c["resolution"] == "cell"
        for c in row["citations"]
        if c["role"] == "value"
    )
    assert not row["blocked_for_qa"]
    assert native.manifest(result, tmp_path)["documents"][0]["artifact_verified"]


def test_white_fill_and_large_shading_are_not_cell_rules(public_pmcf):
    with pdfplumber.open(public_pmcf) as doc:
        page = doc.pages[4]
        raw = next(g for g in page.find_tables() if g.bbox[1] > 400)
        corrected = next(g for g in painted_rules.find_tables(page) if g.bbox[1] > 400)
        assert (len(raw.rows), len(raw.columns)) == (6, 3)
        assert (len(corrected.rows), len(corrected.columns)) == (5, 1)


def test_a_changed_model_value_is_not_silently_replaced_by_native_text(public_pmcf):
    _, _, fragments, pages = original("granite")
    table = fragments[1]
    cell = next(c for c in table.cells if c.raw_text == "SRN:")
    cell.raw_text = "SRN: 0.04"
    before = table.model_dump(mode="json")
    findings = source_grid.reconcile(public_pmcf, [table], pages)
    assert any(
        f.code == "TABLE_VECTOR_TEXT_DISAGREEMENT" and f.severity == "error" for f in findings
    )
    assert table.model_dump(mode="json") == before


def test_reconciliation_is_idempotent_and_keeps_first_model_lineage(public_pmcf):
    _, _, fragments, pages = original("granite")
    table = fragments[1]
    cell = next(c for c in table.cells if c.raw_text == "Legal manufacturer name:")
    cell.raw_text = "Legalmanufacturer name:"
    first = source_grid.reconcile(public_pmcf, [table], pages)
    assert any(f.code == "TABLE_VECTOR_GRID_RECONCILED" for f in first)
    before = table.model_dump(mode="json")
    assert source_grid.reconcile(public_pmcf, [table], pages) == []
    assert table.model_dump(mode="json") == before


def test_an_unconfirmed_render_keeps_the_original_grid_and_risk(public_pmcf, monkeypatch):
    _, _, fragments, pages = original("granite")
    table = fragments[1]
    before = table.model_dump(mode="json")
    monkeypatch.setattr(
        painted_rules.BorderEvidence,
        "check",
        lambda *a: {"supported": False, "reason": "negative-control"},
    )
    findings = source_grid.reconcile(public_pmcf, [table], pages)
    assert table.model_dump(mode="json") == before
    assert any(
        f.code == "TABLE_VECTOR_GRID_DISAGREEMENT" and f.severity == "error" for f in findings
    )


def cells(values):
    return [
        Cell(id=f"r{r}c{c}", row=r, col=c, raw_text=value)
        for r, row in enumerate(values)
        for c, value in enumerate(row)
    ]


@pytest.mark.parametrize("changed", ["0.04", "0.5", "-0.05", "0.05%", "0.05 ML", "0\x005"])
def test_alignment_rejects_numeric_sign_decimal_unit_and_character_changes(changed):
    model = cells([["Dose", "0.05 mL"]])
    assert grid_alignment.align(model, cells([["Dose", changed]])) is None


def test_alignment_rejects_permutations_even_when_all_words_and_numbers_match():
    assert (
        grid_alignment.align(
            cells([["A", "0.05"], ["B", "0.04"]]), cells([["A", "0.04"], ["B", "0.05"]])
        )
        is None
    )
    assert grid_alignment.align(cells([["Count", "1", "2"]]), cells([["Count", "12"]])) is None


def test_alignment_supports_blank_cells_and_rows_without_joining_separate_numbers():
    old = cells([["Section A. Fields", ""], ["Name:", "Example"], ["Count:", "12"]])
    source = cells([["Section A. Fields"], [""], ["Name: Example"], ["Count: 12"]])
    result = grid_alignment.align(old, source)
    assert result and result["row_map"][-1] == {"model_row": 2, "source_row": 3}
    assert result["nonempty_rows_checked"] == 3


@pytest.mark.parametrize(
    "color,expected",
    [
        (1, False),
        ((1, 1, 1), False),
        ((0, 0, 0, 0), False),
        (0, True),
        ((0, 0, 0, 1), True),
        (None, False),
    ],
)
def test_device_color_handling_does_not_confuse_cmyk_white_with_black(color, expected):
    assert painted_rules.ink(color) is expected


@pytest.mark.parametrize("intensity", [0, 255])
def test_a_solid_background_is_not_evidence_of_a_visible_border(intensity):
    frame = Page(page=1, width=400, height=200)
    evidence = painted_rules.BorderEvidence(Path("unused.pdf"), frame)
    evidence.image = np.full((400, 800), intensity, dtype=np.uint8)
    assert not evidence.check([(30, 30, 350, 160)])["supported"]


@pytest.mark.parametrize("guard", ["rotation", "invisible_text", "bad_character_fraction"])
def test_source_repair_skips_unreliable_native_page_frames(public_pmcf, guard):
    _, _, fragments, pages = original("granite")
    setattr(
        pages[0],
        guard,
        {"rotation": 90, "invisible_text": True, "bad_character_fraction": 0.1}[guard],
    )
    before = [t.model_dump(mode="json") for t in fragments]
    assert source_grid.reconcile(public_pmcf, fragments, pages) == []
    assert [t.model_dump(mode="json") for t in fragments] == before


def test_blank_row_filter_keeps_zero_dash_na_and_canonical_row_positions():
    result = Result(
        document_id="d", filename="source.pdf", title="Source", sha256="a" * 64, options={}
    )
    values = [[""], ["0"], ["-"], ["N/A"]]
    result.blocks = [Block(id="fragment", kind="table")]
    result.tables = [
        LogicalTable(
            id="t",
            caption="Values",
            fragment_ids=["fragment"],
            section_id="s",
            section_path=["Source"],
            headers=["Field"],
            rows=values,
            row_cell_ids=[[[]] for _ in values],
        )
    ]
    records = retrieval.build(result)
    assert [r["payload"]["raw_values"] for r in records] == [["0"], ["-"], ["N/A"]]
    assert [r["payload"]["canonical_row"]["row_index"] for r in records] == [1, 2, 3]
    assert result.tables[0].rows == values
    assert retrieval.manifest(result, records)["empty_table_rows_kept_in_canonical"] == 1


@pytest.mark.parametrize(
    "original_text,native_text",
    [
        ("Value 1.0 mg", "Value 10 mg"),
        ("Value -5%", "Value 5%"),
        ("Value 1 mL", "Value 1 ML"),
        ("Price 32,850", "Price 3 2,850"),
        ("Value 10^-3", "Value 10-3"),
    ],
)
@pytest.mark.parametrize("in_table", [False, True])
def test_native_glyph_restoration_does_not_change_numeric_literals_or_units(
    original_text, native_text, in_table
):
    block = Block(
        id="b",
        kind="text",
        raw_text=original_text,
        sources=[Source(page=1, bbox=(10, 10, 300, 50))],
    )
    page = Page(
        page=1,
        width=612,
        height=792,
        native_lines=[{"text": native_text, "bbox": (10, 10, 300, 50), "size": 12, "bold": False}],
    )
    if in_table:
        cell = Cell(id="c", row=0, col=0, raw_text=original_text, sources=block.sources)
        table = Table(id="t", page=1, num_rows=1, num_cols=1, cells=[cell])
        layout.restore_native([], [table], [page])
        assert cell.raw_text == original_text
    else:
        layout.restore_native([block], [], [page])
        assert block.raw_text == original_text
