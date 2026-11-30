"""Regressions from original public research PDFs, without synthetic PDFs."""

import json
import re
from pathlib import Path

import pytest

from pdf_extractor import (
    chunking,
    exports,
    layout,
    quality,
    retrieval,
    roles,
    source_subrows,
    tables,
)
from pdf_extractor.models import Block, Page, Result, Source
from pdf_extractor.parsing import adapt

FIXTURES = Path(__file__).parent / "fixtures/research_papers"


def source_result(name):
    payload = json.loads((FIXTURES / f"{name}_subset.json").read_text())
    return Result.model_validate(payload["result"])


def test_source_native_controls_do_not_replace_correct_reflowed_prose():
    result = source_result("bert")
    paragraph = next(b for b in result.blocks if b.raw_text.startswith("We introduce"))
    original = paragraph.raw_text
    assert "\x02" in result.pages[0].native_text
    layout.restore_native(result.blocks, result.table_fragments, result.pages)
    assert paragraph.raw_text == original
    assert "representation" in paragraph.raw_text
    assert not any(re.search(r"[\x00-\x08]", b.raw_text) for b in result.blocks)


def test_docling_body_order_survives_author_banner_and_columns():
    result = source_result("bert")
    all_ids = {b.id for b in result.blocks}
    before = [b.id for b in result.blocks if b.active and not b.furniture]
    arranged, _ = layout.order_blocks(result.blocks, result.pages)
    after = [b.id for b in arranged if b.active and not b.furniture]
    assert [id for id in before if id in after] == after
    assert {b.id for b in arranged} == all_ids
    text = " ".join(b.raw_text for b in arranged)
    assert text.index("Abstract") < text.index("BERT is conceptually simple")
    assert text.index("1 Introduction") < text.index("There are two existing strategies")
    assert all(
        b.attributes.get("reading_order_method") == "docling_body_traversal"
        for b in arranged
        if b.active and not b.furniture
    )


def test_prominent_paper_title_has_one_root_path_and_retains_parser_role():
    result = source_result("bert")
    layout.restore_native(result.blocks, result.table_fragments, result.pages)
    findings = layout.infer_document_title(result.blocks, result.pages)
    title = next(b for b in result.blocks if b.kind == "title")
    assert title.raw_text.startswith("BERT: Pre-training")
    assert title.attributes["parser_label"] == "section_header"
    assert findings[0].code == "DOCUMENT_TITLE_INFERRED"
    sections, _ = layout.assemble_sections(result.blocks, title.raw_text, {1})
    assert title.section_id == "root" and title.section_path == [title.raw_text]
    assert not any(s.title == title.raw_text for s in sections[1:])


@pytest.mark.parametrize("numbered,first_page", [(True, True), (False, False)])
def test_title_inference_rejects_numbered_heading_and_missing_first_page(numbered, first_page):
    page = 1 if first_page else 2
    block = Block(
        id="heading",
        kind="section_header",
        raw_text="1 Experimental Results" if numbered else "Research Paper Title",
        sources=[Source(page=page, bbox=(50, 60, 550, 90))],
        attributes={"font_size": 20},
    )
    body = Block(
        id="body",
        kind="text",
        raw_text="Body text for the paper.",
        sources=[Source(page=page)],
        attributes={"font_size": 10},
    )
    assert (
        layout.infer_document_title([block, body], [Page(page=page, width=612, height=792)]) == []
    )
    assert block.kind == "section_header"


def test_figure_label_does_not_become_a_body_section_even_if_pdf_outline_matches(monkeypatch):
    result = source_result("attention")
    roles.repair(result.blocks, result.table_fragments)
    labels = {"Scaled Dot-Product Attention", "Multi-Head Attention"}
    inside = [b for b in result.blocks if b.raw_text in labels]
    assert len(inside) == 2 and all(b.kind == "figure_text" for b in inside)
    monkeypatch.setattr(layout.pdf_backend, "outline", lambda path: [(1, x, 4) for x in labels])
    layout.outline_hints(Path("not_opened.pdf"), result.blocks)
    assert all(b.kind == "figure_text" for b in inside)
    result.chunks = chunking.build(result, 3000)
    for b in inside:
        chunk = next(c for c in result.chunks if b.id in c.element_ids)
        assert chunk.blocked_for_qa and "FIGURE_TEXT_UNVERIFIED" in chunk.extraction_risks
        assert "XFA_PARTIAL_NATIVE_RECOVERY" not in chunk.extraction_risks


