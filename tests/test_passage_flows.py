"""RAG context contracts and selected original public IFU regression evidence."""

import json
from pathlib import Path

from pdf_extractor import chunking, citations, layout, native, retrieval
from pdf_extractor.derivation import assemble
from pdf_extractor.models import Block, Cell, Finding, Options, Page, Result, Source, Table
from pdf_extractor.parsing import adapt


def block(identifier, text, kind="text", groups=(), page=1, section="s"):
    return Block(
        id=identifier,
        raw_text=text,
        kind=kind,
        section_id=section,
        section_path=["Manual", section],
        sources=[Source(page=page, bbox=(20, 30, 400, 90))],
        attributes={
            "native_structure": {
                "document_id": "original",
                "self_ref": identifier,
                "ancestors": [{"ref": "#/groups/" + key, "label": label} for key, label in groups],
            }
        },
    )


def document(blocks, findings=()):
    result = Result(
        document_id="doc",
        filename="source.pdf",
        title="Manual",
        sha256="a" * 64,
        options={},
        blocks=blocks,
        pages=[Page(page=i, width=612, height=792, status="processed") for i in range(1, 6)],
        findings=list(findings),
    )
    result.chunks = chunking.build(result, 3000)
    return result


def check_ranges(result, records):
    blocks = {b.id: b for b in result.blocks}
    for record in records:
        for ref in record["citations"]:
            a, b = ref["text_span"]
            x, y = ref["source_text_span"]
            u, v = ref["embedding_text_span"]
            assert (
                record["text"][a:b]
                == record["embedding_text"][u:v]
                == blocks[ref["element_id"]].raw_text[x:y]
                == ref["source_quote"]
            )


def test_paragraph_and_list_groups_keep_the_negative_lead_and_each_source_range():
    lead = block("lead", "These implants are not intended for use in:", groups=[("p", "paragraph")])
    a = block("a", "1. Infection.", "list_item", [("list", "list")])
    b = block("b", "2. Patient conditions affecting healing.", "list_item", [("list", "list")])
    result = document([lead, a, b])
    records = retrieval.build(result)
    assert len(records) == 1
    assert records[0]["element_ids"] == ["lead", "a", "b"]
    assert "not intended" in records[0]["text"]
    check_ranges(result, records)


def test_large_lists_repeat_citable_qualifiers_on_every_overflow_window():
    lead = block("lead", "Do not use these devices in:")
    items = [
        block(
            str(i),
            (f"Condition {i} has an important qualifier. " * 12),
            "list_item",
            [("L", "list")],
        )
        for i in range(4)
    ]
    result = document([lead, *items])
    records = retrieval.build(result, retrieval.Config(max_chars=500, overlap_chars=40))
    assert len(records) > 4
    for record in records:
        if any(identifier != "lead" for identifier in record["element_ids"]):
            assert lead.raw_text in record["text"]
        assert record["embedding_char_count"] <= 500
    check_ranges(result, records)


def test_nested_native_list_keeps_the_outer_qualifier_and_parent_item():
    lead = block("lead", "Do not use in:")
    outer = [("outer", "list")]
    nested = [*outer, ("nested", "list")]
    parent = block("parent", "Patients with these conditions:", "list_item", outer)
    children = [
        block(str(i), "A nested contraindication. " * 18, "list_item", nested) for i in range(3)
    ]
    result = document([lead, parent, *children])
    records = retrieval.build(result, retrieval.Config(max_chars=500))
    child_records = [r for r in records if any(c.id in r["element_ids"] for c in children)]
    assert child_records
    assert all(lead.raw_text in r["text"] and parent.raw_text in r["text"] for r in child_records)
    check_ranges(result, records)


def test_an_oversized_qualifier_is_retained_and_blocked_instead_of_losing_its_negation():
    lead = block(
        "lead", "Do not use in these conditions: " + "A necessary qualification. " * 35 + ":"
    )
    item = block("item", "A listed condition.", "list_item", [("L", "list")])
    records = retrieval.build(document([lead, item]), retrieval.Config(max_chars=500))
    matching = [r for r in records if "item" in r["element_ids"]]
    assert matching and all(r["blocked_for_qa"] for r in matching)
    assert all(lead.raw_text in r["text"] for r in matching)
    assert all("RETRIEVAL_TEXT_OVERSIZE" in r["extraction_risks"] for r in matching)


