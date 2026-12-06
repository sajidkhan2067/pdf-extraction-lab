"""Known CAD regions block their own records; broad conversion risks stay broad."""

import pytest

from pdf_extractor import chunking, retrieval
from pdf_extractor.models import Block, Finding, Page, Result, Source


@pytest.mark.parametrize("scoped", [True, False])
def test_cad_region_risks_do_not_accidentally_escalate_to_every_record_on_the_page(scoped):
    a = Source(page=1, bbox=(40, 80, 120, 100), native_ref="cad:a")
    b = Source(page=1, bbox=(40, 120, 160, 140), native_ref="cad:b")
    result = Result(
        document_id="d",
        filename="drawing.dxf",
        title="Drawing",
        sha256="a" * 64,
        options={},
        pages=[Page(page=1, width=595, height=842, status="processed")],
        blocks=[
            Block(
                id="a",
                kind="text",
                raw_text="Ambiguous grid value",
                sources=[a],
                attributes={"cad_annotation_id": "cad:a"},
            ),
            Block(
                id="b",
                kind="text",
                raw_text="Independent native note",
                sources=[b],
                attributes={"cad_annotation_id": "cad:b"},
            ),
        ],
        findings=[
            Finding(
                code="CAD_NATIVE_GRID_AMBIGUOUS",
                severity="error",
                message="Unknown relation",
                element_ids=["a"],
                sources=[a],
                evidence={"scope": "cad_annotation"} if scoped else {},
            )
        ],
    )
    result.chunks = chunking.build(result, 3000)
    assert next(c for c in result.chunks if c.element_ids == ["a"]).blocked_for_qa
    assert next(c for c in result.chunks if c.element_ids == ["b"]).blocked_for_qa == (not scoped)
    records = retrieval.build(result)
    assert next(r for r in records if r["text"] == "Ambiguous grid value")["blocked_for_qa"]
    assert next(r for r in records if r["text"] == "Independent native note")["blocked_for_qa"] == (
        not scoped
    )


def test_a_cad_row_cannot_use_a_blocked_header_as_unchecked_context():
    from pdf_extractor.models import Cell, LogicalTable, Table

    header_source = Source(page=1, bbox=(40, 80, 120, 100), native_ref="cad:h")
    value_source = Source(page=1, bbox=(40, 120, 160, 140), native_ref="cad:v")
    result = Result(
        document_id="d",
        filename="drawing.dxf",
        title="Drawing",
        sha256="a" * 64,
        options={},
        source_derivation={
            "kind": "cad_annotation_text_rendition",
            "page_reference_kind": "generated_cad_text_rendition",
            "rendition_sha256": "b" * 64,
        },
        pages=[Page(page=1, width=595, height=842, status="processed")],
        blocks=[
            Block(id="t", kind="table", sources=[header_source]),
            Block(
                id="h",
                kind="table_detail",
                raw_text="Volume",
                sources=[header_source],
                attributes={"cad_annotation_id": "cad:h"},
            ),
            Block(
                id="v",
                kind="table_detail",
                raw_text="0.05 mL",
                sources=[value_source],
                attributes={"cad_annotation_id": "cad:v"},
            ),
        ],
        table_fragments=[
            Table(
                id="t",
                page=None,
                num_rows=2,
                num_cols=1,
                cells=[
                    Cell(
                        id="h",
                        row=0,
                        col=0,
                        raw_text="Volume",
                        column_header=True,
                        sources=[header_source],
                    ),
                    Cell(id="v", row=1, col=0, raw_text="0.05 mL", sources=[value_source]),
                ],
            )
        ],
        tables=[
            LogicalTable(
                id="logical:t",
                caption="Grid",
                fragment_ids=["t"],
                section_id="root",
                section_path=[],
                headers=["Volume"],
                rows=[["0.05 mL"]],
                row_cell_ids=[[["v"]]],
            )
        ],
        findings=[
            Finding(
                code="CAD_RENDITION_TEXT_DISAGREEMENT",
                severity="error",
                message="Damaged header",
                element_ids=["h"],
                sources=[header_source],
                evidence={"scope": "cad_annotation"},
            )
        ],
    )
    rows = [r for r in retrieval.build(result) if r["record_type"] == "table_row"]
    assert len(rows) == 1 and rows[0]["blocked_for_qa"]
    assert "CAD_RENDITION_TEXT_DISAGREEMENT" in rows[0]["extraction_risks"]