def test_caption_repair_and_short_continuation_keep_actual_page_eight():
    result = source_result("prisma")
    findings = roles.repair(result.blocks, result.table_fragments)
    assert any(f.code == "CAPTION_ROLE_REPAIRED" for f in findings)
    joined, _ = tables.assemble(result.table_fragments, result.blocks, result.pages)
    assert len(joined) == 1 and len(joined[0].fragment_ids) == 2
    row = next(i for i, r in enumerate(joined[0].rows) if r[1] == "24a")
    cells = {c.id: c for t in result.table_fragments for c in t.cells}
    assert {
        s.page for ids in joined[0].row_cell_ids[row] for id in ids for s in cells[id].sources
    } == {8}
    assert all(j["verified"] is False for j in joined[0].joins)


@pytest.mark.parametrize("conflict", ["geometry", "header", "page_gap"])
def test_short_continuation_does_not_join_on_identity_alone(conflict):
    result = source_result("prisma")
    roles.repair(result.blocks, result.table_fragments)
    other = result.table_fragments[1]
    if conflict == "geometry":
        x0, y0, x1, y1 = other.bbox
        other.bbox = (x0 + 40, y0, x1 + 40, y1)
    elif conflict == "header":
        next(c for c in other.cells if c.column_header).raw_text = "Unrelated schema"
    else:
        other.page = 10
        for b in result.blocks:
            for source in b.sources:
                if source.page == 8:
                    source.page = 10
    joined, _ = tables.assemble(result.table_fragments, result.blocks, result.pages)
    assert not any(len(t.fragment_ids) > 1 for t in joined)


def rag_table_and_reader():
    payload = json.loads((FIXTURES / "rag_subset.json").read_text())
    result = Result.model_validate(payload["result"])
    clips = payload["native_clips"]
    table = next(t for t in result.table_fragments if t.id == clips["table_id"])

    def read(box):
        return clips["readings"][",".join(f"{x:.5f}" for x in box)]

    return table, read


def test_independent_source_rows_separate_merged_model_identifiers_and_exact_values():
    table, read = rag_table_and_reader()
    changes = source_subrows.propose(table, read)
    observed = {cell.raw_text: (rows, values) for cell, rows, _, values in changes}
    assert observed == {
        "RAG-Tok. RAG-Seq.": ([4, 5], ["RAG-Tok.", "RAG-Seq."]),
        "41.5 44.2": ([4, 5], ["41.5", "44.2"]),
    }
    # Proposing changes is read-only; the original parser evidence remains intact.
    assert any(c.raw_text == "41.5 44.2" for c in table.cells)


def test_native_digit_conflict_is_never_silently_used_to_repair_rows():
    table, read = rag_table_and_reader()
    changes = source_subrows.propose(table, lambda box: read(box).replace("41.5", "41.6"))
    assert not any(cell.raw_text == "41.5 44.2" for cell, _, _, _ in changes)


def test_existing_cell_prevents_overwrite_by_a_proposed_subrow():
    table, read = rag_table_and_reader()
    merged = next(c for c in table.cells if c.raw_text == "41.5 44.2")
    occupied = merged.model_copy(deep=True)
    occupied.id, occupied.row, occupied.raw_text = "already-present", 5, "44.2"
    table.cells.append(occupied)
    assert not any(c.id == merged.id for c, _, _, _ in source_subrows.propose(table, read))


@pytest.mark.parametrize("parts", [["some", "description"], ["41.5", "mg"], ["Dose", "Daily"]])
def test_row_repair_rejects_multiline_descriptions_and_units(parts):
    table, _ = rag_table_and_reader()
    assert not source_subrows.supported_parts(table.cells[-1], parts)