def test_native_sidebars_and_unknown_container_groups_remain_separate():
    a = block("a", "Main text.")
    b = block("b", "A sidebar qualification.", groups=[("side", "sidebar")])
    c = block("c", "Main text resumes.")
    d = block("d", "An unknown container.", groups=[("unknown", "new_custom_type")])
    records = retrieval.build(document([a, b, c, d]))
    assert [r["element_ids"] for r in records] == [["a"], ["b"], ["c"], ["d"]]


def test_list_context_can_cross_adjacent_pages_but_cannot_cross_an_excluded_gap():
    lead = block("lead", "Do not use in:", page=1)
    a = block("a", "First condition.", "list_item", page=2)
    b = block("b", "Unrelated list after missing pages.", "list_item", page=5)
    result = document([lead, a, b])
    result.pages[2].status = result.pages[3].status = "excluded"
    records = retrieval.build(result)
    assert records[0]["physical_pages"] == [1, 2]
    assert records[-1]["element_ids"] == ["b"]
    assert lead.raw_text not in records[-1]["text"]
    check_ranges(result, records)


def test_empty_parent_heading_is_context_instead_of_an_independent_embedding():
    parent = block("parent", "Precautions", "section_header")
    child = block("child", "Patient preparation", "section_header")
    child.level = 2
    body = block("body", "Prepare the patient according to these instructions.")
    result = document([parent, child, body])
    result.sections, _ = layout.assemble_sections(result.blocks, result.title, {1})
    result.chunks = chunking.build(result, 3000)
    records = retrieval.build(result)
    assert len(records) == 1 and records[0]["element_ids"] == ["child", "body"]
    assert "Precautions" in records[0]["section_path"]
    assert records[0]["payload"]["context_sources"][0]["element_id"] == "parent"


def test_element_error_blocks_its_target_and_not_an_unrelated_section_on_the_same_page():
    bad = block("bad", "Conflicting table data.", section="bad")
    good = block("good", "Independently extracted prose.", section="good")
    finding = Finding(
        code="TABLE_VECTOR_GRID_DISAGREEMENT",
        severity="error",
        message="Conflicting grid",
        element_ids=["bad"],
        sources=[Source(page=1)],
    )
    result = document([bad, good], [finding])
    records = retrieval.build(result)
    assert records[0]["blocked_for_qa"]
    assert not records[1]["blocked_for_qa"]
    assert not next(c for c in result.chunks if c.element_ids == ["good"]).blocked_for_qa


def test_uncertain_heading_blocks_dependent_content_but_not_a_sibling_section():
    heading = block("h", "1 Safety", "section_header")
    body = block("body", "A dependent statement.")
    sibling = block("sibling", "2 Maintenance", "section_header")
    other = block("other", "An independent statement.")
    result = document([heading, body, sibling, other])
    result.sections, _ = layout.assemble_sections(result.blocks, result.title, {1})
    result.findings = [
        Finding(
            code="OCR_HEADING_UNCERTAIN",
            message="Uncertain scope",
            element_ids=["h"],
            sources=[Source(page=1)],
        )
    ]
    result.chunks = chunking.build(result, 3000)
    records = retrieval.build(result)
    assert records[0]["blocked_for_qa"]
    assert not records[1]["blocked_for_qa"]


def test_old_diagnostic_chunks_do_not_reapply_stale_page_wide_gates_during_reexport():
    bad = block("bad", "Conflicting source cells.", section="bad")
    good = block("good", "Unrelated source prose.", section="good")
    result = document(
        [bad, good],
        [
            Finding(
                code="TABLE_VECTOR_GRID_DISAGREEMENT",
                severity="error",
                message="Cell conflict",
                element_ids=["bad"],
                sources=[Source(page=1)],
            )
        ],
    )
    for old_chunk in result.chunks:
        old_chunk.blocked_for_qa = True
        old_chunk.extraction_risks = ["TABLE_VECTOR_GRID_DISAGREEMENT"]
    records = retrieval.build(result)
    assert records[0]["blocked_for_qa"]
    assert not records[1]["blocked_for_qa"]
    assert "TABLE_VECTOR_GRID_DISAGREEMENT" not in records[1]["extraction_risks"]