def test_formula_candidate_preserves_original_text_and_is_gated_in_retrieval(tmp_path):
    fixture = json.loads((FIXTURES / "formula_item.json").read_text())
    item = fixture["item"]
    item["self_ref"] = "#/texts/0"
    data = {
        "body": {"children": [{"$ref": "#/texts/0"}]},
        "texts": [item],
        "pages": fixture["pages"],
        "_pdf_lab": {"formula_enrichment": True},
    }
    blocks, _ = adapt(data, [4])
    block = blocks[0]
    assert block.raw_text == item["orig"]
    assert block.attributes["formula_candidate"]["latex"] == item["text"]
    assert "\\frac" in item["text"] and "\\sqrt" in item["text"]
    assert block.sources[0].page == 4
    roles.repair(blocks, [])
    result = Result(
        document_id="formula",
        filename="attention.pdf",
        title="Attention",
        sha256=fixture["provenance"]["sha256"],
        options={},
        blocks=blocks,
        pages=[Page(page=4, width=612, height=792)],
    )
    result.chunks = chunking.build(result, 3000)
    records = retrieval.build(result)
    assert all(r["blocked_for_qa"] for r in records)
    assert all("FORMULA_TRANSCRIPTION_UNVERIFIED" in r["extraction_risks"] for r in records)
    exports.write(result, tmp_path)
    text = (tmp_path / "document.md").read_text()
    assert "Formula transcription candidate (unverified)" in text
    assert item["orig"] in text and item["text"] in text


def test_unreviewed_formula_does_not_merge_with_normal_prose_in_retrieval():
    result = source_result("bert")
    body = next(b for b in result.blocks if b.kind == "text")
    formula = Block(
        id="formula",
        kind="formula",
        raw_text="QK / dk",
        sources=body.sources,
        section_id=body.section_id,
        attributes={"processing_mode": "formula_unverified"},
    )
    result.blocks = [body, formula]
    result.chunks = chunking.build(result, 3000)
    records = retrieval.build(result)
    assert len(records) == 2
    assert records[0]["blocked_for_qa"] is False
    assert records[1]["blocked_for_qa"] is True


def test_numbered_box_scope_is_flagged_before_using_its_section_paths_for_answers():
    result = source_result("prisma")
    result.blocks = [
        Block(
            id="box",
            kind="section_header",
            raw_text="Box 2. Noteworthy changes",
            sources=[Source(page=7)],
            section_path=["PRISMA", "Box 2. Noteworthy changes"],
        ),
        *result.blocks,
    ]
    for block in result.blocks:
        block.section_path = ["PRISMA", "Box 2. Noteworthy changes"]
    quality.validate(result)
    result.chunks = chunking.build(result, 3000)
    findings = [f for f in result.findings if f.code == "CALLOUT_SECTION_SCOPE_UNVERIFIED"]
    assert len(findings) == 1
    assert {b.id for b in result.blocks} <= set(findings[0].element_ids)
    assert all(c.blocked_for_qa for c in result.chunks)


def test_single_unreadable_footnote_symbol_is_not_hidden_by_page_average_threshold():
    result = source_result("bert")
    result.blocks = [
        Block(
            id="symbol",
            kind="footnote",
            raw_text="\ufffdThis abstract checklist",
            sources=[Source(page=1)],
        )
    ]
    quality.validate(result)
    finding = next(f for f in result.findings if f.code == "EXTRACTED_CHARACTER_UNCERTAIN")
    assert finding.element_ids == ["symbol"]
    assert finding.evidence["uncertain_character_count"] == 1
    assert chunking.build(result, 3000)[0].blocked_for_qa is True


def test_source_formula_line_omission_is_reported_without_rewriting_either_string():
    fixture = json.loads((FIXTURES / "formula_omission.json").read_text())
    block = Block.model_validate(fixture["block"])
    original = block.raw_text
    latex = block.attributes["formula_candidate"]["latex"]
    findings = roles.repair([block], [])
    issue = next(f for f in findings if f.code == "FORMULA_CANDIDATE_OMISSION")
    assert issue.evidence["missing_source_numeric_literals"] == ["512"]
    assert block.raw_text == original
    assert block.attributes["formula_candidate"]["latex"] == latex