def test_page_and_document_wide_errors_remain_broad_gates():
    a, b = block("a", "First content.", section="a"), block("b", "Other content.", section="b")
    for finding in [
        Finding(
            code="PARSER_FAILED",
            severity="error",
            message="Page failure",
            sources=[Source(page=1)],
            element_ids=["a"],
        ),
        Finding(code="GLOBAL_ERROR", severity="error", message="Document failure"),
        Finding(
            code="PARSER_FAILED", severity="error", message="Unmapped failure", element_ids=["a"]
        ),
    ]:
        result = document([a, b], [finding])
        assert all(r["blocked_for_qa"] for r in retrieval.build(result))
        assert all(c.blocked_for_qa for c in result.chunks)


def test_unverified_figure_text_is_excluded_from_search_but_retained_for_explicit_audit():
    figure = block("figure", "Unverified OCR characters from a chart.")
    figure.attributes["processing_mode"] = "figure_text_unverified"
    prose = block("prose", "A separate body paragraph.")
    result = document([figure, prose])
    records = retrieval.build(result)
    assert len(records) == 1 and records[0]["element_ids"] == ["prose"]
    assert figure.raw_text not in str(records)
    audit = retrieval.build(result, retrieval.Config(include_unverified_figure_text=True))
    candidate = next(r for r in audit if "figure" in r["element_ids"])
    assert candidate["blocked_for_qa"]
    assert figure.active and figure in result.blocks
    assert citations.registry(records)
    assert retrieval.manifest(result, records)["excluded_unverified_figure_block_ids"] == ["figure"]
    assert not retrieval.manifest(result, audit)["excluded_unverified_figure_block_ids"]


def test_blank_grid_rows_are_blocked_metadata_instead_of_answerable_values():
    from pdf_extractor import tables

    parent = block("grid", "", "table")
    fragment = Table(
        id="grid",
        page=1,
        bbox=(20, 30, 400, 90),
        num_rows=1,
        num_cols=2,
        cells=[
            Cell(id=str(i), row=0, col=i, raw_text="", sources=parent.sources) for i in range(2)
        ],
    )
    result = document([parent])
    result.table_fragments = [fragment]
    result.tables, _ = tables.assemble([fragment], result.blocks, result.pages)
    records = retrieval.build(result)
    assert len(records) == 1 and records[0]["record_type"] == "table_metadata"
    assert records[0]["blocked_for_qa"]
    assert "TABLE_ROWS_UNAVAILABLE" in records[0]["extraction_risks"]


def test_actual_three_column_ifu_retains_checked_contraindication_leads_at_700_chars(tmp_path):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures/passage_flows/thorecon_page1.json").read_text()
    )
    blocks, fragments = adapt(fixture["docling"], [1])
    result = Result(
        document_id="original",
        filename="thorecon.pdf",
        title="Thorecon",
        sha256=fixture["source"]["sha256"],
        options={},
        blocks=blocks,
        table_fragments=fragments,
        pages=[Page.model_validate(fixture["page"])],
    )
    path = tmp_path / "native.json"
    path.write_text(json.dumps(fixture["docling"]))
    native.retain(result, path, [1], tmp_path)
    assemble(result, path, Options(), False)
    records = retrieval.build(result, retrieval.Config(max_chars=700, overlap_chars=40))
    lead = (
        "The system is contraindicated, including but not limited to patients with the following:"
    )
    for quote in ["Active infection.", "Inadequate tissue coverage of implant site."]:
        matching = [r for r in records if quote in layout.canonical(r["text"])]
        assert matching and all(lead in layout.canonical(r["text"]) for r in matching)
    check_ranges(result, records)
    assert native.manifest(result, tmp_path)["documents"][0]["identity_verified"]
